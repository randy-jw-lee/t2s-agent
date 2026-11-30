# t2s-agent

한국어 질문을 받아 표준 SQL 한 문장을 만드는 Text-to-SQL 에이전트다.
Google ADK(Agent Development Kit) 1.36 위에서 LLM을 두 번 부른다.
처음에는 카탈로그를 보고 테이블을 고르고, 다음에는 고른 테이블의 설명을 읽고 SQL을 쓴다.
만든 SQL은 DB 없이 항상 정적 검증하고, DuckDB 파일이 있으면 실제로 실행해 본다.

설계 문서는 `/Users/randy/claude_code/t2s_agent/docs/superpowers/specs/2026-11-30-t2s-agent-design.md` 에 있다.

## 설치

Python 3.12와 uv가 필요하다.

```bash
cd /Users/randy/claude_code/t2s_agent
uv sync
```

평가에 쓰는 `t2sgen` 은 `/Users/randy/claude_code/t2s` 에서 경로 의존성으로 설치된다.

## .env 설정

`/Users/randy/claude_code/t2s_agent/.env.example` 을 `/Users/randy/claude_code/t2s_agent/.env` 로 복사하고 값을 채운다.
`/Users/randy/claude_code/t2s_agent/.env` 는 git이 무시하므로 API 키를 넣어도 커밋되지 않는다.

| 변수 | 뜻 |
|---|---|
| `T2S_MODEL` | 모델 ID. 비워 둘 수 없다. |
| `T2S_TEMPERATURE` | 비워 두면 모델에 temperature를 보내지 않는다. |
| `OPENAI_API_KEY` | GPT를 쓸 때 넣는다. |
| `GOOGLE_API_KEY` | Gemini API 키로 Gemini를 쓸 때 넣는다. |
| `T2S_DATA_DIR` | 카탈로그와 테이블 설명이 든 데이터 폴더. 비워 둘 수 없다. |
| `T2S_DUCKDB_PATH` | DuckDB 파일 경로. 비워 두면 정적 검증만 한다. |
| `T2S_MAX_RETRIES` | 검증에 실패했을 때 다시 시도하는 횟수. 기본값은 2다. |

셸에서 같은 이름의 환경 변수를 주면 `/Users/randy/claude_code/t2s_agent/.env` 의 값보다 앞선다.
아래 평가 예시는 이 방법으로 데이터 폴더만 바꿔 돌린다.

### 모델 바꾸기

모델은 `T2S_MODEL` 문자열 하나로 바꾼다.

- GPT는 `T2S_MODEL=openai/<모델명>` 으로 쓴다.
  ADK가 LiteLLM을 거쳐 부르고 `OPENAI_API_KEY` 가 필요하다.
- Gemini는 `T2S_MODEL=gemini-<모델명>` 처럼 `gemini-` 로 시작하는 이름을 접두사 없이 쓴다.
  ADK가 Gemini를 직접 부른다.
  Gemini API 키를 쓰면 `GOOGLE_API_KEY` 가 필요하다.
  Vertex AI를 쓰면 `GOOGLE_GENAI_USE_VERTEXAI=TRUE`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` 이 필요하다.
- `gpt-5` 처럼 접두사 없는 GPT 이름은 ADK가 찾지 못한다.

## 입력 만들기

에이전트는 데이터 폴더에서 `catalog.md` 와 `tables/<테이블명>.md` 를 읽는다.
`t2s_agent.prepare` 는 DBML 스키마를 이 형식으로 바꾼다.
테이블과 컬럼마다 DBML의 `note` 가 있어야 하고, 하나라도 빠지면 빠진 이름을 출력하고 종료 코드 1로 끝난다.

```bash
cd /Users/randy/claude_code/t2s_agent
uv run python -m t2s_agent.prepare tests/data/mini.dbml build/mini
```

위 명령은 테스트용 스키마 `/Users/randy/claude_code/t2s_agent/tests/data/mini.dbml` 을 `/Users/randy/claude_code/t2s_agent/build/mini` 로 바꾼다.
벤치마크 스키마 `/Users/randy/claude_code/t2s/schema.dbml` 은 `T2S_DATA_DIR` 에 적은 `/Users/randy/claude_code/t2s_agent/data` 로 바꾼다.

```bash
uv run python -m t2s_agent.prepare /Users/randy/claude_code/t2s/schema.dbml /Users/randy/claude_code/t2s_agent/data
```

## 실행

ADK는 `/Users/randy/claude_code/t2s_agent/src/t2s_agent/agent.py` 의 `root_agent` 를 찾는다.
`root_agent` 는 불러오는 순간 `/Users/randy/claude_code/t2s_agent/.env` 를 읽어 만들어진다.

브라우저에서 질문하려면 다음을 실행하고 앱 목록에서 `t2s_agent` 를 고른다.

```bash
cd /Users/randy/claude_code/t2s_agent
uv run adk web src
```

터미널에서 질문하려면 다음을 실행한다.
끝낼 때는 `exit` 를 입력한다.

```bash
cd /Users/randy/claude_code/t2s_agent
uv run adk run src/t2s_agent
```

`adk run` 은 표준 입력으로 질문을 받으므로 한 번만 묻고 끝낼 수도 있다.

```bash
printf '서울특별시에 사는 고객의 이름을 알려줘\nexit\n' | uv run adk run src/t2s_agent
```

`adk run` 은 테이블 선택(`selector`)과 SQL 작성(`writer`)의 중간 출력도 함께 보여 준다.
마지막 `[t2s_agent]` 줄이 결과 JSON이다.

## 결과 JSON

에이전트는 질문마다 마지막 이벤트로 JSON 문자열 하나를 낸다.

```json
{
  "sql": "SELECT name FROM customers WHERE region_name = '서울특별시'",
  "tables": ["customers"],
  "static_ok": true,
  "executed": false,
  "execution_ok": null,
  "issues": [],
  "attempts": 1
}
```

| 필드 | 뜻 |
|---|---|
| `sql` | 마지막으로 만든 SQL. 테이블을 끝내 고르지 못해 SQL을 한 번도 만들지 못했으면 `null` 이다. |
| `tables` | 마지막으로 고른 테이블 중 카탈로그에 있는 것 |
| `static_ok` | 마지막 SQL이 정적 검증을 통과했는지 |
| `executed` | DuckDB 실행기가 있어서 실행을 시도했는지 |
| `execution_ok` | 실행에 성공했는지. 실행하지 않았으면 `null` 이다. 결과가 0행이어도 성공으로 본다. |
| `issues` | 마지막 시도에서 남은 문제 목록. 문제마다 `kind` 와 `message` 가 있다. |
| `attempts` | 시도한 횟수. 처음 시도가 1이다. |

`issues` 의 `kind` 는 다음 중 하나다.

| kind | 뜻 | 다시 시도할 때 돌아가는 단계 |
|---|---|---|
| `syntax` | 파싱되지 않는 SQL | SQL 작성 |
| `not_select` | SELECT가 아닌 문장이나 여러 문장 | SQL 작성 |
| `unknown_name` | 없는 테이블이나 컬럼, 고르지 않은 테이블 | 테이블 선택 |
| `ambiguous` | 어느 테이블 것인지 알 수 없는 컬럼 | SQL 작성 |
| `not_portable` | 허용 목록에 없는 함수나 BigQuery로 바뀌지 않는 구문 | SQL 작성 |
| `execution` | 시간 초과나 그 밖의 실행 오류 | SQL 작성 |

재시도를 다 써도 실패하면 예외를 내지 않고 마지막 SQL과 남은 `issues` 를 그대로 낸다.
LLM 호출이 실패하거나 모델 출력이 형식에 맞지 않으면 예외가 그대로 올라온다.

## 평가

`t2s_agent.eval` 은 벤치마크 JSONL의 질문을 하나씩 에이전트에 넣고 채점한다.
줄마다 `id`, `question`, `tables`, `gold_result`, `order_matters` 가 있어야 한다.

```json
{"id": "q2", "question": "텀블러가 담긴 주문의 주문 번호를 알려줘", "tables": ["order_items", "products"], "gold_result": [[10]], "order_matters": false}
```

아래 명령의 `/Users/randy/claude_code/t2s_agent/build/bench.jsonl` 은 위와 같은 줄 두 개를 직접 적은 파일이고, `/Users/randy/claude_code/t2s_agent/build/mini.duckdb` 는 `/Users/randy/claude_code/t2s_agent/tests/conftest.py` 의 `MINI_DB_SQL` 로 만든 DB다.

```bash
cd /Users/randy/claude_code/t2s_agent
T2S_DATA_DIR=build/mini uv run python -m t2s_agent.eval build/bench.jsonl --db build/mini.duckdb --out build/eval_rows.jsonl
```

| 옵션 | 뜻 |
|---|---|
| 첫 번째 인자 | 벤치마크 JSONL 파일 |
| `--db` | 채점에 쓰는 DuckDB 파일. 꼭 넣어야 한다. |
| `--out` | 질문별 채점 결과를 쓸 JSONL 파일. 꼭 넣어야 한다. |
| `--no-exec` | 에이전트가 SQL을 실행해 보지 않고 정적 검증만 하게 한다. 채점용 실행은 이 옵션과 상관없이 한다. |
| `--limit` | 앞에서부터 이 개수만큼만 돌린다. |

에이전트의 실행기는 `T2S_DUCKDB_PATH` 가 아니라 `--db` 파일을 쓴다.
질문마다 정답, 오답, 오류 중 하나를 표준 오류로 출력하고, 다 끝나면 요약 JSON 한 줄을 표준 출력으로 낸다.
오류는 `q1: 오류: <메시지>` 처럼 메시지와 함께 찍는다.
`--out` 의 한 줄은 질문 하나의 채점 행이다.
`--out` 파일은 LLM을 부르기 전에 열고 질문이 끝날 때마다 한 줄씩 쓰므로, 평가가 중간에 멈춰도 끝난 질문의 행은 남는다.
같은 이름의 파일이 있으면 덮어쓴다.
한 질문에서 난 예외는 그 질문의 오류 행으로 남고 다음 질문으로 넘어간다.
행의 `result` 필드에는 에이전트가 낸 결과 JSON 전체가 들어가서 `issues` 로 실패 원인을 볼 수 있다.
에이전트가 예외를 낸 질문은 `result` 가 `null` 이고 `error` 에 메시지가 들어간다.

| 요약 필드 | 뜻 |
|---|---|
| `n` | 질문 수 |
| `errors` | 에이전트가 예외를 낸 질문 수 |
| `first_table_recall` | 첫 테이블 선택에 정답 테이블이 모두 들어간 질문의 비율 |
| `final_table_recall` | 마지막 테이블 선택에 정답 테이블이 모두 들어간 질문의 비율 |
| `avg_selected_tables` | 마지막으로 고른 테이블 수의 평균 |
| `execution_accuracy` | 실행 결과가 `gold_result` 와 같은 질문의 비율 |
| `static_pass_rate` | 마지막 SQL이 정적 검증을 통과한 질문의 비율 |
| `avg_attempts` | 시도 횟수의 평균 |
| `avg_llm_calls` | LLM 호출 수의 평균 |
| `avg_tokens` | 토큰 수의 평균 |

결과 비교는 `/Users/randy/claude_code/t2s` 의 `t2sgen.qa.results_match` 로 한다.

## 실제 모델로 확인한 것

2026-11-30에 `openai/gpt-5-mini-2025-08-07` 로 확인했다.
데이터 폴더는 `/Users/randy/claude_code/t2s_agent/tests/data/mini.dbml` 로 만든 `/Users/randy/claude_code/t2s_agent/build/mini` 를 썼다.
DuckDB 파일은 `/Users/randy/claude_code/t2s_agent/tests/conftest.py` 의 `MINI_DB_SQL` 로 만든 `/Users/randy/claude_code/t2s_agent/build/mini.duckdb` 를 썼다.
모델 요청은 모두 12번 보냈다.

확인한 것

- 이 모델 ID가 ADK 1.36.2와 LiteLLM을 거쳐 돈다.
- 두 `LlmAgent` 의 응답이 `Selection` 과 `SqlAnswer` 로 파싱된다.
- 토큰 수가 이벤트의 `usage_metadata` 로 들어온다.
- DuckDB 없이 "서울특별시에 사는 고객의 이름을 알려줘" 를 물으면 `customers` 를 고르고 정적 검증을 통과한 SQL을 한 번에 낸다.
  토큰은 두 호출에 414와 773을 썼다.
- DuckDB를 붙이고 "고객별 주문 건수를 알려줘" 를 물으면 `customers` 와 `orders` 를 조인한 SQL을 내고 `executed` 와 `execution_ok` 가 모두 `true` 다.
- `python -m t2s_agent.eval` 이 질문 2개짜리 벤치마크를 끝까지 돌리고 요약을 출력한다.
  두 질문 모두 정답이었다.
- `uv run adk web src` 의 `/list-apps` 가 `["t2s_agent"]` 를 돌려주고, 같은 서버의 `/run` 으로 보낸 질문에 결과 JSON을 낸다.
- `uv run adk run src/t2s_agent` 에 표준 입력으로 질문을 넣으면 결과 JSON을 낸다.

확인하지 못한 것

- 재시도.
  모든 질문이 첫 시도에 통과해서 실제 모델로 재시도 흐름을 타 보지 못했다.
- Gemini.
  키가 없어 부르지 않았다.
- `adk web` 의 브라우저 화면.
  서버 API만 불러 봤다.
- 평가의 `--no-exec` 와 `--limit` 는 실제 모델과 함께 써 보지 않았다.
- 실제 벤치마크로 기준 성능을 재지 않았다.

## 알려진 문제

- `openai/gpt-5-mini-2025-08-07` 에는 `T2S_TEMPERATURE` 를 비워 둬야 한다.
  `T2S_TEMPERATURE=0` 을 넣으면 요청을 보내기 전에 LiteLLM이 `litellm.exceptions.UnsupportedParamsError` 를 낸다.
  메시지는 "gpt-5 models (including gpt-5-codex) don't support temperature=0.0. Only temperature=1 is supported." 로 시작한다.
  평가에서는 이 예외 때문에 모든 질문이 오류로 기록된다.
- 오늘 날짜가 필요한 질문은 지원하지 않는다.
  `CURRENT_DATE` 는 허용 목록에 없어서 정적 검증이 거부한다.
- `SUM(x) OVER (ORDER BY d)` 처럼 집계 윈도우에 `ORDER BY` 를 쓰면 오름차순은 `NULLS FIRST`, 내림차순은 `NULLS LAST` 여야 정적 검증을 통과한다.
  sqlglot이 집계 윈도우의 오름차순 `NULLS LAST` 와 내림차순 `NULLS FIRST` 를 BigQuery로 바꾸지 못하기 때문이다.
  내림차순은 `NULLS` 를 적지 않아도 통과하지만 프롬프트는 `NULLS LAST` 를 적게 한다.
- `DATE_TRUNC` 는 BigQuery로 바꾸면 `TIMESTAMP_TRUNC` 가 된다.
  `DATE` 컬럼에 쓰면 결과 타입이 달라질 수 있으므로 BigQuery 실행기를 붙일 때 확인해야 한다.
- 정적 검증의 허용 목록은 함수만 검사하므로 함수가 아닌 DuckDB 전용 구문은 통과한다.
  `ASOF JOIN`, `GLOB`, `name[1:2]`, `LIMIT 10%`, `USING SAMPLE` 이 그렇다.
  같은 SELECT 안에서 앞 컬럼의 별칭을 다시 쓰는 것(`price * 2 AS p2, p2 + 1`), WHERE에서 SELECT의 별칭을 쓰는 것, `날짜 + 정수`, `날짜 - 날짜` 도 통과한다.
  이 구문들은 BigQuery에서 돌지 않거나 뜻이 달라진다.
  프롬프트가 허용 목록을 주므로 모델이 쓸 가능성은 낮다고 보고 검증기는 고치지 않았다.
- 정적 검증의 오류 메시지는 sqlglot이 다시 쓴 함수 이름을 보여 준다.
  예를 들어 `string_agg` 를 썼는데 메시지에는 `LISTAGG` 로 나온다.
- 평가에서 에이전트가 예외를 낸 질문은 호출 수와 토큰 수가 0으로 기록된다.
  실제로 쓴 토큰이 있어도 빠진다.
- DBML에서 `<` 방향 참조는 지원하지 않는다.
  `Ref: orders.customer_id > customers.customer_id` 처럼 `>` 방향만 쓴다.
- `adk run` 과 `adk web` 은 세션을 `/Users/randy/claude_code/t2s_agent/src/t2s_agent/.adk/session.db` 에 저장한다.
  이 폴더는 git이 무시한다.
- 기준 성능은 아직 재지 못했다.
  `/Users/randy/claude_code/t2s/schema.dbml` 은 나왔지만 벤치마크 질문 파일 `benchmark.jsonl` 이 아직 없다.
