# Generation Evaluation contract v1.0

이 문서는 Generation 결과를 평가하는 단계의 파일 경계와 검증 정책을 정의한다. 구조의 단일 기준은
`schemas/generation_evaluation.schema.json`이며, JSON Schema로 표현할 수 없는 교차 필드·원문 근거
조건은 `src/evaluation/generation_evaluation_contracts.py`가 검증한다. 이 규격은 평가 Runner나 점수
계산 실행을 포함하지 않는다.

## 1. 입력과 식별자

Evaluator 실행 입력의 `schema_version`은 `generation-evaluation-input-1.0`이다.

| 필드 | 형식 | 필수 | 의미 |
|---|---|---:|---|
| evaluation_run_id | ID 문자열 | O | 같은 Generation 결과를 다시 평가하는 실행을 구분하는 별도 ID |
| generation_results_path | 비어 있지 않은 문자열 | O | Generator JSONL 경로 |
| eval_questions_path | 비어 있지 않은 문자열 | O | `eval_questions.jsonl` 경로 |
| required_facts_path | 비어 있지 않은 문자열 | O | `required_facts.jsonl` 경로 |
| output_root | 비어 있지 않은 문자열 | O | 네 평가 산출물의 출력 디렉터리 |
| expected_question_count | 1 이상 정수 | O | 평가 데이터셋에서 기대하는 질문 수 |
| comparison | 객체 | O | K01/K02 비교 그룹과 고정 reference 의미 단위 집합 |
| evaluator | 객체 | O | Provider/모델, 지표별 Prompt 버전, 옵션, 재시도·동시성·예산 |

Generator에서 받은 `run_id`, `experiment_id`, `retrieval_run_id`, `query_id`는 질문별 결과에 그대로
보존한다. `evaluation_run_id`는 Generation 실행 ID를 대체하지 않는다. Dashboard join key는
`(run_id, query_id)`이며 `evaluation_run_id`로 재평가 결과를 구분한다.

`comparison.variant_id`는 `K01` 또는 `K02`이고 `context_top_k`는 각각 3 또는 5여야 한다. 두 실행에는
동일한 `comparison_group_id`, `reference_unit_set_id`, `reference_unit_set_sha256`를 기록한다. 이 해시가
가리키는 Answer Correctness 의미 단위의 `unit_id`, `unit_text`, `importance` 순서는 Judge 응답에서도
동일해야 한다. 따라서 K01과 K02가 서로 다른 기준 답변 분해나 가중치를 사용하는 것을 차단한다.

팀이 Judge를 선정하기 전 준비된 입력/Manifest에서는 `evaluator.provider`와 `evaluator.model`을 null로
둘 수 있다. 실제로 평가된 지표의 `judge` 메타데이터에는 사용한 provider, model, prompt_version,
고정 Prompt 템플릿의 `prompt_sha256`, 토큰, 지연 시간, 시도 횟수를 구체적으로 기록한다. 이 규격은
특정 모델을 고정하지 않는다.

## 2. 산출물

### generation_evaluation_results.jsonl

한 줄이 질문 하나이며 `schema_version`은 `generation-evaluation-1.0`이다. 공통 ID, 질문과 기준 답변,
Generation 상태, Mock 여부, 답변 성격, 전체 평가 상태, 세 지표, 오류 참조를 포함한다.

- `generation_status`: `success`, `error`, `abstained`
- `answer_disposition`: `substantive_answer`, `natural_language_abstention`, `non_answer`, `not_applicable`
- `evaluation_status`: `completed`, `partial`, `not_evaluated`, `error`
- `quality_score`: 항상 null. 팀 합의 전에는 종합 점수를 계산하지 않는다.
- `evaluation_status_reasons`: 지표의 non-null `status_reason` 집합과 정확히 일치한다.

각 지표의 공통 필드는 다음과 같다.

| 필드 | 형식 | 규칙 |
|---|---|---|
| status | evaluated / not_evaluated / error | 지표별 독립 상태 |
| status_reason | 열거값 또는 null | evaluated이면 null, 나머지는 원인 필수 |
| score | 0~1 유한 실수 또는 null | evaluated만 숫자, 미평가·오류는 null |
| reason | 비어 있지 않은 문자열 | 판정 또는 미평가 사유 |
| error_id | ID 또는 null | error 상태에서 필수 |
| judge | 메타데이터 또는 null | evaluated에서 필수, not_evaluated에서 null |

Answer Correctness는 `label`, Python 계산 전의 `raw_score`, 고정 `reference_units` 판정을 저장한다.
Faithfulness는 평가 대상 claim 수, supported/unsupported claim과 제외 구간을 저장한다. 중복 claim은
점수 분모에서 제거된 후 결과 artifact에는 포함하지 않는다. Required Facts Recall은 승인/대기/충족
개수와 모든 fact 판정, 충족/미충족 partition을 저장한다.

### generation_evaluation_summary.json

`schema_version`은 `generation-evaluation-summary-1.0`이다. 기대 질문 수와 실제 Generation 결과 수,
`missing_query_ids`, `extra_query_ids`, coverage, Generation/Mock/답변 성격/전체 평가 상태별 건수,
지표별 evaluated/not_evaluated/error 건수와 평균을 저장한다.

지표의 `mean_score_query_count`는 `evaluated_count`와 같아야 한다. 평가된 문항이 0개면 평균은 null이며,
그 외에는 0~1이다. 모든 상태별 건수는 `actual_generation_result_count`와 합이 같아야 한다. coverage는
기대/실제 건수가 같고 missing/extra가 모두 없을 때만 `full`이다. 답변 보류율은
`answer_disposition_counts.natural_language_abstention`과 `generation_status_counts.abstained`를 서로
섞지 않고 계산하며, 평가 커버리지는 각 지표의 evaluated_count와 분모를 이용한다.

K01·K02 비교 통계는 두 Summary를 소비하는 후속 Dashboard/비교 단계가 `(query_id, metric status =
evaluated)`의 교집합에서 계산한다. 이 스키마는 비교 조건을 보존하지만 두 실행을 합친 통계를 미리
기록하지 않는다.

### generation_evaluation_manifest.json

`schema_version`은 `generation-evaluation-manifest-1.0`이다. 실행 상태와 시각, 입력 artifact별 경로·
SHA-256·행 수, 설정 해시, 평가/Prompt 버전, 모델 설정, 고정 reference 단위 집합, Faithfulness 근거
정책, 기대/실제/처리/대기 질문 수를 기록한다.

Faithfulness 근거 정책은 다음 값으로 고정한다.

```json
{
  "source": "generation_results.contexts[].text",
  "fallback_to_retrieval": false,
  "fallback_to_chunk_store": false,
  "requires_all_context_text": true
}
```

즉 실제 LLM에 전달된 최종 Context 본문만 허용한다. 신규 v1.1 Result는 본문 누락을 생성 계약에서
거부한다. legacy v1.0 Result의 `contexts[].text`가 하나라도 없으면 원본 Retrieval 청크를 다시 읽거나
0점 처리하지 않고 Faithfulness만 `not_evaluated/final_context_missing`으로 둔다.

### generation_evaluation_errors.jsonl

`schema_version`은 `generation-evaluation-error-1.0`이다. `error_id`, 가능한 공통 ID, `error_scope`
(`run`, `query`, `metric`, `artifact`), 지표, stage, code, message, retryable, 발생 시각을 저장한다.
metric 범위 오류는 `query_id`와 `metric`이 필수이며, 다른 범위는 metric을 설정하지 않는다. 질문별
결과의 `evaluation_errors`는 지표에 기록된 error_id와 정확히 일치해야 한다.

## 3. Judge 응답 경계

Judge 응답은 점수 자체가 아니라 판정 재료만 반환한다. 최종 비율과 상태는 후속 Python 계산 모듈이
결정한다.

### Answer Correctness

`answer_correctness_judge`는 고정 reference unit마다 `unit_id`, 원문 의미 단위, 중요도, verdict
(`correct`, `partial`, `missing`, `contradicted`), 답변 인용, 사유를 반환한다. 입력의 frozen unit 목록과
ID·본문·중요도·순서가 모두 같아야 한다. `missing`은 인용이 null이어야 하며 나머지 verdict는 답변
원문 인용이 필요하다.

### Faithfulness

`faithfulness_judge`는 원자 claim과 비사실적/검증 불가능 구간을 반환한다. claim verdict는
`supported`, `unsupported`, `contradicted`, `duplicate`다. 모든 claim에는 생성 답변의 `answer_source`
인용이 필요하다. supported/contradicted는 최종 Context 근거가 하나 이상 필요하고 unsupported/
duplicate는 근거를 가질 수 없다. duplicate는 같은 응답의 다른 claim_id를 가리키며 분모에서 제외한다.

Context 근거는 rank, chunk_id, document_id, 정확한 인용을 포함한다. 검증기는 전달받은 최종 Context
목록 밖의 chunk, 메타데이터 불일치, 본문에 없는 인용을 거부한다. reference_answer,
required_facts, 추가 Retrieval 결과는 이 검증 경계에 전달하지 않는다.

### Required Facts Recall

`required_facts_recall_judge`는 승인된 모든 fact_id에 대해 `satisfied`, `partial`, `missing`,
`contradicted`와 답변 인용·사유를 반환한다. 중복·누락·추가 fact_id는 거부한다. pending fact가 하나라도
있으면 Judge를 호출하지 않고 해당 지표만 `not_evaluated/required_facts_unreviewed`로 둔다. 승인 fact가
0개이면 `not_evaluated/no_approved_required_facts`, 자료 자체가 없으면
`not_evaluated/required_facts_missing`이다.

## 4. 상태 및 집계 정책

| 상황 | 지표 상태와 점수 | 집계 |
|---|---|---|
| 세 지표 정상 완료 | evaluated, 0~1 | 전체 completed, 각 평균에 포함 |
| 일부 지표만 완료 | 완료 지표는 숫자, 나머지는 null | 전체 partial, 완료 지표 평균에만 포함 |
| Generation error | 모두 not_evaluated/generation_error, null | 생성 오류 및 지표 미평가 |
| API refusal | status=abstained, 모두 not_evaluated/abstained | API 보류로 별도 집계 |
| 자연어 보류 | success + natural_language_abstention, 모두 null | 자연어 보류로 별도 집계 |
| Mock | 모두 not_evaluated/mock_excluded, null | Mock 건수에는 포함, 점수 평균 제외 |
| 최종 Context 누락 | Faithfulness만 null | 나머지 입력이 있으면 독립 평가 |
| 기준 답변 누락 | Answer Correctness만 null | 다른 지표 독립 평가 |
| pending fact 존재 | Required Facts Recall만 null | 다른 지표 독립 평가 |
| 검증 가능한 claim 0개 | Faithfulness null/no_verifiable_claims | 0점으로 넣지 않음 |
| 승인 fact 0개 | Required Facts Recall null/no_approved_required_facts | 0점으로 넣지 않음 |
| Judge/검증 실행 오류 | 해당 지표 error/evaluator_error, null | 오류 건수, 평균 제외 |

API refusal은 Generator의 `status=abstained`, `answer=null`, `error=null`이다. 자연어 보류는 API 호출은
성공했지만 답변 내용이 정책상 보류 표현인 경우로 `generation_status=success`와
`answer_disposition=natural_language_abstention`을 함께 기록한다. 두 종류는 합치지 않는다.

## 5. Python 검증 API

- `validate_generation_evaluation_payload(kind, payload)`: 필수/추가 필드, 타입, enum, 점수 범위,
  NaN/Infinity를 포함한 JSON 비호환 값을 검증한다.
- `validate_evaluator_input`, `validate_evaluation_result`, `validate_evaluation_summary`,
  `validate_evaluation_manifest`, `validate_evaluation_error`: artifact별 Schema 및 교차 규칙을 검증한다.
- `validate_answer_correctness_judge_response`: frozen reference unit과 응답을 대조한다.
- `validate_faithfulness_judge_response`: claim_id와 최종 Context 근거를 검증한다.
- `validate_required_facts_recall_judge_response`: fact_id 전체 집합을 대조한다.

Judge가 반환한 offset은 신뢰하지 않는다. `(start_char, end_char)`로 자른 문자열이 quote와 정확히
일치하면 사용한다. 일치하지 않을 때 quote가 원문에 정확히 한 번만 나타나면 Python이 offset을 다시
계산한 복사본을 반환한다. 없거나 두 번 이상 나타나 위치가 모호하면 거부한다. 입력 payload 자체는
수정하지 않는다.

## 6. 기존 Generation 규격과의 관계

공통 `generation.schema.json`은 v1.1로 변경되었고 신규 Generation Result의 Context 본문은 필수다.
`text`는 Retrieval 원문 일반이 아니라 절단·정규화 후 실제 LLM `messages`에 삽입된 최종 Context
본문을 뜻한다. Generator는 Request의 최종 Context를 Result에 그대로 보존하며, Evaluator는 계속
Result의 `contexts[].text`만 사용한다.

기존 `schema_version: "1.0"` Result는 Evaluator 전용 legacy 검증 경로에서만 호환한다. 이 경로는
본문 누락·null·빈 문자열·공백 문자열을 구조적으로 읽되 Faithfulness 입력으로 보충하지 않는다.
하나라도 유효하지 않거나 기대 Context 개수와 다르면 Faithfulness만
`not_evaluated/final_context_missing`, `score=null`이다. Retrieval 결과나 청크 JSONL fallback은 없다.
신규 `schema_version: "1.1"` Result는 공통 생성 규격에서 누락 본문 자체를 거부한다.

추가 협의가 남은 항목은 Judge provider/model, 지표별 Prompt 본문과 버전, Answer Correctness의
critical/supporting 가중치와 partial 배점, 자연어 보류 판별 정책, API 비용 상한, K01·K02 통계 검정
방식이다. 이 규격은 해당 값을 기록하고 검증할 자리만 제공한다.

## 7. Judge Client와 Prompt 경계

`src/evaluation/judge_prompts.py`는 지표별 Prompt를 독립적으로 만든다. Answer Correctness에는 질문,
기준 답변, 고정 reference 의미 단위, 생성 답변만 전달한다. Faithfulness에는 생성 답변과 실제 최종
Context의 rank/chunk_id/document_id/text만 전달하며 기준 답변이나 필수 사실은 전달하지 않는다.
Required Facts Recall에는 생성 답변과 승인된 fact_id/fact_text만 전달한다. 입력 객체의 나머지 필드는
명시적 allow-list 과정에서 제거된다.

`ReferenceUnitSet`은 의미 단위 목록의 canonical SHA-256을 가지며 K01과 K02 Prompt에 같은 객체를
재사용한다. `JudgePrompt.prompt_sha256`은 버전이 붙은 고정 system/metric 템플릿의 해시이고,
`rendered_sha256`은 질문별 데이터까지 포함한 전체 메시지 해시다. Client는 호출 전에 전체 메시지가
생성 후 변조되지 않았는지 확인한다.

`src/evaluation/judge_client.py`의 `OpenAIJudgeClient`는 Responses API의 strict JSON Schema 응답을
요청한 뒤 로컬 JSON Schema와 Python 의미 검증을 다시 수행한다. OpenAI SDK의 `max_retries`는 timeout,
rate limit, 일시적 서버 오류 같은 네트워크 재시도에만 사용한다. `invalid_response_retries`는 JSON 파싱,
Schema, ID 집합, 원문 인용 검증 실패에 대한 별도 논리 호출 횟수다. `attempt_count`는 후자에 따른 API
논리 호출 수이며 SDK 내부 네트워크 재시도 횟수와 섞지 않는다.

`MockJudgeClient`는 같은 Prompt 바인딩과 응답 검증 경로를 사용하므로 Runner가 `JudgeClient` Protocol을
주입받아도 실제 API 없이 테스트할 수 있다. `validate_judge_config_pair`는 K01·K02의 모델, Prompt 버전,
옵션, timeout, 두 재시도 정책, 동시성 및 비용 설정의 fingerprint가 같은지 확인한다. API key는 설정이나
오류 메시지에 포함하지 않는다.

## 8. 점수 계산 정책

`src/evaluation/generation_metrics.py`는 Judge의 종합 점수를 사용하지 않고 검증된 개별 판정으로
점수를 결정한다. 모든 함수는 네트워크 호출 없이 동작하며, 반환하기 전에 지표 단위 JSON Schema와
교차 필드 규칙을 다시 검증한다.

- Answer Correctness의 `raw_score`는 `sum(importance_weight * verdict_credit) /
  sum(importance_weight)`이다. critical 모순 상한을 적용한 값이 최종 `score`다. 중요도 가중치,
  판정별 배점, 상한, 완전/부분/오답 분류 임계값에는 프로덕션 기본값이 없다. 실행 설정에서
  `AnswerCorrectnessPolicy`의 모든 값을 명시해야 한다.
- Faithfulness는 duplicate 판정을 제외한 검증 가능 claim 중 supported 비율이다. unsupported와
  contradicted는 분자에 포함하지 않는다. 분모가 0이면 0점이 아니라
  `not_evaluated/no_verifiable_claims`와 null 점수다.
- Required Facts Recall은 approved fact 중 satisfied 비율이다. partial, missing, contradicted는 0점이다.
  pending fact가 하나라도 있거나 approved fact가 0개이면 지표를 평가하지 않고 점수를 null로 둔다.

산식 버전은 `ANSWER_CORRECTNESS_FORMULA_VERSION`, `FAITHFULNESS_FORMULA_VERSION`,
`REQUIRED_FACTS_RECALL_FORMULA_VERSION`으로 관리한다. Answer Correctness 정책은 명시적 `version`과
canonical SHA-256을 가진다. `metric_policy_metadata()`는 향후 Runner Manifest에 기록할 버전·해시를
반환하고, `validate_answer_correctness_comparison()`은 K01/K02의 ReferenceUnitSet과 정책이 같은지
검증한다. 현재 Manifest JSON Schema에는 지표별 정책 해시 전용 필드가 없으므로, 실제 artifact에
이를 추가하는 변경은 팀 합의 후 계약 버전을 올려 진행해야 한다.

## 9. 질문별 Evaluator 통합

`src/evaluation/generation_evaluator.py`의 `GenerationEvaluator`는 한 질문의 Generation 결과,
평가 질문, required facts, `ReferenceUnitSet`을 결합한다. 파일 읽기·쓰기와 Summary/Manifest 집계는
수행하지 않는다. `evaluate()`는 JSON Schema 검증을 마친 질문별 결과를 반환하고,
`evaluate_with_failures()`는 같은 결과와 향후 Error artifact로 변환할 수 있는 민감정보 제거 실패
정보를 함께 반환한다.

정상 답변에서는 Answer Correctness, Faithfulness, Required Facts Recall을 각각 독립적으로 다음 순서로
처리한다.

1. 지표별 입력 및 제외 조건 확인
2. 지표 전용 Prompt 생성
3. 주입된 `JudgeClient` 호출
4. Judge 응답의 Schema·ID·인용 검증
5. Python 점수 계산
6. 지표 결과 Schema 재검증

한 지표에서 `JudgeError`, 계약 위반 또는 실행 오류가 발생하면 해당 지표만
`error/evaluator_error`와 null 점수로 기록하고 나머지 지표는 계속 평가한다. Generation error, API
abstention, Mock Generation, 외부 정책이 판별한 자연어 답변 보류는 모든 지표를 미평가 처리하고 Judge를
호출하지 않는다. reference answer, 최종 Context 본문, required facts 중 일부만 없으면 영향을 받는
지표만 미평가한다.

자연어 답변 보류 문구나 패턴은 모듈에 내장하지 않는다. 성공한 live 답변에 대해 호출자가
`AnswerDispositionDecision`을 반환하는 `answer_disposition_classifier`를 반드시 주입해야 한다.
K01/K02는 `validate_generation_evaluator_pair()`로 Answer Correctness 정책·ReferenceUnitSet·Judge 설정이
같은지 확인한다.

질문별 결과에는 선택 필드 `answer_correctness_policy`를 추가했다. 통합 Evaluator는 이 필드에 산식
버전, 정책 버전, 정책 SHA-256을 항상 기록한다. 기존 `generation-evaluation-1.0` 결과와의 하위 호환을
위해 필드를 Generation Evaluation Schema 필수 목록에는 넣지 않았다. 공통 `generation.schema.json`의
v1.1 변경과는 별개의 평가 결과 호환 정책이다.
## 10. 파일 단위 Runner와 산출물 저장

`src/experiments/generation_evaluation_runner.py`는 질문별 `GenerationEvaluator`를 파일 단위로
실행한다. Runner 설정의 `schema_version`은 `generation-evaluation-runner-1.0`이며, 다음 값을
모두 외부에서 명시해야 한다.

- 네 입력 파일 경로: Generation 결과, 평가 질문, required facts, ReferenceUnitSet
- `evaluation_run_id`, 출력 루트, 기대 질문 수, K01/K02 비교 메타데이터
- Judge 모델·Prompt 버전·옵션·timeout·재시도·예산
- Answer Correctness 채점 정책 전체와 자연어 답변 보류 정책
- 입력·출력 토큰 100만 개당 비용. 단가가 미확정이면 null로 기록하며 비용 상한은 사용할 수 없다.

ReferenceUnitSet 입력은 JSONL 한 줄당 한 질문이며 다음 형태를 사용한다.

```json
{"query_id":"q-001","set_id":"reference-q-001-v1","units":[{"unit_id":"u-001","unit_text":"지원 금액은 10만 원이다.","importance":"critical"}]}
```

자연어 답변 보류는 내장 문구 목록을 사용하지 않는다. 현재 Runner가 지원하는 정책은 답변 전체를
외부 설정의 `exact_answers`와 비교하는 `exact_match`이며, 정책 버전·대소문자 구분·앞뒤 공백 제거
여부까지 실행 서명과 Manifest에 반영한다. 더 넓은 의미 기반 판별 정책은 팀 합의 후 별도 정책
구현으로 추가해야 한다.

실행 예시는 다음과 같다. `--live`는 실제 API 호출을 명시적으로 허용하므로 Judge 모델을 팀에서
결정한 뒤에만 사용한다. 테스트에서는 `--mock-responses`를 사용한다.

```powershell
.\.venv\Scripts\python.exe run_generation_evaluation.py --config configs/generation_evaluation.yaml --mock-responses tests/fixtures/judge_responses.jsonl
.\.venv\Scripts\python.exe run_generation_evaluation.py --config configs/generation_evaluation.yaml --resume --mock-responses tests/fixtures/remaining_judge_responses.jsonl
```

산출물은 `<output_root>/<evaluation_run_id>/` 아래에 생성된다. 기존 디렉터리는 `--resume` 없이
덮어쓰지 않는다.

```text
<evaluation_run_id>/
  generation_evaluation_results.jsonl
  generation_evaluation_summary.json
  generation_evaluation_manifest.json
  generation_evaluation_errors.jsonl
```

Runner는 입력 파일 네 개의 SHA-256, 공개 평가 설정, 채점·보류 정책 해시로 실행 서명을 만든다.
재개 시 서명과 기존 결과를 검증하고 완료된 `query_id`를 건너뛴다. 질문 처리 도중 중단되어
`active_query_id`의 결과가 저장되지 않은 경우에는 중복 API 호출 가능성이 있으므로 자동 재개를
거부한다. 완료된 실행을 다시 열 때는 결과·Summary·Error 파일의 경로, 행 수, SHA-256도 검증한다.
중단 상태에서는 Results·Errors·Manifest를 체크포인트로 보존하고, 전체 결과를 전제로 하는 Summary는
생성하지 않는다. 재개가 끝나야 최종 Summary와 출력 파일 해시가 Manifest에 기록된다.

`max_calls`는 다음 질문에 필요한 최대 3회의 지표 호출을 시작 전에 계산하여 엄격히 지킨다.
Mock·생성 오류·답변 보류처럼 Judge 호출이 0회인 질문은 상한 도달 후에도 결과로 저장한다. 토큰과
비용은 응답 뒤에만 확정되므로 관측 누계가 상한에 도달하면 다음 Judge 호출이 필요한 질문부터
중단한다. 따라서 마지막으로 완료한 호출의 실제 사용량만큼 토큰·비용 상한을 초과할 수 있다.
토큰 사용량이 없는 응답 또는 실패한 호출이 있으면 `cost_complete=false`이며, 비용은 확인된 토큰에
대한 추정치다. `judge_call_count`는 논리적 지표 호출 수, `known_attempt_count`는 응답 검증 재시도를
포함해 Client가 보고한 시도 수다. SDK 내부 네트워크 재시도 횟수는 현재 별도 집계되지 않는다.

Summary 평균은 `status=evaluated`인 점수만 사용하며 `mean_score_query_count`에 분모를 기록한다.
`evaluation_coverage`의 분모는 실제 Generation 결과 수다. `quality_score`는 팀 합의 전까지 항상
null이다. Dashboard는 `(run_id, query_id)`로 Generation 결과와 질문별 평가 결과를 연결하고,
`evaluation_run_id`로 여러 평가 실행을 구분한다. K01/K02 비교는 `comparison_group_id`가 같고 양쪽
지표 상태가 모두 `evaluated`인 동일 `query_id` 교집합에서 수행한다.

`validate_generation_evaluation_config_pair()`는 K01/K02의 평가 질문, required facts,
ReferenceUnitSet 파일 내용과 Judge 설정, 채점 정책, 답변 보류 정책, 비용 단가가 동일한지 확인한다.
Generation 결과 파일, `variant_id`, `context_top_k`, `evaluation_run_id`와 출력 경로는 실험별로 달라질
수 있다.

### Mock Judge 식별

`generation_evaluation_summary.json`과 `generation_evaluation_manifest.json`의
`judge_is_mock`은 필수 boolean이다. 이 값은 Generation 결과의 `is_mock`과 별개이며, 전자는 평가
Judge가 Mock인지, 후자는 Generator 결과가 Mock인지 나타낸다. Runner는 주입된 Judge Client의
`provider`가 `evaluator.provider`와 정확히 일치하지 않으면 출력 디렉터리를 만들기 전에 실행을
거부한다. 따라서 Mock Judge 실행은 `evaluator.provider=mock`, `judge_is_mock=true`로 기록되며 실제
API 평가 산출물과 구분할 수 있다. Dashboard와 후속 분석은 Mock E2E 결과를 실제 RAG 성능 집계에
포함해서는 안 된다.
