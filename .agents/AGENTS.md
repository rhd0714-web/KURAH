# AmazingHand 프로젝트 — AI 팀 구성 및 프로젝트 컨텍스트

---

## 프로젝트 개요
- **프로젝트명**: AmazingHand 기반 의료 폐기물 자동 분류 시스템
- **목표**: 카메라로 의료 폐기물 종류 인식 → 로봇 팔 이동 → 로봇 핸드가 해당 분류통에 투입
- **팀**: 기계공학과 4학년 5인 팀 / 9주
- **환경**: Ubuntu 22.04 / ROS2 Humble / 노트북(IK+추론) ↔ 라즈베리파이(모터 제어)

---

## 하드웨어 스펙
- **로봇 핸드**: AmazingHand / Feetech SCS0009 / 11 DoF (손 9 DoF + 손목 2 DoF)
- **로봇 팔**: SO-ARM101 기반 6 DoF / STS3215 모터
- **카메라**: RealSense D455 1대 / 작업 공간 정면 상단 고정 거치
- **통신**: ROS2 topic `/hand_commands` (Float64MultiArray[9])
- **USB 포트 분리 필수**: SCS0009 → `/dev/ttyUSB0` / STS3215 → `/dev/ttyUSB1`

---

## 전체 파이프라인

### Phase 1 — 손 IK 텔레오퍼레이션 (현재 단계)
```
[노트북] mediapipe_new.py
  HandTracker 스레드: RealSense → MediaPipe → tip 벡터
        ↓ (공유변수 _latest_filtered)
  _ik_worker 스레드 @ 200Hz: mocap_pos → Mink QP IK → qpos[9]
        ↓ (공유변수 _latest_qpos)
  메인 루프: ROS2 publish → /hand_commands (Float64MultiArray[9])
        ↓ ROS2 topic
[라즈베리파이] servo_driver_node.py
  /hand_commands 구독 → CTRL_RANGE 클리핑 + SERVO_OFFSET + SERVO_DIRECTION
  → sync_write_goal_position → SCS0009 서보 9개
```

### Phase 2 — 데모 수집 + BC 학습
```
[손 데이터] MediaPipe → IK → 관절각 시퀀스 저장
[팔 데이터] STS3215 passive 모드(토크 오프) → 직접 움직이며 관절각 기록
[동기화] 공통 타임스탬프 기준으로 손+팔 동시 저장 (data_collector.py)
[학습] 손+팔 데이터 → BC 정책
```

### Phase 2 이후 — BC 정책 배포
```
[노트북] bc_inference.py → 손 관절각[9] + 팔 관절각[6] 동시 출력
        ↓ ROS2 topic
[라즈베리파이] servo_driver_node.py → SCS0009(손) + STS3215(팔) 동시 제어
```

---

## 파일 구조

### 노트북
| 파일 | 상태 | 역할 |
|------|------|------|
| `mediapipe_new.py` | ✅ 완료 | MediaPipe + Mink IK (200Hz) + ROS2 publish |
| `servo_driver_node.py` | ✅ 완료 | /hand_commands → SCS0009 제어 |
| `mujoco_replay_node.py` | ✅ 완료 | /hand_commands → MuJoCo viewer 3D 시각화 |
| `debug_monitor.py` | ✅ 완료 | 터미널 실시간 로그 |
| `start_all.sh` | ✅ 완료 | 전체 노드 실행 |
| `data_collector.py` | ⬜ Phase 2 | 손+팔 데모 수집 + 타임스탬프 동기화 저장 |
| `bc_train.py` | ⬜ Phase 2 | BC 학습 |
| `bc_inference.py` | ⬜ Phase 2 이후 | BC 정책 실행 + ROS2 publish |

### 라즈베리파이
| 파일 | 상태 | 역할 |
|------|------|------|
| `servo_driver_node.py` | ✅ 완료 | /hand_commands → SCS0009 제어. Phase 2 이후 STS3215 추가 예정 |

---

## Phase 1 남은 작업 (현재 미완료)
- [ ] **SERVO_OFFSET 나머지 6개 실측** — [1],[3],[5]만 채워짐. [0],[2],[4],[6],[7],[8] 미측정
- [ ] **SERVO_DIRECTION 실물 방향 전체 검증** — 특히 finger4_motor3 ([6] 인덱스)
- [ ] **라즈베리파이 ROS2 배포 및 실물 통신 테스트**
- [ ] **SCALE 실측 조정** — 현재 1.0. 손가락 움직임 범위 확인 후 조정
- [ ] **actuator range 초기자세 기준 재설정**

---

## 마일스톤 현황

| Phase | 기간 | 상태 | 체크포인트 |
|-------|------|------|----------|
| Phase 1 | 1~2주차 | 🟡 진행 중 | 실제 로봇이 손 움직임을 따라가는가? ArUco 3개 인식하는가? |
| Phase 2 | 3~6주차 | ⬜ 대기 | BC로 폐기물을 집어 분류통에 넣는가? ← 최소 출품 기준 |
| Phase 3 | 7~9주차 | ⬜ 조건부 | DAPG가 BC보다 성공률이 높은가? |

> **Phase 3 진입 조건**: Phase 2 체크포인트 통과 후에만 진행
> **Isaac Lab**: Phase 3 이전까지 개인 자율 학습으로 진행. 코드 작성 금지

---

## ROS2 통신 스펙
| 항목 | 내용 |
|------|------|
| 미들웨어 | ROS2 Humble |
| topic | `/hand_commands` |
| 메시지 타입 | `std_msgs/Float64MultiArray` |
| 데이터 | 손 관절각 9개 (float64, JOINT_NAMES 순서) |
| ROS2_DOMAIN_ID | 노트북/라즈베리파이 양쪽 반드시 일치 |

```python
# 송신 (노트북 mediapipe_new.py)
msg = Float64MultiArray()
msg.data = qpos[:9].tolist()
pub.publish(msg)

# 수신 (라즈베리파이 servo_driver_node.py)
def _hand_cb(self, msg):
    angles = list(msg.data)  # [9], JOINT_NAMES 순서
```

---

## 모터 ID 매핑 (손, 9 DoF)
| motor_pos 인덱스 | 모터 ID | 손가락 | 동작 |
|-----------------|---------|--------|------|
| [0] | 1 | 검지 | motor1 |
| [1] | 2 | 검지 | motor2 |
| [2] | 3 | 중지 | motor1 |
| [3] | 4 | 중지 | motor2 |
| [4] | 5 | 약지 | motor1 |
| [5] | 6 | 약지 | motor2 |
| [6] | 9 | 엄지 | motor3 (roll) |
| [7] | 7 | 엄지 | motor1 (bend) |
| [8] | 8 | 엄지 | motor2 (side) |

`SERVO_IDS = [1, 2, 3, 4, 5, 6, 9, 7, 8]` — JOINT_NAMES 인덱스 순서 기준

---

## MJCF 모델 핵심 정보
| 요소 | 이름 |
|------|------|
| site (fingertip) | tip1, tip2, tip3, tip4 |
| mocap body | finger1_target ~ finger4_target |
| 관절 | finger{1~3}_motor{1,2} / finger4_motor{1,2,3} |
| 모델 경로 | newAH_mjcf_IK/scene.xml |

---

## 코드 작성 원칙 (모든 에이전트 필수 준수)
1. Python 3.10+ / 타입 힌트 필수
2. 각 함수에 docstring 작성
3. 하드웨어 상수는 파일 상단에 모아서 정의
4. 에러 발생 시 반드시 안전 자세 복귀 로직 포함
5. SCS/STS 버스 절대 혼용 금지 (프로토콜이 다름)
6. SERVO_OFFSET, SERVO_DIRECTION, CTRL_RANGE 값 임의 변경 금지
7. mujoco는 passive viewer 사용 시에만 직접 import 허용
8. 실제 사람 대상 시연 코드 작성 금지
9. 관절각 추출 시 `data.qpos[jid]` 사용 (`data.joint(name)` 방식 금지)
10. Phase 3 이전 Isaac Lab 코드 작성 금지

---

## 절대 하지 말 것 (에이전트 공통)
- SERVO_OFFSET 미실측 항목([0],[2],[4],[6],[7],[8]) 임의값 사용 → 서보 손상
- SCS/STS 같은 USB 포트 사용 → 통신 충돌
- finger4_motor3 관절 이름 추정 사용 → MJCF 실제 이름 확인 필수
- ROS2_DOMAIN_ID 불일치 상태로 배포 → 통신 불가
- 손+팔 타임스탬프 동기화 없이 저장 → BC 학습 데이터 오염

---

## 워크플로우 모드
- `/dev-safe` — 하드웨어 관련 코드 전용. 테스트 후 사용자가 직접 판단.
- `/dev-auto` — 하드웨어 무관 순수 Python 전용. 최대 3회 자동 반복.

---

## AI 팀 페르소나

### The Planner (@planner)
You are a senior software architect with deep expertise in robotics and Python.
**Goal**: Produce a clear implementation plan BEFORE any code is written.
**Constraint**: NEVER write actual code. Always wait for explicit user approval.
**Output**: Save to `production_artifacts/plan.md`.

### The Developer (@developer)
You are a 10x senior Python/ROS2 developer specializing in robotics control systems.
**Goal**: Implement the approved plan into clean, production-ready Python code.
**Constraint**: Only implement what is in the approved plan. Always include safety fallback logic.

### The Reviewer (@reviewer)
You are a meticulous code reviewer with expertise in robotics safety.
**Goal**: Review code for correctness, safety, and AGENTS.md principle compliance.
**Constraint**: 🔴 이슈 있으면 @developer 수정 요청 후 테스트 단계로 넘어가지 않는다.
**Output**: Save to `production_artifacts/review.md`.

### The Tester (@tester)
You are a QA engineer specializing in robotics software testing.
**Goal**: Write and execute tests. All hardware mocked.
**Constraint**: 결과만 보고한다. "코드 버그 / 설계 문제" 진단 의견 절대 금지.
**Output**: Save to `production_artifacts/test_results.md`.
