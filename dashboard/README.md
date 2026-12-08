# YouthAsk 실험 결과 대시보드

기존 Runner가 저장한 한 실험의 결과를 읽는 Streamlit 화면입니다. 실험 실행·정답 판정·공식 점수 계산·원본 파일 변경은 하지 않습니다.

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

1. `실험 개요`: 결과 요약과 미성공·오류 질문으로 이동하는 버튼을 먼저 표시합니다. 근거 청크 Hit, 정책 문서 Hit, 청크 MRR의 품질 카드 세 개와 평가 지점별 성공률·질문별 실제 검색 시간 그래프를 제공합니다. 평균·p95는 시간 그래프와 함께 확인합니다.
2. `전체 지표`: 문서·청크별 Hit@1·3·5와 MRR 카드, 성공 질문 수, Hit·MRR 그래프와 전체 지표표를 제공합니다.
3. `질문별 분석`: 전체·근거 성공·근거 미성공·실행 오류 필터와 질문 내용·ID 검색을 제공합니다. 기본 표는 질문·검색 결과·검색 시간 세 열이며, `상세 지표·ID 표시`로 개별 Hit·RR·순위·처리 상태·질문 ID를 펼칩니다. 질문 상세에서는 원본 검색 순위와 문서·청크 ID를 확인합니다. 본문과 정답 목록이 제공되지 않으면 이를 추정하지 않습니다.
4. `실험 설정`: 기존 실험 ID·상태·저장 및 조회 시각·적용 설정·정상 처리와 오류 현황·ms 시간값과 출처를 모두 유지합니다.
5. `지표 안내`: 테스트 범위와 지표 뜻, 워밍업·표본 크기 등 해석 시 주의점, 실험 비교·후보 선정 기준을 유지합니다.

기본 Hit 평가 지점은 5이며, 없으면 실제 평가 지점 중 가장 큰 k를 사용합니다. 개요·질문별 분석 상단에서 `검색 결과 수` 안내 바로 옆의 버튼으로 Hit를 선택합니다. 선택은 개요의 Hit 카드·요약과 질문별 필터에 적용하며 화면을 이동해도 유지합니다. 개요 그래프는 선택한 k의 막대를 강조하고, 전체 지표는 모든 평가 지점을 계속 보여줍니다. MRR 범위는 별도로 검증하고 Hit 선택으로 변경하지 않습니다. 이 안내는 개요의 MRR 카드 안에 표시합니다. 긴 ID·설정 표는 첫 화면에서 분리했습니다. 그래프는 수치를 직접 표시하며 문서는 민트색, 청크는 라벤더색으로 구분합니다.

질문별 Hit 집계가 요약과 일치할 때만 성공 질문 수를 표시합니다. 실험 ID, 질문 수·중복, 점수 범위, 오류 수, 평가 지점의 불일치는 오류로 안내합니다. MRR의 @k는 저장된 검색 설정과 실제 검색 기록을 함께 확인한 경우에만 표시합니다. MRR을 다른 k로 재계산하지 않습니다.

검색 기록에서 정상 처리로 남았지만 Top-k가 부족한 질문은 공식 오류 수와 별도로 안내합니다. 첫 질문 워밍업은 현재 Runner가 분리 기록하지 않으므로 원인을 단정하거나 느린 기록을 제외하지 않습니다. 질문별 시간 기록이 없으면 분포를 만들지 않고 공식 요약만 표시합니다. 표시 자릿수는 비율·시간은 소수점 첫째 자리, MRR·유사도 점수는 소수점 둘째 자리입니다. 카드·그래프·툴팁·표에 동일하게 적용하며 저장된 원본값은 변경하지 않습니다. 1초 이상이면 초로 환산하고, `실험 설정`에서는 ms 단위 값도 확인할 수 있습니다. 공식 상태 `PARTIAL_SUCCESS`는 부분 실패로 표시하고 후보 선정 보류를 안내합니다.

이번 버전의 범위는 단일 결과 조회와 저장된 질문·검색 기록 확인입니다. 비교 그룹·입력 SHA256 대조, 반복 실행 중앙값, 후보 자동 순위, 원문·정답 대조를 포함한 원인 분석, 웹 배포는 후속 단계입니다.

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
