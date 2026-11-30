"""테이블 선택, SQL 작성, 검증, 재시도를 잇는 에이전트."""

import asyncio
import re
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from google.adk.agents import BaseAgent, LlmAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.events import Event, EventActions
from google.adk.models.base_llm import BaseLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import BaseModel, SkipValidation

from t2s_agent.catalog import Catalog, load_table_docs
from t2s_agent.execute import ExecutionError, Executor
from t2s_agent.prompts import selector_instruction, writer_instruction
from t2s_agent.validate import Issue, check_sql

_FENCE = re.compile(r"^```\w*\s*|\s*```$")
_NO_TABLES = Issue(
    "unknown_name", "카탈로그에 있는 테이블을 고르지 못했습니다"
)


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


@dataclass(frozen=True)
class _Check:
    """한 번의 시도에서 SQL 을 검사하고 실행한 결과."""

    issues: list[Issue]
    static_ok: bool = False
    executed: bool = False
    execution_ok: bool | None = None


@dataclass
class _Run:
    """한 질문을 처리하는 동안 바뀌는 값."""

    tables: list[str] = field(default_factory=list)
    sql: str | None = None
    check: _Check = field(default_factory=lambda: _Check([]))
    attempts: int = 1


class T2SAgent(BaseAgent):
    """LLM 은 테이블 선택과 SQL 작성에만 쓰고 나머지는 코드로 한다."""

    selector: LlmAgent
    writer: LlmAgent
    catalog: Catalog
    data_dir: Path
    # Executor 는 Protocol 이라 pydantic 이 isinstance 로 검사할 수 없다
    executor: SkipValidation[Executor | None]
    max_retries: int

    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        yield self._state(ctx, question=_question(ctx), feedback=None)
        run = _Run()
        reselect = True
        for attempt in range(1, self.max_retries + 2):
            run.attempts = attempt
            if reselect:
                async for event in self._select(ctx, run):
                    yield event
            if run.tables:
                async for event in self._write(ctx, run):
                    yield event
                run.check = await self._verify(run)
            else:
                run.check = _Check([_NO_TABLES])
            if not run.check.issues:
                break
            reselect = any(i.kind == "unknown_name" for i in run.check.issues)
            yield self._state(ctx, feedback=_feedback(run))
        yield self._result(ctx, run)

    async def _select(
        self, ctx: InvocationContext, run: _Run
    ) -> AsyncGenerator[Event, None]:
        output: Any = None
        async for event in self.selector.run_async(ctx):
            output = event.actions.state_delta.get("selection", output)
            yield event
        names = Selection.model_validate(_required(output, "selector"))
        resolved = (self.catalog.resolve(n) for n in names.tables)
        run.tables = list(dict.fromkeys(t for t in resolved if t))
        docs = load_table_docs(self.data_dir, run.tables)
        yield self._state(ctx, docs=docs)

    async def _write(
        self, ctx: InvocationContext, run: _Run
    ) -> AsyncGenerator[Event, None]:
        output: Any = None
        async for event in self.writer.run_async(ctx):
            output = event.actions.state_delta.get("answer", output)
            yield event
        answer = SqlAnswer.model_validate(_required(output, "writer"))
        run.sql = (
            _FENCE.sub("", answer.sql.strip()).strip().rstrip(";").rstrip()
        )

    async def _verify(self, run: _Run) -> _Check:
        """정적 검증을 하고, 통과했고 실행기가 있으면 실행한다."""
        assert run.sql is not None
        issues = check_sql(run.sql, self.catalog.schema(), run.tables)
        if issues or self.executor is None:
            return _Check(issues, static_ok=not issues)
        try:
            await asyncio.to_thread(self.executor.run, run.sql)
        except ExecutionError as e:
            return _Check([e.issue], True, True, False)
        return _Check([], True, True, True)

    def _state(self, ctx: InvocationContext, **delta: Any) -> Event:
        return Event(
            author=self.name,
            invocation_id=ctx.invocation_id,
            actions=EventActions(state_delta=delta),
        )

    def _result(self, ctx: InvocationContext, run: _Run) -> Event:
        result = Result(
            sql=run.sql,
            tables=run.tables,
            static_ok=run.check.static_ok,
            executed=run.check.executed,
            execution_ok=run.check.execution_ok,
            issues=[
                IssueOut(kind=i.kind, message=i.message)
                for i in run.check.issues
            ],
            attempts=run.attempts,
        )
        return Event(
            author=self.name,
            invocation_id=ctx.invocation_id,
            content=types.Content(
                role="model", parts=[types.Part(text=result.model_dump_json())]
            ),
        )


def _question(ctx: InvocationContext) -> str:
    parts = ctx.user_content.parts if ctx.user_content else None
    question = "".join(p.text or "" for p in parts or []).strip()
    if not question:
        raise ValueError("질문이 비어 있습니다")
    return question


def _feedback(run: _Run) -> str:
    lines = [f"- {i.message}" for i in run.check.issues]
    if run.sql is not None:
        lines.insert(0, f"직전 SQL: {run.sql}")
    return "\n".join(lines)


def _required(output: Any, agent: str) -> Any:
    # ADK 는 공백뿐인 응답을 저장하지 않고 넘어가므로 여기서 막는다
    if output is None:
        raise ValueError(f"{agent} 가 답을 내지 않았습니다")
    return output


def build_agent(
    model: str | BaseLlm,
    catalog: Catalog,
    data_dir: Path,
    executor: Executor | None = None,
    max_retries: int = 2,
    temperature: float | None = None,
) -> T2SAgent:
    """테이블 선택과 SQL 작성 LlmAgent 를 만들어 T2SAgent 에 붙인다."""
    # None 을 넘기면 ADK 가 빈 설정으로 바꾸므로 아예 넘기지 않는다
    config: dict[str, Any] = (
        {}
        if temperature is None
        else {
            "generate_content_config": types.GenerateContentConfig(
                temperature=temperature
            )
        }
    )

    # 문자열 instruction 은 ADK 가 {이름} 을 치환하려 해서 md 의
    # 중괄호와 부딪친다. 함수로 주면 치환하지 않는다.
    def select_prompt(ctx: ReadonlyContext) -> str:
        return selector_instruction(
            ctx.state["question"], catalog.text, ctx.state["feedback"]
        )

    def write_prompt(ctx: ReadonlyContext) -> str:
        return writer_instruction(
            ctx.state["question"], ctx.state["docs"], ctx.state["feedback"]
        )

    selector = LlmAgent(
        name="selector",
        model=model,
        instruction=select_prompt,
        include_contents="none",
        output_schema=Selection,
        output_key="selection",
        **config,
    )
    writer = LlmAgent(
        name="writer",
        model=model,
        instruction=write_prompt,
        include_contents="none",
        output_schema=SqlAnswer,
        output_key="answer",
        **config,
    )
    return T2SAgent(
        name="t2s_agent",
        sub_agents=[selector, writer],
        selector=selector,
        writer=writer,
        catalog=catalog,
        data_dir=data_dir,
        executor=executor,
        max_retries=max_retries,
    )


async def ask(agent: T2SAgent, question: str) -> tuple[Result, list[Event]]:
    """새 세션에서 질문 하나를 돌려 결과와 모든 이벤트를 돌려준다."""
    service = InMemorySessionService()  # type: ignore[no-untyped-call]
    runner = Runner(app_name=agent.name, agent=agent, session_service=service)
    session = await service.create_session(app_name=agent.name, user_id="user")
    message = types.Content(role="user", parts=[types.Part(text=question)])
    events = [
        event
        async for event in runner.run_async(
            user_id="user", session_id=session.id, new_message=message
        )
    ]
    content = events[-1].content
    assert content is not None and content.parts and content.parts[0].text
    return Result.model_validate_json(content.parts[0].text), events
