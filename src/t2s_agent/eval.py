"""벤치마크 질문을 에이전트에 돌려 정답 결과와 비교해 채점한다."""

from collections.abc import Sequence
from datetime import date, time
from decimal import Decimal


def _plain(value: object) -> object:
    # gold_result 는 t2sgen 이 날짜와 시각을 str() 로 바꿔 JSON 에
    # 적은 값이라 같은 방식으로 맞춘다. datetime 도 date 의 하위
    # 클래스라 함께 걸린다.
    if isinstance(value, date | time):
        return str(value)
    if isinstance(value, Decimal):
        return float(value)
    return value


def normalize_rows(
    rows: Sequence[Sequence[object]],
) -> list[tuple[object, ...]]:
    """DuckDB 결과를 JSON 으로 읽은 gold_result 와 비교할 수 있게 바꾼다.

    날짜와 시각은 문자열로, Decimal 은 float 로 바꾼다.
    """
    return [tuple(_plain(v) for v in row) for row in rows]
