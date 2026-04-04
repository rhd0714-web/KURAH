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

---

## 다음 단계

1. [ ] actuator range 초기자세 기준 재설정
2. [ ] Onshape 파트 재료 지정 → 재export
3. [x] MuJoCo viewer에서 전체 관절 IK 동작 검증 (Mink IK)
4. [x] MediaPipe(핸드 트래킹) → Mink IK 연동 테스트 (`ik_test_visual.py`)
5. [ ] 실제 로봇 하드웨어 배포 및 제어 루프 구축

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
