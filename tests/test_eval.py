import io
import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from fakes import BAD, FakeLlm, ans, make, sel

from t2s_agent import eval as eval_module
from t2s_agent.catalog import Catalog
from t2s_agent.config import Settings
from t2s_agent.eval import evaluate, main, normalize_rows, summarize
from t2s_agent.execute import DuckDBExecutor, ExecutionError, Executor, Row
from t2s_agent.flow import T2SAgent, build_agent
from t2s_agent.validate import Issue

ITEMS = [
    {
        "id": "q1",
        "question": "고객 이름",
        "tables": ["customers"],
        "gold_result": [["김하늘"], ["이바다"]],
        "order_matters": False,
    },
    {
        "id": "q2",
        "question": "주문 날짜",
        "tables": ["orders"],
        "gold_result": [["2025-03-05"], ["2025-03-20"], ["2025-04-01"]],
        "order_matters": True,
    },
    {
        "id": "q3",
        "question": "고객별 주문",
        "tables": ["customers", "orders"],
        "gold_result": [["김하늘", 2]],
        "order_matters": False,
    },
]


def test_normalize_rows() -> None:
    assert normalize_rows(
        [(date(2025, 3, 5), datetime(2025, 3, 5, 10, 0, 0), 1, None)]
    ) == [("2025-03-05", "2025-03-05 10:00:00", 1, None)]


def test_normalize_rows_decimal_to_float() -> None:
    assert normalize_rows([[Decimal("15000.50")]]) == [(15000.5,)]


async def test_evaluate(data_dir: Path, db_path: Path) -> None:
    agent, _ = make(
        data_dir,
        [
            sel("customers"),
            ans("SELECT name FROM customers"),
            sel("orders"),
            ans("SELECT order_date FROM orders ORDER BY order_date"),
            sel("customers"),
            ans("SELECT name FROM customers"),
        ],
    )
    rows = await evaluate(agent, ITEMS, DuckDBExecutor(db_path))
    assert [r["correct"] for r in rows] == [True, True, False]
    assert [r["final_recall"] for r in rows] == [True, True, False]
    assert rows[0]["llm_calls"] == 2 and rows[0]["tokens"] == 26
    assert rows[0]["first_tables"] == ["customers"]
    s = summarize(rows)
    assert s["n"] == 3
    assert s["execution_accuracy"] == pytest.approx(2 / 3)
    assert s["final_table_recall"] == pytest.approx(2 / 3)
    assert s["static_pass_rate"] == 1.0
    assert s["avg_llm_calls"] == 2.0
    assert s["errors"] == 0
    assert s["first_table_recall"] == pytest.approx(2 / 3)
    assert s["avg_selected_tables"] == 1.0
    assert s["avg_attempts"] == 1.0
    assert s["avg_tokens"] == 26.0


async def test_first_tables_are_from_first_selection(
    data_dir: Path, db_path: Path
) -> None:
    join = (
        "SELECT c.name FROM orders o JOIN customers c "
        "ON o.customer_id = c.customer_id"
    )
    agent, _ = make(
        data_dir,
        [sel("Customers", "zzz"), ans(join), sel("customers", "orders")]
        + [ans(join)],
    )
    rows = await evaluate(agent, ITEMS[2:], DuckDBExecutor(db_path))
    assert rows[0]["first_tables"] == ["customers"]
    assert rows[0]["first_recall"] is False
    assert rows[0]["tables"] == ["customers", "orders"]
    assert rows[0]["final_recall"] is True
    assert rows[0]["attempts"] == 2 and rows[0]["llm_calls"] == 4


async def test_agent_error_is_recorded(data_dir: Path, db_path: Path) -> None:
    agent, _ = make(data_dir, ["JSON이 아님"])
    rows = await evaluate(agent, ITEMS[:1], DuckDBExecutor(db_path))
    assert rows[0]["error"] and rows[0]["correct"] is False
    assert rows[0]["first_tables"] == []
    assert rows[0]["result"] is None
    assert summarize(rows)["errors"] == 1


async def test_failed_sql_is_incorrect(
    data_dir: Path, db_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    agent, _ = make(data_dir, [sel("customers"), ans(BAD)], max_retries=0)
    rows = await evaluate(agent, ITEMS[:1], DuckDBExecutor(db_path))
    assert rows[0]["correct"] is False and rows[0]["error"] is None
    assert rows[0]["result"]["issues"][0]["kind"] == "syntax"
    assert rows[0]["result"]["executed"] is False
    assert capsys.readouterr().err == "q1: 오답\n"


class Broken:
    def run(self, sql: str) -> list[Row]:
        raise ExecutionError(Issue("execution", "boom"))


async def test_execution_error_is_incorrect(data_dir: Path) -> None:
    agent, _ = make(
        data_dir, [sel("customers"), ans("SELECT name FROM customers")]
    )
    rows = await evaluate(agent, ITEMS[:1], Broken())
    assert rows[0]["static_ok"] is True
    assert rows[0]["correct"] is False and rows[0]["error"] is None


class Locked:
    def run(self, sql: str) -> list[Row]:
        raise RuntimeError("DB 잠김")


async def test_scoring_error_is_recorded(
    data_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    agent, _ = make(
        data_dir,
        [sel("customers"), ans("SELECT name FROM customers")] * 2,
    )
    rows = await evaluate(agent, ITEMS[:2], Locked())
    assert [r["error"] for r in rows] == ["DB 잠김", "DB 잠김"]
    assert rows[0]["correct"] is False
    assert capsys.readouterr().err == "q1: 오류: DB 잠김\nq2: 오류: DB 잠김\n"


class Peeking:
    """채점할 때마다 그 시점에 out 에 쓰인 내용을 남긴다."""

    def __init__(self, db_path: Path, out: io.StringIO) -> None:
        self.inner = DuckDBExecutor(db_path)
        self.out = out
        self.seen: list[str] = []

    def run(self, sql: str) -> list[Row]:
        self.seen.append(self.out.getvalue())
        return self.inner.run(sql)


async def test_rows_are_written_as_each_question_finishes(
    data_dir: Path, db_path: Path
) -> None:
    agent, _ = make(
        data_dir,
        [sel("customers"), ans("SELECT name FROM customers")] * 2,
    )
    out = io.StringIO()
    grader = Peeking(db_path, out)
    await evaluate(agent, ITEMS[:2], grader, out)
    assert grader.seen[0] == ""
    assert '"id": "q1"' in grader.seen[1]
    assert len(out.getvalue().splitlines()) == 2


def test_main_bad_out_path_fails_before_agent(
    tmp_path: Path,
    db_path: Path,
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bench = tmp_path / "bench.jsonl"
    bench.write_text("", encoding="utf-8")
    built: list[object] = []
    monkeypatch.setattr(
        eval_module,
        "load_settings",
        lambda: Settings("fake", data_dir, None, 2, None),
    )
    monkeypatch.setattr(eval_module, "build_agent", lambda *a: built.append(a))
    out = tmp_path / "none" / "out.jsonl"
    argv = [str(bench), "--db", str(db_path), "--out", str(out)]
    with pytest.raises(FileNotFoundError):
        main(argv)
    assert built == []


def test_main_writes_rows_and_summary(
    tmp_path: Path,
    db_path: Path,
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    bench = tmp_path / "bench.jsonl"
    bench.write_text(
        "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in ITEMS),
        encoding="utf-8",
    )
    executors: list[Executor | None] = []

    def fake_build(
        model: str,
        catalog: Catalog,
        data_dir: Path,
        executor: Executor | None,
        max_retries: int,
        temperature: float | None,
    ) -> T2SAgent:
        executors.append(executor)
        llm = FakeLlm(
            responses=[sel("customers"), ans("SELECT name FROM customers")]
        )
        return build_agent(llm, catalog, data_dir, executor, max_retries)

    monkeypatch.setattr(
        eval_module,
        "load_settings",
        lambda: Settings("fake", data_dir, None, 2, None),
    )
    monkeypatch.setattr(eval_module, "build_agent", fake_build)
    out = tmp_path / "out.jsonl"
    argv = [str(bench), "--db", str(db_path), "--out", str(out)]
    assert main([*argv, "--no-exec", "--limit", "1"]) == 0
    assert executors == [None]
    lines = out.read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines]
    assert [r["id"] for r in rows] == ["q1"]
    assert rows[0]["correct"] is True
    assert json.loads(capsys.readouterr().out)["n"] == 1


def test_summarize_empty() -> None:
    assert summarize([]) == {
        "n": 0,
        "errors": 0,
        "first_table_recall": 0.0,
        "final_table_recall": 0.0,
        "avg_selected_tables": 0.0,
        "execution_accuracy": 0.0,
        "static_pass_rate": 0.0,
        "avg_attempts": 0.0,
        "avg_llm_calls": 0.0,
        "avg_tokens": 0.0,
    }


def test_main_missing_benchmark(
    tmp_path: Path, db_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "none.jsonl"
    out = tmp_path / "out.jsonl"
    argv = [str(missing), "--db", str(db_path), "--out", str(out)]
    assert main(argv) == 1
    assert str(missing) in capsys.readouterr().err
    assert not out.exists()


def test_main_missing_db(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bench = tmp_path / "bench.jsonl"
    bench.write_text("", encoding="utf-8")
    missing = tmp_path / "none.duckdb"
    out = tmp_path / "out.jsonl"
    argv = [str(bench), "--db", str(missing), "--out", str(out)]
    assert main(argv) == 1
    assert str(missing) in capsys.readouterr().err
