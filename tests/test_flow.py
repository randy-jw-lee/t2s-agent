from pathlib import Path

import pytest
from fakes import BAD, FakeLlm, ans, make, sel, system_text

from t2s_agent.catalog import load_catalog
from t2s_agent.execute import DuckDBExecutor, ExecutionError, Row
from t2s_agent.flow import Result, ask, build_agent
from t2s_agent.validate import Issue, IssueKind

GOOD = "SELECT name FROM customers"
JOIN = (
    "SELECT c.name FROM orders o JOIN customers c "
    "ON o.customer_id = c.customer_id"
)


async def test_passes_first_try(data_dir: Path) -> None:
    agent, llm = make(data_dir, [sel("customers"), ans(GOOD)])
    result, _ = await ask(agent, "고객 이름을 모두 알려줘")
    assert result == Result(
        sql=GOOD,
        tables=["customers"],
        static_ok=True,
        executed=False,
        execution_ok=None,
        issues=[],
        attempts=1,
    )
    assert len(llm.requests) == 2
    assert "고객 이름을 모두 알려줘" in system_text(llm.requests[0])
    assert "고객 이름을 모두 알려줘" in system_text(llm.requests[1])
    assert "# customers" in system_text(llm.requests[1])
    assert "# orders" not in system_text(llm.requests[1])


async def test_syntax_error_regenerates_sql_only(data_dir: Path) -> None:
    agent, llm = make(
        data_dir,
        [sel("customers"), ans("SELECT name FROM customers WHERE"), ans(GOOD)],
    )
    result, _ = await ask(agent, "q")
    assert result.static_ok and result.attempts == 2
    assert len(llm.requests) == 3
    assert "SELECT name FROM customers WHERE" in system_text(llm.requests[2])


async def test_unknown_name_goes_back_to_selection(data_dir: Path) -> None:
    agent, llm = make(
        data_dir,
        [sel("customers"), ans(JOIN), sel("customers", "orders"), ans(JOIN)],
    )
    result, _ = await ask(agent, "q")
    assert result.static_ok and result.attempts == 2
    assert result.tables == ["customers", "orders"]
    assert "orders" in system_text(llm.requests[2])


async def test_retries_exhausted(data_dir: Path) -> None:
    bad = ans("SELECT name FROM customers WHERE")
    agent, _ = make(data_dir, [sel("customers"), bad, bad, bad])
    result, _ = await ask(agent, "q")
    assert result.attempts == 3 and not result.static_ok
    assert result.sql == "SELECT name FROM customers WHERE"
    assert [i.kind for i in result.issues] == ["syntax"]


async def test_max_retries_zero(data_dir: Path) -> None:
    agent, llm = make(data_dir, [sel("customers"), ans(BAD)], max_retries=0)
    result, _ = await ask(agent, "q")
    assert result.attempts == 1 and len(llm.requests) == 2


async def test_executor_success(data_dir: Path, db_path: Path) -> None:
    agent, _ = make(
        data_dir, [sel("customers"), ans(GOOD)], DuckDBExecutor(db_path)
    )
    result, _ = await ask(agent, "q")
    assert result.executed and result.execution_ok is True


class Failing:
    def __init__(self, *kinds: IssueKind) -> None:
        self.kinds = list(kinds)

    def run(self, sql: str) -> list[Row]:
        if self.kinds:
            raise ExecutionError(Issue(self.kinds.pop(0), "boom"))
        return []


async def test_execution_error_regenerates_sql(data_dir: Path) -> None:
    agent, llm = make(
        data_dir,
        [sel("customers"), ans(GOOD), ans(GOOD)],
        Failing("execution"),
    )
    result, _ = await ask(agent, "q")
    assert result.execution_ok is True and result.attempts == 2
    assert "boom" in system_text(llm.requests[2])


async def test_execution_unknown_name_reselects(data_dir: Path) -> None:
    agent, llm = make(
        data_dir,
        [sel("customers"), ans(GOOD), sel("customers"), ans(GOOD)],
        Failing("unknown_name"),
    )
    result, _ = await ask(agent, "q")
    assert result.attempts == 2 and len(llm.requests) == 4


async def test_static_failure_skips_execution(data_dir: Path) -> None:
    agent, _ = make(
        data_dir,
        [sel("customers"), ans(BAD)],
        Failing("execution"),
        max_retries=0,
    )
    result, _ = await ask(agent, "q")
    assert result.executed is False and result.execution_ok is None


async def test_execution_failing_to_the_end(data_dir: Path) -> None:
    agent, _ = make(
        data_dir,
        [sel("customers"), ans(GOOD), ans(GOOD), ans(GOOD)],
        Failing("execution", "execution", "execution"),
    )
    result, _ = await ask(agent, "q")
    assert result.static_ok is True and result.executed is True
    assert result.execution_ok is False and result.attempts == 3
    assert [i.kind for i in result.issues] == ["execution"]


async def test_static_failure_after_execution_failure(
    data_dir: Path,
) -> None:
    agent, _ = make(
        data_dir,
        [sel("customers"), ans(GOOD), ans(BAD)],
        Failing("execution"),
        max_retries=1,
    )
    result, _ = await ask(agent, "q")
    assert result.static_ok is False and result.executed is False
    assert result.execution_ok is None and result.attempts == 2
    assert result.sql == BAD


async def test_table_names_are_normalized(data_dir: Path) -> None:
    agent, _ = make(data_dir, [sel("Customers", "no_such_table"), ans(GOOD)])
    result, _ = await ask(agent, "q")
    assert result.tables == ["customers"] and result.static_ok


async def test_empty_selection_to_the_end(data_dir: Path) -> None:
    agent, llm = make(data_dir, [sel(), sel("zzz"), sel()])
    result, _ = await ask(agent, "q")
    assert result.sql is None and not result.static_ok
    assert result.attempts == 3 and len(llm.requests) == 3
    assert result.issues[0].kind == "unknown_name"


@pytest.mark.parametrize(
    "raw",
    [
        "```sql\nSELECT name FROM customers\n```",
        "SELECT name FROM customers;",
        "  SELECT name FROM customers  ",
    ],
)
async def test_sql_is_cleaned(data_dir: Path, raw: str) -> None:
    agent, _ = make(data_dir, [sel("customers"), ans(raw)])
    result, _ = await ask(agent, "q")
    assert result.sql == GOOD and result.static_ok


async def test_blank_question(data_dir: Path) -> None:
    agent, llm = make(data_dir, [])
    with pytest.raises(ValueError, match="질문"):
        await ask(agent, "   ")
    assert llm.requests == []


async def test_output_not_matching_schema_raises(data_dir: Path) -> None:
    agent, _ = make(data_dir, ["customers 테이블이 필요하다"])
    with pytest.raises(ValueError):
        await ask(agent, "q")


def test_temperature_is_optional(data_dir: Path) -> None:
    cat = load_catalog(data_dir)
    off = build_agent(FakeLlm(responses=[]), cat, data_dir)
    on = build_agent(FakeLlm(responses=[]), cat, data_dir, temperature=0.0)
    assert off.writer.generate_content_config is None
    assert on.selector.generate_content_config is not None
    assert on.writer.generate_content_config is not None
    assert on.selector.generate_content_config.temperature == 0.0
    assert on.writer.generate_content_config.temperature == 0.0


async def test_final_event_is_result_json(data_dir: Path) -> None:
    agent, _ = make(data_dir, [sel("customers"), ans(GOOD)])
    result, events = await ask(agent, "q")
    last = events[-1]
    assert last.author == agent.name
    assert last.content is not None and last.content.parts
    text = last.content.parts[0].text
    assert text is not None
    assert Result.model_validate_json(text) == result
