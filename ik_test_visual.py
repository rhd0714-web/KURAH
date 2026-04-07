#!/usr/bin/env python3
"""ik_test_visual.py — 단독 실행 IK 테스트 (dora / ROS2 없음)

웹캠 → MediaPipe 손 추적 → Mink QP IK → MuJoCo viewer 시각화

참고 원본:
  - MediaPipe 로직: AmazingHand-main/Demo/HandTracking/HandTracking/main.py
  - Mink IK 로직 : AmazingHand-main/Demo/AHSimulation/AHSimulation/mj_mink_right.py

관절 추출은 mj_mink_right.py(8 DoF) 가 아닌 ik_node.py 의 JOINT_NAMES 기준
(finger4_motor3 포함, 총 9 DoF)으로 작성.

Usage:
    python3 ik_test_visual.py
    q → 종료
"""

import time

import cv2
import mujoco
import mujoco.viewer
import mink
import mediapipe as mp
import numpy as np
from pathlib import Path

# ── 경로 / 상수 ───────────────────────────────────────────────────────────
MJCF_PATH = Path(__file__).parent / "newAH_mjcf_IK" / "scene.xml"
DT = 0.01        # 100 Hz 목표
CAM_INDEX = 0    # 웹캠 인덱스 — /dev/video6 확인됨 (안 열리면 7로 변경)
DEBUG = False    # True: 터미널 로그 출력 / False: 로그 억제

# ik_node.py 의 JOINT_NAMES 기준 — finger4_motor3 포함 총 9개
# (mj_mink_right.py 는 finger4_motor3 없이 8개만 처리했으나 newAH 는 9 DoF)
JOINT_NAMES = [
    "finger1_motor1",  # [0]  검지 motor1  (서보 ID 1)
    "finger1_motor2",  # [1]  검지 motor2  (서보 ID 2)
    "finger2_motor1",  # [2]  중지 motor1  (서보 ID 3)
    "finger2_motor2",  # [3]  중지 motor2  (서보 ID 4)
    "finger3_motor1",  # [4]  약지 motor1  (서보 ID 5)
    "finger3_motor2",  # [5]  약지 motor2  (서보 ID 6)
    "finger4_motor1",  # [6]  엄지 motor1  (서보 ID 7)
    "finger4_motor2",  # [7]  엄지 motor2  (서보 ID 8)
    "finger4_motor3",  # [8]  엄지 motor3  (서보 ID 9, range -1.0~1.0 rad)
]

mp_drawing = mp.solutions.drawing_utils
mp_drawing_styles = mp.solutions.drawing_styles
mp_hands = mp.solutions.hands


# ── MediaPipe 처리 (main.py 로직 그대로) ─────────────────────────────────

def process_img(hand_proc, image, debug=True):
    """웹캠 프레임에서 tip 벡터 4개를 추출한다.

    Returns:
        image: 랜드마크가 그려진 BGR 프레임
        tip1..tip4: numpy array[3] (검지/중지/약지/엄지),
                    손이 없으면 None
    """
    image.flags.writeable = False
    image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    results = hand_proc.process(image)
    image.flags.writeable = True
    image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)

    r_tip1 = r_tip2 = r_tip3 = r_tip4 = None

    if not results.multi_hand_landmarks:
        if debug:
            print("[MediaPipe] 손 미감지")
        return image, r_tip1, r_tip2, r_tip3, r_tip4

    for index, handedness_classif in enumerate(results.multi_handedness):
        label = handedness_classif.classification[0].label
        score = handedness_classif.classification[0].score
        if debug:
            print(f"[MediaPipe] 감지: label={label}, score={score:.3f}"
                  + (" (score≤0.8 → 무시)" if score <= 0.8 else ""))
        if score <= 0.8:
            continue

        # world landmarks (metric) — tip 벡터 계산용
        lm_world = results.multi_hand_world_landmarks[index]
        # normalized landmarks — 좌표계 구성 + 드로잉용
        lm_norm = results.multi_hand_landmarks[index]

        # ── tip 벡터: TIP - MCP (world/metric) ───────────────────────
        def _vec(tip_lm, mcp_lm):
            return np.array([
                lm_world.landmark[tip_lm].x - lm_world.landmark[mcp_lm].x,
                lm_world.landmark[tip_lm].y - lm_world.landmark[mcp_lm].y,
                lm_world.landmark[tip_lm].z - lm_world.landmark[mcp_lm].z,
            ])

        raw1 = _vec(mp_hands.HandLandmark.INDEX_FINGER_TIP,  mp_hands.HandLandmark.INDEX_FINGER_MCP)
        raw2 = _vec(mp_hands.HandLandmark.MIDDLE_FINGER_TIP, mp_hands.HandLandmark.MIDDLE_FINGER_MCP)
        raw3 = _vec(mp_hands.HandLandmark.RING_FINGER_TIP,   mp_hands.HandLandmark.RING_FINGER_MCP)
        raw4 = _vec(mp_hands.HandLandmark.THUMB_TIP,         mp_hands.HandLandmark.THUMB_MCP)

        # ── 손 좌표계 구성 (normalized landmarks 기준) ───────────────
        def _pt(lm_id):
            lm = lm_norm.landmark[lm_id]
            return np.array([lm.x, lm.y, lm.z])

        origin    = _pt(mp_hands.HandLandmark.WRIST)
        mid_mcp   = _pt(mp_hands.HandLandmark.MIDDLE_FINGER_MCP)
        pinky_mcp = _pt(mp_hands.HandLandmark.PINKY_MCP)
        index_mcp = _pt(mp_hands.HandLandmark.INDEX_FINGER_MCP)

        unit_z = mid_mcp - origin
        unit_z = unit_z / np.linalg.norm(unit_z)

        vec_towards_y = (pinky_mcp - origin) if label == 'Right' else (index_mcp - origin)

        cross_x = np.cross(vec_towards_y, unit_z)
        cross_x_norm = np.linalg.norm(cross_x)

        # ── degenerate 자세 감지 (edge-on) ───────────────────────────
        # 손이 카메라 기준 옆으로 돌아가면 cross_x_norm → 0 → unit_x 폭발.
        if debug:
            print(f"[MediaPipe] cross_x_norm: {cross_x_norm:.6f}")
        if cross_x_norm < 1e-4:
            if debug:
                print(f"[MediaPipe] degenerate 자세 skip (cross_norm={cross_x_norm:.6f})")
            continue

        unit_x = cross_x / cross_x_norm
        unit_y = np.cross(unit_z, unit_x)

        R = np.array([unit_x, -unit_y, unit_z]).reshape((3, 3))

        if debug:
            print(f"[R matrix]:\n{np.round(R, 3)}")

        # ── 드로잉 ───────────────────────────────────────────────────
        mp_drawing.draw_landmarks(
            image, lm_norm, mp_hands.HAND_CONNECTIONS,
            mp_drawing_styles.get_default_hand_landmarks_style(),
            mp_drawing_styles.get_default_hand_connections_style(),
        )

        # score > 0.8 통과한 첫 번째 손을 무조건 사용 (label 무관)
        r_tip1 = _checked(R @ raw1)
        r_tip2 = _checked(R @ raw2)
        r_tip3 = _checked(R @ raw3)
        r_tip4 = _checked(R @ raw4)
        break  # 첫 번째 유효 손만 사용

    return image, r_tip1, r_tip2, r_tip3, r_tip4


MAX_RAW = 0.3  # fingertip-MCP 최대 허용 거리 (생리학적 한계 ~0.15m, 여유 2배)

def _checked(raw):
    """raw 벡터 크기가 MAX_RAW 초과이면 None 반환 (2차 outlier 방어선)."""
    return raw if np.max(np.abs(raw)) <= MAX_RAW else None


def _fmt(v):
    return np.round(v, 4).tolist() if v is not None else "None"


# ── mocap 업데이트 (mj_mink_right.py write_mocap_pos 그대로) ─────────────

SCALE = 1  # 사람 손 6cm × 0.6 → ~3.6cm 이동 (실측 후 조정)

# MediaPipe hand frame → MuJoCo world frame 회전 행렬
#   hand axis 0 (palm normal, unit_x)         → world +x
#   hand axis 1 (index→pinky, −unit_y)        → world −y  (MuJoCo y = ring→index)
#   hand axis 2 (finger direction, unit_z)    → world +z
# y축만 반전: 나머지 두 축은 방향이 일치함.
# ※ 실제 로봇 자세에 따라 행 순서/부호 조정 필요 (캘리브레이션 포인트)
R_HAND_TO_WORLD = np.array([
    [1,  0, 0],   # world x ← hand axis 0
    [0,  1, 0],   # world y ← hand axis 1
    [0,  0, 1],   # world z ← hand axis 2
], dtype=float)


def write_mocap_pos(data, base_pos, neutral_tip, tip1, tip2, tip3, tip4):
    """mocap_pos[i] = base_pos[i] + R_HAND_TO_WORLD @ clip(tip_i - neutral_tip[i]) * SCALE"""
    for i, tip in enumerate([tip1, tip2, tip3, tip4]):
        delta = tip - neutral_tip[i]
        delta = np.clip(delta, -0.15, 0.15)  # 15cm 이상 변화 무시
        data.mocap_pos[i] = base_pos[i] + R_HAND_TO_WORLD @ delta * SCALE
        if DEBUG:
            print(f"[MOCAP {i}] delta={np.round(delta,4).tolist()} "
                  f"→ pos={np.round(data.mocap_pos[i],4).tolist()}")


# ── 메인 ─────────────────────────────────────────────────────────────────

def main():
    # ── MuJoCo / Mink 초기화 ─────────────────────────────────────────
    model = mujoco.MjModel.from_xml_path(str(MJCF_PATH))
    configuration = mink.Configuration(model)
    data = configuration.data

    eq_task      = mink.EqualityConstraintTask(model, cost=1000.0)
    posture_task = mink.PostureTask(model, cost=1e-2)
    task1 = mink.FrameTask('tip1', 'site', position_cost=1.0, orientation_cost=0.0, lm_damping=1.0)
    task2 = mink.FrameTask('tip2', 'site', position_cost=1.0, orientation_cost=0.0, lm_damping=1.0)
    task3 = mink.FrameTask('tip3', 'site', position_cost=1.0, orientation_cost=0.0, lm_damping=1.0)
    task4 = mink.FrameTask('tip4', 'site', position_cost=1.0, orientation_cost=0.0, lm_damping=1.0)
    tasks = [eq_task, posture_task, task1, task2, task3, task4]

    posture_task.set_target_from_configuration(configuration)
    mink.move_mocap_to_frame(model, data, "finger1_target", "tip1", "site")
    mink.move_mocap_to_frame(model, data, "finger2_target", "tip2", "site")
    mink.move_mocap_to_frame(model, data, "finger3_target", "tip3", "site")
    mink.move_mocap_to_frame(model, data, "finger4_target", "tip4", "site")

    # 초기 mocap 위치를 base_pos로 저장
    base_pos = data.mocap_pos[:4].copy()
    print("[INIT] move_mocap_to_frame 완료 — 초기 mocap_pos (= base_pos):")
    for i, name in enumerate(["finger1_target", "finger2_target",
                               "finger3_target", "finger4_target"]):
        print(f"  base_pos[{i}] ({name}): {np.round(base_pos[i], 4).tolist()}")

    # 관절 ID 사전 계산 (ik_node.py 방식 — mj_name2id로 안정적 인덱싱)
    joint_ids = [
        mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, name)
        for name in JOINT_NAMES
    ]
    for name, jid in zip(JOINT_NAMES, joint_ids):
        if jid == -1:
            print(f"[WARN] Joint '{name}' not found in MJCF — 관절 이름 확인 필요")

    # ── 웹캠 초기화 ──────────────────────────────────────────────────
    cap = cv2.VideoCapture(CAM_INDEX)
    if not cap.isOpened():
        raise RuntimeError(f"웹캠을 열 수 없습니다 (VideoCapture({CAM_INDEX}))\n"
                           "  → v4l2-ctl --list-devices  로 올바른 인덱스 확인 후\n"
                           "  → CAM_INDEX 상수를 수정하세요")

    print("IK test 시작 — [SPACE] neutral 재캘리브레이션 / [q] 종료")

    frame_count = 0
    neutral_tip = None   # 첫 손 감지 시 자동 저장, 스페이스바로 재캘리브레이션
    cam_fail_count = 0   # cap.read() 연속 실패 횟수

    with mujoco.viewer.launch_passive(model, data) as viewer, \
         mp_hands.Hands(model_complexity=0,
                        min_detection_confidence=0.5,
                        min_tracking_confidence=0.5) as hands:

        while viewer.is_running():
            step_start = time.time()
            debug = DEBUG and (frame_count % 30 == 0)
            tip1 = tip2 = tip3 = tip4 = None

            # ── 카메라 프레임 처리 ────────────────────────────────────
            ret, frame = cap.read()
            if not ret:
                cam_fail_count += 1
                if cam_fail_count % 30 == 1:  # 첫 실패 및 30회마다 경고
                    print(f"[WARN] cap.read() 실패 {cam_fail_count}회 연속 — 카메라 연결 확인")
            else:
                cam_fail_count = 0
                frame = cv2.flip(frame, 1)
                frame, tip1, tip2, tip3, tip4 = process_img(hands, frame,
                                                             debug=debug)

                if all(t is not None for t in [tip1, tip2, tip3, tip4]):
                    if neutral_tip is None:
                        neutral_tip = [tip1.copy(), tip2.copy(),
                                       tip3.copy(), tip4.copy()]
                        print(f"[CALIB] neutral_tip 자동 저장: "
                              f"tip1={np.round(neutral_tip[0],4).tolist()}, "
                              f"tip2={np.round(neutral_tip[1],4).tolist()}, "
                              f"tip3={np.round(neutral_tip[2],4).tolist()}, "
                              f"tip4={np.round(neutral_tip[3],4).tolist()}")
                    write_mocap_pos(data, base_pos, neutral_tip, tip1, tip2, tip3, tip4)

                # ── 디버그: tip 벡터 (30프레임마다) ──────────────────
                if debug:
                    print(f"[frame {frame_count}] tip vectors:")
                    print(f"  tip1(검지): {_fmt(tip1)}")
                    print(f"  tip2(중지): {_fmt(tip2)}")
                    print(f"  tip3(약지): {_fmt(tip3)}")
                    print(f"  tip4(엄지): {_fmt(tip4)}")

                cv2.imshow("MediaPipe Hands", frame)

            # ── 디버그: mocap_pos (30프레임마다) ─────────────────────
            if debug:
                print(f"[frame {frame_count}] mocap_pos:")
                for i in range(4):
                    print(f"  mocap_pos[{i}]: {np.round(data.mocap_pos[i], 4).tolist()}")

            # ── IK 풀기 (손 미감지 또는 neutral 미저장 시 건너뜀) ────
            if all(t is not None for t in [tip1, tip2, tip3, tip4]) and neutral_tip is not None:
                task1.set_target(mink.SE3.from_mocap_name(model, data, "finger1_target"))
                task2.set_target(mink.SE3.from_mocap_name(model, data, "finger2_target"))
                task3.set_target(mink.SE3.from_mocap_name(model, data, "finger3_target"))
                task4.set_target(mink.SE3.from_mocap_name(model, data, "finger4_target"))

                vel = mink.solve_ik(configuration, tasks, DT, "quadprog", 1e-5)
                configuration.integrate_inplace(vel, DT)

                # ── 관절각 터미널 출력 (디버그) — 총 9개 ──────────────
                motor_pos = np.array([data.joint(jid).qpos[0] for jid in joint_ids])
                if DEBUG:
                    print(f"joints(rad): {np.round(motor_pos, 3)}", end="\r")

            # ── viewer 갱신 ───────────────────────────────────────────
            viewer.sync()

            # ── 키 입력 처리 ─────────────────────────────────────────
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            elif key == ord(" "):
                if all(t is not None for t in [tip1, tip2, tip3, tip4]):
                    neutral_tip = [tip1.copy(), tip2.copy(),
                                   tip3.copy(), tip4.copy()]
                    print(f"[CALIB] neutral_tip 저장 완료: "
                          f"tip1={np.round(neutral_tip[0],4).tolist()}, "
                          f"tip2={np.round(neutral_tip[1],4).tolist()}, "
                          f"tip3={np.round(neutral_tip[2],4).tolist()}, "
                          f"tip4={np.round(neutral_tip[3],4).tolist()}")
                else:
                    print("[CALIB] 손이 감지되지 않아 neutral_tip 저장 실패")

            frame_count += 1

            # ── 루프 속도 제한 ────────────────────────────────────────
            elapsed = time.time() - step_start
            if elapsed < DT:
                time.sleep(DT - elapsed)

    cap.release()
    cv2.destroyAllWindows()
    print()  # 터미널 개행 정리


if __name__ == "__main__":
    main()
