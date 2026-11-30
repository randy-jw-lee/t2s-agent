"""검증을 통과한 SQL 을 실제 DB 에서 실행한다."""

import re
import threading
from pathlib import Path
from typing import Protocol

import duckdb

from t2s_agent.validate import Issue, IssueKind

Row = tuple[object, ...]

# BinderException 은 GROUP BY 오류에도 나서 예외 클래스로는 가를 수
# 없다. 테이블이나 컬럼이 없다는 메시지만 골라낸다.
_UNKNOWN_NAME = re.compile(
    r"Table with name \S+ does not exist"
    r"|Referenced column \S+ not found"
    r"|does not have a column named"
)


class ExecutionError(Exception):
    """실행이 실패했다. 원인은 issue 에 담는다."""

    def __init__(self, issue: Issue) -> None:
        super().__init__(issue.message)
        self.issue = issue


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
        """SQL 을 실행해 모든 행을 돌려준다.

        Raises:
            ExecutionError: DuckDB 가 SQL 을 실행하지 못했을 때.
        """
        # 정적 검증이 파일 접근 구문을 막지만, 벤치마크의 실행기와
        # 같게 DB 밖 파일은 실행기에서도 막는다
        with duckdb.connect(
            str(self._db_path),
            read_only=True,
            config={"enable_external_access": False},
        ) as conn:
            timer = threading.Timer(self._timeout_s, conn.interrupt)
            timer.start()
            try:
                return conn.execute(sql).fetchall()
            except duckdb.InterruptException as e:
                raise ExecutionError(
                    Issue(
                        "execution",
                        f"실행 시간 {self._timeout_s}초를 넘어 중단했습니다",
                    )
                ) from e
            except duckdb.Error as e:
                message = str(e)
                kind: IssueKind = (
                    "unknown_name"
                    if _UNKNOWN_NAME.search(message)
                    else "execution"
                )
                raise ExecutionError(Issue(kind, message)) from e
            finally:
                timer.cancel()
