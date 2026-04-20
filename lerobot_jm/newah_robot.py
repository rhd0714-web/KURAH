"""
NewAH Robot: SO-ARM100 (6-DoF arm) + AmazingHand (9-DoF hand)
"""

import logging
import time
from functools import cached_property

from lerobot.cameras.utils import make_cameras_from_configs
from lerobot.motors import Motor, MotorNormMode
from lerobot.motors.feetech import FeetechMotorsBus
from lerobot.types import RobotAction, RobotObservation
from lerobot.utils.decorators import check_if_already_connected, check_if_not_connected

from lerobot.robots.robot import Robot
from lerobot.robots.so_follower import SOFollowerRobotConfig

logger = logging.getLogger(__name__)


class NewAHRobot(Robot):
    config_class = SOFollowerRobotConfig
    name = "newah"

    def __init__(self, config, arm_port: str, hand_port: str):
        super().__init__(config)
        self.config = config

        self.arm_bus = FeetechMotorsBus(
            port=arm_port,
            motors={
                "shoulder_pan": Motor(1, "sts3215", MotorNormMode.RANGE_M100_100),
                "shoulder_lift": Motor(2, "sts3215", MotorNormMode.RANGE_M100_100),
                "elbow_flex": Motor(3, "sts3215", MotorNormMode.RANGE_M100_100),
                "wrist_flex": Motor(4, "sts3215", MotorNormMode.RANGE_M100_100),
                "wrist_roll": Motor(5, "sts3215", MotorNormMode.RANGE_M100_100),
                "gripper": Motor(6, "sts3215", MotorNormMode.RANGE_M100_100),
            },
        )

        self.hand_bus = FeetechMotorsBus(
            port=hand_port,
            motors={
                "index_a": Motor(1, "scs0009", MotorNormMode.RANGE_0_100),
                "index_b": Motor(2, "scs0009", MotorNormMode.RANGE_0_100),
                "middle_a": Motor(3, "scs0009", MotorNormMode.RANGE_0_100),
                "middle_b": Motor(4, "scs0009", MotorNormMode.RANGE_0_100),
                "pinky_a": Motor(5, "scs0009", MotorNormMode.RANGE_0_100),
                "pinky_b": Motor(6, "scs0009", MotorNormMode.RANGE_0_100),
                "thumb_a": Motor(7, "scs0009", MotorNormMode.RANGE_0_100),
                "thumb_b": Motor(8, "scs0009", MotorNormMode.RANGE_0_100),
                "thumb_pivot": Motor(9, "scs0009", MotorNormMode.RANGE_0_100),
            },
            protocol_version=1,
        )

        self.cameras = make_cameras_from_configs(config.cameras) if config.cameras else {}

    @property
    def all_motor_names(self):
        return (
            [f"arm.{m}" for m in self.arm_bus.motors]
            + [f"hand.{m}" for m in self.hand_bus.motors]
        )

    @cached_property
    def observation_features(self):
        ft = {f"{name}.pos": float for name in self.all_motor_names}
        for cam_key in self.cameras:
            cfg = self.config.cameras[cam_key]
            ft[cam_key] = (cfg.height, cfg.width, 3)
        return ft

    @cached_property
    def action_features(self):
        return {f"{name}.pos": float for name in self.all_motor_names}

    @property
    def is_connected(self):
        return self.arm_bus.is_connected and self.hand_bus.is_connected

    @property
    def is_calibrated(self):
        return True

    @check_if_already_connected
    def connect(self, calibrate=True):
        self.arm_bus.connect(handshake=False)
        self.hand_bus.connect()
        for cam in self.cameras.values():
            cam.connect()
        logger.info(f"{self} connected.")

    def calibrate(self):
        pass

    def configure(self):
        pass

    @check_if_not_connected
    def get_observation(self):
        obs = {}
        arm_pos = self.arm_bus.sync_read("Present_Position")
        for motor, val in arm_pos.items():
            obs[f"arm.{motor}.pos"] = val
        for motor in self.hand_bus.motors:
            obs[f"hand.{motor}.pos"] = self.hand_bus.read("Present_Position", motor)
        for cam_key, cam in self.cameras.items():
            obs[cam_key] = cam.read_latest()
        return obs

    @check_if_not_connected
    def send_action(self, action):
        arm_goals = {}
        hand_goals = {}
        for key, val in action.items():
            if not key.endswith(".pos"):
                continue
            name = key.removesuffix(".pos")
            if name.startswith("arm."):
                arm_goals[name.removeprefix("arm.")] = val
            elif name.startswith("hand."):
                hand_goals[name.removeprefix("hand.")] = val
        if arm_goals:
            self.arm_bus.sync_write("Goal_Position", arm_goals)
        for motor, val in hand_goals.items():
            self.hand_bus.write("Goal_Position", motor, val)
        return action

    @check_if_not_connected
    def disconnect(self):
        self.arm_bus.disconnect()
        self.hand_bus.disconnect()
        for cam in self.cameras.values():
            cam.disconnect()
        logger.info(f"{self} disconnected.")
