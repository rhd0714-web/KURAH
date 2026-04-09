"""
mujoco_replay_node.py
역할: /hand_commands (Float64MultiArray[9]) 구독 → data.qpos에 직접 쓰기 → MuJoCo viewer 반영
IK 계산 없음. servo_driver_node.py와 동시에 실행하지 않음.
"""

import threading
import rclpy
from rclpy.node import Node
from std_msgs.msg import Float64MultiArray
import mujoco
import mujoco.viewer
import numpy as np

MODEL_PATH = "/home/rhd0714/KURAH/newAH_mjcf_IK/scene.xml"

JOINT_NAMES = [
    "finger1_motor1", "finger1_motor2",
    "finger2_motor1", "finger2_motor2",
    "finger3_motor1", "finger3_motor2",
    "finger4_motor3", "finger4_motor1", "finger4_motor2",
]

VIEWER_HZ = 30


class MuJoCoReplayNode(Node):
    def __init__(self, model, data, joint_ids):
        super().__init__("mujoco_replay_node")

        self.model = model
        self.data = data
        self.joint_ids = joint_ids
        self.lock = threading.Lock()

        self.create_subscription(
            Float64MultiArray,
            "/hand_commands",
            self.hand_commands_cb,
            10,
        )

        self.create_timer(1.0 / VIEWER_HZ, self.viewer_sync_cb)

        self._viewer = None  # set after launch_passive
        self.get_logger().info("MuJoCoReplayNode ready. Waiting for /hand_commands ...")

    def set_viewer(self, viewer):
        self._viewer = viewer

    def hand_commands_cb(self, msg: Float64MultiArray):
        if len(msg.data) != len(self.joint_ids):
            self.get_logger().warn(
                f"Expected {len(self.joint_ids)} values, got {len(msg.data)}"
            )
            return

        with self.lock:
            for i, jid in enumerate(self.joint_ids):
                self.data.qpos[jid] = msg.data[i]
            mujoco.mj_forward(self.model, self.data)

    def viewer_sync_cb(self):
        if self._viewer is None:
            return
        with self.lock:
            self._viewer.sync()


def main():
    rclpy.init()

    model = mujoco.MjModel.from_xml_path(MODEL_PATH)
    data = mujoco.MjData(model)

    joint_ids = []
    for name in JOINT_NAMES:
        jid = model.joint(name).qposadr
        joint_ids.append(jid)

    node = MuJoCoReplayNode(model, data, joint_ids)

    with mujoco.viewer.launch_passive(model, data) as viewer:
        node.set_viewer(viewer)
        try:
            rclpy.spin(node)
        except KeyboardInterrupt:
            pass

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
