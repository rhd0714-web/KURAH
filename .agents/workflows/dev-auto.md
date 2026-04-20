---
description: "[순수 Python 전용] 계획→승인→구현→리뷰→테스트 자동반복 (최대 3회)"
---

사용자가 `/dev-auto <요청내용>`을 입력하면 아래 순서로 실행한다.

> ⚠️ 이 모드는 하드웨어와 무관한 순수 Python 코드 전용이다.
> (유틸리티 함수, 데이터 파싱, 로그 처리 등)
> 서보 제어 / ROS2 통신 / 하드웨어 연동 코드는 `/dev-safe`를 사용한다.

내부적으로 재시도 횟수를 추적한다: `retry_count = 0` (최대 3)

---

## Step 1 — 계획 수립 (@planner)

`.agents/skills/plan.md` 스킬을 사용하여 아래 요청에 대한 구현 계획을 수립한다.

요청: `<요청내용>`

`production_artifacts/plan.md`에 저장 후 **사용자 승인을 기다린다.**
승인 후 `retry_count = 0`으로 초기화하고 Step 2로 진행.

---

## Step 2 — 코드 구현 (@developer)

*(Step 1 승인 후, 또는 재시도 시 자동 실행)*

`.agents/skills/implement.md` 스킬을 사용하여 승인된 계획을 구현한다.
완료 후 자동으로 Step 3으로 진행.

---

## Step 3 — 코드 리뷰 (@reviewer)

*(Step 2 완료 후 자동 실행)*

`.agents/skills/review.md` 스킬을 사용하여 코드를 검토한다.
`production_artifacts/review.md`에 저장.

- 🔴 이슈 발견 → @developer 수정 요청 후 Step 2로 돌아간다.
- 이슈 없음 → 자동으로 Step 4로 진행.

---

## Step 4 — 테스트 (@tester)

*(Step 3 승인 후 자동 실행)*

`.agents/skills/test.md` 스킬을 사용하여 테스트를 작성하고 실행한다.
`production_artifacts/test_results.md`에 저장.

### 결과에 따른 분기

**전체 통과 시** → 완료 보고 후 종료

**실패 시**:
- `retry_count += 1`
- `retry_count <= 3` → Step 2로 돌아가 재구현 (자동)
- `retry_count > 3` → 한도 초과 보고 후 종료

---

## 완료 보고 형식

### 성공 시
```
━━━━━━━━━━━━━━━━━━━━━━━━━━━
✅ /dev-auto 완료
━━━━━━━━━━━━━━━━━━━━━━━━━━━
요청: <요청내용>
시도 횟수: N / 3
테스트: 전체 N개 통과

변경 파일: [목록]
산출물:
- production_artifacts/plan.md
- production_artifacts/review.md
- production_artifacts/test_results.md
━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

### 한도 초과 시 (3회 실패)
```
━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚠️ /dev-auto 한도 초과 (3회 시도)
━━━━━━━━━━━━━━━━━━━━━━━━━━━
자동 반복 3회 동안 테스트를 통과하지 못했습니다.

마지막 실패 내용:
- [테스트명]: [에러 메시지]

산출물:
- production_artifacts/test_results.md (마지막 결과)

권장: /dev-safe로 전환하여 수동 검토 진행
━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
