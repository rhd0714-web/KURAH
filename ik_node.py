#!/usr/bin/env python3
"""IK Node — Mink QP IK solver wrapped as a ROS2 node.

MJCF: newAH_mjcf_IK/scene.xml  (newAH.xml 포함)

Subscribes : /tip_vectors    (Float64MultiArray[12])
             [tip1_x, tip1_y, tip1_z,
              tip2_x, tip2_y, tip2_z,
              tip3_x, tip3_y, tip3_z,
              tip4_x, tip4_y, tip4_z]
Publishes  : /joint_commands (Float64MultiArray[9])  단위: rad
             [0] finger1_motor1   (검지  motor1, 서보 ID 1)
             [1] finger1_motor2   (검지  motor2, 서보 ID 2)
             [2] finger2_motor1   (중지  motor1, 서보 ID 3)
             [3] finger2_motor2   (중지  motor2, 서보 ID 4)
             [4] finger3_motor1   (약지  motor1, 서보 ID 5)
             [5] finger3_motor2   (약지  motor2, 서보 ID 6)
             [6] finger4_motor1   (엄지  motor1, 서보 ID 7)
             [7] finger4_motor2   (엄지  motor2, 서보 ID 8)
             [8] finger4_motor3  (엄지  motor3, 서보 ID 9, range -1.0~1.0 rad)
Timer      : 100 Hz (DT = 0.01 s)
"""

import mujoco
import mink
import numpy as np
import rclpy
from pathlib import Path
from rclpy.node import Node
from std_msgs.msg import Float64MultiArray

# newAH_mjcf_IK 기준 경로 (ik_node.py 가 KURAH 루트에 위치)
MJCF_PATH = Path(__file__).parent / "newAH_mjcf_IK" / "scene.xml"

# 관절 이름 → motor_pos 인덱스 순서
# newAH_mjcf_IK/newAH.xml 의 실제 관절 이름 기준.
# 엄지 3번째 DoF: finger4_motor3 (range -1.0~1.0 rad, 서보 ID 9)
JOINT_NAMES = [
    "finger1_motor1",   # [0]  검지 motor1  (서보 ID 1)
    "finger1_motor2",   # [1]  검지 motor2  (서보 ID 2)
    "finger2_motor1",   # [2]  중지 motor1  (서보 ID 3)
    "finger2_motor2",   # [3]  중지 motor2  (서보 ID 4)
    "finger3_motor1",   # [4]  약지 motor1  (서보 ID 5)
    "finger3_motor2",   # [5]  약지 motor2  (서보 ID 6)
    "finger4_motor1",   # [6]  엄지 motor1  (서보 ID 7)
    "finger4_motor2",   # [7]  엄지 motor2  (서보 ID 8)
    "finger4_motor3",   # [8]  엄지 motor3  (서보 ID 9, range -1.0~1.0 rad)
]

SOLVER = "quadprog"
DT = 0.01  # 100 Hz


class IKNode(Node):
    def __init__(self):
        super().__init__('ik_node')

        # ── Mink / MuJoCo 초기화 ─────────────────────────────────────────
        model = mujoco.MjModel.from_xml_path(str(MJCF_PATH))
        self.configuration = mink.Configuration(model)
        self.model = self.configuration.model
        self.data = self.configuration.data

        # ── Tasks ────────────────────────────────────────────────────────
        self.eq_task = mink.EqualityConstraintTask(self.model, cost=1000.0)
        self.posture_task = mink.PostureTask(self.model, cost=1e-2)

        self.task1 = mink.FrameTask(
            frame_name='tip1', frame_type='site',
            position_cost=1.0, orientation_cost=0.0, lm_damping=1.0)
        self.task2 = mink.FrameTask(
            frame_name='tip2', frame_type='site',
            position_cost=1.0, orientation_cost=0.0, lm_damping=1.0)
        self.task3 = mink.FrameTask(
            frame_name='tip3', frame_type='site',
            position_cost=1.0, orientation_cost=0.0, lm_damping=1.0)
        self.task4 = mink.FrameTask(
            frame_name='tip4', frame_type='site',
            position_cost=1.0, orientation_cost=0.0, lm_damping=1.0)

        self.tasks = [
            self.eq_task,
            self.posture_task,
            self.task1,
            self.task2,
            self.task3,
            self.task4,
        ]

        # posture 기준: 기본 자세 (newAH 에 keyframe 없으므로 현재 configuration 사용)
        self.posture_task.set_target_from_configuration(self.configuration)

        # mocap target 을 각 fingertip site 초기 위치로 이동
        mink.move_mocap_to_frame(self.model, self.data, "finger1_target", "tip1", "site")
        mink.move_mocap_to_frame(self.model, self.data, "finger2_target", "tip2", "site")
        mink.move_mocap_to_frame(self.model, self.data, "finger3_target", "tip3", "site")
        mink.move_mocap_to_frame(self.model, self.data, "finger4_target", "tip4", "site")

        # 관절 ID 사전 계산 (mj_name2id — Mink 버전 무관하게 안정적)
        self._joint_ids = [
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_JOINT, name)
            for name in JOINT_NAMES
        ]
        for name, jid in zip(JOINT_NAMES, self._joint_ids):
            if jid == -1:
                self.get_logger().error(f"Joint '{name}' not found in MJCF — 관절 이름 확인 필요")

        self.motor_pos = np.zeros(9)

        # ── ROS2 인터페이스 ──────────────────────────────────────────────
        self.sub = self.create_subscription(
            Float64MultiArray, '/tip_vectors', self._update_target, 10)
        self.pub = self.create_publisher(
            Float64MultiArray, '/joint_commands', 10)
        self.timer = self.create_timer(DT, self._ik_callback)

        self.get_logger().info(
            f"IK node started | MJCF: {MJCF_PATH}\n"
            f"Joints: {JOINT_NAMES}")

    # ── 콜백 ─────────────────────────────────────────────────────────────

    def _update_target(self, msg: Float64MultiArray):
        """/tip_vectors 수신 → mocap_pos 갱신.

        스케일 ×1.5 + 오프셋은 mj_mink_right.py write_mocap_pos() 그대로 유지.
        손목 2 DoF 추가 후 Phase 1 완료 시점에 실측으로 재보정 필요.
        """
        d = list(msg.data)
        if len(d) < 12:
            self.get_logger().warn(
                f"/tip_vectors: 12 floats 필요, {len(d)} 수신")
            return

        tip1, tip2 = d[0:3], d[3:6]
        tip3, tip4 = d[6:9], d[9:12]

        self.data.mocap_pos[0] = [
            tip1[0]*1.5 - 0.025, tip1[1]*1.5 + 0.022, tip1[2]*1.5 + 0.098]  # 검지
        self.data.mocap_pos[1] = [
            tip2[0]*1.5 - 0.025, tip2[1]*1.5 - 0.009, tip2[2]*1.5 + 0.092]  # 중지
        self.data.mocap_pos[2] = [
            tip3[0]*1.5 - 0.025, tip3[1]*1.5 - 0.040, tip3[2]*1.5 + 0.082]  # 약지
        self.data.mocap_pos[3] = [
            tip4[0]*1.5 + 0.024, tip4[1]*1.5 + 0.019, tip4[2]*1.5 + 0.017]  # 엄지

    def _ik_callback(self):
        """100 Hz: IK 풀기 → 관절각 추출 → /joint_commands 발행."""
        # mocap 위치 → FrameTask 목표 설정
        self.task1.set_target(
            mink.SE3.from_mocap_name(self.model, self.data, "finger1_target"))
        self.task2.set_target(
            mink.SE3.from_mocap_name(self.model, self.data, "finger2_target"))
        self.task3.set_target(
            mink.SE3.from_mocap_name(self.model, self.data, "finger3_target"))
        self.task4.set_target(
            mink.SE3.from_mocap_name(self.model, self.data, "finger4_target"))

        # IK 풀기 + 적분
        vel = mink.solve_ik(self.configuration, self.tasks, DT, SOLVER, 1e-5)
        self.configuration.integrate_inplace(vel, DT)

        # 관절각 추출
        for i, jid in enumerate(self._joint_ids):
            self.motor_pos[i] = self.data.joint(jid).qpos[0]

        # 발행
        out = Float64MultiArray()
        out.data = self.motor_pos.tolist()
        self.pub.publish(out)


def main():
    rclpy.init()
    node = IKNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
    