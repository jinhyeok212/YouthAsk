# Generation Evaluator 구현 보고서

## 1. 목적과 담당 범위

Generation Evaluator는 Generator가 만든 질문별 답변을 다음 세 지표로 독립 평가하고, 질문별 결과와
실행 단위 산출물을 검증 가능한 JSON으로 저장한다.

- Answer Correctness: 기준 답변의 고정 의미 단위 충족 정도
- Faithfulness: 실제 LLM에 전달된 최종 Context에 대한 생성 답변의 근거성
- Required Facts Recall: 승인된 필수 사실의 충족 정도

구현 범위는 평가 계약과 검증, 지표별 Prompt, Judge Client, 결정론적 점수 계산, 질문별 통합
Evaluator, 파일 Runner와 CLI, Summary/Manifest/Error 저장, Mock E2E 검증이다. 이번 v1.1 연동에서
Generator 공통 계약과 legacy Generation Result 입력 검증 경로를 갱신했다. Retrieval 평가,
Context/Prompt Builder, 전체 RAG Runner, Dashboard는 변경하지 않았다. 종합 `quality_score`도 팀 합의
전까지 계산하지 않는다.

2026-12-22 전체 회귀 테스트는 `.venv\Scripts\python.exe -m pytest tests -q` 기준
**411 passed (165.76초)**다. 실제 OpenAI API와 200문항 본실험은 실행하지 않았다.

## 2. 아키텍처

```text
generation_results.jsonl ─┐
eval_questions.jsonl ─────┼─> Generation Evaluation Runner
required_facts.jsonl ─────┤       │
ReferenceUnitSet JSONL ───┘       ├─> GenerationEvaluator (질문 단위)
                                 │     ├─> 독립 Prompt Builder 3종
외부 Judge/정책 설정 ─────────────┤     ├─> 주입된 JudgeClient
                                 │     └─> Python 점수 계산 3종
                                 └─> Results / Summary / Manifest / Errors
```

JSON Schema가 파일 형식의 단일 기준이며, 원문 인용, ID 집합, 상태와 점수의 관계처럼 Schema만으로
표현하기 어려운 조건은 Python 계약 검증기가 담당한다. Judge는 판정만 반환하고 최종 점수는 네트워크와
분리된 Python 함수가 계산한다.

## 3. 평가 지표

### Answer Correctness

질문별로 고정된 `ReferenceUnitSet`의 모든 의미 단위를 `correct`, `partial`, `missing`,
`contradicted` 중 하나로 판정한다.

```text
raw_score = Σ(importance_weight × verdict_credit) / Σ(importance_weight)
score = critical 모순 상한을 적용한 raw_score
```

`critical`/`supporting` 가중치, 판정별 배점, 핵심 모순 상한, 완전/부분/오답 경계값에는 프로덕션
기본값이 없다. 모두 외부 `AnswerCorrectnessPolicy`로 주입하며 정책 버전과 canonical SHA-256을
질문별 결과와 Manifest에 기록한다. K01/K02는 동일한 ReferenceUnitSet 파일과 정책 해시를 사용해야
한다.

### Faithfulness

생성 답변을 원자적 주장으로 나누고 각 주장을 오직 Generator 결과의 최종
`contexts[].text`와 비교한다.

```text
score = supported claim 수 / duplicate를 제외한 검증 가능 claim 수
```

`unsupported`와 `contradicted`는 분모에는 포함되고 분자에는 포함되지 않는다. `duplicate`와 평가
제외 구간은 분모에서 제외한다. 검증 가능한 주장이 0개이면 실제 0점이 아니라
`not_evaluated/no_verifiable_claims`, `score=null`이다. 근거에는 chunk ID, rank, 정확한 인용과
Python이 검증·계산한 offset을 보존한다. `reference_answer`, `required_facts`, 추가 Retrieval 결과는
Prompt나 검증에 사용하지 않는다. 신규 v1.1 Generation Result는 Context 본문 누락을 생성 계약에서
거부한다. legacy v1.0 Result에서 Context 본문이 하나라도 없거나 기대 Top-k와 다르면 원본 청크를
다시 불러오지 않고 Faithfulness만 미평가한다.

### Required Facts Recall

승인된 모든 required fact를 `satisfied`, `partial`, `missing`, `contradicted`로 판정한다.

```text
score = satisfied fact 수 / approved fact 수
```

`satisfied`만 1점이며 나머지는 0점이다. pending fact가 하나라도 있으면 이 지표만
`not_evaluated/required_facts_unreviewed`로 처리한다. approved fact가 0개이면
`not_evaluated/no_approved_required_facts`, required facts 자료 자체가 없으면
`not_evaluated/required_facts_missing`이며 모두 `score=null`이다.

## 4. 주요 모듈과 인터페이스

| 파일 | 주요 인터페이스 | 역할 |
|---|---|---|
| `schemas/generation_evaluation.schema.json` | 8개 Schema kind | 입력, 질문 결과, Summary, Manifest, Error, Judge 응답 3종 |
| `src/evaluation/generation_evaluation_contracts.py` | `validate_evaluation_result()`, `validate_evaluation_summary()`, `validate_evaluation_manifest()`, Judge 응답 검증 함수 | JSON 호환성, Schema, 교차 필드, ID·인용 정합성 검증 |
| `src/evaluation/judge_prompts.py` | `build_reference_unit_set()`, 지표별 `build_*_prompt()` | 지표 간 데이터 격리, Prompt 버전·SHA-256, Prompt injection 방어 |
| `src/evaluation/judge_client.py` | `OpenAIJudgeClient`, `MockJudgeClient`, `JudgeClient.judge()` | strict JSON Schema 응답, 재시도 분리, 응답 검증, 호출 메타데이터 |
| `src/evaluation/generation_metrics.py` | `calculate_answer_correctness()`, `calculate_faithfulness()`, `calculate_required_facts_recall()` | Judge 종합 점수를 신뢰하지 않는 결정론적 Python 계산 |
| `src/evaluation/generation_evaluator.py` | `GenerationEvaluator.evaluate()`, `evaluate_with_failures()` | 질문별 입력 결합, 지표 독립 실행, 부분 평가, 최종 결과 검증 |
| `src/experiments/generation_evaluation_runner.py` | `run_generation_evaluation()`, `build_evaluation_summary()`, `validate_generation_evaluation_config_pair()` | 파일 로딩, 예산·재개, 네 산출물 저장, K01/K02 조건 검증 |
| `run_generation_evaluation.py` | CLI 진입점 | Runner 실행 |
| `scripts/run_generation_evaluation_mock_e2e.py` | `prepare()`, `verify()`, `main()` | 실제 API 없는 재현 가능한 K01/K02 Mock E2E |

`GenerationEvaluator`는 Generator 결과, 평가 질문, required facts, `ReferenceUnitSet`,
`evaluation_run_id`를 받아 Schema를 통과한 질문별 결과를 반환한다. `evaluate_with_failures()`는 같은
결과와 함께 Error artifact로 변환할 수 있는 민감정보 제거 실패 레코드를 반환한다.

## 5. 입력과 출력

Runner 입력은 다음 네 JSONL과 외부 YAML 설정이다.

- `generation_results.jsonl`
- `eval_questions.jsonl`
- `required_facts.jsonl`
- 질문별 `ReferenceUnitSet` JSONL
- Judge 모델/옵션/재시도/예산, Answer Correctness 정책, 자연어 답변 보류 정책, 가격 설정

모든 Generation 행은 하나의 `(run_id, experiment_id, retrieval_run_id)`를 가져야 한다. 데이터는
`query_id`로 결합하며 중복 ID, 평가 질문에 없는 Generation ID, 기대 질문 수 불일치,
ReferenceUnitSet 누락을 실행 전에 거부한다. 입력 파일별 SHA-256과 실행 설정 해시를 Manifest와 실행
서명에 기록한다.

산출물은 `<output_root>/<evaluation_run_id>/` 아래에 저장한다.

```text
generation_evaluation_results.jsonl
generation_evaluation_summary.json
generation_evaluation_manifest.json
generation_evaluation_errors.jsonl
```

질문별 결과는 원본 `run_id`, `experiment_id`, `retrieval_run_id`, `query_id`를 보존한다. Dashboard
연결 키는 `(run_id, query_id)`이고 평가 재실행 구분은 `evaluation_run_id`다. 점수는 평가 완료 시에만
0~1 숫자이며, 미평가와 오류는 항상 `null`이다.

Summary와 Manifest의 필수 `judge_is_mock`은 Judge 실행 종류를 나타낸다. 질문별 `is_mock`과 Summary의
`mock_counts`는 Generator 결과의 Mock 여부이므로 서로 다른 개념이다. Runner는 주입된 Client의
`provider`와 `evaluator.provider`가 다르면 출력 디렉터리를 만들기 전에 거부한다.

## 6. 실행 방법

팀이 모델과 정책을 확정한 Runner YAML을 준비한 뒤 다음과 같이 실행한다.

```powershell
# 오프라인 Mock 검증
.\.venv\Scripts\python.exe run_generation_evaluation.py `
  --config <mock-runner-config.yaml> `
  --mock-responses <mock-judge-responses.jsonl>

# 명시적으로 허용한 실제 Judge 실행
.\.venv\Scripts\python.exe run_generation_evaluation.py `
  --config <approved-live-runner-config.yaml> `
  --live

# 안전한 재개
.\.venv\Scripts\python.exe run_generation_evaluation.py `
  --config <same-runner-config.yaml> `
  --resume --mock-responses <remaining-mock-responses.jsonl>
```

기존 출력 디렉터리는 `--resume` 없이 덮어쓰지 않는다. 재개 시 실행 서명, 입력 해시, 완료된 결과,
기존 산출물 해시를 검증한다. Judge 호출 후 결과를 기록하기 전에 중단된 `active_query_id`가 있으면
중복 과금을 피하기 위해 자동 재개를 거부한다.

Mock K01/K02 E2E는 다음 명령으로 재현한다. 기본 출력은 `.gitignore` 대상인
`smoke_checks/generation_evaluation/mock_e2e_20261222_v3/`다. 같은 경로가 이미 있으면 덮어쓰지
않으므로 새 경로를 위치 인자로 전달한다.

```powershell
.\.venv\Scripts\python.exe scripts\run_generation_evaluation_mock_e2e.py `
  smoke_checks\generation_evaluation\mock_e2e_<unique-id>
```

## 7. 상태와 예외 처리

- Generation `error`, API `abstained`, Mock Generation, 외부 정책이 판정한 자연어 답변 보류는 모든
  지표를 미평가하고 Judge를 호출하지 않는다.
- 기준 답변 누락은 Answer Correctness만, 최종 Context 누락은 Faithfulness만, required facts 문제는
  Required Facts Recall만 미평가한다.
- 한 지표의 Judge 또는 검증 실패는 해당 지표만 `error`, `score=null`로 만들고 나머지 지표를 계속
  평가한다. Error JSONL과 질문 결과의 `error_id`는 일치해야 한다.
- 정상 0점은 `status=evaluated, score=0`; 미평가·오류는 `score=null`로 구분한다.
- Summary 평균은 `status=evaluated`인 점수만 사용하고 `mean_score_query_count`에 정확한 분모를
  기록한다. `evaluation_coverage`의 분모는 실제 Generation 결과 수다.
- Prompt의 모든 평가 데이터는 신뢰하지 않는 인용 데이터로 선언한다. 각 지표에는 필요한 필드만
  allow-list로 전달하며 Judge 응답의 JSON, ID, 원문 인용을 다시 검증한다.
- API Key는 환경에서만 읽으며 설정, 로그, Manifest에 저장하지 않는다. 지속 오류 메시지는
  `JudgeError`의 정형화된 안전 메시지만 사용한다.

`max_calls`는 다음 질문의 예상 호출 수를 선검사하므로 엄격하게 지킨다. 토큰과 비용은 응답 후에만
정확해지므로 마지막 완료 호출이 관측 상한을 넘을 수 있으며, 이후 호출부터 중단한다. 사용량 없는
성공 응답 또는 실패 호출이 있으면 비용 완전성은 `cost_complete=false`다. SDK 내부 네트워크 재시도
횟수는 현재 별도 집계되지 않고 설정된 상한만 Manifest에 남는다.

## 8. Dashboard 연동

1. Results JSONL을 `(run_id, query_id)`로 원본 Generation 결과에 연결한다.
2. 같은 `evaluation_run_id`의 Summary와 Manifest로 실행 상태, 정책, 입력 해시를 확인한다.
3. `judge_is_mock=true`인 실행은 실제 RAG 성능 집계와 차트에서 제외하거나 명확히 Mock으로 표시한다.
4. 질문별 `is_mock=true`도 별도로 제외한다. `judge_is_mock`과 `is_mock`을 혼동하지 않는다.
5. K01/K02는 같은 `comparison_group_id`를 사용하고, 각 지표가 양쪽 모두 `evaluated`인 동일
   `query_id` 교집합에서만 비교한다.
6. 평균과 함께 `mean_score_query_count`, `evaluation_coverage`, 상태별 건수를 항상 표시한다.
7. `quality_score`는 현재 항상 null이므로 대체 계산하거나 0으로 표시하지 않는다.

## 9. 테스트 결과

평가 계약, Prompt 격리, Judge 응답 검증·재시도, 점수 계산, 질문 통합, 파일 Runner, 중단·재개,
예산, 덮어쓰기 방지, K01/K02 동일 조건 검증을 단위 테스트로 다룬다. 최종 리뷰에서 다음 검증을
수행했다.

- 계약 및 Runner 집중 테스트: `40 passed in 15.99s`
- 전체 테스트: `384 passed in 110.60s`
- 실제 OpenAI API 호출: `0회`

## 10. Mock E2E 결과

실제 평가 데이터에서 선택한 동일 10개 `query_id`를 대상으로 K01 Top-3와 K02 Top-5 synthetic
Generation 입력을 만들고, 같은 reference answer, approved/pending facts, ReferenceUnitSet, Judge 설정,
채점 정책을 적용했다. 완전 정답, 부분 정답, 실제 0점, Generation 오류, API 답변 보류, Context 본문
누락, pending fact, Mock Generation, 자연어 답변 보류, 의도된 Judge 오류를 포함했다.

| 지표 | K01 평균 / 분모 | K02 평균 / 분모 |
|---|---:|---:|
| Answer Correctness | 0.7 / 5 | 0.7 / 5 |
| Faithfulness | 0.8 / 5 | 0.8 / 5 |
| Required Facts Recall | 0.6 / 5 | 0.6 / 5 |

두 변형 모두 `completed_with_errors`이며 이는 한 문항의 Answer Correctness Judge 오류를 의도적으로
주입한 결과다. 각각 결과 10행, Error 1행, Judge 논리 호출 16회(성공 15, 실패 1)이고
`judge_is_mock=true`, `provider=mock`, `openai_api_called=false`가 검증됐다. 네 산출물의 Schema,
행 수, ID, 상태, SHA-256과 수동 평균·분모가 모두 일치했다.

이 점수는 결정론적 Mock 응답으로 Runner와 계약을 검증한 결과일 뿐 실제 K01/K02 또는 RAG 성능을
나타내지 않는다. 대시보드용 연동 fixture로만 사용해야 한다.

## 11. 실제 API 평가 전 협의 사항

- Judge provider/model과 해당 모델이 지원하는 옵션
- 지표별 Prompt 최종 문구와 버전
- Answer Correctness 가중치, 판정별 배점, 핵심 모순 상한, 분류 경계값
- 자연어 답변 보류 정책과 버전
- 모델별 입력·출력 가격, 호출/토큰/비용 상한
- Context/Prompt Builder 실제 구현에서 최종 Context 단일 객체 목록 재사용 및 all-and-only 전달 검증
- Dashboard의 `judge_is_mock` 제외 정책과 K01/K02 paired comparison 표시 방식
- SDK 내부 네트워크 재시도 횟수와 실패 호출 사용량을 운영에서 수집할 방법

## 12. 현재 한계

- 공통 `generation.schema.json` v1.1의 Context/Prompt/Request/Result에서는 `text`가 필수다. Python
  계약은 Prompt/Request의 각 본문이 `messages`에 그대로 포함되는지 검증하고 Generator는 Request
  Context를 Result에 보존한다. 다만 현재 `src/rag/context_builder.py`는 인터페이스 수준이고
  `src/rag/prompt_builder.py` 구현은 확인되지 않아, 절단 전 원문에서 최종 Context를 만드는 upstream
  단계와 실제 Builder의 all-and-only 전달은 담당 구현과 통합 테스트가 필요하다.
- 기존 `schema_version: "1.0"` Result는 Evaluator 전용 legacy 경로에서만 읽는다. 본문 누락 시
  Faithfulness는 `not_evaluated/final_context_missing`, `score=null`이고 원본 Retrieval 또는 청크
  저장소 fallback은 사용하지 않는다. 신규 Result는 `schema_version: "1.1"`이다.
- 실제 Judge 모델, 실험용 채점 정책, 본실험 가격은 미확정이며 코드에 임의 기본값을 두지 않았다.
- Mock E2E는 Judge의 의미 판정 품질, 실제 토큰 사용량, 네트워크 장애 특성을 검증하지 않는다.
- 토큰/비용 상한은 관측 기반이어서 마지막 호출이 상한을 넘을 수 있다.
- 한 질문의 Judge 호출 뒤 결과 저장 전에 프로세스가 종료되면 중복 과금 방지를 위해 자동 재개하지
  않고 수동 확인을 요구한다.

## 13. PR 초안

제목:

```text
Add Generation Evaluator contracts, metrics, Judge client, and resumable runner
```

본문:

```text
## Summary
- Generation Evaluation JSON Schema와 Python 교차 검증을 추가했습니다.
- Answer Correctness, Faithfulness, Required Facts Recall Prompt/Judge/점수 계산을 독립 구현했습니다.
- 질문별 GenerationEvaluator와 재개 가능한 파일 Runner/CLI를 추가했습니다.
- Results, Summary, Manifest, Errors 산출물과 K01/K02 동일 조건 검증을 추가했습니다.
- Mock Judge와 Mock Generation을 별도 식별하고, Mock Judge 산출물이 실평가로 오인되지 않도록
  judge_is_mock 및 provider/client 일치 검증을 추가했습니다.

## Safety and scope
- Retrieval 평가, Generator, Context/Prompt Builder, 전체 RAG Runner, Dashboard는 변경하지 않았습니다.
- 실제 OpenAI API, 200문항 본실험, quality_score 계산은 수행하지 않았습니다.
- Judge 모델과 프로덕션 채점 정책에는 임의 기본값을 두지 않았습니다.

## Validation
- pytest tests -q: 384 passed
- K01/K02 10문항 offline Mock E2E: Schema/ID/상태/SHA-256/수동 평균 검증 통과
- OpenAI API calls: 0

## Follow-up
- Context/Prompt Builder 담당은 절단·정규화 후 최종 Context 단일 목록으로 messages와 contexts를
  함께 생성하고, 실제 LLM 미전달 청크가 저장되지 않는 통합 테스트를 추가해야 합니다.
- Judge 모델, Prompt/채점/보류 정책, 가격 및 운영 예산은 본실험 전에 확정해야 합니다.
```
