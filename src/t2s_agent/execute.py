"""검증을 통과한 SQL 을 실제 DB 에서 실행한다."""

from pathlib import Path
from typing import Protocol

import duckdb

Row = tuple[object, ...]


class Executor(Protocol):
    def run(self, sql: str) -> list[Row]: ...


class DuckDBExecutor:
    """DuckDB 파일을 읽기 전용으로 열어 SQL 을 그대로 실행한다."""

    def __init__(self, db_path: Path, timeout_s: float = 5.0) -> None:
        # read_only 로 열면 없는 파일도 IOException 이 나지만,
        # 설정 실수는 첫 질문이 아니라 시작할 때 드러나야 한다.
        if not db_path.is_file():
            raise FileNotFoundError(f"DB 파일이 없습니다: {db_path}")
        self._db_path = db_path
        self._timeout_s = timeout_s

    def run(self, sql: str) -> list[Row]:
        """SQL 을 실행해 모든 행을 돌려준다."""
        with duckdb.connect(str(self._db_path), read_only=True) as conn:
            return conn.execute(sql).fetchall()
