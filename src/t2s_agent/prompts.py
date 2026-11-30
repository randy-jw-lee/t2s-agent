"""두 LLM 에이전트의 instruction 을 만든다."""

_SELECTOR_RULES = """\
너는 질문에 답하는 SQL 에 필요한 테이블을 고른다.

규칙
- 카탈로그에 있는 테이블 이름만 그대로 쓴다.
- 조인에 필요한 연결 테이블도 포함한다.
- 필요한지 애매한 테이블은 빼지 말고 넣는다.
- {"tables": ["테이블", ...]} 형식의 JSON 으로만 답한다."""

_WRITER_RULES = """\
너는 질문에 답하는 SQL 을 쓴다.

규칙
- 아래 테이블 문서에 있는 테이블과 컬럼만 쓴다.
- SELECT 문 하나만 쓴다. 끝에 세미콜론을 붙이지 않는다.
- 질문이 요구한 컬럼만, 질문이 요구한 순서와 개수로 낸다.
- 아래 허용 목록에 있는 문법과 함수만 쓴다.
- 집계 윈도우 함수(SUM, AVG, COUNT, MIN, MAX 에 OVER)의 ORDER BY 는
  오름차순이면 NULLS FIRST, 내림차순(DESC)이면 NULLS LAST 를 적는다.
  - 오름차순: SUM(x) OVER (ORDER BY d NULLS FIRST)
  - 내림차순: SUM(x) OVER (ORDER BY d DESC NULLS LAST)
- {"sql": "SELECT ..."} 형식의 JSON 으로만 답한다.

허용 목록
- 구문: SELECT, JOIN, WHERE, GROUP BY, HAVING, ORDER BY, LIMIT, WITH(CTE),
  서브쿼리, UNION 계열, CASE, CAST, 윈도우 함수
- 집계: COUNT, SUM, AVG, MIN, MAX
- 일반 함수: COALESCE, NULLIF, ROUND, ABS, UPPER, LOWER, TRIM, SUBSTRING,
  LENGTH, 문자열 연결 ||
- 윈도우 함수: ROW_NUMBER, RANK, DENSE_RANK, LAG, LEAD
- 날짜 연산은 아래 네 가지 모양만 쓴다. 단위는 day, month, year 만 쓴다.
  - 연월일 추출: EXTRACT(YEAR FROM d)
  - 월이나 연 단위로 자르기: DATE_TRUNC('month', d)
  - 두 날짜의 차이: DATE_DIFF('day', a, b)
  - 날짜에 기간 더하기: d + INTERVAL '7' DAY
- 날짜 상수는 DATE '2025-03-01' 처럼 쓴다."""


def selector_instruction(
    question: str, catalog_text: str, feedback: str | None
) -> str:
    """테이블 선택 에이전트의 instruction 을 만든다."""
    return _join(
        _SELECTOR_RULES,
        f"카탈로그\n{catalog_text}",
        f"질문\n{question}",
        feedback,
    )


def writer_instruction(question: str, docs: str, feedback: str | None) -> str:
    """SQL 작성 에이전트의 instruction 을 만든다."""
    return _join(
        _WRITER_RULES,
        f"테이블 문서\n{docs}",
        f"질문\n{question}",
        feedback,
    )


def _join(
    rules: str, context: str, question: str, feedback: str | None
) -> str:
    parts = [rules, context, question]
    if feedback is not None:
        parts.append(
            f"직전 시도의 오류\n아래 문제를 고쳐 다시 답한다.\n{feedback}"
        )
    return "\n\n".join(parts)
