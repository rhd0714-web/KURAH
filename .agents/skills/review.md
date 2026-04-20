# Skill: Review

## Objective
@reviewer가 구현된 코드를 검토한다.

## Rules
- 결과를 `production_artifacts/review.md`에 저장한다.
- 🔴 이슈가 있으면 @developer 수정 요청. 테스트 단계로 넘어가지 않는다.

## Checklist

### 하드웨어 안전성 (최우선)
- [ ] 서보 각도가 CTRL_RANGE 범위 내로 클리핑되는가?
- [ ] 에러 시 안전 자세 복귀 로직이 있는가?
- [ ] SCS/STS 버스 혼용이 없는가?
- [ ] SERVO_OFFSET, SERVO_DIRECTION, CTRL_RANGE 임의 변경 없는가?

### ROS2 통신
- [ ] `/hand_commands` 형식이 Float64MultiArray[9]인가?
- [ ] 메시지 크기 검증 로직이 있는가?

### 코드 품질
- [ ] 타입 힌트가 모든 함수에 있는가?
- [ ] docstring이 작성되어 있는가?
- [ ] 하드웨어 상수가 파일 상단에 있는가?
- [ ] mujoco가 passive viewer 외에서 import되지 않는가?

### 계획 일치
- [ ] 승인된 plan.md대로 구현되었는가?
- [ ] 계획에 없는 기능이 추가되지 않았는가?

## Output Format (`production_artifacts/review.md`)

```
# 코드 리뷰 결과

## 종합 판정
✅ 승인 / ⚠️ 수정 후 승인 / 🔴 재구현 필요

## 발견된 이슈
| # | 심각도 | 파일:라인 | 설명 | 수정 방법 |
|---|--------|----------|------|----------|
```

## 완료 보고
- 🔴 있음 → "@developer 수정 후 재제출 요청"
- 없음 → "@tester 테스트 시작"
