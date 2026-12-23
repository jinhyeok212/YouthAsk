# YouthAsk 실험 결과 대시보드

기존 Runner가 저장한 한 실험의 결과를 읽는 Streamlit 화면입니다. 실험 실행·정답 판정·공식 점수 계산·원본 파일 변경은 하지 않습니다.

사이드바의 `Retrieval` / `Generation`으로 검색 분석과 생성 답변 분석을 전환합니다. Generation은 [개발용 잠정 규격](../docs/generation_dashboard_data_contract.md)을 사용하며, 기본 예시는 가상 정책 질문 10개 × K01/K02 두 조건의 **Mock 20건**입니다. 실제 LLM 성능·시간·토큰으로 해석하지 않습니다.

## Generation 개발 화면

기존 의존성만 사용합니다. 저장소 루트에서 아래 명령으로 Mock 화면을 바로 실행합니다.

```powershell
& .\dashboard\.venv\Scripts\python.exe -m streamlit run dashboard/app.py --server.fileWatcherType none -- --view generation
```

합의된 동일 규격의 실제 결과 또는 다른 Mock 폴더는 경로를 지정해 연결합니다. 파일 형식이 다르면 규격 합의·변환이 필요합니다.

```powershell
& .\dashboard\.venv\Scripts\python.exe -m streamlit run dashboard/app.py --server.fileWatcherType none -- --view generation --generation-results "생성 결과 루트"
```

환경 변수 `YOUTHASK_GENERATION_RESULTS_DIR`도 사용할 수 있습니다. 지정 경로에 데이터가 없거나 검증에 실패하면 안내하며 기본 Mock으로 몰래 대체하지 않습니다. 실험 선택이나 목록 새로고침 시 파일을 다시 읽습니다.

이 PC에서 Streamlit의 모듈 파일 경로 감시 중 첫 화면 전송이 지연되는 것을 확인해, 위 미리보기 명령은 파일 변경 감시를 끕니다. 코드 수정 시 서버를 다시 실행합니다. 결과 파일 조회·실험 목록 새로고침 기능은 유지됩니다. 자동 코드 감시가 필요한 다른 개발 환경에서는 해당 옵션을 생략할 수 있습니다.

- `전체 요약`: 지표별 평가 완료 분모, 생성/평가/보류 상태, 평균 생성 시간·토큰
- `실험 비교`: 고정 설정·질문·정답·검색 Top-5를 확인하고 공통 평가 질문의 품질·시간·토큰 비교
- `답변 상세`: 참고 정답, K01/K02 답변, 지표별 상태·평가 사유, 필수 사실, 실제 전달 근거
- `실패 분석`: 기록된 누락·잘못된 사실·근거 없는 주장·생성/평가 오류와 조건별 변화 조회

점수 조회 기준은 탐색용이며 공식 합격선이 아닙니다. 환각 유형은 평가 결과에 기록된 값을 표시하며 대시보드가 평가를 새로 수행하지 않습니다. 평가 완료 0점은 평균에 포함하고, 미평가·평가 실패·미기록 토큰은 null로 구분합니다. K01/K02는 지표마다 양쪽 평가가 완료된 같은 질문만 비교합니다.

개요와 비교 화면에는 평균의 집계 대상이 달라질 수 있음을 안내합니다. 문제 있는 답변은 기록된 사유를 먼저 보여주고, 평가 완료된 누락 사실이 있으면 목록을 자동으로 펼칩니다. 정상 답변·미평가는 접힌 상태를 유지합니다. 정수 필드에 소수·문자열 등이 들어오면 필드명을 안내하고 해당 실험만 연결을 보류합니다.

Mock을 별도 새 폴더에 다시 생성하려면 `python scripts/create_generation_mock.py --output <새 폴더>`를 사용합니다. 기존 Mock 폴더와 실제 실험 결과를 덮어쓰지 않습니다.

```powershell
& .\dashboard\.venv\Scripts\python.exe -m pytest tests/test_dashboard.py tests/test_generation_dashboard.py -q
```

## 실행

저장소 루트에서 실행합니다. Python 3.11 이상의 독립 환경이 필요합니다. 현재 검증 환경은 Python 3.12.5, Streamlit 1.66.1, Plotly 6.9.0, Pandas 3.0.1입니다.

```powershell
python -m venv dashboard/.venv
& .\dashboard\.venv\Scripts\python.exe -m pip install -r dashboard/requirements.txt
& .\dashboard\.venv\Scripts\python.exe -m streamlit run dashboard/app.py -- --results "실험 결과 폴더"
```

필수 입력은 `experiment_manifest.json`, `metrics_summary.json`입니다. `resolved_config.json`, `metrics_by_query.jsonl`, `retrieval_results.jsonl`도 같은 결과 폴더에 연결하면 적용 설정, 성공 질문 수, MRR 범위를 확인할 수 있습니다. 누락된 지표·설정은 0으로 대체하지 않습니다. 오래된 `evaluation/document_summary.json` 구조는 이 화면에서 자동 변환하지 않습니다.

결과를 바꾸려면 실행 명령의 `--results` 경로를 변경합니다. 첫 버전에는 실험 선택, 별도 새로고침 버튼, 자동 갱신을 넣지 않습니다.

## 소규모 실제 실행 연결

Runner 실행 환경에서 먼저 [소규모 테스트 안내](../docs/smoke_test_guide.md)를 따라 실행합니다.

```powershell
python scripts/run_smoke.py --question-count 8 --device cpu
```

출력된 `verification.json`의 `status=PASS`와 `runner_status=SUCCESS`를 확인한 뒤, 그 보고서의 `output_dir`을 연결합니다.

```powershell
& .\dashboard\.venv\Scripts\python.exe -m streamlit run dashboard/app.py -- --results "smoke_checks/<run_id>/results/<run_id>" --smoke-test
```

`--smoke-test`는 실제 소규모 연동 점검임을 표시합니다. 합성 점수를 생성하는 옵션이 아닙니다. 소규모 표본은 검색 후보 문서도 줄어 있으므로 전체 데이터와 성능을 직접 비교하지 않습니다.

## 화면과 검증

공식 문서·UI 사례 101개를 검토한 [레퍼런스와 적용 판단](REFERENCE_REVIEW.md)에 따라 결과 → 사례 → 설정 순서로 구성합니다. 사이드바에서 목적별 화면을 이동합니다.

2026-11-12 디자인 보완은 사용자가 제공한 UI 이미지 3개의 밝은 배경·둥근 카드·좁은 메뉴·포인트 색상을 참고했습니다. 핵심 청크 성공률은 라벤더 카드로 강조하며, 나머지는 흰 카드와 작은 아이콘으로 구분합니다. 스타일은 `styles.css`에서 관리합니다. 기존 평가 지표와 차트 종류·질문 기록은 유지하고, 이미지의 예시 수치나 추이 그래프는 추가하지 않았습니다.

상단에는 화면 제목·상태·정상 처리 수와 실행 오류 수를 표시합니다. 제목 옆 `실험 정보 보기` 버튼을 누르면 긴 실험 ID, 문서·청크 수, 저장 시각과 테스트 범위 설명을 확인할 수 있습니다. 좁은 화면에서는 버튼이 다음 줄로 내려갑니다. 주요 카드와 행 사이 간격은 24px, 개요의 두 그래프 사이 간격은 40px로 구분합니다.

1. `실험 개요`: 결과 요약과 미성공·오류 질문으로 이동하는 버튼을 먼저 표시합니다. 근거 청크 Hit, 정책 문서 Hit, 청크 MRR의 품질 카드 세 개와 실패·확인 유형별 질문 수를 표시합니다. 평가 지점별 성공률·질문별 실제 검색 시간 그래프와 평균·p95를 제공합니다.
2. `전체 지표`: 문서·청크별 Hit@1·3·5와 MRR 카드, 성공 질문 수, Hit·MRR 그래프와 전체 지표표를 제공합니다.
3. `질문별 분석`: 검색 결과·실패 유형·필수 사실 누락 필터와 질문 내용·ID 검색을 제공합니다. 기본 표는 질문·검색 결과·실패/확인 유형·검색 시간 네 열이며, `상세 지표·ID 표시`로 개별 Hit·RR·순위·처리 상태·질문 ID를 펼칩니다. 질문 상세에서는 판정 이유와 다음 확인 항목을 먼저 안내하고, 참고 정답·정답 정책·정답 청크와 실제 검색된 청크를 나란히 비교합니다. 저장된 필수 사실의 포함·누락과 원문 인용을 확인할 수 있으며, 점수·전체 순위·ID는 별도로 펼쳐봅니다.
4. `실험 설정`: 기존 실험 ID·상태·저장 및 조회 시각·적용 설정·정상 처리와 오류 현황·ms 시간값과 출처를 모두 유지합니다.
5. `지표 안내`: 테스트 범위와 지표 뜻, 워밍업·표본 크기 등 해석 시 주의점, 실험 비교·후보 선정 기준을 유지합니다.

기본 Hit 평가 지점은 5이며, 없으면 실제 평가 지점 중 가장 큰 k를 사용합니다. 개요·질문별 분석 상단에서 `검색 결과 수` 안내 바로 옆의 버튼으로 Hit를 선택합니다. 선택은 개요의 Hit 카드·요약과 질문별 필터에 적용하며 화면을 이동해도 유지합니다. 개요 그래프는 선택한 k의 막대를 강조하고, 전체 지표는 모든 평가 지점을 계속 보여줍니다. MRR 범위는 별도로 검증하고 Hit 선택으로 변경하지 않습니다. 이 안내는 개요의 MRR 카드 안에 표시합니다. 긴 ID·설정 표는 첫 화면에서 분리했습니다. 그래프는 수치를 직접 표시하며 문서는 민트색, 청크는 라벤더색으로 구분합니다.

질문별 Hit 집계가 요약과 일치할 때만 성공 질문 수를 표시합니다. 실험 ID, 질문 수·중복, 점수 범위, 오류 수, 평가 지점의 불일치는 오류로 안내합니다. MRR의 @k는 저장된 검색 설정과 실제 검색 기록을 함께 확인한 경우에만 표시합니다. MRR을 다른 k로 재계산하지 않습니다.

검색 기록에서 정상 처리로 남았지만 Top-k가 부족한 질문은 공식 오류 수와 별도로 안내합니다. 첫 질문 워밍업은 현재 Runner가 분리 기록하지 않으므로 원인을 단정하거나 느린 기록을 제외하지 않습니다. 질문별 시간 기록이 없으면 분포를 만들지 않고 공식 요약만 표시합니다. 표시 자릿수는 비율·시간은 소수점 첫째 자리, MRR·유사도 점수는 소수점 둘째 자리입니다. 카드·그래프·툴팁·표에 동일하게 적용하며 저장된 원본값은 변경하지 않습니다. 1초 이상이면 초로 환산하고, `실험 설정`에서는 ms 단위 값도 확인할 수 있습니다. 공식 상태 `PARTIAL_SUCCESS`는 부분 실패로 표시하고 후보 선정 보류를 안내합니다.

이번 버전의 범위는 단일 결과 조회, 질문별 정답·근거 대조와 관찰 가능한 실패 유형 확인입니다. 실험 간 비교 그룹 판정, 반복 실행 중앙값, 후보 자동 순위, 기술적 실패 원인의 자동 확정, 웹 배포는 후속 단계입니다.

## 정답·근거·실패 유형 연결

`질문별 분석`에 진입하면 적용 설정에 기록된 아래 파일을 읽기 전용으로 연결합니다. 연결·검증은 `evidence.py`, 상세 화면은 `query_details.py`에서 관리합니다.

| 원본 파일 | 표시 내용 |
| --- | --- |
| `evaluation.questions_path` | 질문 원문·참고 정답·검수 기록 |
| `evaluation.document_qrels_path` | 질문별 정답 정책 목록(다중 정답 포함) |
| `evaluation.chunk_qrels_path` | 해당 청킹 조건의 정답 청크·저장된 근거 인용 |
| `dataset.document_path` | 정책명·출처 URL |
| `chunking.chunk_path` | 정답 및 검색된 청크 본문 |
| `evaluation.context_metrics.required_facts_path` | 필수 사실과 저장된 원문 인용·검수 정보 |

다른 팀원 PC의 절대 경로는 `/data/` 또는 `/smoke_checks/` 뒤의 동일한 저장소 경로로 연결합니다. 파일명만으로 다른 버전의 데이터를 검색하지 않습니다. Manifest에 원본 SHA256이 있으면 대조하며, LF/CRLF 줄바꿈 변환만으로 기록된 해시와 정확히 일치하는 경우는 연결 상태에 이를 명시합니다. 파일을 수정하지 않습니다. 내용이 다른 파일, 질문 원문·정답 순위가 불일치하는 매핑, 청킹 버전이 다른 청크는 해당 연결을 보류합니다. 원본 해시가 없는 자료는 연결 상태에 `원본 해시 미기록 · ID 대조`로 표시합니다.

실패 해석은 저장된 질문별 Hit와 첫 정답 순위로 `정답 정책 미검색`, `정책은 찾았지만 근거 미검색`, `정답 근거 낮은 순위`, `실행 오류`를 구분합니다. 현재 선택한 Hit@k의 해석과 공식 `failure_type`(실제 평가 지점 중 최대 k 기준)을 구분해서 표시합니다. 낮은 순위는 검색 성공일 수 있으며, 이 분류만으로 모델·청킹 등의 기술적 원인을 확정하지 않습니다.

필수 사실의 포함·누락은 `required_fact_ids`, `supported_fact_ids`, `missing_fact_ids`와 `context_recall_status`를 사용합니다. 저장된 `context_k`를 유지하고 Hit 선택으로 재계산하지 않습니다. 미평가·검수 대기·불일치 자료를 누락이나 0점으로 바꾸지 않습니다. 본문의 노란 강조는 원문에 실제 포함된 인용만 표시하며, 참고 정답과 서비스 생성 답변을 구분합니다. 원본이 없거나 확인할 수 없으면 연결 상태와 확인 불가 안내를 표시하고 공식 점수는 유지합니다.

## 2026-11-03 실제 연동 검증

검수된 질문 8개, 문서 9개, 청크 67개로 KURE-v1 검색·평가를 실행했습니다. 첫 실행은 인덱스 생성 후 검색용 모델을 다시 로딩하는 단계에서 프로세스가 종료되어, 새 실행 ID `dashboard_smoke_20261103_reuse_01`로 저장된 인덱스를 재사용했습니다. 최초 종료 원인은 확정하지 않았습니다. 재시도는 Runner `SUCCESS`, 실행 오류 0건이며 원본·표본 해시와 인덱스 ID·개수 검증도 통과했습니다.

이 컴퓨터에서 검증한 결과를 여는 명령:

```powershell
& .\dashboard\.venv\Scripts\python.exe -m streamlit run dashboard/app.py -- --results "smoke_checks/dashboard_smoke_20261103_network_01/results/dashboard_smoke_20261103_reuse_01" --smoke-test
```

원본·인덱스 검증 보고서는 `smoke_checks/dashboard_smoke_20261103_network_01/verification.json`, 실제 카드·그래프 연동 검증은 같은 폴더의 `dashboard_verification.json`에 있습니다. 이 로컬 결과·모델·인덱스·가상환경은 Git에서 제외합니다. 팀원은 본인 결과 폴더를 연결해야 합니다.

공식 Runner의 평가·검색·점수 계산 코드는 변경하지 않았습니다. 검증 도구에만 기존 인덱스 재사용을 명시적으로 허용하는 옵션을 추가했습니다. 원본 점수·전체 정보 보존, 표시 자릿수, Hit 선택, 질문 검색·이동, 느린 첫 질문 보존을 테스트합니다. 데스크톱·모바일 브라우저에서도 확인합니다.

테스트 실행:

```powershell
& .\dashboard\.venv\Scripts\python.exe -m pip install pytest
& .\dashboard\.venv\Scripts\python.exe -m pytest tests/test_dashboard.py -q
```
