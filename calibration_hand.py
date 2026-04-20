"""SCS0009 서보 캘리브레이션 스크립트.

MuJoCo에서 qpos=0 상태의 자세를 실제 핸드로 재현한 뒤 서보 틱을 읽어
SERVO_OFFSET을 계산하고 servo_driver_node.py에 붙여 넣을 수 있는 형태로 출력.

기준: MJCF qpos=0 자세 = 각 관절의 0 rad 기준점
변환식: SERVO_OFFSET[i] = (current_tick - 512) / 195.6
        → rustypot: tick = 512 + angle_rad * 195.6 이므로 부호 그대로 사용

Usage:
    python3 calibration_hand.py
"""

import time
import serial

# ---------------------------------------------------------------------------
# Constants (servo_driver_node.py와 동일)
# ---------------------------------------------------------------------------

SCS_PORT     = "/dev/ttyACM0"
SCS_BAUDRATE = 1_000_000

SERVO_IDS = [1, 2, 3, 4, 5, 6, 9, 7, 8]

JOINT_NAMES = [
    "finger1_motor1",  # [0] ID 1
    "finger1_motor2",  # [1] ID 2
    "finger2_motor1",  # [2] ID 3
    "finger2_motor2",  # [3] ID 4
    "finger3_motor1",  # [4] ID 5
    "finger3_motor2",  # [5] ID 6
    "finger4_motor3",  # [6] ID 9
    "finger4_motor1",  # [7] ID 7
    "finger4_motor2",  # [8] ID 8
]

TICKS_PER_RAD = 195.6  # SCS0009: 1024 ticks / (2π * ...) ≈ 195.6
NEUTRAL_TICK  = 512    # MJCF 0 rad 기준 틱

CTRL_RANGE = [
    (-1.3697, 1.7718),   # [0] finger1_motor1
    (-1.6860, 1.4556),   # [1] finger1_motor2
    (-1.3910, 1.7506),   # [2] finger2_motor1
    (-1.5925, 1.5491),   # [3] finger2_motor2
    (-1.4031, 1.7385),   # [4] finger3_motor1
    (-1.6228, 1.5188),   # [5] finger3_motor2
    (-1.0000, 1.0000),   # [6] finger4_motor3
    (-1.5837, 1.5579),   # [7] finger4_motor1
    (-1.7790, 1.3626),   # [8] finger4_motor2
]

# SCS0009 레지스터 주소
ADDR_TORQUE_ENABLE    = 40
ADDR_PRESENT_POSITION = 56


# ---------------------------------------------------------------------------
# SCS 프로토콜 헬퍼 (pyserial 직접 구현)
# ---------------------------------------------------------------------------

def _checksum(data: list[int]) -> int:
    return (~sum(data)) & 0xFF


def _write1(ser: serial.Serial, servo_id: int, addr: int, value: int):
    """1바이트 WRITE 패킷 전송."""
    packet = [servo_id, 4, 0x03, addr, value]
    frame = bytes([0xFF, 0xFF] + packet + [_checksum(packet)])
    ser.reset_input_buffer()
    ser.write(frame)
    time.sleep(0.002)


def _read2(ser: serial.Serial, servo_id: int, addr: int) -> int | None:
    """2바이트 READ 패킷 전송 후 응답 파싱. 실패 시 None."""
    packet = [servo_id, 4, 0x02, addr, 2]
    frame = bytes([0xFF, 0xFF] + packet + [_checksum(packet)])
    ser.reset_input_buffer()
    ser.write(frame)
    time.sleep(0.005)

    # 응답: FF FF ID LEN ERROR POS_L POS_H CHECKSUM (8바이트)
    resp = ser.read(8)
    if len(resp) < 8 or resp[0] != 0xFF or resp[1] != 0xFF:
        return None
    return (resp[6] << 8) | resp[5]


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    ser = serial.Serial(SCS_PORT, baudrate=SCS_BAUDRATE, timeout=0.1)

    # 1. 토크 OFF (개별 write)
    print("토크 OFF 중...")
    for sid in SERVO_IDS:
        _write1(ser, sid, ADDR_TORQUE_ENABLE, 0)
    print("토크 OFF 완료. 서보를 손으로 움직일 수 있습니다.\n")

    # 2. 안내
    input("MuJoCo viewer에서 qpos=0 상태 자세를 실제 핸드로 재현한 뒤 Enter를 누르세요... ")

    # 3. 현재 서보 위치 읽기 (raw tick)
    ticks = []
    for sid in SERVO_IDS:
        tick = _read2(ser, sid, ADDR_PRESENT_POSITION)
        if tick is None:
            print(f"  경고: ID {sid} 읽기 실패 — 512(중립)으로 대체")
            tick = 512
        ticks.append(tick)

    ser.close()
    print(f"raw ticks: {ticks}")

    # Big Endian 바이트 스왑 + 10-bit 마스킹
    ticks = [((t & 0xFF) << 8 | (t >> 8) & 0xFF) & 0x3FF for t in ticks]
    print(f"변환된 ticks: {ticks}")

    # 4. 오프셋 계산
    offsets = []
    for i, (tick, name, sid) in enumerate(zip(ticks, JOINT_NAMES, SERVO_IDS)):
        offset_rad = (tick - NEUTRAL_TICK) / TICKS_PER_RAD
        offsets.append(offset_rad)
        lo, hi = CTRL_RANGE[i]
        warn = "  ⚠️ ctrlrange 초과 — 자세 재조정 필요" if not (lo <= offset_rad <= hi) else ""
        print(f"  [{i}] {name:20s}  ID={sid}  tick={tick:4d}  offset={offset_rad:+.4f} rad{warn}")

    # 5. 복붙용 출력
    print("\n" + "=" * 60)
    print("servo_driver_node.py의 SERVO_OFFSET에 붙여넣기:")
    print("=" * 60)
    print("SERVO_OFFSET = [")
    for i, (offset, name) in enumerate(zip(offsets, JOINT_NAMES)):
        print(f"    {offset:+.4f},   # [{i}] {name}")
    print("]")


if __name__ == "__main__":
    main()
