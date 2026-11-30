from pathlib import Path

import pytest
from fakes import FakeLlm, ans, sel, system_text

from t2s_agent.catalog import load_catalog
from t2s_agent.execute import Executor
from t2s_agent.flow import Result, T2SAgent, ask, build_agent

GOOD = "SELECT name FROM customers"


def make(
    data_dir: Path,
    responses: list[str],
    executor: Executor | None = None,
    max_retries: int = 2,
) -> tuple[T2SAgent, FakeLlm]:
    llm = FakeLlm(responses=responses)
    agent = build_agent(
        llm, load_catalog(data_dir), data_dir, executor, max_retries
    )
    return agent, llm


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


async def test_table_names_are_normalized(data_dir: Path) -> None:
    agent, _ = make(data_dir, [sel("Customers", "no_such_table"), ans(GOOD)])
    result, _ = await ask(agent, "q")
    assert result.tables == ["customers"] and result.static_ok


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
