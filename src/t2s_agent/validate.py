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
    expr = statements[0]
    tables = _tables(expr)
    return _table_issues(tables, schema, selected)


def _tables(expr: exp.Expr) -> dict[str, str]:
    """CTE 를 뺀 테이블 이름을 소문자 키로 모은다."""
    ctes = {c.alias_or_name.lower() for c in expr.find_all(exp.CTE)}
    return {
        t.name.lower(): t.name
        for t in expr.find_all(exp.Table)
        if t.name.lower() not in ctes
    }


def _table_issues(
    tables: Mapping[str, str],
    schema: Mapping[str, Sequence[str]],
    selected: Collection[str],
) -> list[Issue]:
    known = {t.lower() for t in schema}
    chosen = {t.lower() for t in selected}
    issues = []
    for key, name in tables.items():
        if key not in known:
            msg = f"테이블 '{name}' 은 스키마에 없다"
        elif key not in chosen:
            msg = f"테이블 '{name}' 은 선택한 테이블이 아니다"
        else:
            continue
        issues.append(Issue("unknown_name", msg))
    return issues
