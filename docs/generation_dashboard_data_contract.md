# Generation 대시보드 데이터 규격 — 개발용 잠정안

상태: **팀장·평가 담당자 협의 전 DRAFT**. 기존 Runner의 확정 출력 규격이 아니다. 화면 개발을 위해 `generation_dashboard_draft_v1`을 사용하며, 실제 출력 규격이 합의되면 생산자 또는 변환 계층에서 이 형식에 맞춘다. 실제 모델을 호출하거나 평가 알고리즘을 실행하지 않는다.

## 파일 구성

```text
<generation 결과 루트>/
  <실험 ID>/
    generation_manifest.json
    generation_results.jsonl
```

질문별 결과는 UTF-8 JSONL이며 한 줄에 한 질문을 저장한다. 개발용 예시는 `dashboard/demo_data/generation/mock_generation_k01_v1`, `mock_generation_k02_v1`이다. 가상 정책 질문 10개를 두 조건에 동일하게 사용한 **총 20건**이며, 답변·점수·시간·토큰은 모두 가상 값이다. 실제 `experiments/`나 공용 실험 비교표에 실행 기록으로 등록하지 않는다. 기존 완료 실험과 파일을 변경하지 않는다.

청크 수·검색 개수·순위·질문 수·최대 출력 토큰은 JSON 정수로 기록한다. `3.0`, `"3"`, `true`를 정수로 자동 변환하지 않는다. 입력 형식이 맞지 않으면 수정할 필드와 질문 ID를 안내하고 해당 실험의 로딩을 보류한다. 다른 정상 실험은 계속 조회할 수 있다.

## Manifest

| 필드 | 자료형 | 의미 |
| --- | --- | --- |
| `schema_version` | string | 현재 `generation_dashboard_draft_v1` |
| `schema_status` | string | 잠정안은 `draft` |
| `experiment_id` | string | 결과 폴더와 연결하는 고유 실행 ID |
| `data_kind` | string | `mock` 또는 `actual`; 두 종류를 혼합 비교하지 않음 |
| `condition_id` | string | `K01` / `K02` |
| `query_count` | integer | 실제 질문별 결과 행 수 |
| `retrieval_max_k` | integer | 두 조건 모두 5 |
| `context_count` | integer | K01은 3, K02는 5 |
| `comparison` | object | 두 조건의 고정 변수를 확인하는 설정 |

`comparison`에는 `question_set_id`, `retrieval_snapshot_id`, `embedding_model`, `llm_model`, `prompt_version`, `temperature`, `top_p`, `max_output_tokens`, `evaluator_version`을 기록한다. 질문·참고 정답·필수 사실·검색 Top-5 본문도 질문 ID별로 대조한다. 고정 조건이 다르면 공통 질문의 점수 증감 집계를 보류한다. 설정은 임의의 기본값으로 채우지 않는다.

## 질문별 결과

기존 Retrieval과 연결하기 위해 질문 ID는 `question_id` 대신 **`query_id`**를 사용한다. 사용자 질문 문자열은 `question`이다.

| 필드 | 자료형 | 의미 |
| --- | --- | --- |
| `experiment_id`, `data_kind` | string | Manifest와 일치해야 함 |
| `query_id`, `question` | string | 질문 ID·질문 원문 |
| `reference_answer` | string | 참고 정답 |
| `required_facts` | array | `{fact_id, text}` 필수 사실 목록 |
| `retrieved_contexts` | array | 검색 순서대로 Top-5. 각 항목은 `{rank, document_id, chunk_id, text}` |
| `context`, `context_count` | array, integer | LLM에 전달한 근거와 개수. Top-5의 앞 3개 또는 5개 |
| `generated_answer` | string / null | 생성 답변. API 실패 시 null |
| `generation_status` | string | `success` / `failed` |
| `answer_status` | string | `answered` / `abstained` / `not_generated` |
| `generation_error` | string / null | 생성 실패의 오류 기록 |
| `generation_latency_ms` | number / null | 생성 구간 시간. 미측정은 null |
| `input_tokens`, `output_tokens` | integer / null | 음수가 아닌 실제 사용량. 미기록은 null |
| `metrics` | object | 지표별 점수·상태·평가 사유 |
| `evaluation_status` | string | 필수 3지표 기준 `completed` / `partial` / `failed` / `not_evaluated` |
| `evaluation_reason` | string | 전체 평가 사유 |
| `covered_fact_ids`, `missing_fact_ids` | array | 생성 답변의 사실 포함·누락 결과. 사실 평가가 완료된 경우만 기록 |
| `failure_types` | array | 평가/검수 단계가 기록한 확인 유형. 대시보드가 환각을 임의 판단하지 않음 |
| `mock_case` | string, 선택 | Mock의 검증 사례 표시 |

## 지표별 상태와 범위

필수 지표는 `answer_correctness`, `faithfulness`, `required_facts_recall`이며 `answer_relevancy`는 추가 지표다. 각각 다음 객체로 저장한다.

```json
{"status": "evaluated", "value": 0.0, "reason": "평가가 완료된 실제 0점"}
```

```json
{"status": "failed", "value": null, "reason": "평가기 호출 실패"}
```

```json
{"status": "not_evaluated", "value": null, "reason": "생성 답변이 없거나 평가 대상에서 제외"}
```

- `evaluated`: 유한한 0~1 점수. 0점도 평균에 포함한다.
- `failed`, `not_evaluated`: 값은 null, 사유 필수. 평균에서 제외하고 지표별 평가 질문 수를 표시한다.
- 필수 3지표가 모두 완료되면 `completed`, 일부만 완료되면 `partial`이다. 하나도 완료되지 않고 평가 실패가 있으면 `failed`, 나머지는 `not_evaluated`다.
- 생성 API 실패는 답변이 없으므로 품질 점수를 만들지 않는다. 답변 보류는 생성 성공과 별도 `answer_status=abstained`로 표현하며 보류의 평가 정책은 팀 합의가 필요하다.
- `required_facts_recall`은 생성 답변에 포함된 고유 필수 사실 수 / 전체 필수 사실 수다. 포함·누락 ID와 점수가 일치해야 한다. 미평가 사실을 누락으로 채우지 않는다. 기존 검색의 Context Recall과 구분한다.
- 정확성·충실도 등의 구체 평가 방식과 점수 척도는 평가 담당자와 확정해야 한다. 대시보드가 이 점수를 산출하지 않는다.

## 비교·집계

- 단일 실험 평균은 각 지표의 평가 완료 질문만 사용하고 분모를 함께 표시한다.
- 개요와 비교 화면에 각각 집계 대상을 안내한다. 개별 실험의 평가 완료 질문과 양쪽 공통 평가 질문이 다르면 같은 조건의 평균도 달라질 수 있다.
- K01/K02 품질 비교는 **동일 질문 ID이면서 양쪽 해당 지표가 모두 평가 완료인 질문**만 사용한다. 지표마다 공통 평가 질문 수가 다를 수 있다.
- 시간·토큰은 양쪽 생성이 성공했고 해당 값이 모두 기록된 공통 질문만 비교한다. 시간은 검색·평가 시간을 제외한 생성 시간이다.
- 누락된 조건의 점수를 0으로 대체하지 않는다. 데이터가 없으면 미평가·미기록·비교 불가로 표시한다.
- 실패 분석의 점수 조회 기준은 사용자가 정하는 탐색 기준이며 공식 합격선이 아니다. 미평가를 품질 미달로 간주하지 않는다.

답변 상세에서는 기록된 잘못된 사실·근거 없는 주장·필수 사실 누락·평가 실패 사유를 답변보다 먼저 표시한다. 필수 사실 평가는 완료됐고 누락이 있을 때만 사실 목록을 자동으로 펼치고 누락을 먼저 배치한다. 정상 답변과 미평가 목록은 접어두며, 미평가 사실을 누락으로 표시하지 않는다.

## 확인 유형

| 코드 | 화면 표시 |
| --- | --- |
| `required_fact_omission` | 필수 사실 누락 |
| `incorrect_fact` | 잘못된 사실 |
| `unsupported_claim` | 근거 없는 주장 |
| `abstention` | 답변 보류 |
| `generation_api_error` | 생성 API 오류 |
| `evaluation_error` | 평가 오류 |

## 팀 협의 항목

1. 실제 Runner의 저장 파일명·폴더와 `query_id` 사용 여부
2. 지표별 점수 범위·평가 방법·평가기/프롬프트 버전
3. 답변 보류·부분 평가·API 재시도의 처리 기준
4. 생성 시간의 측정 시작/종료 지점과 토큰 제공 여부
5. 실패 유형을 누가 어떤 기준으로 기록할지
6. 실제 파일이 위 잠정 규격과 다르면 생산자 수정 또는 변환 계층 중 어떤 방식으로 연동할지

합의된 규격을 따르는 실제 파일은 `--generation-results` 경로를 바꿔 연결한다. 아직 합의되지 않은 임의 형식까지 코드 수정 없이 읽을 수 있다는 의미는 아니다.
