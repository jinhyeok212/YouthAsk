# Generation 재검토 결과

검토 기준은 브랜치 `feature/generation-openai`의 현재 작업 파일, 기반 커밋 `3793bb1`, `docs/generation_contract.md` 및 `schemas/generation.schema.json`이다. 모델 선정과 실제 OpenAI 호출 검증은 이 검토에 포함하지 않았다.

## 판정

공통 규격의 필수 필드·타입·상태와 실제 Generator 출력이 일치한다. 첫 재검토에서 경계 조건 네 가지를, 마지막 재검토에서 입력·저장 오류 세 가지를 재현·수정했다. 문서 예시와 앞선 수정의 조합 테스트도 통과했다. 기존 Retrieval 추적 파일은 변경되지 않았으며 기존 테스트도 모두 통과했다.

| 항목 | 검증 근거 | 결과 |
| --- | --- | --- |
| Context → Prompt | context_input의 본문·ID·순위·제목/URL 규격, 문서 JSON 스키마 검증 | 일치. 담당자 구현과의 실제 통합은 후속 |
| Prompt → Generator | prompt/request 필수 필드, retrieval_run_id·prompt_version·3/5개 선택 검증 | 일치 |
| Generator → Evaluator | success/error/abstained, 모델·답변·사용량·시간·오류·출처 필드, 실제 SDK 응답 대역 | 일치 |
| 문서와 실제 출력 | 입력 예시로 Mock Generator 실행 후 출력 예시와 시간만 제외하고 모든 필드 대조 | 일치 |
| 저장 → Dashboard | 결과/오류/요약/Manifest 테스트, 실패와 품질 0점 구분, 중복 폴더 거부 | 통과. Dashboard 실제 연동은 후속 |
| K01/K02 | 동일 모델·생성 옵션·Prompt·검색 설정, 3/5개 전달, 별도 실험 ID | 통과, prepared 유지 |
| 기존 Retrieval 보존 | 기반 커밋과 아래 보호 경로의 git diff exit code 0 | 변경 없음 |
| 전체 테스트 | `python -m pytest tests -q` | **285 passed in 14.27s** |

## 발견 및 수정

1. **미완료 응답과 보류의 구분:** API 응답이 incomplete이면서 refusal을 포함하면 abstained로 분류되었다. `generator.py`에서 completed 여부를 먼저 검사하여 incomplete_response 오류로 처리하도록 수정했다.
2. **실행 범위 표시:** summary의 coverage가 항상 partial이었다. expected_question_count와 실행 질문 수가 같으면 full, 적으면 partial로 기록한다. 품질 평가는 여전히 not_evaluated/null이며 full은 생성 처리 건수 범위만 뜻한다.
3. **예상 질문 수 초과:** 입력 건수가 설정의 예상 질문 수를 초과해도 실행되었다. API 호출·결과 폴더 생성 전에 거부하도록 수정했다.
4. **비교 실험 ID 중복:** K01/K02 비교 검증에서 experiment_id를 비교 대상에서 제외하면서 중복 ID까지 허용했다. 두 ID가 서로 다른지 먼저 검사하도록 수정했다.

위 네 조건은 추가 테스트에서 수정 전 `4 failed, 39 passed`로 재현했다. 수정 및 문서 예시 테스트 추가 후 Generation 44개와 기존 213개, 총 257개가 모두 통과했다. 기존 테스트를 삭제·수정·skip하지 않았다.

## 마지막 검토와 수정 간 충돌 확인

마지막 검토에서 다음 세 오류를 `3 failed, 48 passed`로 재현한 후 수정했다.

1. **유효하지 않은 JSON 숫자:** NaN은 일반 JSON Schema의 숫자 범위 검사를 통과할 수 있었다. 모든 Generation 계약에서 엄격한 JSON 직렬화 검사로 NaN·Infinity·직렬화 불가 값을 사전에 거부한다.
2. **YAML 문법 오류 미처리:** 파서 예외가 CLI 검증 오류 처리에 포함되지 않았다. Generation 전용 로더에서 ConfigValidationError로 변환하고 원문 대신 행·열 위치만 안내한다. Retrieval 공용 YAML 로더는 변경하지 않았다.
3. **중간 실패 시 이전 결과 미저장:** 모든 답변 생성 후 일괄 저장하여 후속 질문의 예외가 이전 답변까지 미저장 상태로 남겼다. 각 답변을 다음 호출 전에 저장·flush하고, 실패 Manifest에 처리된 건수와 상태별 건수를 기록한다. 비정상 두 번째 응답을 주입한 테스트에서 첫 번째 답변이 보존됨을 확인했다.

추가로 full coverage 상태에서도 오류/보류를 성공으로 바꾸거나 품질 0점으로 기록하지 않는 조합 테스트 두 개가 통과했다. 미완료 refusal의 오류 분류, K01/K02 ID 구분, 3/5개 전달, 기존 중복 폴더 방지도 계속 통과했다. 당시 Generation 51개 + 기존 213개 = 264개가 통과했다.

Git의 unmerged 항목은 없고 `git diff --check`도 통과했다. 변경 파일에서 병합 충돌 마커가 없음을 확인했다. 마지막 수정도 Generation 코드·테스트·문서에 한정했다.

## 누락 방지 검토 및 수정 후 재검토

추가 검토에서 limit 밖 질문의 미기록, 일부 미측정 시 알려진 토큰 합계의 미표시, 비정상 Provider 응답으로 인한 후속 질문 중단, 중단/저장 실패 시 추적 정보 부족을 보완했다. 중복 설정/JSON 키의 조용한 덮어쓰기도 차단했다. 미완료 텍스트는 정상 answer와 구분된 partial_answer로 보존한다.

수정한 뒤 같은 기준으로 다시 검토하고 다음 검증을 마쳤다.

| 시나리오 | 확인 결과 |
| --- | --- |
| limit로 일부 선택 | 전체 입력 검증 후 선택·제외 ID/건수 명시. CLI에서도 안내 |
| 선택 밖 입력의 오류·중복 query_id | 실제 호출 전에 거부, 숨겨진 잘못된 입력 없음 |
| 잘못된 토큰/모델 응답 | invalid_response 행을 남기고 후속 질문 계속 처리 |
| 일부 usage 미측정 | 전체 합계 null 유지, 알려진 합계와 측정/미측정 건수 보존 |
| incomplete 응답 | status=error, answer=null, partial_answer에 진단용 텍스트 보존 |
| 사용자 중단 | 기존 결과 보존, interrupted 상태와 진행 중/미처리 ID 기록 |
| 오류 파일 열기 실패 | 실제 호출 0회, failed 및 미처리 ID 기록 |
| 오류 미러 쓰기 실패 | 원본 결과의 오류 행 유지, failed 및 후속 미처리 ID 기록 |
| summary 또는 최종 Manifest 저장 실패 | 원본 결과 보존, completed로 오인하지 않음 |
| Manifest 교체 실패 | 이전 유효 JSON 스냅샷 보존, 임시 파일 정리 |
| 실패 상태 저장도 실패 | 최초 예외 유지, 고정 오류 로그, 원본 결과 유지 |
| YAML/JSON 중복 키 | 조용한 덮어쓰기 대신 입력 오류 |
| 성공·오류·보류·제외 혼합 | 입력 5 = 선택 3 + 제외 2, 결과 3 = 성공 1 + 오류 1 + 보류 1. 결과/오류 미러/요약/Manifest 대조 일치 |

미완료 텍스트와 잘못된 토큰이 함께 오는 조합도 추가로 확인했다. invalid_response로 변환할 때 기존 partial_answer가 사라지지 않도록 보완하고 해당 조합 테스트를 추가했다.

현재 최종 결과는 **기존 213개 + Generation 72개 = 285개 통과**다. 수정 후 재검토 및 장애 주입 범위에서 추가 미해결 충돌이나 조용한 결과 제외는 발견하지 않았다. 디스크 장애로 상태 저장 자체가 불가능한 경우에는 마지막 스냅샷이 뒤처질 수 있음을 문서화했고, 원본 결과 확인을 요구하며 완료로 처리하지 않는다.

## Retrieval 변경 여부

`git diff HEAD --name-only`의 기존 추적 파일 변경은 `.gitignore`, `src/rag/generator.py` 두 개뿐이다. Generator는 기존에 docstring만 있던 모듈이다. 나머지 추가 파일은 Generation 전용 코드·설정·스키마·테스트·문서·키 예시다.

다음 경로의 추적 파일은 기반 커밋과 차이가 없다.

- `src/retrieval`, `src/indexing`, `src/chunking`, `src/evaluation`, `src/common`
- 기존 Experiment Runner·config_validator·contracts·artifact_writer와 `run_experiment.py`
- `src/rag/context_builder.py`, `src/rag/rag_pipeline.py`
- 기존 YAML과 Retrieval JSON Schema, 기존 테스트
- `data`, `experiments`, `indexes`, `docs/shared_experiment_comparison.md`

새 Generation 설정은 별도 로더와 스키마를 사용한다. 기존 Retrieval 실행에 Generation을 강제로 연결하지 않았다. 테스트 산출물은 pytest 임시 폴더를 사용했고, 기존 완료 실험 결과를 덮어쓰지 않았다.

## 재현 명령과 한계

```powershell
.\.venv-embedding\Scripts\python.exe -m pytest tests -q
.\.venv-embedding\Scripts\python.exe -m pytest tests/test_generation.py -q
git diff --check
```

실제 과금 API 호출은 없으며 SDK 테스트는 httpx.MockTransport와 가짜 모델·키만 사용한다. 모델별 옵션 허용 목록은 자동 지원 여부 조회가 아니라 선정 모델 명세를 확인한 설정이다. API 연결·선정 모델 옵션 호환성·정식 Prompt·200문항 품질·타 담당자 모듈 전체 연동은 아직 검증하지 않았다.
