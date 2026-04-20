# Skill: Implement

## Objective
@developer가 승인된 계획을 기반으로 Python 코드를 구현한다.

## Rules
- `production_artifacts/plan.md` 승인된 계획만 구현한다. 범위 임의 확장 금지.
- AGENTS.md 코드 작성 원칙 8가지 필수 준수.
- 계획에 명시된 파일 경로에 정확히 저장한다.

## Code Standards

```python
# 하드웨어 상수는 파일 상단에 모아서 정의
SERVO_IDS = [1, 2, 3, 4, 5, 6, 9, 7, 8]
CTRL_RANGE = [(-1.37, 1.77), ...]

def function_name(param: type) -> return_type:
    """한 줄 요약.

    Args:
        param: 설명
    Returns:
        설명
    Raises:
        예외 상황
    """
    try:
        pass
    except Exception as e:
        self._safe_return()  # 안전 자세 복귀 필수
        raise
```

## 완료 보고
"구현 완료. 변경 파일: [목록]"
