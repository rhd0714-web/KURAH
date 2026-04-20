---
description: "[하드웨어 코드 전용] 계획→승인→구현→리뷰→테스트→사용자 판단"
---

사용자가 `/dev-safe <요청내용>`을 입력하면 아래 순서로 실행한다.

> ⚠️ 이 모드는 서보 제어, ROS2 통신, 하드웨어 연동 코드 전용이다.
> 순수 Python 유틸리티는 `/dev-auto`를 사용한다.

---

## Step 1 — 계획 수립 (@planner)

`.agents/skills/plan.md` 스킬을 사용하여 아래 요청에 대한 구현 계획을 수립한다.

요청: `<요청내용>`

`production_artifacts/plan.md`에 저장 후 **사용자 승인을 기다린다.**
사용자가 "승인" / "ok" / "진행" 으로 응답하거나 파일에 코멘트를 남기면 Step 2로 진행.

---

## Step 2 — 코드 구현 (@developer)

*(Step 1 승인 후 자동 실행)*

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

테스트 완료 후 **반드시 사용자에게 결과를 보고하고 대기한다.**
진단 의견 없이 결과만 보고한다.

---

## Step 4 완료 보고 형식 (사용자에게 표시)

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━
📋 테스트 완료 — 판단이 필요합니다
━━━━━━━━━━━━━━━━━━━━━━━━━━━
결과: 전체 N개 / 통과 N개 / 실패 N개

실패 목록:
- [테스트명]: [에러 메시지] @ [발생 위치]

산출물:
- production_artifacts/plan.md
- production_artifacts/review.md
- production_artifacts/test_results.md
━━━━━━━━━━━━━━━━━━━━━━━━━━━
다음 중 하나를 입력해주세요:
  "step2" → 계획부터 다시 수립
  "step3" → 코드만 수정
  "done"  → 완료 (전체 통과 시)
━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

사용자 입력에 따라:
- `step2` → Step 1로 돌아가 재계획
- `step3` → Step 2로 돌아가 재구현
- `done`  → 파이프라인 종료
