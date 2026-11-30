"""DB 에 닿지 않고 SQL 을 정적으로 검사한다."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError

IssueKind = Literal[
    "syntax",
    "not_select",
    "unknown_name",
    "ambiguous",
    "not_portable",
    "execution",
]


@dataclass(frozen=True)
class Issue:
    kind: IssueKind
    message: str


def check_sql(
    sql: str,
    schema: Mapping[str, Sequence[str]],
    selected: Collection[str],
) -> list[Issue]:
    """SQL 의 문제 목록을 돌려준다. 비어 있으면 통과다."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s]
    except (ParseError, TokenError) as e:
        return [Issue("syntax", f"SQL 을 파싱할 수 없다: {e}")]
    if not statements:
        return [Issue("syntax", "SQL 문장이 없다")]
    if len(statements) > 1:
        return [Issue("not_select", "SELECT 문 하나만 쓴다")]
    if not isinstance(statements[0], exp.Query):
        return [Issue("not_select", "SELECT 가 아닌 문장이다")]
    return []
