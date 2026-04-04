#!/usr/bin/env python3
"""mediapipe_test.py — MediaPipe tip 벡터 시각 확인용 (IK / mink 완전 제거)

웹캠 → MediaPipe → delta → mocap_pos 직접 업데이트 → MuJoCo viewer

확인 포인트:
  - 손을 굽히면 구체가 아래로 내려가는가
  - 손을 좌우로 움직이면 구체가 따라 움직이는가
  - 움직임 방향이 직관적으로 맞는가

Usage:
    python3 mediapipe_test.py
    [SPACE] → neutral 재캘리브레이션
    q       → 종료
"""

import time

import cv2
import mujoco
import mujoco.viewer
import mediapipe as mp
import numpy as np
from pathlib import Path

# ── 상수 ──────────────────────────────────────────────────────────────────
MJCF_PATH = Path(__file__).parent / "newAH_mjcf_IK" / "scene.xml"
DT        = 0.01   # 100 Hz
CAM_INDEX = 0
SCALE     = 1.0

# tip site 이름 → mocap body 이름 → mocap index 순서
SITE_NAMES  = ["tip1",          "tip2",          "tip3",          "tip4"]
MOCAP_NAMES = ["finger1_target","finger2_target","finger3_target","finger4_target"]

mp_drawing       = mp.solutions.drawing_utils
mp_drawing_styles = mp.solutions.drawing_styles
mp_hands         = mp.solutions.hands


# ── MediaPipe 처리 ────────────────────────────────────────────────────────

def process_img(hand_proc, image, debug=False):
    """프레임에서 hand-frame 기준 tip 벡터 4개를 반환한다."""
    image.flags.writeable = False
    image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    results = hand_proc.process(image)
    image.flags.writeable = True
    image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)

    tip1 = tip2 = tip3 = tip4 = None

    if not results.multi_hand_landmarks:
        return image, tip1, tip2, tip3, tip4

    for index, classif in enumerate(results.multi_handedness):
        label = classif.classification[0].label
        score = classif.classification[0].score
        if score <= 0.8:
            continue

        lm_world = results.multi_hand_world_landmarks[index]
        lm_norm  = results.multi_hand_landmarks[index]

        def _vec(tip_id, mcp_id):
            return np.array([
                lm_world.landmark[tip_id].x - lm_world.landmark[mcp_id].x,
                lm_world.landmark[tip_id].y - lm_world.landmark[mcp_id].y,
                lm_world.landmark[tip_id].z - lm_world.landmark[mcp_id].z,
            ])

        raw1 = _vec(mp_hands.HandLandmark.INDEX_FINGER_TIP,  mp_hands.HandLandmark.INDEX_FINGER_MCP)
        raw2 = _vec(mp_hands.HandLandmark.MIDDLE_FINGER_TIP, mp_hands.HandLandmark.MIDDLE_FINGER_MCP)
        raw3 = _vec(mp_hands.HandLandmark.RING_FINGER_TIP,   mp_hands.HandLandmark.RING_FINGER_MCP)
        raw4 = _vec(mp_hands.HandLandmark.THUMB_TIP,         mp_hands.HandLandmark.THUMB_MCP)

        def _pt(lm_id):
            lm = lm_norm.landmark[lm_id]
            return np.array([lm.x, lm.y, lm.z])

        origin    = _pt(mp_hands.HandLandmark.WRIST)
        mid_mcp   = _pt(mp_hands.HandLandmark.MIDDLE_FINGER_MCP)
        pinky_mcp = _pt(mp_hands.HandLandmark.PINKY_MCP)
        index_mcp = _pt(mp_hands.HandLandmark.INDEX_FINGER_MCP)

        unit_z = mid_mcp - origin
        unit_z /= np.linalg.norm(unit_z)

        vec_y  = (pinky_mcp - origin) if label == 'Right' else (index_mcp - origin)
        cross_x = np.cross(vec_y, unit_z)
        norm_cx = np.linalg.norm(cross_x)

        if norm_cx < 1e-4:
            continue

        unit_x = cross_x / norm_cx
        unit_y = np.cross(unit_z, unit_x)
        R = np.array([unit_x, -unit_y, unit_z]).reshape((3, 3))

        if debug:
            print(f"[R matrix]:\n{np.round(R, 3)}")

        mp_drawing.draw_landmarks(
            image, lm_norm, mp_hands.HAND_CONNECTIONS,
            mp_drawing_styles.get_default_hand_landmarks_style(),
            mp_drawing_styles.get_default_hand_connections_style(),
        )

        tip1 = _checked(R @ raw1)
        tip2 = _checked(R @ raw2)
        tip3 = _checked(R @ raw3)
        tip4 = _checked(R @ raw4)
        break

    return image, tip1, tip2, tip3, tip4


MAX_RAW = 0.3

def _checked(raw):
    return raw if np.max(np.abs(raw)) <= MAX_RAW else None

def _fmt(v):
    return np.round(v, 4).tolist() if v is not None else "None"


# ── mocap 업데이트 ────────────────────────────────────────────────────────

def update_mocap(data, base_pos, neutral_tip, tip1, tip2, tip3, tip4):
    for i, tip in enumerate([tip1, tip2, tip3, tip4]):
        delta = np.clip(tip - neutral_tip[i], -0.15, 0.15)
        data.mocap_pos[i] = base_pos[i] + delta * SCALE
        print(f"[MOCAP {i}] delta={np.round(delta,4).tolist()} "
              f"→ pos={np.round(data.mocap_pos[i],4).tolist()}")


# ── 메인 ─────────────────────────────────────────────────────────────────

def main():
    # ── MuJoCo 초기화 (mink 없음) ────────────────────────────────────
    model = mujoco.MjModel.from_xml_path(str(MJCF_PATH))
    data  = mujoco.MjData(model)

    # 구체 크기를 눈에 잘 보이도록 키움 (기본 5mm → 20mm)
    for mocap_name in MOCAP_NAMES:
        body_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, mocap_name)
        for gid in range(model.ngeom):
            if model.geom_bodyid[gid] == body_id:
                model.geom_size[gid, 0] = 0.02

    mujoco.mj_forward(model, data)

    # ik_test_visual.py 와 동일한 초기 위치:
    # mink.move_mocap_to_frame 과 동일하게 tip site xpos → mocap_pos 복사
    for site_name, mocap_name in zip(SITE_NAMES, MOCAP_NAMES):
        site_id  = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SITE, site_name)
        body_id  = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, mocap_name)
        mocap_idx = model.body_mocapid[body_id]
        data.mocap_pos[mocap_idx] = data.site_xpos[site_id].copy()

    mujoco.mj_forward(model, data)  # mocap_pos 변경 반영

    base_pos = data.mocap_pos[:4].copy()
    print("[INIT] base_pos (tip site 위치, ik_test_visual 동일):")
    for i, name in enumerate(MOCAP_NAMES):
        print(f"  [{i}] {name}: {np.round(base_pos[i], 4).tolist()}")

    # ── 웹캠 초기화 ──────────────────────────────────────────────────
    cap = cv2.VideoCapture(CAM_INDEX)
    if not cap.isOpened():
        raise RuntimeError(f"웹캠을 열 수 없습니다 (index={CAM_INDEX})")

    print("시작 — [SPACE] neutral 재캘리브레이션 / [q] 종료")

    frame_count  = 0
    neutral_tip  = None
    cam_fail_cnt = 0

    with mujoco.viewer.launch_passive(model, data) as viewer, \
         mp_hands.Hands(model_complexity=0,
                        min_detection_confidence=0.5,
                        min_tracking_confidence=0.5) as hands:

        while viewer.is_running():
            step_start = time.time()
            debug = (frame_count % 30 == 0)
            tip1 = tip2 = tip3 = tip4 = None

            ret, frame = cap.read()
            if not ret:
                cam_fail_cnt += 1
                if cam_fail_cnt % 30 == 1:
                    print(f"[WARN] cap.read() 실패 {cam_fail_cnt}회")
            else:
                cam_fail_cnt = 0
                frame = cv2.flip(frame, 1)
                frame, tip1, tip2, tip3, tip4 = process_img(hands, frame, debug=debug)

                if all(t is not None for t in [tip1, tip2, tip3, tip4]):
                    if neutral_tip is None:
                        neutral_tip = [tip1.copy(), tip2.copy(),
                                       tip3.copy(), tip4.copy()]
                        print(f"[CALIB] neutral 자동 저장: "
                              f"{[np.round(t,4).tolist() for t in neutral_tip]}")
                    update_mocap(data, base_pos, neutral_tip, tip1, tip2, tip3, tip4)
                    mujoco.mj_forward(model, data)  # mocap_pos 변경을 뷰어에 반영

                if debug:
                    print(f"[frame {frame_count}] tip1={_fmt(tip1)} "
                          f"tip2={_fmt(tip2)} tip3={_fmt(tip3)} tip4={_fmt(tip4)}")

                cv2.imshow("MediaPipe Test", frame)

            viewer.sync()

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            elif key == ord(" "):
                if all(t is not None for t in [tip1, tip2, tip3, tip4]):
                    neutral_tip = [tip1.copy(), tip2.copy(),
                                   tip3.copy(), tip4.copy()]
                    print(f"[CALIB] neutral 재저장: "
                          f"{[np.round(t,4).tolist() for t in neutral_tip]}")
                else:
                    print("[CALIB] 손 미감지 — 저장 실패")

            frame_count += 1
            elapsed = time.time() - step_start
            if elapsed < DT:
                time.sleep(DT - elapsed)

    cap.release()
    cv2.destroyAllWindows()
    print()


if __name__ == "__main__":
    main()
