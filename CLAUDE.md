# AmazingHand 기반 의료 보조 자동 시술 시스템

> Medical Assistance Automated Procedure System Based on AmazingHand  
> 기계공학과 4학년 | 5인 팀 | 9주

---

## 📌 프로젝트 개요

저비용 오픈소스 로봇 핸드(AmazingHand)를 이용하여 시술 동작을 모방학습으로 저장한 뒤, 실리콘 팔 팬텀을 대상으로 자동 재현하는 시스템 구축.

### 목표 작업

| 단계 | 내용 | 구분 |
|------|------|------|
| 1단계 | 핀셋으로 거즈를 집어 상처 위에 올린 뒤 내려놓기 | 필수 |
| 2단계 | 핀셋으로 거즈를 집은 상태를 유지하며 상처 위를 문지르기 | 조건부 |

### 핵심 스토리

```
팀이 100~300회 시술 동작을 시연하여 모방학습 데이터 수집
        ↓
로봇이 ArUco 마커 기반 좌표계로 자동 반복 수행
        ↓
직접 프로그래밍 없이 시연만으로 로봇 동작 정의 가능
        ↓
간단한 시술 자동화로 의료 보조 인력 부담 감소
```

### 차별점

1. 실제 의료 보조 맥락 적용으로 캡스톤 출품 목적에 부합
2. ArUco 마커 3개 기반 작업 좌표계 정의로 구현 안정성 확보
3. 핀셋 파지 + 거즈 조작으로 섬세한 in-hand manipulation 어필
4. Phase 3에서 상처 인식 딥러닝으로 교체 가능한 모듈형 구조

---

## 🛠️ 기술 스택

| 분류 | 내용 |
|------|------|
| 하드웨어 | AmazingHand — Feetech SCS0009 서보, 11 DoF (손 9 DoF + 손목 2 DoF) |
| 손목 모터 | Feetech STS3215 (12V) — Pitch + Yaw 2자유도 / SO-ARM101 설계 참고 |
| 손-손목 연동 | SO-ARM101 기반 통합 제어. 향후 팔 확장 가능성 유지 |
| 위치 인식 | ArUco 마커 3개 + RealSense D455 1대 고정 거치 (OpenCV ArUco 라이브러리) |
| 시연 수집 | MediaPipe 듀얼 카메라 — confidence 기반 keypoint 선택 (21개 keypoint) |
| 리타게팅 | AmazingHand 내장 IK — fingertip 5개 엔드포인트 → 관절각 변환 |
| 시뮬레이터 | MuJoCo (Phase 2 중심) / Isaac Lab (Phase 3 조건부) |
| 학습 | BC → DAPG 확장 (BC는 DAPG Stage 1로 동일 데모 데이터 재활용) |
| 제어 | Python + ROS2 |
| 시연 대상 | 실리콘 팔 팬텀 고정 세팅 (실제 사람 대상 시연 없음) |

---

## ✅ 확정 사항

### ArUco 마커 구성 (방식 B: 지정 위치 거치대)

마커는 절대 좌표 기준점 제공 역할. 실시간 추적 아님.  
핀셋/거즈/팬텀은 항상 동일한 위치와 방향으로 세팅하여 좌표 안정성 확보.

| 마커 | 부착 위치 | 역할 |
|------|----------|------|
| 마커 A | 팬텀 상처 부위 옆 | 거즈 목표 좌표 정의. 상처-마커 오프셋은 고정값으로 코드에 입력 |
| 마커 B | 핀셋 거치대 옆 | 핀셋 파지 시작 좌표 정의. 핀셋은 항상 동일 방향으로 거치 |
| 마커 C | 거즈 트레이 옆 | 거즈 집기 시작 좌표 정의. 거즈는 항상 동일 위치/방향으로 세팅 |

**동작 흐름**

```
카메라가 마커 A, B, C 동시 인식
        ↓
마커 B 기준 → 핀셋 파지
        ↓
마커 C 기준 → 거즈 집기
        ↓
마커 A 기준 → 거즈를 상처 위에 올리기
```

### 거즈 모델링

- 실물 거즈 대용: 종이를 겹쳐서 거즈와 유사한 두께/강성으로 세팅
- 겹침 수는 실제 핀셋 파지 테스트로 사전 확인 (팀원 E 담당, 3주차 확정)
- MuJoCo에서는 단단한 물체로 근사 모델링, 실물에서 검수

### 데모 데이터 수집

| 항목 | 내용 |
|------|------|
| 수집 주체 | 팀 자체 수집 (팀원이 직접 시술 동작 시연) |
| 수집 방식 | MediaPipe 듀얼 카메라 — keypoint별 visibility 높은 카메라 결과 채택 |
| 리타게팅 | AmazingHand 내장 IK (5개 fingertip → 관절각) |
| 수집량 | 100~300회 (성공 에피소드만 저장) |
| 에피소드 길이 | 10~15초 |
| 초기 세팅 변형 | 3~5가지로 분산 수집 (과적합 방지) |

### 학습 파이프라인

- **Phase 2**: MuJoCo 단일 환경 집중 (BC)
- **Phase 3 (조건부)**: Isaac Lab 이식 후 DAPG 확장
- BC는 DAPG의 Stage 1 — 동일 데모 데이터 + 정책 네트워크 재사용
- 보상함수: Dense Reward (핀셋 파지 유지 + 거즈 이동량 + 목표 위치 도달)
- Domain Randomization: 거즈 크기/무게/마찰, 상처 위치 변형 (Phase 3)

### 성공 기준

육안으로 거즈가 상처 부위를 전부 덮었는지 확인.  
발표 시 성공 케이스 영상을 제시하며 파이프라인 완성도를 어필.

### Phase 3 업그레이드 옵션 (조건부)

```
[현재 Phase 1~2]
RealSense → ArUco 마커 인식 → 상처 좌표 추정

[Phase 3 선택적 업그레이드]
RealSense → 상처 segmentation 모델 → 상처 좌표 직접 추정
(마커 A만 교체, 나머지 파이프라인 유지)
```

---

## 🗓️ 마일스톤 구조 (9주)

### Phase 1 — 기반 구축 (1~2주차)

| 담당 | 작업 |
|------|------|
| A+B | AmazingHand URDF 완성 (차동 메커니즘 단순화 허용) |
| A+B | 듀얼캠 MediaPipe 파이프라인 + ArUco 마커 3개 인식 + IK 리타게팅 연결 |
| C+D | MuJoCo 튜토리얼 + URDF 임포트 선행 테스트 + DAPG 원본 코드 분석 |
| E | 하드웨어 수정 + 서보 동작 테스트 + 핀셋 거치대 제작 + SCS/STS 이중 전원 관리 |

> **✔ 체크포인트 A (2주차 말)**  
> - 실제 로봇이 사람 손 움직임을 실시간으로 따라가는가?  
> - ArUco 마커 3개로 상처/핀셋/거즈 위치를 정확히 인식하는가?  
> - 실패 시: 단일 카메라 후퇴, IK 연결 1주 연장

---

### Phase 2 — MuJoCo BC (3~6주차)

| 주차 | 담당 | 작업 |
|------|------|------|
| 3주차 | C+D | MuJoCo 환경 완성 (핀셋+거즈 근사 모델 + 팬텀 충돌 모델) |
| 3주차 | A+B | 데모 수집 프로토콜 확정 + 수집 스크립트 완성 |
| 3주차 | E | 거즈 대용 종이 겹침 수 실물 테스트 확정 |
| 4주차 | A+B+E | 데모 100~300회 수집 (성공 에피소드만 저장) |
| 4주차 | C+D | BC 학습 코드 구현 (정책 네트워크, 데이터로더, 학습 루프) |
| 5주차 | 전원 | MuJoCo BC 학습 실행 + 실제 로봇 배포 인터페이스 준비 (ROS2 브릿지, 서보 제어) |
| 5주차 | E | 핀셋 파지 force 튜닝 |
| 6주차 | 전원 | BC 정책 실제 로봇 배포 + 팬텀 대상 성능 검증 |

> **✔ 체크포인트 B (6주차 말) ← 캡스톤 최소 출품 기준**  
> - BC로 거즈를 집어 상처 위에 올리는가? (육안으로 상처 전부 덮임 확인)  
> - 실패해도: 텔레오퍼레이션 + BC 시도 자체로 출품 가능  
> - 성공 시: Phase 3 진행

---

### Phase 3 — Isaac Lab + DAPG (7~9주차, 조건부)

| 주차 | 담당 | 작업 |
|------|------|------|
| 7주차 | C+D | LEAP → AmazingHand URDF 이식 + MuJoCo → Isaac Lab 정책 transfer 테스트 |
| 8주차 | 전원 | DAPG fine-tuning (BC 정책 초기값 + 100~300회 데모 보조 보상 재활용) |
| 8주차 | C+D | Domain Randomization (거즈/상처 위치 변형) |
| 8주차 | 선택 | 마커 A → 상처 인식 모델 교체 시도 |
| 9주차 | 전원 | sim2real 배포 + 최종 성능 평가 + 발표 자료 정리 |

> **✔ 체크포인트 C (9주차 말)**  
> - DAPG가 BC보다 나은 성공률을 보이는가?  
> - 성공 시: 2단계(거즈 문지르기) 가능 여부 검토

---

## 👥 팀 역할 분담

| 팀원 | Phase 1 (1~2주) | Phase 2 (3~6주) | Phase 3 (7~9주) |
|------|----------------|----------------|----------------|
| A | URDF 모델링 + IK 연결 | 데모 수집 + 학습 모니터링 | sim2real 배포 + 성능 평가 |
| B | 듀얼캠 MediaPipe + ArUco 인식 | 데모 수집 + 하이퍼파라미터 튜닝 | 서보 피드백 System ID |
| C | MuJoCo 튜토리얼 + URDF 임포트 | MuJoCo 환경 구축 + BC 코드 구현 | Isaac Lab 이식 + DAPG 학습 |
| D | DAPG 원본 코드 분석 | BC 학습 코드 구현 + ROS2 브릿지 | Domain Randomization + 상처 인식 모델 시도 |
| E | 하드웨어 수정 + 서보 테스트 + 핀셋 거치대 제작 | 데모 수집 + 핀셋 파지 force 튜닝 + 실제 로봇 배포 인터페이스 | 발표 자료 + 최종 성능 평가 |

**공통 원칙**

- Isaac Lab은 Phase 3 이전까지 개인 자율 학습으로 진행
- 3주차 초반 C+D 진행 상황 중간 점검 필수 (MuJoCo 환경이 데모 수집 선행 조건)
- 거즈 대용 종이 겹침 수는 3주차 초반 E가 실물 테스트로 확정

---

## 🎬 출품 시나리오

| 달성 수준 | 출품 내용 |
|---------|---------|
| Phase 1만 | ArUco 기반 실시간 텔레오퍼레이션 시연 |
| Phase 1+2 | BC 기반 자율 거즈 부착 1단계 (최소 출품 기준) |
| Phase 1+2+3 | DAPG 기반 강화학습 + 2단계(거즈 문지르기) 또는 상처 인식 모델 시연 |

---

## 🚨 리스크 현황

| 리스크 | 수준 | 대응 방안 |
|--------|------|-----------|
| Phase 1 일정 압축 (2주) | 🔴 높음 | URDF+듀얼캠+ArUco+IK 병렬 작업 필수. 단일 카메라 후퇴 플랜 유지 |
| 핀셋 파지 안정성 | 🔴 높음 | 거치대 고정 + ArUco 기준 좌표 단순화 + E 전담 force 튜닝 |
| MuJoCo 환경 완성 지연 (3주차) | 🔴 높음 | 3주차 초반 C+D 중간 점검. 지연 시 A+B+E 데모 수집 전체 대기 |
| SCS/STS 이중 전원 관리 | 🔴 높음 | Phase 1에서 E가 전원 분리 회로 사전 확인 필수 |
| Sim-to-Real 전이 실패 | 🔴 높음 | Phase 3 조건부 진행으로 최소 출품엔 영향 없음 |
| 거즈 근사 모델링 오차 | 🟡 중간 | 종이 겹침 수 실물 테스트 확정 후 MuJoCo 파라미터 입력. E 실물 검수 |
| AmazingHand IK 실시간 스트리밍 미지원 | 🟡 확인 필요 | 미지원 시 별도 IK solver 구현 |
| BC 과적합 | 🟡 중간 | 초기 세팅 3~5가지 분산, 100~300회 수집으로 완화 |
| MuJoCo→Isaac Lab 정책 transfer 실패 | 🟡 중간 | 7주차 전용 테스트 후 진행 여부 결정 |
| DAPG 학습 불안정 | 🟡 중간 | 체크포인트 B까지 BC 완성으로 출품 보장 |

---

## 📚 핵심 레퍼런스

| 논문/프로젝트 | 활용 목적 |
|-------------|----------|
| DexMV (ECCV 2022) | 인간 비디오 → 리타게팅 → DAPG 파이프라인 구조 참고 |
| LEAP Hand Isaac Lab | Isaac Lab 환경 뼈대 및 sim2real 배포 코드 참고 (Phase 3) |
| DAPG — Rajeswaran et al., ICLR 2018 | BC → RL fine-tuning 2단계 구조 |
| SO-ARM101 | 손목 Pitch+Yaw 2자유도 설계 및 STS3215 모터 적용 참고 |

---

*최종 업데이트: 2026-04-01*


---

# CLAUDE.md — AmazingHand IK 리타게팅 프로젝트

## 프로젝트 목적
AmazingHand 원본 레포의 dora/MuJoCo 기반 파이프라인을 제거하고
Mink IK + ROS2 + Python으로 재구성.
손 9 DoF만 IK 적용. 팔 6 DoF는 직접 조작 BC 학습.

---

## 핵심 파일 위치

| 파일 | 역할 |
|------|------|
| AmazingHand-main/Demo/AHSimulation/AHSimulation/mj_mink_right.py | IK 로직 참고 원본 |
| AmazingHand-main/Demo/HandTracking/HandTracking/main.py | MediaPipe 로직 참고 |
| AmazingHand-main/PythonExample/AmazingHand_Demo.py | 서보 제어 패턴 참고 |
| AmazingHand-main/Demo/AHSimulation/AHSimulation/AH_Right/mjcf/scene.xml | MJCF 모델 (수정 없이 재사용) |

---

## 구현할 파일

### ik_node.py
mj_mink_right.py 기반, dora + MuJoCo 완전 제거 후 ROS2 노드로 구현.

**인터페이스:**
- subscribe: /tip_vectors (Float64MultiArray[12])
  [tip1_x, tip1_y, tip1_z, tip2_x, ..., tip4_z]
- publish: /joint_commands (Float64MultiArray[9])
  [finger1_m1, finger1_m2, ..., finger4_m1, finger4_m2, finger4_m3]
- Timer: 100Hz → create_timer(0.01, ik_callback)
- Executor: rclpy.spin() (기본, SingleThreadedExecutor 불필요)

**제거할 코드:**
```
import mujoco
import mujoco.viewer
from dora import Node
import pyarrow as pa
from mink.contrib import TeleopMocap
self.node = Node()
for event in self.node: (이벤트 루프 전체)
self.node.send_output()
pa.array(), .values, .as_py()
mujoco.viewer.launch_passive()
viewer.sync()
```

**유지할 코드:**
```
import mink
MJCF 로드: mink.Configuration(model_path)
FrameTask × 4 (tip1, tip2, tip3, tip4)
PostureTask (cost=1e-2)
EqualityConstraintTask (cost=1000.0)
write_mocap_pos() 스케일/오프셋 로직
mink.solve_ik() + configuration.integrate_inplace()
motor_pos[9] 추출
```

**pyarrow → Float64MultiArray 교체:**
```python
# 원본 (pyarrow)
[x,y,z] = hand[0]['r_tip1'].values
x.as_py()

# 교체
data = list(msg.data)
tip1 = data[0:3]
tip2 = data[3:6]
tip3 = data[6:9]
tip4 = data[9:12]
self.data.mocap_pos[0] = [tip1[0]*1.5-0.025,
                          tip1[1]*1.5+0.022,
                          tip1[2]*1.5+0.098]
```

**전체 뼈대:**
```python
import rclpy
from rclpy.node import Node
from std_msgs.msg import Float64MultiArray
import mink
import numpy as np
from pathlib import Path

MJCF_PATH = Path(__file__).parent / "newAH_mjcf_IK/scene.xml"

class IKNode(Node):
    def __init__(self):
        super().__init__('ik_node')
        # Mink 초기화 (MuJoCo 없이)
        self.configuration = mink.Configuration(MJCF_PATH)
        # FrameTask × 4
        self.tasks = [
            mink.EqualityConstraintTask(self.configuration.model, cost=1000.0),
            mink.PostureTask(self.configuration.model, cost=1e-2),
            mink.FrameTask('tip1', 'site', position_cost=1.0),
            mink.FrameTask('tip2', 'site', position_cost=1.0),
            mink.FrameTask('tip3', 'site', position_cost=1.0),
            mink.FrameTask('tip4', 'site', position_cost=1.0),
        ]
        self.motor_pos = np.zeros(9)
        self.sub = self.create_subscription(
            Float64MultiArray, '/tip_vectors', self.update_target, 10)
        self.pub = self.create_publisher(
            Float64MultiArray, '/joint_commands', 10)
        self.timer = self.create_timer(0.01, self.ik_callback)

    def update_target(self, msg):
        data = list(msg.data)
        tip1, tip2 = data[0:3], data[3:6]
        tip3, tip4 = data[6:9], data[9:12]
        self.configuration.data.mocap_pos[0] = [
            tip1[0]*1.5-0.025, tip1[1]*1.5+0.022, tip1[2]*1.5+0.098]
        self.configuration.data.mocap_pos[1] = [
            tip2[0]*1.5-0.025, tip2[1]*1.5-0.009, tip2[2]*1.5+0.092]
        self.configuration.data.mocap_pos[2] = [
            tip3[0]*1.5-0.025, tip3[1]*1.5-0.040, tip3[2]*1.5+0.082]
        self.configuration.data.mocap_pos[3] = [
            tip4[0]*1.5+0.024, tip4[1]*1.5+0.019, tip4[2]*1.5+0.017]

    def ik_callback(self):
        # task target 설정
        for i, task in enumerate(self.tasks[2:], start=0):
            task.set_target(
                mink.SE3.from_mocap_name(
                    self.configuration.model,
                    self.configuration.data,
                    f"finger{i+1}_target"))
        # IK 풀기
        vel = mink.solve_ik(
            self.configuration, self.tasks, 0.01, "quadprog", 1e-5)
        self.configuration.integrate_inplace(vel, 0.01)
        # 관절각 추출
        joint_names = [
            "finger1_motor1","finger1_motor2",
            "finger2_motor1","finger2_motor2",
            "finger3_motor1","finger3_motor2",
            "finger4_motor1","finger4_motor2","finger4_motor3"]
        for i, name in enumerate(joint_names):
            self.motor_pos[i] = self.configuration.data.joint(name).qpos[0]
        # publish
        msg = Float64MultiArray()
        msg.data = self.motor_pos.tolist()
        self.pub.publish(msg)

def main():
    rclpy.init()
    node = IKNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()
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
| [6] | 7 | 엄지 | finger4_motor1 (bend) |
| [7] | 8 | 엄지 | finger4_motor2 (side) |
| [8] | 9 | 엄지 | finger4_motor3 (opposition, range -1.0~1.0 rad) |

---

## MJCF 모델 핵심 정보

| 요소 | 이름 |
|------|------|
| site (fingertip) | tip1, tip2, tip3, tip4 |
| mocap body | finger1_target ~ finger4_target |
| 관절 | finger{1~3}_motor{1,2} / finger4_motor{1,2,3} |
| finger4_motor3 범위 | -1.0~1.0 rad (서보 ID 9) |
| 모델 경로 | newAH_mjcf_IK/scene.xml |

---

## 서보 제어
```python
# SCS0009 (손가락 9개)
from rustypot import Scs0009PyController
c = Scs0009PyController(serial_port="/dev/ttyUSB0", baudrate=1000000)
MiddlePos = [3, 0, -5, -8, -2, 5, -12, 0, 0]  # 실측 후 교체 필수

# STS3215 (팔 6 DoF)
from scservo_sdk import PortHandler, sms_sts
port = PortHandler("/dev/ttyUSB1")
```

---

## 필요 패키지
```
mujoco>=3.3.2     # Mink 의존성 (시뮬레이터 불사용, 모델 로딩용)
mink>=0.0.11
qpsolvers[quadprog]>=4.7.1
mediapipe>=0.10.14
opencv-python>=4.8.0
numpy>=1.26
scipy>=1.12
rustypot
ftservo-python-sdk
rclpy, std_msgs  # ROS2 Humble (시스템 설치)
```

주의: mujoco 패키지는 Mink 의존성으로 여전히 설치 필요.
      단, 코드에서 import mujoco는 하지 않음.

---

## 주의사항

1. MiddlePos[9] 반드시 실물 캘리브레이션 후 교체
2. mocap_pos 오프셋(×1.5, ±0.025 등) 손목 추가 후 재보정
3. SCS0009 + STS3215 USB 포트 물리 분리 필수
4. finger4_motor3: newAH_mjcf_IK/newAH.xml 에 정의됨 (서보 ID 9, range -1.0~1.0 rad)
   원래 MJCF 내 이름은 thumb_opposition 이었으나 finger4_motor3 으로 통일 완료
5. configuration.data.joint(name).qpos[0] 방식은
   Mink 버전에 따라 동작 안 할 수 있음.
   안 되면 mujoco의 mj_name2id로 인덱스 직접 조회 필요.
```

---

---

## 환경

ROS2: Humble (Ubuntu 22.04)
Python: 3.10 (ROS2 Humble 기본)
Executor: SingleThreadedExecutor
IK 주기: 100Hz