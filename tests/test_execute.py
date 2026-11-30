from pathlib import Path

import pytest

from t2s_agent.execute import DuckDBExecutor, ExecutionError


def test_run_returns_rows(db_path: Path) -> None:
    rows = DuckDBExecutor(db_path).run(
        "SELECT name FROM customers ORDER BY customer_id"
    )
    assert rows == [("김하늘",), ("이바다",)]


def test_standard_date_syntax_runs_as_is(db_path: Path) -> None:
    rows = DuckDBExecutor(db_path).run(
        "SELECT EXTRACT(MONTH FROM order_date) AS m, COUNT(*) "
        "FROM orders GROUP BY 1 ORDER BY 1"
    )
    assert rows == [(3, 2), (4, 1)]


def test_zero_rows_is_not_an_error(db_path: Path) -> None:
    assert (
        DuckDBExecutor(db_path).run(
            "SELECT name FROM customers WHERE customer_id = 99"
        )
        == []
    )


def test_missing_db_file_fails_at_start(tmp_path: Path) -> None:
    missing = tmp_path / "none.duckdb"
    with pytest.raises(FileNotFoundError, match="none.duckdb"):
        DuckDBExecutor(missing)
    assert not missing.exists()


@pytest.mark.parametrize(
    ("sql", "kind"),
    [
        ("SELECT name FROM customer", "unknown_name"),
        ("SELECT nmae FROM customers", "unknown_name"),
        ("SELECT c.nmae FROM customers c", "unknown_name"),
        ("SELECT name, COUNT(*) FROM customers", "execution"),
        ("DELETE FROM customers", "execution"),
    ],
)
def test_errors_are_classified(db_path: Path, sql: str, kind: str) -> None:
    with pytest.raises(ExecutionError) as e:
        DuckDBExecutor(db_path).run(sql)
    assert e.value.issue.kind == kind


def test_timeout(db_path: Path) -> None:
    ex = DuckDBExecutor(db_path, timeout_s=0.2)
    with pytest.raises(ExecutionError) as e:
        ex.run("SELECT COUNT(*) FROM range(100000000000) a, range(1000) b")
    assert e.value.issue.kind == "execution"
    assert "0.2초" in e.value.issue.message


def test_external_files_are_blocked(db_path: Path, tmp_path: Path) -> None:
    csv = tmp_path / "x.csv"
    csv.write_text("a\n1\n", encoding="utf-8")
    with pytest.raises(ExecutionError):
        DuckDBExecutor(db_path).run(f"SELECT * FROM read_csv('{csv}')")
