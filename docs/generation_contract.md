# Generation 공통 규격 v1.1

현재 상태는 **개별 모듈 구현 및 K01·K02 설정 준비**다. 모델 선정, 실제 API 검증, Prompt 확정, 전체 Runner 통합과 200문항 품질 평가는 후속 작업이다. Provider는 OpenAI만 지원하며 Mock은 오프라인 테스트 대역이다.

기계 검증 원본: [`schemas/generation.schema.json`](../schemas/generation.schema.json). Python 검증: `src.rag.generation_contracts.validate_generation_payload(kind, payload)`. `kind`는 `context_input`, `prompt`, `request`, `result`, `config`다. 알 수 없는 필드는 거부한다. JSON의 `null`은 미선정·미측정을 뜻하며 0점 또는 토큰 0개와 구분한다.

NaN·Infinity 및 JSON으로 표현할 수 없는 값은 스키마 검사 전에 거부한다. Generation YAML 문법 오류는 원문 값을 노출하지 않고 가능한 경우 행·열 위치만 안내한다.

Generation YAML과 Prompt JSONL은 중복 키도 거부한다. 같은 모델명·옵션·query_id 필드를 여러 번 적어 앞선 값이 조용히 덮어써지는 것을 허용하지 않는다. YAML merge 확장으로 생긴 중복도 거부한다. Prompt 파일의 기본 로더는 `load_generation_prompts(path)`다.

## 담당자 간 연결

| 경계 | 생산자 → 소비자 | 규격 및 책임 |
| --- | --- | --- |
| Context → Prompt | Context Builder → Prompt Builder | `context_input`: query_id, query, retrieval_run_id, 순위가 있는 contexts(본문 필수) |
| Prompt → Generator | Prompt Builder → Runner → Generator | `prompt`에 Runner가 run_id, experiment_id, model, generation_config를 붙여 `request` 생성 |
| Generator → Evaluator | Generator → Generation Evaluator | `result`: 답변·상태·실제/요청 모델·토큰·시간·출처. 평가 정답은 Evaluator가 별도로 query_id로 결합 |
| 저장 → Dashboard | Generation 실행기 → Dashboard | 아래 네 산출물. 집계는 run_id, 질문 비교는 `(run_id, query_id)` 사용 |

`experiment_id`는 실험 설정 식별자이고 `run_id`는 실제 실행 및 저장 폴더 식별자다. 기본값은 둘을 같게 사용한다. 운영 반복 시 마지막 `_vN`만 증가시키고 기존 YAML·결과를 보존한다. `query_id`는 Retrieval 원본 값을 유지한다. 재실행 간 결합에는 query_id만 사용하지 않는다.

## Context Builder → Prompt Builder

```json
{
  "query_id": "oy_eval_repair_q0007",
  "query": "대구 창업경진대회 관련 정책은 무엇인가요?",
  "retrieval_run_id": "exp_full_kure_v3_200_fixed_800_ov120_v1",
  "contexts": [
    {
      "rank": 1,
      "chunk_id": "ontong_youth_20250710005400211180__chunk_001",
      "document_id": "ontong_youth_20250710005400211180",
      "title": "정책 제목",
      "url": "https://example.org/policy",
      "text": "검색된 청크 본문"
    }
  ]
}
```

위 예시는 필드 구조 설명용 1개 청크다. 본실험에서는 K01 3개, K02 5개를 전달한다. URL·제목을 확보하지 못했다면 `null`을 기록하고 임의로 만들지 않는다.

본문 조회 방법은 다음과 같다.

1. `experiments/exp_full_kure_v3_200_fixed_800_ov120_v1/retrieval_results.jsonl`의 각 행에서 `results[:5]`를 읽는다. 기존 설정의 `context_top_k: 3`으로 자르지 않는다.
2. `data/processed/ontong_youth_full_v1/chunks/eval_200_v1/fixed_800_ov120_v1/chunks.jsonl`을 `chunk_id`로 조회한다. 본문은 `text`, 제목·출처는 `metadata.title`, `metadata.url`에 있다. 검색 결과의 document_id와도 일치하는지 확인한다.
3. 동일 Top-5를 K01에서는 `[:3]`, K02에서는 `[:5]`로 선택한다. rank·chunk_id·document_id를 보존한다. 누락 청크는 조용히 건너뛰거나 다른 청크로 교체하지 않고 통합 단계의 오류로 처리한다.
4. ChromaDB 직접 조회가 필요한 경우 동일 index/collection의 `get(ids=[chunk_id], include=["documents", "metadatas"])`로 조회할 수 있다. 이번 구현은 저장 JSONL 재사용을 우선하며 DB를 열거나 Index를 다시 생성하지 않는다.

구현 시 읽기 확인: 저장 검색 결과 200행, 청크 3,462개, Top-5 검색 청크 ID의 본문 누락 0개. Context/Prompt 구성 구현 자체는 담당자 모듈과 연결할 후속 작업이다.

권장 담당자 함수 형태(아직 구현하지 않은 인터페이스):

```python
def build_context(retrieval_row: dict, chunks_by_id: dict, *, context_top_k: int) -> dict:
    """context_input을 반환. 동일 Top-5에서 상위 3/5개를 선택."""

def build_prompt(context_input: dict, *, prompt_version: str) -> dict:
    """prompt를 반환. 메시지와 실제 사용한 contexts를 함께 제공."""
```

Context Builder와 Prompt Builder는 아직 구현되지 않았다. 담당 구현은 Retrieval Top-5에서 K01은 3개,
K02는 5개를 선택한 뒤, 절단·정규화가 끝난 하나의 최종 Context 객체 목록에서 `messages`와
`contexts`를 함께 만들어야 한다. 메시지용 본문과 저장용 본문을 별도 경로에서 다시 생성하거나,
Generator 결과를 Retrieval 원문으로 사후 복원해서는 안 된다. 실제 LLM에 넣지 않은 청크도
`contexts`에 포함해서는 안 된다.

## Prompt Builder → Generator

Prompt Builder의 `prompt` 필드: `query_id`, `retrieval_run_id`, `messages`, `prompt_version`, `contexts`. Context의 `text`는 이 경계에서도 필수이며 null, 빈 문자열, 공백 문자열을 허용하지 않는다. 이 값은 길이 제한·절단·정규화를 모두 마치고 실제 `messages`에 삽입한 최종 본문이다. Python 계약 검증은 각 `contexts[].text`가 `messages[].content`에 동일한 문자열로 존재하는지 확인한다. messages는 순서가 있는 `{role, content}` 배열이며 role은 system/developer/user/assistant, content는 비어 있지 않은 문자열이다. 도구 호출·멀티모달은 이번 규격 범위에서 제외한다.

실제 제공하는 함수:

```python
from src.experiments.generation_config import load_generation_config
from src.experiments.generation_runner import build_generation_request
from src.rag.generator import Generator
from src.rag.llm_client import MockClient, OpenAIClient

config = load_generation_config("configs/experiments/exp_generation_k01_v1.yaml")
request = build_generation_request(config, prompt, run_id="exp_generation_k01_v1")
result = Generator(MockClient()).generate(request)
# 모델·키 준비 후: Generator(OpenAIClient()).generate(request)
```

`build_generation_request`는 원본 검색 실행 ID·프롬프트 버전 일치, 3/5개 개수, 중복 chunk_id, 순위를 검증한다. 정식 입력은 빈 Context를 거부한다. 독립 Mock 인터페이스 smoke만 `allow_empty_contexts=True` 또는 Mock Runner 경로로 빈 배열을 명시적으로 허용하며, live 실행과 K01·K02 본실험에서는 허용하지 않는다. 이는 K01·K02 근거 구성 검증을 대신하지 않는다.

`validate_generation_pair`는 두 실험의 ID가 서로 다르고, 전달 개수 외의 비교 조건이 같은지 검증한다.

Generator 입력 예시(독립 smoke):

```json
{
  "run_id": "mock_generation_smoke_v1",
  "experiment_id": "exp_generation_k01_v1",
  "query_id": "mock_q001",
  "retrieval_run_id": "exp_full_kure_v3_200_fixed_800_ov120_v1",
  "messages": [
    {"role": "system", "content": "This is a standalone interface smoke test."},
    {"role": "user", "content": "Reply with a short greeting."}
  ],
  "model": null,
  "generation_config": {
    "options": {},
    "supported_options": [],
    "timeout_seconds": 60,
    "max_retries": 2
  },
  "prompt_version": "mock_prompt_v1",
  "contexts": []
}
```

Generator는 정책 프롬프트를 추가하거나 교체하지 않는다. `reference_answer`, `ground_truth_document_ids`, document/chunk qrels, `required_facts`는 입력에 넣지 않는다. 스키마는 추가 구조화 필드를 거부하지만, messages 안에 이미 들어간 평가 정답을 자동 판별하지는 못한다. Prompt Builder에서 평가용 데이터를 읽지 않는 것이 필수다.

## Generator → Generation Evaluator

```json
{
  "schema_version": "1.1",
  "run_id": "mock_generation_smoke_v1",
  "experiment_id": "exp_generation_k01_v1",
  "query_id": "mock_q001",
  "retrieval_run_id": "exp_full_kure_v3_200_fixed_800_ov120_v1",
  "provider": "openai",
  "is_mock": true,
  "requested_model": null,
  "model": null,
  "answer": "Mock answer for interface verification.",
  "input_tokens": null,
  "output_tokens": null,
  "generation_latency_ms": 0.1,
  "response_id": null,
  "status": "success",
  "error": null,
  "prompt_version": "mock_prompt_v1",
  "generation_config": {
    "options": {}, "supported_options": [], "timeout_seconds": 60, "max_retries": 2
  },
  "contexts": []
}
```

시간 값은 예시이며 실제로는 `perf_counter`로 측정한다.

| status | answer | error | 평가 측 처리 |
| --- | --- | --- | --- |
| `success` | 비어 있지 않은 문자열 | null | 실제 API 결과만 품질 평가 대상. Mock은 제외 |
| `abstained` | null | null | API의 명시적 refusal. 답변 보류로 별도 집계 |
| `error` | null | code/message/retryable | 통신·설정·빈 답변·미완료. 품질 0점과 구분 |

`model`은 API 응답의 실제 모델명, `requested_model`은 YAML의 요청 모델명이다. usage는 API 값을 사용하고 미제공이면 null이다. 생성 시간은 재시도·대기를 포함한 Client 호출 전체이며 검색·Prompt 구성·평가 시간은 제외한다. 답변 도중 종료는 `incomplete_response`로 처리하고 불완전한 답변을 성공으로 평가하지 않는다. 모델이 자연어로 근거 부족을 답한 경우의 판정은 Prompt/Evaluator 담당자와 후속 조율한다.

Generator는 검증된 Request의 `contexts`를 깊은 복사하여 Result에 그대로 보존한다. Client에는 같은
Request의 `messages`를 전달하며, Retrieval 원본이나 청크 저장소를 다시 읽지 않는다. 따라서 Result의
`contexts[].text`는 Faithfulness가 사용할 실제 최종 Context이고, 사후 복원된 원문이 아니다.

## 버전 및 기존 산출물 호환

`generation.schema.json`은 비호환 변경에 따라 v1.1로 올렸다. 신규 Result의 `schema_version`은 `1.1`,
Generation YAML의 `schema_version`은 `generation-1.1`이다. v1.1의 Context Builder Output, Prompt
Builder Output, Generator Request, Generator Result에서는 모든 개별 Context의 비공백 `text`가 필수다.

기존 `schema_version: "1.0"` Result는 신규 생성 계약에는 사용할 수 없다. Generation Evaluator의
전용 legacy 입력 경로에서만 읽을 수 있으며, 본문이 누락·null·빈 문자열·공백 문자열이면 Retrieval
결과나 청크 JSONL로 보충하지 않고 Faithfulness를
`not_evaluated/final_context_missing`, `score: null`로 기록한다. 신규 v1.1 Result에는 이 예외를
적용하지 않는다.

미완료 응답의 생성된 텍스트는 선택 필드 `partial_answer`에 진단용으로 보존한다. 이 경우 `answer`는 null, status는 error이며 Evaluator는 partial_answer를 정상 답변으로 평가하지 않는다. Provider가 잘못된 타입·음수 토큰·NaN 등의 응답을 반환하면 `invalid_response` 오류 행을 기록하고 다음 질문을 처리한다. 유효한 응답 메타데이터·토큰과 진단 가능한 답변은 보존하고 잘못된 값은 정상 데이터로 기록하지 않는다.

오류 예시:

```json
{"code":"authentication_error","message":"OpenAI authentication failed; check OPENAI_API_KEY.","retryable":false}
```

입력 규격 위반은 API 호출 전 `ContractError`로 처리한다. 외부 API 실패는 구조화된 result로 반환한다. 인증·권한·요청 형식 오류와 timeout/connection/rate_limit/service_error를 구분하며 SDK 예외 원문은 저장하지 않는다.

## OpenAI 설정

공식 Python SDK의 Responses API (`client.responses.create`)를 사용한다. YAML의 `generation.model`에 모델명, 프로젝트 루트의 `.env`에 `OPENAI_API_KEY`를 설정하면 준비된 Prompt 입력으로 실제 API를 실행할 수 있다. 모델명의 소스코드 기본값은 없다. 환경변수가 .env보다 우선한다. `.env`와 `.env.*`는 Git 제외, `.env.example`은 빈 키 예시만 포함한다.

모델 선정 후 K01·K02 양쪽 YAML에 같은 모델과 설정을 반영한다. `prompt_version: null`은 미확정이며 입력 Prompt의 실제 버전을 기록한다. 확정 후 고정값을 설정하면 불일치를 검출할 수 있다.

초기 options는 비어 있으며 temperature 등을 전송하지 않는다. 선택 옵션은 `options`와 `supported_options` 양쪽에 명시한다. 후자는 팀에서 선정 모델의 공식 명세를 확인한 허용 목록이며 API를 통한 자동 지원 여부 판정은 아니다. 알 수 없거나 허용되지 않은 옵션은 전송 전에 거부한다. 지원 키는 `max_output_tokens`, `temperature`, `top_p`, `reasoning_effort`, `text_verbosity`다. reasoning_effort와 text_verbosity는 Responses API의 reasoning/text 객체로 변환한다.

```yaml
config:
  options:
    max_output_tokens: 512
  supported_options: [max_output_tokens]
  timeout_seconds: 60
  max_retries: 2
```

모델별 temperature·reasoning 등의 지원 여부는 모델 선정 후 확인한다. max_output_tokens는 모델에 따라 reasoning에도 소모되므로 상한 부족으로 미완료되면 오류로 확인한다. SDK의 유한 재시도만 사용하고 외부 중복 재시도는 없다. timeout은 SDK에 전달하는 HTTP 타임아웃이며 재시도를 포함한 총시간의 마감은 아니다. SDK 재시도 대상은 연결·timeout·408/409/429·5xx 등이다. 성공 이외 시도에 과금된 토큰은 API가 제공하지 않는 한 측정할 수 없다.

공식 참조: [Quickstart](https://developers.openai.com/api/docs/quickstart), [Python SDK 및 오류·timeout·재시도](https://github.com/openai/openai-python), [Responses create](https://developers.openai.com/api/reference/resources/responses/methods/create).

## 결과 저장 → Dashboard

```text
<output_root>/<run_id>/
  generation_results.jsonl
  generation_summary.json
  generation_manifest.json
  generation_errors.jsonl
```

각 result는 Evaluator 입력과 Dashboard의 질문별 근거가 된다. errors는 error 결과만 같은 규격으로 저장한다. summary는 실행 건수·성공/오류/보류·시간·토큰과 `is_mock`, `coverage`, `evaluation_status: not_evaluated`, `quality_score: null`을 가진다. coverage는 설정의 expected_question_count와 실행 질문 수가 같으면 `full`, 적으면 `partial`이다. 예상 질문 수를 초과하는 입력은 실행 전에 거부한다. 이는 생성 처리 건수의 범위이며, 품질 평가 완료나 모든 질문의 생성 성공을 뜻하지 않는다. 현 단계의 200문항 설정으로 1~5개를 실행하면 partial이다. 이 실행기는 질문 목록 전체의 일치 여부를 검증하지 않으므로 본실험에서는 Runner의 query_id 집합 검증도 필요하다.

일부 질문의 토큰이 미측정이면 전체 `input_tokens`/`output_tokens`는 null을 유지한다. 이때도 `known_input_tokens`/`known_output_tokens`에 알려진 합계를 보존한다. `input_tokens_measured_query_count`, `input_tokens_unmeasured_query_count` 및 output_tokens의 대응 필드로 측정 범위를 구분한다. 측정된 질문이 하나도 없으면 known 값도 null이다. 알려진 합계를 전체 비용이나 전체 토큰으로 해석하지 않는다.

독립 CLI의 `--limit` 기본값은 1이고 최대 5다. 파일 전체를 검증한 뒤 선택된 질문만 실행한다. 제외가 있으면 stderr로 개수를 안내하고 manifest/summary에 제외 ID와 건수를 남긴다. `run_generation(..., limit=None)`은 입력 전체가 1~5개일 때 사용하며 명시적인 limit을 주면 더 큰 입력에서 앞부분을 선택할 수 있다. 원본 입력 수는 설정의 expected_question_count를 초과할 수 없다.

질문 추적 필드는 다음과 같다.

| 필드 | 의미 |
| --- | --- |
| `input_query_count` | 파일/함수에 제공된 전체 질문 수 |
| `selected_query_ids` | 이번에 실행하도록 선택한 ID |
| `excluded_query_ids` | limit 때문에 이번 실행에서 제외한 ID |
| `processed_query_ids` | 결과 파일에 기록한 ID. 성공·오류·보류 모두 포함 |
| `pending_query_ids` | 선택되었지만 결과 기록이 완료되지 않은 ID |
| `active_query_id`, `failure_stage` | 실행 실패/중단 당시 처리 질문과 단계 |

정상적인 저장 환경에서는 선택 ID가 처리 완료 ID와 미처리 ID로 나뉘며 누락되지 않는다. 입력 수는 선택 수와 제외 수의 합이고, 완료 결과 수는 success/error/abstained 건수의 합이다. 입력 전체와 선택 요청은 각각 `source_input_sha256`, `input_sha256`에 정규화한 요청 내용의 해시로 기록한다. 원본 파일 바이트의 해시는 아니다.

manifest는 run_id, experiment_id, Retrieval 실행, 데이터·질문·Embedding·chunking·index 버전을 포함한 설정, 실제 Prompt 버전, Git commit/dirty, Python/SDK 환경, 시작/종료 UTC, 입력 SHA256, 상태·건수를 저장한다. YAML의 prepared는 준비 상태를 유지하며 실행 결과의 completed와 구분한다. `running`은 처리 중이거나 강제 종료되었을 수 있고, 사용자 중단은 `interrupted`, 실행/저장 실패는 `failed`다. Dashboard는 completed/completed_with_errors를 확인하고 정상 실행 결과를 읽는다.

각 답변은 다음 질문을 호출하기 전에 JSONL에 기록하고 flush/fsync한다. 이후 질문에서 처리 예외가 나더라도 이전 결과를 보존하고 manifest에 처리 완료 건수와 상태별 건수를 남긴다. Manifest와 summary는 임시 파일을 완성한 뒤 원자적으로 교체하여 저장 실패가 이전 스냅샷을 잘라내지 않도록 한다. failed/interrupted 실행에는 최종 summary가 없을 수 있다. 그 결과는 진단용 부분 산출물이며 정상 완료 실험으로 집계하지 않는다. 자동 재개는 이번 범위에 포함하지 않는다.

원본 근거는 `generation_results.jsonl`이다. 오류 미러 파일 저장 실패 시에도 원본 오류 행은 보존하며 실행 상태를 failed로 남긴다. 디스크 장애로 실패 Manifest마저 갱신할 수 없다면 원래 예외를 유지하고 고정 오류 로그를 남긴다. 이 경우 마지막 Manifest는 running 상태로 남거나 실제 저장된 결과보다 뒤처질 수 있으므로 완료로 해석하지 않고 원본 결과를 확인한다. 저장 장치 자체의 장애나 강제 전원 종료까지 데이터 보존을 보장하지는 않는다.

동명 폴더는 API 호출 전 배타적으로 거부하며 실패한 실행도 지우지 않고 다음 _vN을 사용한다. 기존 Retrieval 결과와 Index는 변경하지 않는다. API Key는 설정·출력에 포함하지 않고 오류 로그는 안전한 고정 문구만 저장한다. Prompt 입력 원문은 출력하지 않지만 생성 답변·출처 본문을 저장하면 그 데이터 자체는 산출물에 포함된다.

향후 본실험은 공용 비교표 `docs/shared_experiment_comparison.md`에 run_id별로 등록하고 상세 결과·비교 CSV에 연결한다. 현재 Mock smoke는 품질 실험이 아니므로 정식 실험 완료 행을 추가하지 않는다.
