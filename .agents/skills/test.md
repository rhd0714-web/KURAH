# Skill: Test

## Objective
@tester가 테스트를 작성하고 실행한다.

## Rules
- 물리적 하드웨어 없이 실행 가능해야 한다. 서보 컨트롤러는 Mock으로 대체.
- 결과를 `production_artifacts/test_results.md`에 저장한다.
- 결과만 보고한다. "코드 버그 / 설계 문제" 진단 의견 절대 제시 금지.

## Test Template

```python
import pytest
from unittest.mock import MagicMock, patch

@pytest.fixture
def mock_servo():
    with patch('rustypot.Scs0009PyController') as mock:
        mock.return_value.sync_write_goal_position = MagicMock()
        mock.return_value.sync_write_goal_speed = MagicMock()
        yield mock

class TestNormalOperation:
    def test_valid_input(self, mock_servo): ...

class TestBoundaryValues:
    def test_servo_limit_clipping(self, mock_servo): ...
    def test_wrong_message_size(self, mock_servo): ...

class TestHardwareFailure:
    def test_servo_connection_error(self, mock_servo):
        mock_servo.return_value.sync_write_goal_position.side_effect = Exception("lost")
        ...
```

## Execution
```bash
python -m pytest tests/ -v --tb=short
```

## Output Format (`production_artifacts/test_results.md`)

```
# 테스트 결과

## 요약
- 전체: N개 / 통과: N개 / 실패: N개

## 실패한 테스트
| 테스트명 | 에러 메시지 | 발생 위치 |
|---------|------------|---------|

## 커버되지 않은 케이스
```

## 완료 보고
결과를 그대로 보고한다. 판단 없이 사실만 기술.
