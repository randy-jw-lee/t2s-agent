# T2S 에이전트 설계

## 목적
한국어 질문을 받아 SQL을 만드는 T2S(Text-to-SQL) 에이전트의 기본형을 만든다.
기본형은 LLM을 두 번 부른다.
첫 번째 호출은 카탈로그를 보고 테이블을 고르고, 두 번째 호출은 고른 테이블의 md 원문을 보고 SQL을 쓴다.

기본형을 먼저 만드는 이유는 기준 성능을 재기 위해서다.
벡터 검색, 조인 그래프, 값 인덱스는 측정 결과가 필요하다고 말해 줄 때 추가한다.

## 사용자가 정한 것
- 입력은 두 종류다.
  - 테이블마다 `테이블명.md` 하나. 컬럼 목록과 컬럼별 설명이 들어 있다.
  - 카탈로그. 모든 테이블의 한 줄 설명과 컬럼 이름이 들어 있다.
- 에이전트는 카탈로그로 테이블을 고르고, 고른 테이블의 md를 읽어 SQL을 만든다.
- DB 없이 할 수 있는 SQL 검증은 항상 한다.
- SQL을 실제 DB에 실행해 보는 검증은 선택 사항이다.
  실행할 수 없는 환경에서도 에이전트는 동작한다.
  실행 검증은 DB 없는 검증과 코드에서 구분한다.
- 연구 환경은 DuckDB다. 실제 환경은 BigQuery나 다른 DB가 될 수 있다.
  그래서 에이전트는 표준 SQL만 출력한다.
  - 처음에는 SQLite였다.
    SQLite는 날짜를 문자열로 저장하고 `EXTRACT` 같은 표준 날짜 구문을 받지 못해서 DuckDB로 바꿨다.
- 벤치마크 정답 SQL도 에이전트와 같은 허용 목록 안에서 쓴다.
- Spider는 쓰지 않는다. `/Users/randy/claude_code/t2s` 가 만드는 벤치마크로만 개발하고 평가한다.
- 벤치마크 생성기를 DuckDB로 바꾸는 작업이 먼저이고 에이전트가 다음이다.
  DB가 필요 없는 부분은 나란히 진행한다.
- 프레임워크는 Google ADK(Agent Development Kit) 1.36이다.
- LLM 모델은 설정으로 바꿀 수 있게 한다. 이 단계에서는 GPT를 쓴다.
  - 처음에는 Gemini로 정했다가 바꿨다.
- 흐름은 커스텀 에이전트 하나가 직접 제어한다. (아래 "검토한 방식"의 A)
- 실행 오류가 나면 오류 메시지를 넣어 한두 번 다시 생성한다.
  테이블이나 컬럼이 없다는 오류면 테이블 선택부터 다시 한다.

## 목표
- 질문 하나에 LLM 호출 수가 "2회 + 재시도"로 정해져 있다.
- DB 연결이 없어도 SQL을 내고, 정적 검증 결과를 함께 알려 준다.
- 벤치마크로 테이블 선택 재현율과 실행 정확도를 잰다.

## 목표가 아닌 것
- 벡터 검색, 조인 그래프, 값 인덱스
- 모델이 도구를 골라 부르는 에이전트 방식
- BigQuery 실행기 구현. 인터페이스만 맞춰 두고 DuckDB 실행기만 만든다.
- 쿼리 결과를 자연어로 설명하는 답변
- 여러 턴에 걸친 대화. 질문 하나에 SQL 하나를 낸다.

## 하면 안 되는 것
- DuckDB에서만 도는 SQL을 최종 출력으로 내는 것
- 실행기가 없다는 이유로 오류를 내고 멈추는 것
- 검증에 실패한 SQL을 검증된 것처럼 내는 것

## 제약
- `google-adk~=1.36.0` 으로 고정한다. 확인한 버전은 1.36.2다.
  공식 문서는 2.x 기준이라 1.36에 없는 API가 나온다.
  `Workflow`, `google.adk.workflow`, `RetryConfig`, `Event(output=...)` 는 쓰지 않는다.
  동작이 불확실하면 `google/adk-python` 저장소의 `v1.36.2` 태그 소스를 본다.
- Python 3.12, uv, ruff, mypy(strict), pytest를 쓴다.
- 환경변수는 `.env` 에서 읽는다.
  `adk run` 과 `adk web` 은 `.env` 를 스스로 읽지만, `Runner` 를 직접 쓰는 평가 실행기는 `load_dotenv()` 를 불러야 한다.
- 모델 ID는 `.env` 의 `T2S_MODEL` 로 항상 명시한다.
  ADK 1.36의 기본 모델 `gemini-2.5-flash` 는 2026-12-01부터 다른 모델로 연결된다.
- 모델은 `T2S_MODEL` 문자열 하나로 바꾼다. ADK 1.36.2에서 확인한 동작이다.
  - `openai/<모델명>` 처럼 제공자 접두사가 붙으면 ADK가 LiteLLM을 거쳐 부른다.
  - `gemini-` 로 시작하면 ADK가 Gemini를 직접 부른다.
  - `gpt-5` 처럼 접두사 없는 GPT 이름은 ADK가 찾지 못한다.
- LiteLLM은 `litellm>=1.83.7,<=1.83.14` 로 직접 의존한다.
  ADK 1.36.2가 요구하는 범위다.
  `google-adk[extensions]` 는 관련 없는 패키지를 200개 넘게 설치하므로 쓰지 않는다.

## 검토한 방식
- A. 흐름을 직접 제어하는 커스텀 에이전트 하나 (선택)
  - `BaseAgent` 를 상속한 에이전트가 `LlmAgent` 두 개를 순서대로 부르고, 나머지 단계는 파이썬 코드로 처리한다.
  - 호출 횟수가 고정돼 결과를 비교하기 쉽다.
    테이블 선택으로 돌아가는 분기를 `if` 문 하나로 쓴다.
  - 흐름 제어 코드를 직접 써야 한다.
- B. `SequentialAgent` 와 `LoopAgent` 로 구성
  - ADK 기본 부품만 써서 `adk web` 에 단계가 그대로 보인다.
  - 테이블 선택으로 돌아가려면 반복을 이중으로 감싸야 한다.
    반복 안의 멈춤 신호가 바깥으로 어떻게 전달되는지 1.36에서 확인하지 못했다.
- C. 도구를 쥔 `LlmAgent` 하나
  - 코드가 가장 적고 모델이 필요하면 테이블을 더 읽는다.
  - 질문마다 호출 횟수가 달라 기준 성능을 재기 어렵다.

사용자가 A를 골랐다.
기준 성능을 먼저 재는 것이 목적이기 때문이다.
나중에 C로 바꾸더라도 검증기와 실행기는 다시 쓴다.

## 구성
아래부터는 사용자가 정한 것을 바탕으로 설계자가 정한 내용이다.

프로젝트 위치는 `/Users/randy/claude_code/t2s_agent` 이고 패키지 이름은 `t2s_agent` 다.

| 모듈 | 하는 일 | LLM | DB |
|---|---|---|---|
| `t2s_agent.prepare` | DBML 스키마를 `테이블명.md` 와 카탈로그로 바꾼다 | 안 씀 | 안 씀 |
| `t2s_agent.catalog` | 카탈로그와 md를 읽는다 | 안 씀 | 안 씀 |
| `t2s_agent.validate` | SQL을 정적으로 검증한다 | 안 씀 | 안 씀 |
| `t2s_agent.execute` | SQL을 실제 DB에 실행한다 | 안 씀 | 씀 |
| `t2s_agent.agent` | 흐름을 제어한다. `root_agent` 를 둔다 | 씀 | 실행기를 거쳐서만 씀 |
| `t2s_agent.eval` | 벤치마크를 돌려 지표를 낸다 | 에이전트를 거쳐 씀 | 씀 |

`validate` 는 DB에 접근하는 코드를 import하지 않는다.
DB 접근은 `execute` 에만 둔다.

## 입력 형식
실제 환경의 파일 형식은 아직 정해지지 않았다.
그래서 아래 형식을 이 프로젝트의 기준으로 삼고, 읽는 코드는 `t2s_agent.catalog` 한 곳에 둔다.
실제 환경의 형식이 다르면 `t2s_agent.catalog` 만 바꾼다.

```
<데이터 폴더>/
├── catalog.md
└── tables/
    ├── orders.md
    └── customers.md
```

- `catalog.md` 는 테이블마다 한 줄이다.
  ```
  - orders | 고객이 넣은 주문 한 건 | order_id, customer_id, order_date, total_amount
  ```
- `tables/<테이블명>.md` 는 제목(테이블명), 테이블 설명, 컬럼 표로 이뤄진다.
  컬럼 표에는 컬럼명, 타입, 설명, 키 정보(PK, 참조하는 테이블과 컬럼)를 적는다.
- 데이터 폴더 경로는 `.env` 의 `T2S_DATA_DIR` 로 정한다.

정적 검증에 쓰는 스키마(테이블과 컬럼 이름)는 `catalog.md` 에서 얻는다.
컬럼 타입은 검증에 쓰지 않는다.

### 입력 만들기
`t2s_agent.prepare` 는 `/Users/randy/claude_code/t2s` 의 `schema.dbml` 을 읽어 md와 카탈로그를 만든다.
테이블 설명과 컬럼 설명은 DBML의 `note` 에서 가져온다.
타입은 DBML에 적힌 타입을 그대로 적는다.

`schema.dbml` 은 `/Users/randy/claude_code/t2s/schema.dbml` 에 있다.
테스트는 테스트용으로 만든 작은 DBML `/Users/randy/claude_code/t2s_agent/tests/data/mini.dbml` 로 한다.
벤치마크 질문 파일 `benchmark.jsonl` 은 아직 없다.

## 흐름
`root_agent` 는 `BaseAgent` 를 상속한 `T2SAgent` 다.
`T2SAgent` 는 `LlmAgent` 두 개(`selector`, `writer`)를 하위 에이전트로 갖는다.

1. 사용자 메시지에서 질문을 꺼내 세션 상태 `question` 에 넣는다.
2. `selector` 를 부른다.
   질문과 카탈로그 전체를 주고 테이블 이름 목록을 받는다.
3. 받은 이름 중 카탈로그에 없는 것은 버린다.
   남은 테이블의 md 원문을 읽는다.
4. `writer` 를 부른다.
   질문과 md 원문을 주고 SQL을 받는다.
5. 정적 검증을 한다.
6. 정적 검증을 통과했고 실행기가 설정돼 있으면 SQL을 실행한다.
7. 5나 6에서 실패했고 재시도 횟수가 남았으면 다시 한다.
   - 테이블이나 컬럼이 없다는 종류의 실패면 2로 돌아간다.
   - 그 외의 실패면 4로 돌아간다.
   - 직전 SQL과 오류 메시지를 다음 호출의 프롬프트에 넣는다.
8. 결과를 마지막 이벤트로 낸다.

재시도는 최대 2회다. 횟수는 `.env` 의 `T2S_MAX_RETRIES` 로 바꾼다.
질문 하나에 LLM 호출은 2회에서 6회 사이다.

3에서 남은 테이블이 하나도 없으면 실패로 보고 7로 간다.
이때는 2로 돌아간다.

### 결과
마지막 이벤트의 내용은 JSON 문자열이다.

```json
{
  "sql": "SELECT ...",
  "tables": ["orders", "customers"],
  "static_ok": true,
  "executed": false,
  "execution_ok": null,
  "issues": [],
  "attempts": 1
}
```

- `executed` 는 실행기가 설정돼 있어서 실행을 시도했는지를 뜻한다.
- 재시도를 다 쓰고도 실패하면 예외를 내지 않는다.
  마지막 SQL과 남은 `issues` 를 그대로 내고 `static_ok` 나 `execution_ok` 를 `false` 로 둔다.
- 테이블 선택이 끝까지 비어 SQL을 한 번도 만들지 못했으면 `sql` 은 `null`, `static_ok` 는 `false` 로 두고 `issues` 에 이유를 적는다.
- 한 번의 검증에서 여러 종류의 문제가 나왔을 때 `unknown_name` 이 하나라도 있으면 테이블 선택으로 돌아간다.
- LLM 호출이 실패하거나 출력이 `output_schema` 에 맞지 않으면 에이전트는 예외를 그대로 올린다.
  평가 실행기는 그 질문을 오류로 기록하고 다음 질문으로 넘어간다.

### LLM 호출 설정
ADK 1.36.2에서 실험으로 확인한 동작에 맞춘다.

- 두 `LlmAgent` 모두 `include_contents="none"` 으로 둔다.
  재시도 때 이전 대화가 쌓여 토큰이 늘어나는 것을 막는다.
- `include_contents="none"` 이면 `writer` 는 사용자 질문을 보지 못하고 바로 앞 에이전트의 출력만 본다.
  그래서 질문, 카탈로그, md 원문, 직전 오류를 모두 `instruction` 에 넣는다.
- `instruction` 은 문자열이 아니라 함수로 만든다.
  문자열로 주면 ADK가 `{이름}` 을 세션 상태 값으로 바꾸려 하고, md 원문에 중괄호가 있으면 오류가 난다.
- 두 `LlmAgent` 모두 도구 없이 `output_schema` 와 `output_key` 를 쓴다.
  `selector` 는 `{"tables": [...]}`, `writer` 는 `{"sql": "..."}` 를 낸다.
  세션 상태에는 dict로 저장된다.
- `T2SAgent` 가 세션 상태를 바꿀 때는 `EventActions(state_delta=...)` 를 담은 이벤트를 낸다.
- `temperature` 는 `.env` 의 `T2S_TEMPERATURE` 로 정한다. 값이 없으면 모델에 보내지 않는다.
  기본값을 두지 않는 이유는 GPT의 추론 모델 일부가 기본값이 아닌 `temperature` 를 거부하기 때문이다.
- GPT를 쓸 때 `output_schema` 는 OpenAI의 strict JSON 스키마 응답 형식으로 전달된다.
  토큰 수는 Gemini와 같이 이벤트의 `usage_metadata` 로 들어온다.
  ADK 1.36.2에서 LiteLLM 응답을 가짜로 바꿔 확인했다.

### 프롬프트에 담을 규칙
- `selector`
  - 조인에 필요한 연결 테이블도 포함한다.
  - 애매하면 빼지 말고 넣는다.
  - 카탈로그에 있는 이름만 쓴다.
- `writer`
  - 주어진 md에 있는 테이블과 컬럼만 쓴다.
  - SELECT 문 하나만 쓴다.
  - 아래 "표준 SQL" 절의 허용 목록만 쓴다.
  - 질문이 요구한 컬럼만, 질문이 요구한 순서와 개수로 낸다.

프롬프트 문구는 구현자가 정한다.

## 표준 SQL
에이전트는 기준 문법 하나로만 SQL을 낸다.
기준 문법은 DuckDB 문법으로 파싱되는 SQL 중 아래 허용 목록에 드는 것이다.

- DuckDB 실행기는 기준 문법의 SQL을 바꾸지 않고 그대로 실행한다.
- 정적 검증은 SQL이 BigQuery 문법으로 변환되는지 확인한다.
  변환되지 않으면 `not_portable` 문제로 본다.
- 다른 DB의 실행기를 붙일 때는 그 실행기가 실행 직전에 자기 문법으로 바꾼다.
  에이전트가 내는 최종 SQL은 언제나 기준 문법이다.

허용 목록
- 구문: `SELECT`, `JOIN`, `WHERE`, `GROUP BY`, `HAVING`, `ORDER BY`, `LIMIT`, CTE(Common Table Expression, 공통 테이블 식), 서브쿼리, `UNION` 계열, `CASE`, `CAST`, 윈도우 함수
- 집계: `COUNT`, `SUM`, `AVG`, `MIN`, `MAX`
- 일반 함수: `COALESCE`, `NULLIF`, `ROUND`, `ABS`, `UPPER`, `LOWER`, `TRIM`, `SUBSTRING`, `LENGTH`, 문자열 연결 `||`
- 윈도우 함수: `ROW_NUMBER`, `RANK`, `DENSE_RANK`, `LAG`, `LEAD`
- 날짜 연산 네 가지: 연월일 추출, 월이나 연 단위로 자르기, 두 날짜의 차이, 날짜에 기간 더하기
  - 날짜 차이와 기간 더하기의 단위는 일, 월, 연만 허용한다.
  - 추출의 단위는 연, 월, 일만 허용한다.
    `DOW`, `WEEK`, `EPOCH`, `HOUR` 같은 단위는 허용하지 않는다.
  - 자르기의 단위는 월, 연만 허용한다.
    주 단위로 자르면 주가 시작하는 요일이 DuckDB와 BigQuery에서 달라 뜻이 바뀐다.

`LIMIT` 은 ISO 표준이 아니지만 DuckDB와 BigQuery가 모두 받으므로 허용한다.

집계 함수(`COUNT`, `SUM`, `AVG`, `MIN`, `MAX`)를 윈도우로 쓰면서 `ORDER BY` 를 붙이면 NULL 정렬을 방향에 맞춰 적는다.
- 오름차순은 `NULLS FIRST` 를 적는다.
- 내림차순은 `NULLS LAST` 를 적는다.
  적지 않아도 DuckDB의 기본값이 `NULLS LAST` 라 통과한다.
- 반대 조합인 오름차순 `NULLS LAST` 와 내림차순 `NULLS FIRST` 는 BigQuery의 집계 윈도우로 표현할 수 없어서 sqlglot 30.35.0이 변환을 거부한다.
  `NULLS` 를 적지 않은 오름차순도 DuckDB에서는 `NULLS LAST` 라 거부된다.

실험으로 확인한 것 (DuckDB 2.0.1, sqlglot 30.35.0)
- DuckDB는 `EXTRACT(YEAR FROM d)`, `DATE_TRUNC('month', d)`, `DATE_DIFF('day', a, b)`, `d + INTERVAL '7' DAY`, `DATE '2025-03-01'` 을 그대로 실행한다.
- `DATE_DIFF('day', a, b)` 를 sqlglot 기본 방언으로 읽어 DuckDB로 변환하면 인자 순서가 틀어진다.
  그래서 SQL은 항상 `read="duckdb"` 로 파싱한다.

날짜 연산 네 가지의 정확한 모양은 구현자가 정한다.
조건은 두 가지다.
DuckDB가 그대로 실행하고, `read="duckdb"` 로 읽어 BigQuery로 변환했을 때 뜻이 같아야 한다.

## 정적 검증
`t2s_agent.validate` 는 SQL과 스키마(테이블과 컬럼 이름)를 받아 문제 목록을 돌려준다.
목록이 비면 통과다.
문제마다 종류와 메시지가 있다.

| 종류 | 잡는 것 | 재시도 때 돌아갈 단계 |
|---|---|---|
| `syntax` | 파싱되지 않는 SQL | SQL 생성 |
| `not_select` | SELECT가 아닌 문장, 여러 문장 | SQL 생성 |
| `unknown_name` | 스키마에 없는 테이블이나 컬럼 | 테이블 선택 |
| `ambiguous` | 어느 테이블 것인지 알 수 없는 컬럼 | SQL 생성 |
| `not_portable` | 허용 목록에 없는 함수, BigQuery로 변환되지 않는 구문 | SQL 생성 |

스키마는 선택된 테이블만이 아니라 카탈로그 전체로 만든다.
선택되지 않은 테이블을 SQL이 쓴 경우에도 이름 자체는 있는 것이므로 따로 가려낸다.
SQL이 쓴 테이블 중 선택 목록에 없는 것이 있으면 `unknown_name` 으로 본다.
그 테이블의 md를 `writer` 가 보지 못했기 때문이다.

SQL은 `read="duckdb"` 로 파싱한다.
sqlglot 30.35.0에서 `sqlglot.optimizer.qualify.qualify` 가 없는 컬럼, 모호한 컬럼, CTE 안의 없는 컬럼을 잡는 것을 확인했다.
없는 테이블은 "컬럼을 찾을 수 없다"로 보고되므로 테이블 이름은 따로 검사한다.

## 실행 검증
`t2s_agent.execute` 는 실행기 인터페이스와 DuckDB 실행기를 둔다.

- 실행기는 기준 문법의 SQL을 받아 실행하고 행을 돌려준다.
- 실패하면 정적 검증과 같은 종류 체계로 문제를 돌려준다.
  테이블이나 컬럼이 없다는 DuckDB 오류는 `unknown_name` 이다.
  시간 초과와 그 외 오류는 `execution` 이고 SQL 생성으로 돌아간다.
- DuckDB 실행기는 DB 파일을 읽기 전용으로 열고 5초 시간 제한을 둔다.
  시간 제한은 타이머로 `connection.interrupt()` 를 불러서 건다.
- 실행에 성공했지만 0행인 경우는 실패로 보지 않는다.
- `.env` 에 `T2S_DUCKDB_PATH` 가 있으면 DuckDB 실행기를 만든다.
  없으면 실행기 없이 정적 검증만 한다.
- BigQuery 실행기는 만들지 않는다.
  같은 인터페이스를 구현하면 붙일 수 있게만 한다.

## 평가
`t2s_agent.eval` 은 평가 파일의 질문을 하나씩 에이전트에 넣고 지표를 낸다.
ADK의 `adk eval` 은 쓰지 않는다.
실행 결과를 비교하려면 DB 실행이 필요한데, ADK의 지표 함수는 응답 텍스트만 받기 때문이다.

- 입력: `/Users/randy/claude_code/t2s` 의 `benchmark/benchmark.jsonl` 형식.
  쓰는 필드는 `id`, `question`, `gold_result`, `order_matters`, `tables` 다.
- 질문마다 새 세션을 만들어 `Runner.run_async` 로 돌린다.
- 질문마다 기록하는 것
  - 첫 선택 테이블, 최종 선택 테이블, 최종 SQL, 결과 JSON
  - LLM 호출 수, 재시도 수, 이벤트의 `usage_metadata` 를 더한 토큰 수
  - 최종 SQL을 DuckDB 실행기로 실행한 결과가 `gold_result` 와 같은지
- 전체 지표
  - 테이블 선택 재현율: 정답 테이블이 모두 선택된 질문의 비율. 첫 선택과 최종 선택을 따로 낸다.
  - 선택한 테이블 수의 평균
  - 실행 정확도: 실행 결과가 정답과 같은 질문의 비율
  - 정적 검증 통과율, 평균 호출 수, 평균 토큰 수
- 결과 비교는 `/Users/randy/claude_code/t2s` 의 `t2sgen.qa.results_match` 를 쓴다.
  벤치마크가 정한 비교 규칙과 어긋나지 않게 하기 위해서다.
  `t2sgen` 은 uv 경로 의존성으로 넣고, 평가에만 쓰는 의존성 그룹에 둔다.
  에이전트 본체는 `t2sgen` 을 import하지 않는다.
- DuckDB는 날짜를 `date` 객체로 돌려주는데 `gold_result` 는 JSON이라 문자열이다.
  비교하기 전에 실행 결과의 날짜와 시각을 벤치마크가 `gold_result` 를 쓸 때와 같은 규칙으로 문자열로 바꾼다.
- 실행기 없이 돌렸을 때와 실행기를 켜고 돌렸을 때를 비교할 수 있게, 에이전트의 실행기 사용 여부를 명령행 옵션으로 고른다.
  채점용 실행은 이 옵션과 무관하게 항상 한다.

## 테스트
- `validate`, `execute`, `prepare`, `catalog` 는 LLM 없이 단위 테스트한다.
- `agent` 의 흐름은 `BaseLlm` 을 상속한 가짜 모델로 테스트한다.
  가짜 모델은 정해 둔 응답을 차례로 돌려주고 받은 요청을 기록한다.
  ADK 1.36.2에서 이 방식이 동작하는 것을 확인했다.
  확인할 경로는 첫 시도에 통과, SQL 생성만 재시도, 테이블 선택부터 재시도, 재시도 소진, 실행기 없음이다.
- 실제 LLM 호출은 테스트에 넣지 않는다. 평가 실행기로만 부른다.

## 구현자가 확인할 것
- `T2S_MODEL` 에 넣을 GPT 모델 ID. 사용자가 정해 `openai/<모델명>` 형식으로 넣는다.
  실제 GPT 호출은 확인하지 못했다.
  첫 실제 호출에서 `output_schema` 가 동작하는지, 고른 모델이 `T2S_TEMPERATURE` 값을 받는지 함께 확인한다.
- Gemini로 바꿀 때 쓸 모델 ID.
  2026-11-30 기준 모델 목록에는 `gemini-4-hydrogen`, `gemini-3.8-flash`, `gemini-3.5-flash-lite` 가 있다.
  ADK 1.36.2와 함께 도는지는 확인하지 못했다.
- 사고(thinking) 설정. 기본값으로 두고, 필요해지면 `generate_content_config` 로 조정한다.
- 인증 방식. GPT는 `.env` 에 `OPENAI_API_KEY` 를 둔다.
  Gemini는 `.env` 에 `GOOGLE_API_KEY` 를 두거나, Vertex AI를 쓰면 `GOOGLE_GENAI_USE_VERTEXAI=TRUE`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` 을 둔다.

## 구현자에게 맡기는 것
- 프롬프트 문구
- md와 카탈로그를 파싱하는 세부 방법
- 날짜 연산 네 가지의 기준 문법 모양
- 허용 목록을 검사하는 방법
- 평가 결과 파일의 세부 필드와 요약 출력 모양

## 벤치마크 생성기에 필요한 변경
`/Users/randy/claude_code/t2s` 에서 따로 진행할 작업이다.
이 문서의 구현 범위에는 넣지 않는다.
에이전트의 평가 단계는 이 작업이 끝나야 돌릴 수 있다.

- 설계 문서 `/Users/randy/claude_code/t2s/docs/superpowers/specs/2026-11-30-t2s-benchmark-generator-design.md`
  - DB를 SQLite에서 DuckDB로 바꾼다.
  - 질문 규칙에 "정답 SQL은 이 문서의 허용 목록 안에서 쓴다"를 추가한다.
    예: 연도와 월은 `EXTRACT` 로 정수 컬럼을 낸다. `strftime`, `GROUP_CONCAT`, `printf` 는 쓰지 않는다.
  - `gold_result` 에 날짜와 시각을 어떤 문자열로 쓸지 정한다.
    제안은 ISO 8601 형식이다. 예: `2025-03-05`, `2025-03-05 10:00:00`
- `/Users/randy/claude_code/t2s/src/t2sgen/schema.py`
  - 타입 변환표를 DuckDB 타입으로 바꾼다. `date` 는 `DATE`, `datetime` 과 `timestamp` 는 `TIMESTAMP` 로 둔다.
- `/Users/randy/claude_code/t2s/src/t2sgen/build.py`
  - 연결을 DuckDB로 바꾼다.
  - DuckDB는 FK 검사를 커밋 때로 미루지 못한다.
    FK 그래프의 위상 순서대로 부모 테이블부터 넣는다.
  - SQLite 전용인 `PRAGMA foreign_key_check` 를 FK 위반을 찾는 쿼리로 바꾼다.
- `/Users/randy/claude_code/t2s/src/t2sgen/qa.py`
  - 실행과 시간 제한 코드를 DuckDB로 바꾼다.
  - sqlglot 파싱 방언을 `sqlite` 에서 `duckdb` 로 바꾼다.
  - 후보 검사에 허용 목록 검사를 추가한다.
    허용 목록 검사 코드는 `t2s_agent.validate` 와 같은 규칙이어야 한다.
    어느 쪽에 코드를 두고 어느 쪽이 가져다 쓸지는 벤치마크 생성기를 고칠 때 정한다.
