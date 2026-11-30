"""DB 에 닿지 않고 SQL 을 정적으로 검사한다."""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

import sqlglot
from sqlglot import ErrorLevel, exp
from sqlglot.errors import (
    OptimizeError,
    ParseError,
    TokenError,
    UnsupportedError,
)
from sqlglot.optimizer.qualify import qualify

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


_TERMINAL_CODE = re.compile(r"\x1b\[\d+m")


def check_sql(
    sql: str,
    schema: Mapping[str, Sequence[str]],
    selected: Collection[str],
) -> list[Issue]:
    """SQL 의 문제 목록을 돌려준다. 비어 있으면 통과다."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s]
    except (ParseError, TokenError) as e:
        # sqlglot 이 오류 위치에 넣는 밑줄 색 코드를 걷어낸다
        message = _TERMINAL_CODE.sub("", str(e))
        return [Issue("syntax", f"SQL 을 파싱할 수 없다: {message}")]
    if not statements:
        return [Issue("syntax", "SQL 문장이 없다")]
    if len(statements) > 1:
        return [Issue("not_select", "SELECT 문 하나만 쓴다")]
    if not isinstance(statements[0], exp.Query):
        return [Issue("not_select", "SELECT 가 아닌 문장이다")]
    expr = statements[0]
    tables = _tables(expr)
    issues = _table_issues(tables, schema, selected)
    if not issues:
        issues = _column_issues(expr, tables, schema)
    return issues + _portability_issues(sql, expr)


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


_UNRESOLVED_COLUMN = re.compile(r"Column '([^']+)'")


def _column_issues(
    expr: exp.Expr,
    tables: Mapping[str, str],
    schema: Mapping[str, Sequence[str]],
) -> list[Issue]:
    """qualify 가 풀지 못한 컬럼을 찾는다.

    qualify 는 모호한 컬럼도 없는 컬럼과 같은 메시지로 보고한다. 그래서
    한정 없이 쓴 컬럼이 쿼리의 테이블 둘 이상에 있으면 ambiguous 로
    가른다.
    """
    typed: dict[str, object] = {
        t: dict.fromkeys(cols, "UNKNOWN") for t, cols in schema.items()
    }
    try:
        qualify(expr.copy(), schema=typed, dialect="duckdb")
    except OptimizeError as e:
        match = _UNRESOLVED_COLUMN.search(str(e))
        name = match.group(1).lower() if match else ""
        columns = {
            t.lower(): {c.lower() for c in cs} for t, cs in schema.items()
        }
        # 자기 조인도 가리도록 이름이 아니라 쓰인 횟수로 센다
        owners = [
            t.alias_or_name
            for t in expr.find_all(exp.Table)
            if t.name.lower() in tables and name in columns[t.name.lower()]
        ]
        bare = any(
            c.name.lower() == name and not c.table
            for c in expr.find_all(exp.Column)
        )
        if len(owners) > 1 and bare:
            msg = f"컬럼 '{name}' 이 {', '.join(owners)} 에 모두 있다"
            return [Issue("ambiguous", msg)]
        return [Issue("unknown_name", f"컬럼을 찾을 수 없다: {e}")]
    return []


# 설계 문서 "표준 SQL" 절의 허용 목록. 클래스는 read="duckdb" 로
# 파싱해 확인했다. DATE_TRUNC 는 TimestampTrunc, DATE '...' 는 Cast
# 가 되고, || 와 d + INTERVAL 은 함수 노드가 아니다. AND, OR,
# EXISTS 는 함수가 아니지만 sqlglot 에서 Func 를 상속해서 목록에
# 넣는다.
# Binary 전체를 빼면 Pow, RegexpLike 같은 함수도 함께 빠져서
# 클래스를 하나씩 적는다.
_PORTABLE_FUNCS: frozenset[type[exp.Func]] = frozenset(
    {
        exp.And,
        exp.Or,
        exp.Exists,
        exp.Count,
        exp.Sum,
        exp.Avg,
        exp.Min,
        exp.Max,
        exp.Coalesce,
        exp.Nullif,
        exp.Round,
        exp.Abs,
        exp.Upper,
        exp.Lower,
        exp.Trim,
        exp.Substring,
        exp.Length,
        exp.Case,
        exp.Cast,
        exp.RowNumber,
        exp.Rank,
        exp.DenseRank,
        exp.Lag,
        exp.Lead,
        exp.Extract,
        exp.TimestampTrunc,
        exp.DateDiff,
    }
)

# INTERVAL '3 days' 는 단위가 복수형 DAYS 로 파싱된다
_DATE_UNITS = frozenset({"DAY", "DAYS", "MONTH", "MONTHS", "YEAR", "YEARS"})

# 노드마다 단위를 담은 속성과 허용 단위가 다르다. EXTRACT 는 단위를
# this 에 둔다.
_UNIT_RULES: tuple[tuple[type[exp.Expr], str, frozenset[str], str], ...] = (
    (exp.DateDiff, "unit", _DATE_UNITS, "일, 월, 연"),
    (exp.Interval, "unit", _DATE_UNITS, "일, 월, 연"),
    (exp.Extract, "this", frozenset({"YEAR", "MONTH", "DAY"}), "일, 월, 연"),
    (exp.TimestampTrunc, "unit", frozenset({"MONTH", "YEAR"}), "월, 연"),
)


def _portability_issues(sql: str, expr: exp.Expr) -> list[Issue]:
    issues = [
        Issue("not_portable", f"허용하지 않는 함수다: {f.sql('duckdb')}")
        for f in expr.find_all(exp.Func)
        if type(f) not in _PORTABLE_FUNCS
        # CASE 의 WHEN 가지는 If 노드라서 따로 허용한다
        and not (isinstance(f, exp.If) and isinstance(f.parent, exp.Case))
    ]
    issues += [
        Issue(
            "not_portable",
            f"날짜 단위 {unit} 는 쓸 수 없다. {label}만 쓴다: "
            f"{n.sql('duckdb')}",
        )
        for cls, attr, allowed, label in _UNIT_RULES
        for n in expr.find_all(cls)
        if (unit := n.text(attr).upper()) not in allowed
    ]
    try:
        sqlglot.transpile(
            sql,
            read="duckdb",
            write="bigquery",
            unsupported_level=ErrorLevel.RAISE,
        )
    except UnsupportedError as e:
        msg = f"BigQuery 로 변환되지 않는다: {e}"
        issues.append(Issue("not_portable", msg))
    return issues
