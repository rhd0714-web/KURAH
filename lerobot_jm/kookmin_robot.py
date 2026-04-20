# 팔 모터 (ID: 1~6) - STS3215, protocol 0
ARM_MOTORS = {
    "shoulder_pan": (1, "sts3215"),
    "shoulder_lift": (2, "sts3215"),
    "elbow_flex": (3, "sts3215"),
    "wrist_flex": (4, "sts3215"),
    "wrist_roll": (5, "sts3215"),
    "gripper": (6, "sts3215"),
}

# 핸드 모터 (ID: 1~9) - SCS0009, protocol 1, 별도 USB 버스
HAND_MOTORS = {
    "thumb_base": (1, "scs0009"),
    "thumb_tip": (2, "scs0009"),
    "index_base": (3, "scs0009"),
    "index_tip": (4, "scs0009"),
    "middle_base": (5, "scs0009"),
    "middle_tip": (6, "scs0009"),
    "ring": (7, "scs0009"),
    "pinky": (8, "scs0009"),
    "palm": (9, "scs0009"),
}
