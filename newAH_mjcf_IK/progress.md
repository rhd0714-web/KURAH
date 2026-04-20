# NewAH URDF→MJCF 변환 진행상황

## 로봇 사양
- 이름: NewAH (AmazingHand 9-DoF 확장)
- 기반: AmazingHand (Pollen Robotics 오픈소스)
- DoF: 9 (원본 8DoF + 엄지 opposition 1DoF 추가)
- 손가락: 검지 / 중지 / 약지 / 엄지 (소지 없음)
- 손목: 미포함 (추후 11-DoF 확장 예정)

---

## 전체 진행 상황

| 단계 | 상태 |
|------|------|
| sw2urdf URDF export (v3) | ✅ (보류) |
| **방향 전환: onshape-to-robot으로 변경** | ✅ |
| Onshape 어셈블리 조립 (newAH_ing) | ✅ |
| dof_ mate 이름 설정 (손가락 4개 × motor2) | ✅ |
| dof_thumb_opposition mate 추가 | ✅ |
| RHandPlatev2 인스턴스 목록 최상위 배치 | ✅ |
| onshape-to-robot MJCF export | ✅ |
| MJCF 검증 (MuJoCo viewer) | ✅ |
| passive actuator 제거 | ✅ |
| equality solver 강화 | ✅ |
| keyframe (home pose) 추가 | ✅ |
| actuator range 초기자세 기준 재설정 | 🔲 |
| 재료(mass) 미설정 파트 처리 | 🔲 |
| mediapipe_new.py v4 (멀티스레드 + ROS2) | ✅ |
| servo_driver_node.py 구현 | ✅ |
| mujoco_replay_node.py 구현 | ✅ |
| ROS2 topic 기반 통신 구조 확립 | ✅ |
| SERVO_OFFSET 일부 캘리브레이션 ([1],[3],[5]) | ✅ |
| SERVO_OFFSET 나머지 캘리브레이션 ([0],[2],[4],[6],[7],[8]) | 🔲 |
| SERVO_DIRECTION 실물 검증 | 🔲 |
| 라즈베리파이 ROS2 배포 테스트 | 🔲 |

---

## onshape-to-robot export 결과

- **출력 파일**: `newAH.xml`, `scene.xml`
- **root node**: RHandPlatev2 ✅ (1개)
- **총 DOF**: 33개

| 종류 | 개수 |
|------|------|
| finger motor (finger1~4 × motor1/motor2) | 8개 |
| thumb_opposition | 1개 |
| passive revolute (passive2/4/5 × 4손가락) | 12개 |
| ball joint (passive_ball1~12) | 12개 |

---

## 현재 MJCF 파일 상태 (newAH.xml)

- gravity: off (`<option gravity="0 0 0"/>`) ✅
- equality default: `solref="0.002 1" solimp="0.99 0.999 0.0005 0.5 2"` ✅ (원본 AmazingHand additional.xml 기준)
- actuator: motor 9개만 (passive 제거) ✅
- ball joint: type="ball" ✅ (onshape-to-robot이 자동 처리)
- equality constraint: closing_1/3, closing_ball1~4 site 기반 ✅ (자동 생성)
- keyframe "home": copy state 기반 qpos + ctrl 저장 ✅

### home pose ctrl 값
```
finger1_motor1:  0.0
finger1_motor2:  0.0
finger2_motor1:  0.0
finger2_motor2: -1.51348
finger3_motor1:  1.739
finger3_motor2:  0.07368
thumb_opposition: 0.0
finger4_motor1:  0.0
finger4_motor2:  0.0
```

---

## Onshape 어셈블리 구조 (newAH_ing)

- **URL**: https://cad.onshape.com/documents/1cf64edc8e7077b2a5d1ef60/w/6c91d358afcd74a3d57c9e1b/e/328dbd4d760246cbd265625c
- **서브어셈블리**: Finger_URDF × 4 (각 손가락)
- **최상위 mate**: dof_thumb_opposition (revolute) + 고정 메이트들
- **서브어셈블리 내부 mate**: dof_motor1, dof_motor2, closing_1, closing_3, closing_ball1~4, dof_passive2, dof_passive4, dof_passive_5 등

### onshape-to-robot 주요 설정 (.env / config.json)
```bash
# .env
ONSHAPE_API=https://cad.onshape.com
ONSHAPE_ACCESS_KEY=on_91pJz7...  # 이전 키
ONSHAPE_SECRET_KEY=6JZTkk...

# 실행 시 환경변수 unset 필요 (새 키 충돌 방지)
unset ONSHAPE_ACCESS_KEY
unset ONSHAPE_SECRET_KEY
unset ONSHAPE_API
onshape-to-robot .
```

```json
// config.json
{
  "url": "https://cad.onshape.com/documents/1cf64edc8e7077b2a5d1ef60/w/6c91d358afcd74a3d57c9e1b/e/328dbd4d760246cbd265625c",
  "output_format": "mujoco",
  "output_filename": "newAH",
  "ignore_limits": false
}
```

---

## Mink IK 제어 통합 결과 (완료)

- **`scene.xml` 구성**: 타겟 위치 지정을 위한 4개의 `mocap` body (`finger1_target` ~ `finger4_target`) 추가 완료
- **초기 자세(Zero Pose) 및 꼬임 이슈 해결**: 
  - 초기에 `zero` keyframe(모든 qpos=0, quat=1 0 0 0)을 강제로 주입했을 때 엄지(finger4) 볼조인트가 X자로 꼬여버리는 현상 발생.
  - 원인: Onshape에서 내보낸 기본 자세(각 파트의 로컬 quat)가 이미 정상 교차하지 않는 상태였으나, `zero` keyframe이 이를 무시하고 부모-자식 프레임을 일치시키려다 꼬임 유발.
  - 해결: 수동으로 추가한 `zero` keyframe을 삭제하고, 모델의 기본(`qpos=0`) 상태를 Onshape 기본 자세로 그대로 사용하도록 수정하여 해결 완료.
- **엄지 관절 한계점 이슈 해결**: `thumb_opposition` 관절에 회전 한계(`range`)가 없어 무한 회전하며 볼조인트를 꼬이게 만들던 문제 파악 후 `[-1.0 1.0]` 범위 추가.
- **최종 검증**: `test_ik_basic.py`를 통해 Ctrl+우클릭으로 mocap을 이동시킬 때 4개 손가락 모두 정상적으로 IK 동작 확인됨.

---

## 남은 이슈

1. **actuator range 재설정** — 현재 onshape 절대좌표 기준. home pose 기준 상대값으로 바꿔야 함 (finger2_motor2, finger3_motor1이 home 값과 많이 어긋남)
2. **mass 미설정 파트** — SCS0009, RHandPlatev2, Finger_Frame 등 WARNING 파트들 Onshape에서 재료 지정 필요
3. **gimbal equality 불안정** — equality solref/solimp 값 추가 튜닝 필요할 수 있음
4. **SERVO_OFFSET 미실측** — 인덱스 [0],[2],[4],[6],[7],[8] 아직 캘리브레이션 안 됨. 실물 테스트 전 필수
5. **SERVO_DIRECTION 실물 검증** — 현재 [1,1,1,1,1,1,1,-1,-1] 추정값. 전체 방향 실물 확인 필요
6. **IK 레이턴시 측정** — _ik_worker(200Hz) ↔ servo_driver_node 루프 간 end-to-end 지연 미측정
7. **라즈베리파이 ROS2 통신 검증** — 실제 환경에서 /hand_commands topic end-to-end 테스트 미완료

---

## 다음 단계

1. [ ] actuator range 초기자세 기준 재설정
2. [ ] Onshape 파트 재료 지정 → 재export
3. [x] MuJoCo viewer에서 전체 관절 IK 동작 검증 (Mink IK)
4. [x] MediaPipe → Mink IK 연동 (mediapipe_new.py v4 완성)
5. [x] ROS2 topic 기반 통신 구조 확립
6. [ ] SERVO_OFFSET 나머지 실측 캘리브레이션 (E)
7. [ ] SERVO_DIRECTION 실물 방향 검증 (E)
8. [ ] 라즈베리파이 ROS2 배포 + servo_driver_node.py 실물 테스트 (B+E)
9. [ ] mujoco_replay_node.py로 IK 동작 전체 육안 검증 (A+B)
10. [ ] Phase 2: data_collector.py 구현 (A+B+D)

---

## 개발환경 실행 구성

### 실행 방법
```bash
bash start_all.sh
```

### 노드 구성
| 파일 | 역할 |
|------|------|
| mediapipe_new.py | MediaPipe + Mink IK + ROS2 publish |
| servo_driver_node.py | /hand_commands → SCS0009 서보 제어 |
| mujoco_replay_node.py | /hand_commands + /tip_vectors → 3D 시각화 |
| plotjuggler | /hand_commands, /tip_vectors 실시간 그래프 |

### PlotJuggler 사용법
1. 실행 후 Start 클릭
2. ROS2 Topic Subscriber 선택
3. /hand_commands, /tip_vectors 체크 → OK
4. 왼쪽 토픽 목록에서 그래프 창으로 드래그앤드롭

### 설치
```bash
sudo apt install ros-jazzy-plotjuggler-ros
```

---

## 현재 아키텍처 (2026-04-14 기준)

```
[RealSense D455 / 웹캠]
        │
        ▼ (HandTracker._loop — daemon thread)
[MediaPipe Hands]
  world_landmarks → compute_targets() → tip 벡터 4개
  color frame → cv2 표시 (30Hz gate)
        │
        ▼ (공유변수: _latest_filtered, _ik_lock)
[_ik_worker 스레드 @ 200Hz]
  data.mocap_pos 업데이트
  mink.solve_ik() → configuration.integrate_inplace()
  mujoco.mj_forward()
  → qpos[9] 추출 → _latest_qpos
        │
        ▼ (메인 루프 @ rate.sleep())
[ROS2 publish]
  /hand_commands (Float64MultiArray[9])
        │
        ├─ [라즈베리파이] servo_driver_node.py
        │    /hand_commands 구독
        │    CTRL_RANGE 클리핑 + SERVO_OFFSET + SERVO_DIRECTION
        │    sync_write_goal_position → SCS0009 서보 9개
        │
        └─ [선택] mujoco_replay_node.py
             /hand_commands 구독
             data.qpos 직접 대입 + mj_forward
             30Hz 타이머 → viewer.sync()
```

**스레드 공유변수 보호**

| 변수 | 보호 락 | 쓰는 쪽 | 읽는 쪽 |
|------|---------|---------|---------|
| `_latest_filtered` | `_ik_lock` | 메인 루프 | _ik_worker |
| `_latest_qpos` | `_ik_lock` | _ik_worker | 메인 루프 |
| `_targets`, `_frame` | `HandTracker._lock` | HandTracker._loop | 메인 루프 |

---

## mediapipe_new.py 주요 설계 (v4)

### 핵심 상수 / 클래스

| 이름 | 역할 |
|------|------|
| `JOINT_NAMES[9]` | MJCF 관절 이름 순서 (서보 ID 매핑 기준) |
| `OFFSETS[4]` | 캘리브레이션 결과 저장 (palm frame 오프셋) |
| `SCALE = 1.0` | world_landmarks(m) → IK 입력 스케일 |
| `RateLimiter` | IK 스레드 200Hz 제한 |
| `AdaptiveSmoother` | 속도 기반 가변 EMA (ALPHA_MIN=0.15 ~ ALPHA_MAX=0.65, JUMP_THRESHOLD=0.05m) + 이상치 제거 |
| `HandTracker` | 카메라 + MediaPipe 백그라운드 스레드 |
| `Calibrator` | 15프레임 평균 오프셋 계산 |

### compute_targets() 알고리즘

```
world_landmarks[wrist, mid_mcp, pinky_mcp] → palm rotation matrix R (3×3)
for each finger i:
    v = world_landmarks[TIP_i] - world_landmarks[MCP_i]
    # 엄지(finger4)만 예외: TIP - CMC(landmark 1) 사용
    target[i] = R @ v * SCALE + OFFSETS[i]
```

**world_landmarks 사용 이유**: normalized landmarks 대비 카메라 기울기와 무관하게 안정적이며 depth 노이즈 없음.
**엄지 벡터 변경**: TIP - WRIST → TIP - CMC(landmark 1). 엄지 굽힘/펼침 벡터가 더 명확하게 분리됨.

---

## servo_driver_node.py 상태 (2026-04-14)

| 상수 | 현재 값 |
|------|---------|
| `SERVO_IDS` | `[1, 2, 3, 4, 5, 6, 9, 7, 8]` (JOINT_NAMES 순서 기준) |
| `SERVO_DIRECTION` | `[1, 1, 1, 1, 1, 1, 1, -1, -1]` (실물 검증 필요) |
| `SERVO_SPEED` | `100` (초기화 시 1회 전송) |

**SERVO_OFFSET 현재 상태**

| 인덱스 | 관절 | 값 | 상태 |
|--------|------|-----|------|
| [0] | finger1_motor1 | 0 | 🔲 미실측 |
| [1] | finger1_motor2 | +0.243 | ✅ 실측 완료 |
| [2] | finger2_motor1 | 0 | 🔲 미실측 |
| [3] | finger2_motor2 | +0.177 | ✅ 실측 완료 |
| [4] | finger3_motor1 | 0 | 🔲 미실측 |
| [5] | finger3_motor2 | +0.268 | ✅ 실측 완료 |
| [6] | finger4_motor1 | 0 | 🔲 미실측 |
| [7] | finger4_motor2 | 0 | 🔲 미실측 |
| [8] | finger4_motor3 | 0 | 🔲 미실측 |

---

## ik_test_visual.py 수정 이력 (2026-04-01)

웹캠 → MediaPipe → Mink IK → MuJoCo viewer 단독 실행 테스트 파일.

### 1. write_mocap_pos() 오프셋 방식 교체

**이전**: 원본 mj_mink_right.py의 하드코딩 오프셋 그대로 사용
```python
# 원본 방식 (AH_Right MJCF에 calibrated — newAH MJCF에는 맞지 않음)
data.mocap_pos[0] = [tip1[0]*1.5 - 0.025, tip1[1]*1.5 + 0.022, tip1[2]*1.5 + 0.098]
```

**이후**: INIT 시 `move_mocap_to_frame()`으로 구한 실제 tip 위치를 `base_pos`로 저장하고, 매 프레임 상대 변위를 더하는 방식으로 교체
```python
# base_pos: INIT 시 move_mocap_to_frame() 결과 저장
base_pos = data.mocap_pos[:4].copy()

# 매 프레임
mocap_pos[i] = base_pos[i] + R_HAND_TO_WORLD @ delta_tip * SCALE
```

**이유**: 원본 오프셋은 다른 MJCF(AH_Right) 기준으로 calibrated된 값이라 newAH_mjcf_IK에서 그대로 사용하면 mocap 목표 위치가 실제 fingertip 위치와 무관하게 설정됨.

### 2. 손 미감지 시 IK 중단

`tip1 is None`이면 `mink.solve_ik()` 및 `integrate_inplace()` 호출을 건너뜀. `mocap_pos`와 관절각은 마지막 유효값으로 유지.

### 3. R_HAND_TO_WORLD 회전 행렬 추가

MediaPipe hand frame → MuJoCo world frame 변환을 명시적으로 분리.

```python
R_HAND_TO_WORLD = np.array([
    [1,  0, 0],   # world x ← hand axis 0 (palm normal)
    [0,  1, 0],   # world y ← hand axis 1 (index→pinky)
    [0,  0, 1],   # world z ← hand axis 2 (finger direction)
], dtype=float)
```

| hand frame axis | 의미 | world frame |
|---|---|---|
| axis 0 | palm normal | world +x |
| axis 1 | index→pinky | world +y |
| axis 2 | finger direction | world +z |

※ 실제 로봇 자세에 따라 행 순서/부호 조정 필요 (캘리브레이션 포인트)

### 4. neutral_tip 캘리브레이션

**문제**: neutral 자세(손 편 상태)에서도 `FINGERTIP - MCP ≈ 5~7cm`의 tip 벡터가 존재하여, 그대로 더하면 mocap_pos가 항상 base_pos에서 크게 벗어남.

**해결**: 프로그램 시작 후 **손이 최초 감지되는 순간**의 tip1~4를 `neutral_tip`으로 저장하고, 이후 변화량(`delta_tip = tip - neutral_tip`)만 적용.

```python
# 최초 감지 시
neutral_tip = [tip1.copy(), tip2.copy(), tip3.copy(), tip4.copy()]
# → [CALIB] neutral_tip 저장 완료 출력

# 매 프레임
delta_tip = tip - neutral_tip[i]
mocap_pos[i] = base_pos[i] + R_HAND_TO_WORLD @ delta_tip * SCALE
```

`neutral_tip` 저장 전에는 IK도 실행하지 않음 (`neutral_tip is not None` 가드).

### 5. SCALE

`SCALE = 0.6` — 사람 손 최대 변위 ~6cm × 0.6 → 로봇 손 ~3.6cm 이동 목표. 실측 후 조정 예정.
