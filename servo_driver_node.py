"""ROS2 node: /hand_commands → SCS0009 servo control via rustypot.

Subscribes to /hand_commands (Float64MultiArray[9]) and forwards
joint angles to the AmazingHand finger servos.

Topic layout (index → joint → servo ID):
  [0] finger1_motor1 → ID 1
  [1] finger1_motor2 → ID 2
  [2] finger2_motor1 → ID 3
  [3] finger2_motor2 → ID 4
  [4] finger3_motor1 → ID 5
  [5] finger3_motor2 → ID 6
  [6] finger4_motor3 → ID 9
  [7] finger4_motor1 → ID 7
  [8] finger4_motor2 → ID 8

Usage:
  python servo_driver_node.py
"""

import numpy as np
import rclpy
from rclpy.node import Node
from std_msgs.msg import Float64MultiArray
from rustypot import Scs0009PyController

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SCS_PORT     = "/dev/ttyACM0"
SCS_BAUDRATE = 1_000_000

# Servo IDs in JOINT_NAMES order (must match mediapipe_new.py JOINT_NAMES)
SERVO_IDS = [1, 2, 3, 4, 5, 6, 9, 7, 8]

# ctrlrange (rad) from MJCF — actuator inheritrange=1 copies joint range
CTRL_RANGE = [
    (-1.3697, 1.7718),   # finger1_motor1
    (-1.6860, 1.4556),   # finger1_motor2
    (-1.3910, 1.7506),   # finger2_motor1
    (-1.5925, 1.5491),   # finger2_motor2
    (-1.4031, 1.7385),   # finger3_motor1
    (-1.6228, 1.5188),   # finger3_motor2
    (-1.0000, 1.0000),   # finger4_motor3
    (-1.5837, 1.5579),   # finger4_motor1
    (-1.7790, 1.3626),   # finger4_motor2
]

# Per-joint additive offset (rad) — fill in after physical calibration
SERVO_OFFSET = [     0.0,    # [0] finger1_motor1  (0에 가까움 → 보정 불필요)
    +0.243,   # [1] finger1_motor2 
     0.0,    # [2] finger2_motor1
    +0.177,   # [3] finger2_motor2 
     0.0,    # [4] finger3_motor1
    +0.268,   # [5] finger3_motor2
     0.0,    # [6] finger4_motor3
     0.0,    # [7] finger4_motor1
     0.0,    # [8] finger4_motor2
]

# Per-joint direction: +1 = same as IK, -1 = inverted (servo mounted opposite)
# Tune one motor at a time: set all others to 0 in SERVO_OFFSET and test
SERVO_DIRECTION = [1, 1, 1, 1, 1, 1, 1, -1, -1]

# Goal speed sent before every position command (0 = max, 1–1023 = scaled)
SERVO_SPEED = 100

# ---------------------------------------------------------------------------
# STS3215 팔 제어 자리 (나중에 /arm_commands topic 추가 시 여기 구현)
# STS_PORT     = "/dev/ttyUSB1"
# STS_BAUDRATE = 1_000_000
# ARM_SERVO_IDS = [...]  # arm_joint1~6 servo IDs
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Node
# ---------------------------------------------------------------------------

class ServoDriverNode(Node):
    def __init__(self, scs: Scs0009PyController):
        super().__init__("servo_driver_node")
        self._scs = scs
        # Set speed once at startup — no need to repeat every callback
        try:
            scs.sync_write_goal_speed(SERVO_IDS, [SERVO_SPEED] * 9)
            self.get_logger().info(f"Servo speed set to {SERVO_SPEED}")
        except Exception as e:
            self.get_logger().error(f"Failed to set servo speed: {e}")
        self.create_subscription(
            Float64MultiArray,
            "/hand_commands",
            self._hand_cb,
            10,
        )
        self.get_logger().info("ServoDriverNode ready — listening on /hand_commands")

    def _hand_cb(self, msg: Float64MultiArray):
        if len(msg.data) != 9:
            self.get_logger().warn(
                f"Expected 9 values, got {len(msg.data)} — skipping"
            )
            return

        try:
            rads = []
            for i, raw in enumerate(msg.data):
                lo, hi = CTRL_RANGE[i]
                val = float(np.clip(raw * SERVO_DIRECTION[i], lo, hi)) + SERVO_OFFSET[i]
                rads.append(val)

            self._scs.sync_write_goal_position(SERVO_IDS, rads)

        except Exception as e:
            self.get_logger().error(f"servo write error: {e}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    rclpy.init()
    scs = Scs0009PyController(serial_port=SCS_PORT, baudrate=SCS_BAUDRATE, timeout=0.02,)

    # STS3215 초기화 자리 (팔 제어 추가 시)
    # sts = Sts3215PyController(serial_port=STS_PORT, baudrate=STS_BAUDRATE)

    node = ServoDriverNode(scs)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
