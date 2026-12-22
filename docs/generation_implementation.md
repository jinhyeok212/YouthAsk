# Generation 구현 및 인수인계

2026-12-15 기준, `feature/generation-openai` 브랜치에서 OpenAI Client·Generator·공통 규격·K01/K02 준비 설정·독립 실행 및 테스트를 구현했다. 생성 모델과 정식 Prompt는 미선정이다. 실제 API와 200문항 Generation 실험은 실행하지 않았다. 설정 상태는 `prepared`이며 본실험 완료를 의미하지 않는다.

2026-12-22 변경으로 공통 계약을 v1.1로 올렸다. Context Builder Output, Prompt Builder Output,
Generator Request, Generator Result의 모든 개별 Context는 비공백 `text`를 필수로 가진다. Prompt와
Request는 저장된 최종 본문이 `messages`에 그대로 존재하는지 Python 교차 검증을 수행하고, Generator는
Request Context를 Result에 깊은 복사하여 보존한다. 실제 API와 200문항 본실험은 실행하지 않았다.

이번 변경 검증은 `.venv\Scripts\python.exe -m pytest tests -q` 기준 **411 passed (165.76초)**다.
실제 OpenAI API 호출과 200문항 본실험은 없었다. Mock Client로 전달 `messages`, 절단 후 최종 Context,
Request/Result 동일성, K01 Top-3·K02 Top-5, v1.1 Evaluator 연동 및 legacy v1.0 미평가 정책을 검증했다.

## 변경 파일과 역할

| 구분 | 경로 | 역할 |
| --- | --- | --- |
| 신규 | `src/rag/llm_client.py` | 공식 OpenAI Responses SDK, Mock, 제한 재시도·timeout, 안전한 오류 변환 |
| 수정 | `src/rag/generator.py` | 입력 검증, Client 호출, 답변·토큰·시간·상태·출처 반환 |
| 수정 | `src/rag/generation_contracts.py` | v1.1 스키마, messages/최종 Context 본문 결합, Evaluator 전용 v1.0 호환 검증 |
| 수정 | `schemas/generation.schema.json` | 모든 단계의 `contexts[].text` 필수화 및 v1.1 버전 |
| 신규 | `src/experiments/generation_config.py` | Generation 전용 로딩·검증, 기존 공통 의미 검증 재사용, K01/K02 대조 |
| 신규 | `src/experiments/generation_runner.py`, `run_generation.py` | 준비된 Prompt JSONL로 1~5문항 독립 실행, 결과·오류·요약·Manifest 저장 |
| 신규 | `configs/experiments/exp_generation_k01_v1.yaml` | 동일 Top-5 검색에서 3개 전달하는 준비 설정 |
| 신규 | `configs/experiments/exp_generation_k02_v1.yaml` | 동일 Top-5 검색에서 5개 전달하는 준비 설정 |
| 신규 | `configs/generation_mock_prompts.jsonl` | 평가 정답이나 실제 정책 정보 없는 독립 smoke 입력 |
| 신규 | `requirements-generation.txt`, `.env.example` | OpenAI/python-dotenv 의존성, 빈 키 설정 예시 |
| 수정 | `.gitignore` | `.env.*` 제외 및 `.env.example` 추적 허용 |
| 신규 | `tests/test_generation.py` | Mock 및 공식 SDK의 오프라인 HTTP 테스트 72개 |
| 신규 | `docs/generation_contract.md`, 이 문서 | 담당자별 JSON/함수 규격, 실행·검증·후속 작업 및 PR 설명 |

기존 Retrieval Runner·run_experiment.py·스키마·평가·데이터·Index·완료 결과·공용표는 수정하지 않았다. Context Builder·Prompt Builder·Generation Evaluator·Dashboard 구현은 담당자 영역으로 유지했다. 스키마 읽기·UTC 시각은 기존 `src.common.io`를 사용하고, 설정 의미 검증도 기존 함수를 재사용한다. Generation YAML/JSONL 입력은 중복 키를 거부하는 전용 로더, Manifest/summary는 원자적 저장, 결과 JSONL은 답변별 순차 저장을 사용한다. Generation YAML은 기존 Retrieval 실행 명령에 넣지 않는다.

## 설치와 실행

프로젝트 루트의 활성화된 Python 환경에서 실행한다. 이번 검증 환경은 `.venv-embedding/Scripts/python.exe`, Python 3.11, OpenAI SDK 2.54.0이다.

```powershell
python -m pip install -r requirements-generation.txt
# 기존 Dashboard 회귀 테스트도 실행할 경우
python -m pip install -r dashboard/requirements.txt
python -m pytest tests/test_generation.py -q
python -m pytest tests -q
```

Mock 독립 실행은 키·모델명 없이 가능하다. 결과 폴더 충돌을 피하기 위해 기존 `mock_generation_smoke_vN`을 확인하고 다음 번호를 쓴다.

```powershell
python run_generation.py --config configs/experiments/exp_generation_k01_v1.yaml --prompts configs/generation_mock_prompts.jsonl --mock --run-id mock_generation_smoke_v1 --output-root smoke_checks/generation
Get-Content smoke_checks/generation/mock_generation_smoke_v1/generation_results.jsonl
Get-Content smoke_checks/generation/mock_generation_smoke_v1/generation_summary.json
Get-Content smoke_checks/generation/mock_generation_smoke_v1/generation_manifest.json
```

위 v1은 이번 작업에서 이미 실행했다. 재실행은 v2부터 확인한다. smoke_checks는 기존 Git 제외 경로이며 정식 K01·K02 결과와 분리한다. Mock 산출물은 `is_mock: true`, 토큰 `null`, `coverage: partial`, `quality_score: null`, `evaluation_status: not_evaluated`로 표시된다. Mock 시간은 인터페이스 실행 시간이며 모델 속도 비교에 사용하지 않는다.

모델 선정 후 양쪽 YAML의 `generation.model`을 같은 모델명으로 설정하고 프로젝트 루트에 `.env.example`을 `.env`로 복사한 뒤 `OPENAI_API_KEY`를 채운다. 이미 .env가 있다면 기존 파일을 유지하고 해당 항목만 편집한다. 프로세스 환경변수가 있으면 .env보다 우선한다. 파일 내용이나 키를 터미널 로그에 출력하지 않는다.

실제 API 소량 smoke 예시(모델·키 설정 후 수동 실행):

```powershell
python run_generation.py --config configs/experiments/exp_generation_k01_v1.yaml --prompts configs/generation_mock_prompts.jsonl --live --limit 1 --run-id live_generation_smoke_v1 --output-root smoke_checks/generation
```

이 입력은 짧은 인사 요청이므로 API 연결만 검증한다. 실제 근거 답변 검증은 Prompt Builder가 만든 3/5개 청크 입력을 사용해야 한다. `--live`를 생략하면 Mock이다. 모델 또는 키 누락 시 실제 호출 전에 오류로 중단하며 결과 폴더를 만들지 않는다. 독립 실행기는 최대 5개만 허용하며 전체 200개 실행은 후속 Runner 통합 범위다. 종료 코드는 성공 0, 생성 오류 포함 1, 사전 검증/파일 오류 2다.

공정 비교 설정 확인:

```powershell
python -c "from src.experiments.generation_config import load_generation_config as load, validate_generation_pair; validate_generation_pair(load('configs/experiments/exp_generation_k01_v1.yaml'), load('configs/experiments/exp_generation_k02_v1.yaml')); print('K01/K02 controls match')"
```

모델별 선택 옵션은 contract 문서의 `options`/`supported_options` 설명대로 같은 값으로 조정한다. 모델 지원 여부를 확인하기 전에는 빈 옵션을 유지한다. 정식 실행 ID 배정 시 원격 브랜치·공용표·YAML·결과 폴더를 다시 확인하고 마지막 `_vN`만 증가시킨다.

## 2026-12-15 최초 구현 테스트 기록

- 신규 Generation 테스트 72개 통과. 실제 API 요청 없이 공식 SDK와 `httpx.MockTransport`로 요청 직렬화, 실제 모델명/usage 추출, 미측정 토큰 null, 401/403/400 오류, 429/500의 최대 3회 시도, timeout 및 재시도 후 성공을 검증했다.
- 빈 답변·미완료·명시적 refusal, 필수 입력 누락, 평가/비밀 필드 거부, 지원 미확인 옵션의 호출 전 거부, K01/K02 3/5개 검증, 중복 query_id, 경로 이탈 run_id, 결과 덮어쓰기 방지, 오류 산출물, 독립 CLI를 검증했다.
- 최초 구현 검증은 252개, 이후 재검토는 257개·264개 통과였다. 누락 및 수정 간 충돌을 집중 검토한 현재 최종 결과는 **285 passed (14.27초)**다. 기존 테스트 213개와 Generation 72개가 모두 통과했다. 초기 전체 검사에서 Dashboard 11개가 Streamlit 미설치로 실패했으며, 기존 Dashboard 의존성 설치 후 모두 통과했다. 기존 테스트를 건너뛰거나 수정하지 않았다.
- 실제 API 호출 없음. 키 조회나 실제 계정 연결 검증도 실행하지 않았다. 테스트는 가짜 키·가짜 모델·로컬 HTTP 대역만 사용했다.
- 별도 Mock CLI 1문항 성공. 로컬 결과: `smoke_checks/generation/mock_generation_smoke_v1/`의 네 산출물. 정식 실험 완료 행은 공용표에 추가하지 않았다.
- 읽기 검증: 원본 Retrieval 200행의 Top-5 청크 모두 로컬 본문에 존재(청크 3,462개, 누락 0개).

구현 중 검토와 최종 코드 검토에서 보완한 사항:

1. YAML 로딩 경로뿐 아니라 `run_generation(config, ...)` 직접 호출에도 공통 의미/옵션 검증을 적용했다.
2. 실제 호출 전에 모델·키와 모든 Prompt 입력을 검증하고, 같은 run_id 폴더를 먼저 배타적으로 확보하도록 했다.
3. SDK 원문 오류가 키나 프롬프트를 포함할 수 있어 저장 오류를 고정 문구로 제한했다.
4. 공식 SDK만 재시도를 담당하게 하여 이중 재시도를 피했고, latency에 그 시간을 포함했다.
5. 빈 답변·토큰 미제공·부분 응답을 정상 성공이나 0점으로 기록하지 않도록 했다.
6. Git 메타데이터는 호출 위치에 관계없이 프로젝트 루트를 기준으로 읽도록 했다.

추가 재검토에서는 미완료 응답에 refusal이 함께 있을 때 오류를 우선하도록 수정했고, 실행 건수에 따라 full/partial을 구분하며 예상 건수 초과를 거부하도록 했다. K01·K02의 실험 ID 중복도 거부한다. 이 네 경계 조건은 수정 전 실패를 재현한 후 수정 후 통과를 확인했다. 문서의 JSON 예시와 Generator의 실제 반환값이 일치하는 테스트도 추가했다. 상세 근거는 [generation_review.md](generation_review.md)를 참조한다.

마지막 검토에서는 NaN의 계약 검증 통과, YAML 문법 오류의 미처리, 뒤 질문 예외로 인한 이전 답변 미저장을 재현·수정했다. 유한한 JSON 값만 허용하고, YAML 오류를 안전하게 안내하며, 답변별 즉시 저장과 실패 Manifest의 처리 건수 기록을 추가했다. 앞선 수정의 full/partial 집계와 error/abstained 분류를 함께 적용한 테스트도 통과했다.

후속 누락 검토에서는 limit 제외 질문·미처리 질문·알려진 부분 토큰·미완료 텍스트를 명시적으로 추적하도록 보완했다. 비정상 Provider 응답은 오류 행으로 남기고 다음 질문을 처리한다. 중복 YAML/JSON 키는 덮어쓰기 전에 거부한다. Manifest/summary 원자적 저장, 사용자 중단, 저장 실패 및 실패 기록의 2차 실패를 주입하여 원본 결과와 최초 예외가 보존되는지 확인했다. 수정 후 같은 기준으로 다시 대조한 혼합 실행에서 입력 5개 = 선택 3개 + 제외 2개, 선택 3개 = 성공 1개 + 오류 1개 + 보류 1개가 일치했다.

## 후속 연동

| 담당 | 후속 작업 |
| --- | --- |
| 팀 모델 선정 | Responses API 지원 모델 확정, 양쪽 YAML의 동일 모델·옵션 반영, 실제 API 소량 검증 |
| Context/Prompt | 동일 저장 Top-5를 본문과 연결, 3/5개 선택, 실제 정책 Prompt 및 prompt_version 확정 |
| Evaluator | `(run_id, query_id)`로 결과와 별도 평가 정답 결합, 성공/오류/보류와 Mock 구분, 품질 지표 산출 |
| Dashboard | generation_* 네 파일 읽기, 완료 상태 확인, 미평가 null·부분 실행·Mock 표시 |
| Runner | 200개 입력 사전 검증, 실행 번호 등록, 중단/재개 정책, 평가·비교 CSV·공용표 연결 |

Context/Prompt 담당 구현은 절단·정규화가 끝난 하나의 최종 Context 목록으로 `messages`와 `contexts`를
동시에 만들어야 한다. 현재 `src/rag/context_builder.py`는 docstring만 있고 Prompt Builder 구현은 없어,
이번 변경은 공통 인터페이스와 downstream 검증까지만 제공한다. 실제 Builder가 같은 최종 객체를
재사용하는지, LLM에 전달하지 않은 청크를 제외하는지는 해당 구현과 통합 테스트가 추가되기 전까지
완료로 간주할 수 없다.

기존 `schema_version: "1.0"` Generation 결과는 Evaluator의 legacy 읽기 경로에서만 허용한다. Context
본문이 없거나 유효하지 않으면 기존 정책대로 Faithfulness만
`not_evaluated/final_context_missing`, `score=null`이며 Retrieval·청크 JSONL fallback은 없다. 신규
Generator 결과는 `schema_version: "1.1"`이므로 누락 본문이 생성 계약을 통과할 수 없다.

공통 JSON 예시와 함수 규격은 [generation_contract.md](generation_contract.md)를 각 담당자에게 공유하면 된다. 팀원에게 메시지나 파일을 전송하지는 않았다.

## PR 설명 초안

제목: `Add OpenAI Generation client, contracts and offline experiment preparation`

기존 Retrieval 전용 실행에 연결할 OpenAI 기반 Generation 모듈을 추가한다. 생성 모델이 미선정이어도 Mock으로 답변·토큰/시간·오류/보류·결과 저장을 검증할 수 있으며, 모델명은 YAML, API Key는 환경변수/.env에서 관리한다. 기본 실행은 Mock이고 `--live`로 실제 호출을 명시한다.

KURE-v3/fixed_800_ov120의 같은 Top-5 결과를 참조하는 K01(3개)/K02(5개) 설정을 prepared로 추가했다. 공통 Context/Prompt/Generator/Evaluator/Dashboard 경계와 JSON 예시를 문서화했다. 기존 Retrieval 및 다른 담당자 모듈은 유지했다.

검증: 신규 Generation 72개 및 기존 테스트를 포함한 총 285개 통과. 독립 Mock 1문항 성공. 실제 API·모델 선정·정식 Prompt·200문항 품질 평가·전체 Runner/Dashboard 연동은 후속 작업이다. 실행 명령은 이 문서의 설치와 실행 절을 참조한다.

Generation 개별 구현 결과는 feature/generation-openai 브랜치의 PR #36으로 제출하였으며, 현재 코드 리뷰 및 병합 검토 단계이다. 전체 Runner 통합과 실제 OpenAI API 검증은 후속 작업으로 진행한다.
