"""벤치마크 질문을 에이전트에 돌려 정답 결과와 비교해 채점한다."""

from collections.abc import Iterable, Mapping, Sequence
from datetime import date, time
from decimal import Decimal
from typing import Any

from google.adk.events import Event
from t2sgen.qa import results_match

from t2s_agent.execute import ExecutionError, Executor
from t2s_agent.flow import Result, T2SAgent, ask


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


async def evaluate(
    agent: T2SAgent,
    items: Sequence[Mapping[str, Any]],
    executor: Executor,
) -> list[dict[str, Any]]:
    """질문을 하나씩 에이전트에 돌려 질문마다 채점한 행을 만든다.

    executor 는 에이전트의 실행기와 별개로 채점에만 쓴다.
    """
    return [await _score(agent, item, executor) for item in items]


def summarize(rows: Sequence[Mapping[str, Any]]) -> dict[str, float | int]:
    """질문별 채점 행을 비율과 평균으로 요약한다. 분모는 질문 수다."""
    n = len(rows)

    def avg(values: Iterable[float]) -> float:
        return sum(values) / n if n else 0.0

    return {
        "n": n,
        "errors": sum(r["error"] is not None for r in rows),
        "first_table_recall": avg(r["first_recall"] for r in rows),
        "final_table_recall": avg(r["final_recall"] for r in rows),
        "avg_selected_tables": avg(len(r["tables"]) for r in rows),
        "execution_accuracy": avg(r["correct"] for r in rows),
        "static_pass_rate": avg(r["static_ok"] for r in rows),
        "avg_attempts": avg(r["attempts"] for r in rows),
        "avg_llm_calls": avg(r["llm_calls"] for r in rows),
        "avg_tokens": avg(r["tokens"] for r in rows),
    }


async def _score(
    agent: T2SAgent, item: Mapping[str, Any], executor: Executor
) -> dict[str, Any]:
    # 한 질문 때문에 평가 전체를 멈추지 않고 오류를 기록해 둔다
    try:
        result, events = await ask(agent, item["question"])
    except Exception as e:  # noqa: BLE001
        return _row(
            item, [], [], None, False, 0, [], correct=False, error=str(e)
        )
    return _row(
        item,
        _first_tables(agent, events),
        result.tables,
        result.sql,
        result.static_ok,
        result.attempts,
        events,
        correct=_correct(item, result, executor),
        error=None,
    )


def _row(
    item: Mapping[str, Any],
    first_tables: list[str],
    tables: list[str],
    sql: str | None,
    static_ok: bool,
    attempts: int,
    events: list[Event],
    *,
    correct: bool,
    error: str | None,
) -> dict[str, Any]:
    gold = set(item["tables"])
    used = [e.usage_metadata for e in events if e.usage_metadata]
    return {
        "id": item["id"],
        "question": item["question"],
        "first_tables": first_tables,
        "tables": tables,
        "gold_tables": item["tables"],
        "first_recall": gold <= set(first_tables),
        "final_recall": gold <= set(tables),
        "sql": sql,
        "static_ok": static_ok,
        "attempts": attempts,
        "llm_calls": len(used),
        "tokens": sum(u.total_token_count or 0 for u in used),
        "correct": correct,
        "error": error,
    }


def _first_tables(agent: T2SAgent, events: list[Event]) -> list[str]:
    selection = next(
        e.actions.state_delta["selection"]
        for e in events
        if "selection" in e.actions.state_delta
    )
    resolved = (agent.catalog.resolve(n) for n in selection["tables"])
    return list(dict.fromkeys(t for t in resolved if t))


def _correct(
    item: Mapping[str, Any], result: Result, executor: Executor
) -> bool:
    if result.sql is None or not result.static_ok:
        return False
    try:
        rows = executor.run(result.sql)
    except ExecutionError:
        return False
    same: bool = results_match(
        item["gold_result"], normalize_rows(rows), item["order_matters"]
    )
    return same
