"""테이블 선택, SQL 작성, 검증, 재시도를 잇는 에이전트."""

from pydantic import BaseModel


class Selection(BaseModel):
    tables: list[str]


class SqlAnswer(BaseModel):
    sql: str


class IssueOut(BaseModel):
    kind: str
    message: str


class Result(BaseModel):
    sql: str | None
    tables: list[str]
    static_ok: bool
    executed: bool
    execution_ok: bool | None
    issues: list[IssueOut]
    attempts: int
