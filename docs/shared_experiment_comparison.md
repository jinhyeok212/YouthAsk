# 공용 실험 비교표

담당: 진혁. 계획 주차는 제외하고 실제 실행을 기준으로 관리한다.
동일 설정 재실행은 마지막 `_vN` 숫자만 증가시키고, 실제 실행마다 새 행을 추가한다. 기존 완료 실행 이름은 보존한다.

최신 반복 검증: 3개 모델·10개 조건의 신규 50회가 완료됐다. 별도 보고서와 비교 CSV는 요청에 따라 삭제했으며, 실행별 원본 결과·설정과 아래 공용 기록은 보존한다.

현재 Context 설정의 다음 실행 ID: **`exp_full_kure_200_context_v7`** (마지막 완료: `exp_full_kure_200_context_v6`).

## 1. 실험 계획·실행 목록 — 진혁

| 계획 ID | 실제 실행 ID | 모델 | 청킹 방식/크기/겹침 | 반복 번호 | 실행 상태 | 설정·입력·결과 링크 |
| --- | --- | --- | --- | --- | --- | --- |
| B01 | exp_full_kure_200_v1 | KURE-v1 | section / 800 / 120 | 1 | 완료 — SUCCESS | [최초 실행 기입안](baseline_200_comparison_entry.md) / [결과](../experiments/exp_full_kure_200_v1/experiment_manifest.json) |
| B01 | exp_full_kure_200_context_v1 | KURE-v1 | section / 800 / 120 | 2 — Context 평가 활성화 | 완료 — SUCCESS | [추가 실행 기입안](context_eval_200_v1_comparison_entry.md) / [결과](../experiments/exp_full_kure_200_context_v1/experiment_manifest.json) |
| C01 | exp_full_kure_200_fixed_800_ov120_v1 | KURE-v1 | fixed / 800 / 120 | 1 | 완료 — SUCCESS | [설정](../configs/experiments/exp_full_kure_200_fixed_800_ov120_v1.yaml) / [결과](../experiments/exp_full_kure_200_fixed_800_ov120_v1/experiment_manifest.json) |
| C02 | exp_full_kure_200_section_500_ov120_v1 | KURE-v1 | section / 500 / 120 | 1 | 완료 — SUCCESS | [설정](../configs/experiments/exp_full_kure_200_section_500_ov120_v1.yaml) / [결과](../experiments/exp_full_kure_200_section_500_ov120_v1/experiment_manifest.json) |
| C03 | exp_full_kure_200_section_800_ov0_v1 | KURE-v1 | section / 800 / 0 | 1 | 완료 — SUCCESS | [설정](../configs/experiments/exp_full_kure_200_section_800_ov0_v1.yaml) / [결과](../experiments/exp_full_kure_200_section_800_ov0_v1/experiment_manifest.json) |
| M01 | exp_full_kure_200_fixed_800_ov120_v2 | KURE-v1 | fixed / 800 / 120 | 2 | 완료 — SUCCESS | [설정](../configs/experiments/exp_full_kure_200_fixed_800_ov120_v2.yaml) / [결과](../experiments/exp_full_kure_200_fixed_800_ov120_v2/experiment_manifest.json) |

두 번째 행은 첫 번째 행과 별개의 실제 실행이다. 검색 설정은 동일하며 Context 평가를 활성화했다. 두 실행 모두 2026-11-17에 완료했다. 임의의 v2 별칭으로 이미 완료된 실행을 재명명하지 않는다.

## 2. 비교 가능 여부 — 진혁·관련 담당자

| 비교 대상 | 기준 실제 실행 ID | 후보 실제 실행 ID | 변경 변수 | 품질 비교 가능 여부 | 시간 비교 가능 여부 | 조건 차이·제약 |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline 재실행 확인 | exp_full_kure_200_v1 | exp_full_kure_200_context_v1 | Context 평가 활성화 | 문서·청크 Hit/MRR 직접 비교 가능. Context는 원본 미평가로 증감 비교 불가 | 제한적 비교 가능 | 전체200문항 Top-5 순위 동일. Context Recall은197문항 부분 평가. 별도 워밍업 없음 |
| C01 청킹 비교 | exp_full_kure_200_context_v1 | exp_full_kure_200_fixed_800_ov120_v1 | 청킹 fixed/800/120  | 문서 지표 직접 비교; 청크·Precision은 공통 사실 기준 보조 Baseline 참조 | 제한적 | 동일 모델·질문·207 Gold 연결·691 사실. Recall197/200. 헤더 구성 차이 포함 |
| C02 청킹 비교 | exp_full_kure_200_context_v1 | exp_full_kure_200_section_500_ov120_v1 | 청킹 section/500/120  | 문서 지표 직접 비교; 청크·Precision은 공통 사실 기준 보조 Baseline 참조 | 제한적 | 동일 모델·질문·207 Gold 연결·691 사실. Recall197/200. 헤더 구성 차이 포함 |
| C03 청킹 비교 | exp_full_kure_200_context_v1 | exp_full_kure_200_section_800_ov0_v1 | 청킹 section/800/0  | 문서 지표 직접 비교; 청크·Precision은 공통 사실 기준 보조 Baseline 참조 | 제한적 | 동일 모델·질문·207 Gold 연결·691 사실. Recall197/200. 헤더 구성 차이 포함 |
| M01 청킹 비교 | exp_full_kure_200_context_v1 | exp_full_kure_200_fixed_800_ov120_v2 | 청킹 fixed/800/120 선택 조건 재실행 | 문서 지표 직접 비교; 청크·Precision은 공통 사실 기준 보조 Baseline 참조 | 제한적 | 동일 모델·질문·207 Gold 연결·691 사실. Recall197/200. 헤더 구성 차이 포함 |

청킹3조건과 선택 조건 확인 실행을 추가했다. 모델 비교는 이후 진행한다.

## 3-1. 문서 검색 품질 — 예지

| 실제 실행 ID | 평가셋 | N | Hit@1 | Hit@3 | Hit@5 | Hit@5 성공 수/N | MRR@5 | 실행 오류 수 | 결과·실패 사례 링크 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| exp_full_kure_200_v1 | eval_200_v1 | 200 | 0.900 | 0.955 | 0.960 | 192/200 | 0.925417 | 0 | [요약](../experiments/exp_full_kure_200_v1/metrics_summary.json) / [실패](../experiments/exp_full_kure_200_v1/failure_cases.csv) |
| exp_full_kure_200_context_v1 | eval_200_v1 | 200 | 0.900 | 0.955 | 0.960 | 192/200 | 0.925417 | 0 | [요약](../experiments/exp_full_kure_200_context_v1/metrics_summary.json) / [실패](../experiments/exp_full_kure_200_context_v1/failure_cases.csv) |
| exp_full_kure_200_fixed_800_ov120_v1 | eval_200_v1 | 200 | 0.895 | 0.955 | 0.965 | 193/200 | 0.923667 | 0 | [요약](../experiments/exp_full_kure_200_fixed_800_ov120_v1/metrics_summary.json) / [실패](../experiments/exp_full_kure_200_fixed_800_ov120_v1/failure_cases.csv) |
| exp_full_kure_200_section_500_ov120_v1 | eval_200_v1 | 200 | 0.905 | 0.955 | 0.960 | 192/200 | 0.927917 | 0 | [요약](../experiments/exp_full_kure_200_section_500_ov120_v1/metrics_summary.json) / [실패](../experiments/exp_full_kure_200_section_500_ov120_v1/failure_cases.csv) |
| exp_full_kure_200_section_800_ov0_v1 | eval_200_v1 | 200 | 0.900 | 0.955 | 0.960 | 192/200 | 0.925417 | 0 | [요약](../experiments/exp_full_kure_200_section_800_ov0_v1/metrics_summary.json) / [실패](../experiments/exp_full_kure_200_section_800_ov0_v1/failure_cases.csv) |
| exp_full_kure_200_fixed_800_ov120_v2 | eval_200_v1 | 200 | 0.895 | 0.955 | 0.965 | 193/200 | 0.923667 | 0 | [요약](../experiments/exp_full_kure_200_fixed_800_ov120_v2/metrics_summary.json) / [실패](../experiments/exp_full_kure_200_fixed_800_ov120_v2/failure_cases.csv) |

## 3-2. 청크 검색 품질 — 예지·상준

청크 qrels는 두 실행 모두 동일한211개 query-document-chunk-relevance 매핑이며, 두 번째 입력에 Context 검수 메타데이터만 추가했다. 청킹 버전은 section_heading_800_ov120_v1이다.

| 실제 실행 ID | N | Hit@1 | Hit@3 | Hit@5 | Hit@5 성공 수/N | MRR@5 | 결과 링크 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| exp_full_kure_200_v1 | 200 | 0.690 | 0.820 | 0.885 | 177/200 | 0.763667 | [질문별 결과](../experiments/exp_full_kure_200_v1/metrics_by_query.jsonl) |
| exp_full_kure_200_context_v1 | 200 | 0.690 | 0.820 | 0.885 | 177/200 | 0.763667 | [질문별 결과](../experiments/exp_full_kure_200_context_v1/metrics_by_query.jsonl) |
| exp_full_kure_200_fixed_800_ov120_v1 | 200 | 0.820 | 0.910 | 0.930 | 186/200 | 0.864833 | [질문별 결과](../experiments/exp_full_kure_200_fixed_800_ov120_v1/metrics_by_query.jsonl) |
| exp_full_kure_200_section_500_ov120_v1 | 200 | 0.690 | 0.810 | 0.870 | 174/200 | 0.759583 | [질문별 결과](../experiments/exp_full_kure_200_section_500_ov120_v1/metrics_by_query.jsonl) |
| exp_full_kure_200_section_800_ov0_v1 | 200 | 0.690 | 0.815 | 0.880 | 176/200 | 0.761750 | [질문별 결과](../experiments/exp_full_kure_200_section_800_ov0_v1/metrics_by_query.jsonl) |
| exp_full_kure_200_fixed_800_ov120_v2 | 200 | 0.820 | 0.910 | 0.930 | 186/200 | 0.864833 | [질문별 결과](../experiments/exp_full_kure_200_fixed_800_ov120_v2/metrics_by_query.jsonl) |

## 3-3. 검색 근거 품질 — 예지·종선·상준

| 실제 실행 ID | Context Precision@5 | Precision 평가 질문 수/N | Context Recall@5 | Recall 평가 질문 수/N | 평가 버전·검수 입력 | 미평가 사유 |
| --- | --- | --- | --- | --- | --- | --- |
| exp_full_kure_200_v1 | 미평가 | 0/200 | 미평가 | 0/200 | Context 비활성 | 최초 실행에서 미산출 |
| exp_full_kure_200_context_v1 | 0.762000 | 200/200 | 0.883249 **부분 평가** | **197/200** | [context_eval_200_v1](../data/evaluation/eval_200_v1/context_eval_200_v1/preparation_manifest.json) | 원문 인원 모순0021, 문구 절단0025·0120 |
| exp_full_kure_200_fixed_800_ov120_v1 | 0.860417 | 200/200 | 0.914842 **부분 평가** | **197/200** | context_eval_200_v1 공통 사실·조건별 매핑 | 동일한 원문 문제3문항 |
| exp_full_kure_200_section_500_ov120_v1 | 0.757917 | 200/200 | 0.859137 **부분 평가** | **197/200** | context_eval_200_v1 공통 사실·조건별 매핑 | 동일한 원문 문제3문항 |
| exp_full_kure_200_section_800_ov0_v1 | 0.760083 | 200/200 | 0.878173 **부분 평가** | **197/200** | context_eval_200_v1 공통 사실·조건별 매핑 | 동일한 원문 문제3문항 |
| exp_full_kure_200_fixed_800_ov120_v2 | 0.860417 | 200/200 | 0.914842 **부분 평가** | **197/200** | context_eval_200_v1 공통 사실·조건별 매핑 | 동일한 원문 문제3문항 |

미평가3문항을0점으로 바꾸거나197문항 평균을전체200문항의완료지표로 표시하지 않는다. [보류3건 검수표](../experiments/context_comparison_eval_200_v1/recall_pending_review.csv).

## 4-1. 인덱스 생성·용량 — 찬진·상준

| 실제 실행 ID | 청크 수 | Index 레코드 수 | Index 생성 시간(초) | 용량(MiB) | Index 재사용 | 최초 생성 실행 ID | 근거 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| exp_full_kure_200_v1 | 25,829 | 25,829 | 249.3048 | 332.3969 — 최초 실행 후 측정 | 아니오 | exp_full_kure_200_v1 | [Manifest](../experiments/exp_full_kure_200_v1/experiment_manifest.json) |
| exp_full_kure_200_context_v1 | 25,829 | 25,829 | 재사용 | — 별도 재측정 안 함 | 예 | exp_full_kure_200_v1 | [Manifest](../experiments/exp_full_kure_200_context_v1/experiment_manifest.json) |
| exp_full_kure_200_fixed_800_ov120_v1 | 3,462 | 3,462 | 123.0483 | 65.2372 — 이번 측정 | 아니오 | exp_full_kure_200_fixed_800_ov120_v1 | [Manifest](../experiments/exp_full_kure_200_fixed_800_ov120_v1/experiment_manifest.json) |
| exp_full_kure_200_section_500_ov120_v1 | 26,059 | 26,059 | 236.0709 | 332.6118 — 이번 측정 | 아니오 | exp_full_kure_200_section_500_ov120_v1 | [Manifest](../experiments/exp_full_kure_200_section_500_ov120_v1/experiment_manifest.json) |
| exp_full_kure_200_section_800_ov0_v1 | 25,825 | 25,825 | 256.9587 | 331.9217 — 이번 측정 | 아니오 | exp_full_kure_200_section_800_ov0_v1 | [Manifest](../experiments/exp_full_kure_200_section_800_ov0_v1/experiment_manifest.json) |
| exp_full_kure_200_fixed_800_ov120_v2 | 3,462 | 3,462 | 재사용 | 65.2372 — 이번 측정 | 예 | exp_full_kure_200_fixed_800_ov120_v1 | [Manifest](../experiments/exp_full_kure_200_fixed_800_ov120_v2/experiment_manifest.json) |

같은 Index를 재사용했다. 이전 용량 측정값을 새로 측정한 값처럼 기록하지 않는다.

## 4-2. 검색 시간 — 실행별 원본

**작성 현수**

- 전체 요약

  측정 범위는 **질문 임베딩 시작부터 Vector DB 검색 응답 반환 완료까지**다. 기록된 CPU 반복 실행 15건은 평가 전 5문항을 별도로 워밍업한 후 전체 평가 질문 200개를 다시 측정했다. 검색 후 평가 지표 계산 시간은 제외했다. 15건 모두 기존 3,462개 레코드의 Index를 재사용했으며 질문별 실행 오류는 0건이었다.

| 실제 실행 ID | 측정 질문 수 | 워밍업 조건 | 검색 평균(ms) | 검색 p95(ms) | 검색 최대(ms) | 실제 device·장비 | 환경·질문별 시간 링크 |
| --- | ---: | --- | ---: | ---: | ---: | --- | --- |
| exp_full_kure_200_v1 | 200 | 별도 워밍업 없음 | 23.5478 | 30.1256 | 60.4364 | RTX4060 / CUDA | [환경](../experiments/exp_full_kure_200_v1/environment.json) / [질문별 시간](../experiments/exp_full_kure_200_v1/retrieval_results.jsonl) |
| exp_full_kure_200_context_v1 | 200 | 별도 워밍업 없음 | 25.3207 | 29.9328 | 149.9605 | RTX4060 / CUDA | [환경](../experiments/exp_full_kure_200_context_v1/environment.json) / [질문별 시간](../experiments/exp_full_kure_200_context_v1/retrieval_results.jsonl) |
| exp_full_kure_200_fixed_800_ov120_v1 | 200 | 별도 워밍업 없음 | 16.3344 | 19.4267 | 41.3765 | RTX4060 / CUDA | [환경](../experiments/exp_full_kure_200_fixed_800_ov120_v1/environment.json) / [질문별 시간](../experiments/exp_full_kure_200_fixed_800_ov120_v1/retrieval_results.jsonl) |
| exp_full_kure_200_section_500_ov120_v1 | 200 | 별도 워밍업 없음 | 24.3752 | 29.0869 | 48.5228 | RTX4060 / CUDA | [환경](../experiments/exp_full_kure_200_section_500_ov120_v1/environment.json) / [질문별 시간](../experiments/exp_full_kure_200_section_500_ov120_v1/retrieval_results.jsonl) |
| exp_full_kure_200_section_800_ov0_v1 | 200 | 별도 워밍업 없음 | 19.6991 | 26.3949 | 33.4653 | RTX4060 / CUDA | [환경](../experiments/exp_full_kure_200_section_800_ov0_v1/environment.json) / [질문별 시간](../experiments/exp_full_kure_200_section_800_ov0_v1/retrieval_results.jsonl) |
| exp_full_kure_200_fixed_800_ov120_v2 | 200 | 별도 워밍업 없음 | 16.1796 | 17.0281 | 132.7094 | RTX4060 / CUDA | [환경](../experiments/exp_full_kure_200_fixed_800_ov120_v2/environment.json) / [질문별 시간](../experiments/exp_full_kure_200_fixed_800_ov120_v2/retrieval_results.jsonl) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1 | 200 | 별도 워밍업 없음 | 14.8872 | 21.3059 | 29.4710 | RTX4060 / CUDA | [환경](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1/environment.json) / [질문별 시간](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1/retrieval_results.jsonl) |
| exp_full_kure_v3_200_fixed_800_ov120_v1 | 200 | 별도 워밍업 없음 | 37.3352 | 33.3672 | 1312.4923 | RTX4060 / CUDA | [환경](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v1/environment.json) / [질문별 시간](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v1/retrieval_results.jsonl) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v2 | 200 | 5문항 별도 워밍업 | 474.2142 | 660.7759 | 934.5842 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v2/environment.json) / [질문별 시간](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v2/retrieval_results.jsonl) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v3 | 200 | 5문항 별도 워밍업 | 480.6253 | 560.4950 | 911.2607 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v3/environment.json) / [질문별 시간](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v3/retrieval_results.jsonl) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v4 | 200 | 5문항 별도 워밍업 | 511.9726 | 671.0287 | 1015.3221 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v4/environment.json) / [질문별 시간](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v4/retrieval_results.jsonl) |
| exp_full_kure_v3_200_fixed_800_ov120_v2 | 200 | 5문항 별도 워밍업 | 1480.7239 | 2198.8950 | 4924.5075 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v2/environment.json) / [질문별 시간](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v2/retrieval_results.jsonl) |
| exp_full_kure_v3_200_fixed_800_ov120_v3 | 200 | 5문항 별도 워밍업 | 1290.0523 | 2010.8887 | 2769.7453 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v3/environment.json) / [질문별 시간](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v3/retrieval_results.jsonl) |
| exp_full_kure_v3_200_fixed_800_ov120_v4 | 200 | 5문항 별도 워밍업 | 1255.8404 | 1747.7007 | 2303.3432 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v4/environment.json) / [질문별 시간](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v4/retrieval_results.jsonl) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v10 | 200 | 5문항 별도 워밍업 | 304.5724 | 390.3730 | 871.8489 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v10/environment.json) / [질문별 시간](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v10/retrieval_results.jsonl) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v11 | 200 | 5문항 별도 워밍업 | 390.5614 | 543.5362 | 907.4696 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v11/environment.json) / [질문별 시간](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v11/retrieval_results.jsonl) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v12 | 200 | 5문항 별도 워밍업 | 842.6196 | 1640.9058 | 3011.8925 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v12/environment.json) / [질문별 시간](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v12/retrieval_results.jsonl) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v13 | 200 | 5문항 별도 워밍업 | 605.5798 | 916.0356 | 1144.8303 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v13/environment.json) / [질문별 시간](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v13/retrieval_results.jsonl) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v14 | 200 | 5문항 별도 워밍업 | 704.8359 | 1058.6599 | 2340.0142 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v14/environment.json) / [질문별 시간](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v14/retrieval_results.jsonl) |
| exp_full_kure_v3_200_fixed_800_ov120_v8 | 200 | 5문항 별도 워밍업 | 1559.4953 | 1997.7377 | 5661.2711 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v8/environment.json) / [질문별 시간](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v8/retrieval_results.jsonl) |
| exp_full_kure_v3_200_fixed_800_ov120_v10 | 200 | 5문항 별도 워밍업 | 2108.1868 | 3134.1376 | 23344.6256 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v10/environment.json) / [질문별 시간](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v10/retrieval_results.jsonl) |
| exp_full_kure_v3_200_fixed_800_ov120_v11 | 200 | 5문항 별도 워밍업 | 1409.5729 | 2522.0413 | 4010.4560 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v11/environment.json) / [질문별 시간](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v11/retrieval_results.jsonl) |
| exp_full_kure_v3_200_fixed_800_ov120_v12 | 200 | 5문항 별도 워밍업 | 1872.5323 | 2975.7444 | 5491.9714 | Intel Core i5-1035G4 CPU / 8 logical processors | [환경](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v12/environment.json) / [질문별 시간](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v12/retrieval_results.jsonl) |

기존 GPU 실행은 별도 워밍업 없이 측정했으므로 최근 CPU 반복 실행과 시간값을 직접 비교하지 않는다. 오류 실행의 시간은 진단용으로 표시하며, 시간을 측정하지 않았거나 비교할 수 없으면 사유를 적는다.

## 5. 반복 측정 요약

| 계획 ID·조건 | 연결 실제 실행 ID 목록 | 정상 반복 수 | 대표 평균(ms) | 대표 p95(ms) | 실행별 p95 최소~최대(ms) | 품질 일관성 | 제외 실행·사유 |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| B01 / KURE-v1 / section800/120 / Top-5 / 워밍업 없음 | exp_full_kure_200_v1, exp_full_kure_200_context_v1 | 2 | 미확정 — 참고 중앙값 24.4343 | 미확정 — 참고 중앙값 30.0292 | 29.9328~30.1256 | 동일 — 200문항 Top-5 순위와 Hit/MRR 동일 | 없음. Context 활성화 조건 차이와 반복 수 부족으로 대표값 미확정 |
| C01·M01 / KURE-v1 / fixed800/120 / Top-5 / 워밍업 없음 | exp_full_kure_200_fixed_800_ov120_v1, exp_full_kure_200_fixed_800_ov120_v2 | 2 | 미확정 — 참고 중앙값 16.2570 | 미확정 — 참고 중앙값 18.2274 | 17.0281~19.4267 | 동일 — 200문항 Top-5 및 품질 지표 동일 | 없음. 반복 수 부족으로 대표값 미확정 |
| M02 / Snowflake Arctic L v2.0 KO / fixed800/120 / Top-5 / CPU / 워밍업5 | exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v2, exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v3, exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v4, exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v10, exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v11, exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v12, exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v13, exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v14 | 8 | 496.2990 | 665.9023 | 390.3730~1640.9058 | 차이 확인 완료 — 8회 품질 지표 동일. `oy_eval200_new_0002`의 5위에서 동일 거리 청크만 교체됨 | 없음 |
| M03 / KURE-v3 / fixed800/120 / Top-5 / CPU / 워밍업5 | exp_full_kure_v3_200_fixed_800_ov120_v2, exp_full_kure_v3_200_fixed_800_ov120_v3, exp_full_kure_v3_200_fixed_800_ov120_v4, exp_full_kure_v3_200_fixed_800_ov120_v8, exp_full_kure_v3_200_fixed_800_ov120_v10, exp_full_kure_v3_200_fixed_800_ov120_v11, exp_full_kure_v3_200_fixed_800_ov120_v12 | 7 | 1480.7239 | 2198.8950 | 1747.7007~3134.1376 | 차이 확인 완료 — 7회 품질 지표 동일. `oy_eval_repair_q0024`의 5위에서 동일 거리 청크만 교체됨 | 없음 |

속도가 후보 선택에 영향을 주면 동일 조건의 정상 실행을 최소 3회 확보한다.

- **대표 평균**: 실행별 평균의 중앙값
- **대표 p95**: 실행별 p95의 중앙값
- **품질 일관성**: 동일 / 차이 발생·원인 확인 중 / 차이 확인 완료

오류 실행도 원본을 보존하고 제외 사유를 기록한다.

## 이후 단계

6번 질문별 개선·악화는 아래 CSV에 작성했다. 7번 답변 품질은 미평가다. 8·9번은 fixed/800/120을 다음 모델 비교용 잠정 기준으로 선택했으며, 답변 품질까지 반영한 최종 채택은 미확정이다.

팀원별 상세 확인 파일은 [최초 실행 기입안](baseline_200_comparison_entry.md)과 [Context 추가 실행 기입안](context_eval_200_v1_comparison_entry.md)에 정리했다. [CSV 비교표2행](../experiments/context_comparison_eval_200_v1/comparison_rows.csv)도 함께 사용할 수 있다.

## 청킹 비교 추가 근거 — 진혁·팀원

[상세 비교·선정 이유·팀원별 확인 자료](chunking_200_comparison_results.md), [비교 CSV](../experiments/chunking_comparison_eval_200_v1/comparison_rows.csv), [질문별 개선·악화 CSV](../experiments/chunking_comparison_eval_200_v1/query_improvement_decline.csv).

기존 B01은 211개 정답 매핑과 원래 결과를 그대로 보존했다. 새 조건과 동일한 전체 사실 포함 기준으로 원래 검색 순위만 보조 재평가한 B01은213매핑이며 Precision@5=0.761167이다(원래 기록0.762000). 두 매핑 추가 이유와 원문은 상세 보고서·baseline_common_gold_evaluation에 있다. 보조 재평가는 새 검색 실행 행으로 세지 않는다.

진혁은1·2·8·9번의 실행ID·조건·비교 제약·잠정 선정 이유를 사용한다. 예지는3번의 metrics_summary와6번 질문별 CSV/실패 사례를 확인한다. 상준은조건별 C*_chunk_review.csv·qrels·chunk_fact_map과 청크Manifest를 확인한다. 종선은동일 required_facts와 보류3문항을 확인한다. 찬진은4-1번 Index Manifest·용량, 현수는4-2·5번 retrieval_results의 질문별 시간을 확인한다. 각 담당자는 실제 실행ID로 같은 행에 연결한다.

선택 조건의 다음 동일 설정 재실행 ID는 `exp_full_kure_200_fixed_800_ov120_v8`이다(추가 반복 `_v3`~`_v7` 완료). 모델·청킹·Index 버전은 실행 번호와 별개로 유지한다.


## 반복 검색 검증 — 2026-12-08

병합 시 중복 ID 구분: 아래 GPU 기록 중 KURE-v3·Snowflake fixed/800/120의 v2~v4는 기존 CPU 기록과 ID가 겹쳤다. 해당 GPU 원본은 [커밋별 보관 경로](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/README.md)에 내용·ID 변경 없이 보존했고 아래 링크도 보관본으로 연결했다. 앞의 CPU 표와 합쳐 반복 수나 시간 통계를 계산하지 않는다. 이는 과거 중복 ID의 출처 구분이며 새 실행 ID를 부여하거나 실험을 추가한 것이 아니다.


KURE-v3·Snowflake KO의 6개 모델/청킹 조건을 각각 5회 새로 실행했다. 총 30회, 측정 검색 6,000건(고유 질문은 조건별 200개)이다. 기존 v1 실행과 별도로 v2~v6를 기록했다. KURE-v1의 4개 조건은 기존 Index가 없어 추가 반복하지 않았다.

기존 실행 대비 질문별 Top-5 ID·순위 변경은 25/6,000건이다. 전체 조건의 문서·청크·Context 품질 지표는 기존 실행과 모두 같다. 이는 고정된 200문항에서의 검색 재현성 근거이며 질문 표본을 늘린 결과는 아니다.

청크·평가 입력 SHA256, 모델 revision 및 Index 버전을 기준 실행과 대조했다. 기존 청크와 Index를 재사용했으며 새 문서 임베딩·Index 생성은 하지 않았다. 각 조건에서 200문항 1회 전체 워밍업을 먼저 수행하고, 그 200건은 아래 5회 통계에서 제외했다. 질의 임베딩은 매번 다시 계산했다. 검색 시간은 기존 Retriever의 질의 임베딩+Chroma 검색 범위다. 모델 로딩·평가 계산·파일 저장은 포함하지 않는다.

새 반복 실행의 환경은 RTX 4060 / CUDA이며 기준 실행과 environment.json 전체가 동일한 조건은 6/6개다. 각 모델의 설정된 dtype·입력 프롬프트·revision을 유지했다.

같은 프로세스에서 모델을 유지하며 조건별 동일 질문 순서로 연속 측정한 정상 상태 성능이다. 독립 프로세스 시작 시간, 부하·동시성, Index 재생성 편차, 새로운 질문에 대한 일반화는 이번 검증 범위에 포함되지 않는다. 기존 워밍업 없는 실행 시간은 새 5회 통계에 섞지 않았다. 회차 표준편차는 5개 회차 평균의 표본 표준편차이며, 통합 p95는 해당 조건의 측정 1,000건을 합쳐 계산했다.

모든 실행의 문서·청크 지표와 Context Precision은 200/200 평가다. Context Recall은 기존 보류 3문항을 유지한 **197/200 부분 평가**이며, 0점이나 전체 평가로 표시하지 않는다. 표의 각 기존·신규 실행은 SUCCESS이고 신규 실행은 모두 Index 재사용이다. 답변 생성·답변 품질은 미평가다.

### 조건별 반복 요약

| 모델 / 청킹 | 새 반복 수 | 문서 Hit@5 / MRR@5 | 청크 Hit@5 / MRR@5 | Context P@5 / R@5 | 평균 ms ± 회차 표준편차 | 통합 p95 ms | 기존 대비 Top-5 변경 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| KURE-v3 / fixed_800_ov120 | 5 | 0.980 / 0.957667 | 0.950 / 0.908500 | 0.901333 / 0.941624 | 27.871 ± 0.397 | 30.029 | 0/1000 |
| KURE-v3 / section_heading_500_ov120 | 5 | 0.955 / 0.916667 | 0.930 / 0.852000 | 0.850333 / 0.925761 | 34.821 ± 0.279 | 37.221 | 20/1000 |
| KURE-v3 / section_heading_800_ov0 | 5 | 0.960 / 0.921667 | 0.925 / 0.846000 | 0.845167 / 0.926396 | 30.991 ± 0.632 | 34.921 | 0/1000 |
| Snowflake KO / fixed_800_ov120 | 5 | 0.965 / 0.932917 | 0.930 / 0.872917 | 0.868333 / 0.920341 | 14.519 ± 0.359 | 16.161 | 5/1000 |
| Snowflake KO / section_heading_500_ov120 | 5 | 0.970 / 0.945833 | 0.830 / 0.703417 | 0.699250 / 0.824412 | 17.853 ± 0.461 | 20.589 | 0/1000 |
| Snowflake KO / section_heading_800_ov0 | 5 | 0.970 / 0.948333 | 0.835 / 0.706333 | 0.706333 / 0.829949 | 18.443 ± 1.191 | 22.133 | 0/1000 |

### 실제 실행별 기록

이번에 공용표에 처음 연결하는 기존 모델 실행 6회와 신규 반복 30회를 각각 한 행으로 기록한다. 위 요약은 이 행들의 집계이며 추가 실행 수로 세지 않는다. 상세 차원·장비·패키지는 각 결과 폴더의 environment.json과 Manifest에 있다.

| 실제 실행 ID | 구분 | 문서 Hit@1/3/5 · MRR@5 | 청크 Hit@1/3/5 · MRR@5 | Context P@5 / R@5 | 평균 / p95 / 최대 ms | 오류 | 근거 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| exp_full_kure_v3_200_fixed_800_ov120_v1 | 기존 1회·워밍업 없음 | 0.940/0.975/0.980 · 0.957667 | 0.875/0.945/0.950 · 0.908500 | 0.901333 / 0.941624 | 37.335 / 33.367 / 1312.492 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v1/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v1/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v1/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v1/experiment_config.yaml) |
| exp_full_kure_v3_200_fixed_800_ov120_v2 (GPU 원본 · d4cbaeb) | 새 반복·워밍업 후 | 0.940/0.975/0.980 · 0.957667 | 0.875/0.945/0.950 · 0.908500 | 0.901333 / 0.941624 | 27.344 / 29.160 / 30.338 | 0 | [Manifest](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_kure_v3_200_fixed_800_ov120_v2/experiment_manifest.json) · [지표](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_kure_v3_200_fixed_800_ov120_v2/metrics_summary.json) · [검색 원본](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_kure_v3_200_fixed_800_ov120_v2/retrieval_results.jsonl) · [YAML](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_kure_v3_200_fixed_800_ov120_v2/experiment_config.yaml) |
| exp_full_kure_v3_200_fixed_800_ov120_v3 (GPU 원본 · d4cbaeb) | 새 반복·워밍업 후 | 0.940/0.975/0.980 · 0.957667 | 0.875/0.945/0.950 · 0.908500 | 0.901333 / 0.941624 | 27.979 / 30.029 / 49.445 | 0 | [Manifest](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_kure_v3_200_fixed_800_ov120_v3/experiment_manifest.json) · [지표](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_kure_v3_200_fixed_800_ov120_v3/metrics_summary.json) · [검색 원본](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_kure_v3_200_fixed_800_ov120_v3/retrieval_results.jsonl) · [YAML](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_kure_v3_200_fixed_800_ov120_v3/experiment_config.yaml) |
| exp_full_kure_v3_200_fixed_800_ov120_v4 (GPU 원본 · d4cbaeb) | 새 반복·워밍업 후 | 0.940/0.975/0.980 · 0.957667 | 0.875/0.945/0.950 · 0.908500 | 0.901333 / 0.941624 | 27.576 / 29.204 / 36.837 | 0 | [Manifest](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_kure_v3_200_fixed_800_ov120_v4/experiment_manifest.json) · [지표](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_kure_v3_200_fixed_800_ov120_v4/metrics_summary.json) · [검색 원본](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_kure_v3_200_fixed_800_ov120_v4/retrieval_results.jsonl) · [YAML](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_kure_v3_200_fixed_800_ov120_v4/experiment_config.yaml) |
| exp_full_kure_v3_200_fixed_800_ov120_v5 | 새 반복·워밍업 후 | 0.940/0.975/0.980 · 0.957667 | 0.875/0.945/0.950 · 0.908500 | 0.901333 / 0.941624 | 28.215 / 30.235 / 32.977 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v5/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v5/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v5/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v5/experiment_config.yaml) |
| exp_full_kure_v3_200_fixed_800_ov120_v6 | 새 반복·워밍업 후 | 0.940/0.975/0.980 · 0.957667 | 0.875/0.945/0.950 · 0.908500 | 0.901333 / 0.941624 | 28.241 / 30.205 / 34.134 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v6/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v6/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v6/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_fixed_800_ov120_v6/experiment_config.yaml) |
| exp_full_kure_v3_200_section_500_ov120_v1 | 기존 1회·워밍업 없음 | 0.890/0.945/0.955 · 0.916667 | 0.800/0.910/0.930 · 0.852000 | 0.850333 / 0.925761 | 38.635 / 40.368 / 933.787 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_section_500_ov120_v1/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_section_500_ov120_v1/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_section_500_ov120_v1/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_section_500_ov120_v1/experiment_config.yaml) |
| exp_full_kure_v3_200_section_500_ov120_v2 | 새 반복·워밍업 후 | 0.890/0.945/0.955 · 0.916667 | 0.800/0.910/0.930 · 0.852000 | 0.850333 / 0.925761 | 35.072 / 37.730 / 42.093 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_section_500_ov120_v2/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_section_500_ov120_v2/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_section_500_ov120_v2/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_section_500_ov120_v2/experiment_config.yaml) |
| exp_full_kure_v3_200_section_500_ov120_v3 | 새 반복·워밍업 후 | 0.890/0.945/0.955 · 0.916667 | 0.800/0.910/0.930 · 0.852000 | 0.850333 / 0.925761 | 35.085 / 37.699 / 40.964 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_section_500_ov120_v3/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_section_500_ov120_v3/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_section_500_ov120_v3/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_section_500_ov120_v3/experiment_config.yaml) |
| exp_full_kure_v3_200_section_500_ov120_v4 | 새 반복·워밍업 후 | 0.890/0.945/0.955 · 0.916667 | 0.800/0.910/0.930 · 0.852000 | 0.850333 / 0.925761 | 34.638 / 36.740 / 40.833 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_section_500_ov120_v4/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_section_500_ov120_v4/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_section_500_ov120_v4/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_section_500_ov120_v4/experiment_config.yaml) |
| exp_full_kure_v3_200_section_500_ov120_v5 | 새 반복·워밍업 후 | 0.890/0.945/0.955 · 0.916667 | 0.800/0.910/0.930 · 0.852000 | 0.850333 / 0.925761 | 34.442 / 36.246 / 39.441 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_section_500_ov120_v5/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_section_500_ov120_v5/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_section_500_ov120_v5/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_section_500_ov120_v5/experiment_config.yaml) |
| exp_full_kure_v3_200_section_500_ov120_v6 | 새 반복·워밍업 후 | 0.890/0.945/0.955 · 0.916667 | 0.800/0.910/0.930 · 0.852000 | 0.850333 / 0.925761 | 34.868 / 37.463 / 46.486 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_section_500_ov120_v6/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_section_500_ov120_v6/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_section_500_ov120_v6/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_section_500_ov120_v6/experiment_config.yaml) |
| exp_full_kure_v3_200_section_800_ov0_v1 | 기존 1회·워밍업 없음 | 0.895/0.950/0.960 · 0.921667 | 0.790/0.910/0.925 · 0.846000 | 0.845167 / 0.926396 | 50.588 / 120.442 / 871.547 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_section_800_ov0_v1/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_section_800_ov0_v1/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_section_800_ov0_v1/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_section_800_ov0_v1/experiment_config.yaml) |
| exp_full_kure_v3_200_section_800_ov0_v2 | 새 반복·워밍업 후 | 0.895/0.950/0.960 · 0.921667 | 0.790/0.910/0.925 · 0.846000 | 0.845167 / 0.926396 | 30.151 / 32.219 / 39.690 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_section_800_ov0_v2/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_section_800_ov0_v2/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_section_800_ov0_v2/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_section_800_ov0_v2/experiment_config.yaml) |
| exp_full_kure_v3_200_section_800_ov0_v3 | 새 반복·워밍업 후 | 0.895/0.950/0.960 · 0.921667 | 0.790/0.910/0.925 · 0.846000 | 0.845167 / 0.926396 | 30.696 / 33.237 / 41.656 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_section_800_ov0_v3/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_section_800_ov0_v3/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_section_800_ov0_v3/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_section_800_ov0_v3/experiment_config.yaml) |
| exp_full_kure_v3_200_section_800_ov0_v4 | 새 반복·워밍업 후 | 0.895/0.950/0.960 · 0.921667 | 0.790/0.910/0.925 · 0.846000 | 0.845167 / 0.926396 | 31.414 / 34.597 / 55.977 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_section_800_ov0_v4/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_section_800_ov0_v4/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_section_800_ov0_v4/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_section_800_ov0_v4/experiment_config.yaml) |
| exp_full_kure_v3_200_section_800_ov0_v5 | 새 반복·워밍업 후 | 0.895/0.950/0.960 · 0.921667 | 0.790/0.910/0.925 · 0.846000 | 0.845167 / 0.926396 | 30.913 / 34.104 / 41.398 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_section_800_ov0_v5/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_section_800_ov0_v5/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_section_800_ov0_v5/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_section_800_ov0_v5/experiment_config.yaml) |
| exp_full_kure_v3_200_section_800_ov0_v6 | 새 반복·워밍업 후 | 0.895/0.950/0.960 · 0.921667 | 0.790/0.910/0.925 · 0.846000 | 0.845167 / 0.926396 | 31.779 / 35.988 / 37.975 | 0 | [Manifest](../experiments/exp_full_kure_v3_200_section_800_ov0_v6/experiment_manifest.json) · [지표](../experiments/exp_full_kure_v3_200_section_800_ov0_v6/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_v3_200_section_800_ov0_v6/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_v3_200_section_800_ov0_v6/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1 | 기존 1회·워밍업 없음 | 0.910/0.960/0.965 · 0.932917 | 0.830/0.925/0.930 · 0.872917 | 0.868333 / 0.920341 | 14.887 / 21.306 / 29.471 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v2 (GPU 원본 · d4cbaeb) | 새 반복·워밍업 후 | 0.910/0.960/0.965 · 0.932917 | 0.830/0.925/0.930 · 0.872917 | 0.868333 / 0.920341 | 14.308 / 16.056 / 20.563 | 0 | [Manifest](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v2/experiment_manifest.json) · [지표](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v2/metrics_summary.json) · [검색 원본](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v2/retrieval_results.jsonl) · [YAML](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v2/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v3 (GPU 원본 · d4cbaeb) | 새 반복·워밍업 후 | 0.910/0.960/0.965 · 0.932917 | 0.830/0.925/0.930 · 0.872917 | 0.868333 / 0.920341 | 14.372 / 16.037 / 20.976 | 0 | [Manifest](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v3/experiment_manifest.json) · [지표](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v3/metrics_summary.json) · [검색 원본](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v3/retrieval_results.jsonl) · [YAML](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v3/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v4 (GPU 원본 · d4cbaeb) | 새 반복·워밍업 후 | 0.910/0.960/0.965 · 0.932917 | 0.830/0.925/0.930 · 0.872917 | 0.868333 / 0.920341 | 15.059 / 16.453 / 20.400 | 0 | [Manifest](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v4/experiment_manifest.json) · [지표](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v4/metrics_summary.json) · [검색 원본](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v4/retrieval_results.jsonl) · [YAML](../experiments/archived_duplicate_ids/d4cbaebbb89fdf3527e43d297a982863b5a02f17/experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v4/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v5 | 새 반복·워밍업 후 | 0.910/0.960/0.965 · 0.932917 | 0.830/0.925/0.930 · 0.872917 | 0.868333 / 0.920341 | 14.694 / 16.316 / 25.696 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v5/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v5/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v5/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v5/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v6 | 새 반복·워밍업 후 | 0.910/0.960/0.965 · 0.932917 | 0.830/0.925/0.930 · 0.872917 | 0.868333 / 0.920341 | 14.164 / 15.507 / 18.130 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v6/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v6/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v6/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v6/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v1 | 기존 1회·워밍업 없음 | 0.930/0.960/0.970 · 0.945833 | 0.620/0.780/0.830 · 0.703417 | 0.699250 / 0.824412 | 21.161 / 26.217 / 51.670 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v1/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v1/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v1/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v1/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v2 | 새 반복·워밍업 후 | 0.930/0.960/0.970 · 0.945833 | 0.620/0.780/0.830 · 0.703417 | 0.699250 / 0.824412 | 17.302 / 19.616 / 23.927 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v2/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v2/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v2/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v2/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v3 | 새 반복·워밍업 후 | 0.930/0.960/0.970 · 0.945833 | 0.620/0.780/0.830 · 0.703417 | 0.699250 / 0.824412 | 17.767 / 19.209 / 24.690 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v3/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v3/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v3/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v3/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v4 | 새 반복·워밍업 후 | 0.930/0.960/0.970 · 0.945833 | 0.620/0.780/0.830 · 0.703417 | 0.699250 / 0.824412 | 17.820 / 21.478 / 38.904 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v4/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v4/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v4/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v4/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v5 | 새 반복·워밍업 후 | 0.930/0.960/0.970 · 0.945833 | 0.620/0.780/0.830 · 0.703417 | 0.699250 / 0.824412 | 17.793 / 20.357 / 36.865 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v5/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v5/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v5/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v5/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v6 | 새 반복·워밍업 후 | 0.930/0.960/0.970 · 0.945833 | 0.620/0.780/0.830 · 0.703417 | 0.699250 / 0.824412 | 18.584 / 21.976 / 96.636 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v6/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v6/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v6/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v6/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v1 | 기존 1회·워밍업 없음 | 0.935/0.960/0.970 · 0.948333 | 0.625/0.780/0.835 · 0.706333 | 0.706333 / 0.829949 | 20.939 / 23.364 / 24.070 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v1/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v1/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v1/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v1/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v2 | 새 반복·워밍업 후 | 0.935/0.960/0.970 · 0.948333 | 0.625/0.780/0.835 · 0.706333 | 0.706333 / 0.829949 | 19.274 / 22.120 / 29.244 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v2/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v2/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v2/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v2/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v3 | 새 반복·워밍업 후 | 0.935/0.960/0.970 · 0.948333 | 0.625/0.780/0.835 · 0.706333 | 0.706333 / 0.829949 | 19.999 / 24.946 / 64.126 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v3/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v3/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v3/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v3/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v4 | 새 반복·워밍업 후 | 0.935/0.960/0.970 · 0.948333 | 0.625/0.780/0.835 · 0.706333 | 0.706333 / 0.829949 | 17.227 / 19.239 / 21.890 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v4/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v4/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v4/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v4/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v5 | 새 반복·워밍업 후 | 0.935/0.960/0.970 · 0.948333 | 0.625/0.780/0.835 · 0.706333 | 0.706333 / 0.829949 | 17.415 / 19.276 / 26.650 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v5/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v5/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v5/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v5/experiment_config.yaml) |
| exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v6 | 새 반복·워밍업 후 | 0.935/0.960/0.970 · 0.948333 | 0.625/0.780/0.835 · 0.706333 | 0.706333 / 0.829949 | 18.301 / 21.614 / 24.114 | 0 | [Manifest](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v6/experiment_manifest.json) · [지표](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v6/metrics_summary.json) · [검색 원본](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v6/retrieval_results.jsonl) · [YAML](../experiments/exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v6/experiment_config.yaml) |

### KURE-v1 후속 확인

| KURE-v1 기준 실행 | 이번 추가 반복 | 사유 / 후속 조치 |
| --- | --- | --- |
| exp_full_kure_200_context_v1 | 미실행 | 이 PC에 기존 Index 없음. 기존 담당자의 동일 Index·환경 반복 결과를 별도 실행 ID로 추가 |
| exp_full_kure_200_fixed_800_ov120_v2 | 미실행 | 이 PC에 기존 Index 없음. 기존 담당자의 동일 Index·환경 반복 결과를 별도 실행 ID로 추가 |
| exp_full_kure_200_section_500_ov120_v1 | 미실행 | 이 PC에 기존 Index 없음. 기존 담당자의 동일 Index·환경 반복 결과를 별도 실행 ID로 추가 |
| exp_full_kure_200_section_800_ov0_v1 | 미실행 | 이 PC에 기존 Index 없음. 기존 담당자의 동일 Index·환경 반복 결과를 별도 실행 ID로 추가 |

KURE-v1은 기존 완료 결과를 유지한다. 원 담당자에게 기존 Index를 재사용하여 같은 200문항으로 워밍업 1회 후 측정 5회, 질문별 검색 원본·환경·Manifest·YAML을 요청한다. fixed/800/120의 다음 ID는 기존 규칙대로 exp_full_kure_200_fixed_800_ov120_v3, Context 활성화 기준은 exp_full_kure_200_context_v2다. 다른 조건도 해당 계열의 마지막 번호 다음을 사용한다. 기존 Index를 재생성한 경우에는 동일 Index 반복과 구분해 기록해야 한다.

### 원본·전달 자료

[검증 결과](../experiments/repeated_retrieval_eval_200_v1/verification.json) · [실행 계획·상태](../experiments/repeated_retrieval_eval_200_v1/plan.json)

워밍업 원본은 집계 폴더의 *_warmup.jsonl에 별도 저장했다. 신규 실행마다 repeat_protocol.json에 측정 회차와 워밍업 근거를 연결했다. 기존 완료 실행·YAML·입력·소스의 추적 파일 변경 여부는 verification.json에서 확인한다.

### 질문별 순위 차이 추가 검증

새 반복 5회끼리는 6,000건의 Top-5 ID·순위가 모두 같았다. 기존 실행과의 차이는 KURE-v3 section/500/120의 4문항과 Snowflake fixed/800/120의 1문항에서 **5위 청크 교체**로 한정됐다. 같은 5문항이 매회 반복되어 실행 건수로는 25/6,000건이다. 1~4위는 같으며, 질문별 문서·청크 Hit/MRR, Context 점수·지원/누락 사실 ID 등 평가 결과도 전부 같다. 전체 평균만 같고 질문별 점수가 상쇄된 경우는 아니다.

변경된 5위의 거리가 모두 동점인 것은 아니므로 원인을 동점 정렬로 단정하지 않는다. 원인은 이번 검증에서 확정하지 않았다. 따라서 '품질 지표 재현 및 새 5회 내부 순위 일치'로 기록하며, '과거 실행과 검색 결과 전체 동일'로 표시하지 않는다.

| 기준 실행 | 질문 ID | 변경 순위 | 영향 회차 |
| --- | --- | --- | --- |
| exp_full_kure_v3_200_section_500_ov120_v1 | oy_eval200_new_0005 | 5위 | 5/5 |
| exp_full_kure_v3_200_section_500_ov120_v1 | oy_eval200_new_0064 | 5위 | 5/5 |
| exp_full_kure_v3_200_section_500_ov120_v1 | oy_eval200_new_0126 | 5위 | 5/5 |
| exp_full_kure_v3_200_section_500_ov120_v1 | oy_eval200_new_0141 | 5위 | 5/5 |
| exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1 | oy_eval200_new_0073 | 5위 | 5/5 |

[추가 검증 JSON](../experiments/repeated_retrieval_eval_200_v1/rank_change_verification.json)

관련 검색·지표·평가 입력 검증 테스트 9개가 통과했다. 기존 완료 실험·설정·입력·src 추적 파일은 변경하지 않았다.


## KURE-v1 추가 반복 완료 — 2026-12-08

1차 보고서의 'KURE-v1 추가 반복 미실행·담당자 요청'은 당시 점검 상태다. 사용자가 Index 재생성을 포함한 실행을 요청하여, KURE-v1의 4개 청킹 조건도 각 5회, 총 **20회 추가 완료**했다. 앞서 수행한 KURE-v3·Snowflake의 30회를 합하면 **10개 조건·50회·측정 검색 10,000건**이다. 고유 평가 질문은 조건별 200개로 유지했다.

KURE-v1 Index 4개는 원래 물리 파일이 없어 기존 청크·모델 revision·논리 Index 버전·경로·collection 설정으로 각각 1회 재생성했다. 과거 물리 Index를 복구한 것은 아니다. 각 신규 5회는 이 재생성 Index를 함께 재사용했다. 따라서 새 5회 내부의 재현성과 과거 실행 대비 재현성을 구분한다. 문서·청크·평가 입력 SHA256과 논리 Index 버전은 원래 실행과 대조했다.

Context 활성화 기준(section/800/120)은 원래의 211개 chunk qrels를 유지했다. 다른 청킹과의 공통 규칙 비교를 위해 과거에 만든 213개 보조 정답으로 이번 실행을 재평가한 것은 아니다. 청킹 간 Context Precision 비교에는 기존 [청킹 비교 보고서](chunking_200_comparison_results.md)의 Gold 검수 범위 제약도 함께 적용한다. fixed/800/120의 모델 간 비교는 같은 정답 입력을 사용한다.

각 조건은 전체 200문항 워밍업 1회 후 5회 연속 측정했다. 워밍업·모델 로딩·Index 생성·평가 계산은 검색 시간 통계에서 제외했다. 측정 범위와 질문 순서는 앞선 6개 조건과 같다. 시간은 질의 임베딩+검색이며 평균±표준편차는 5개 회차 평균의 평균±표본 표준편차, p95는 1,000건 통합값이다. 각 원본 environment.json을 함께 보존했으며 과거 KURE-v1과는 Python/라이브러리 환경도 달라 과거 대비 차이를 Index 재생성 하나의 효과로 단정하지 않는다.

모든 신규 실행은 SUCCESS·검색 오류 0이다. 전체 3모델의 신규 50회 environment.json이 모두 같음을 확인했다. 문서·청크·Context Precision은 200/200, **Context Recall은 동일한 보류 3문항을 유지한 197/200 부분 평가**다. 답변 생성 품질은 미평가다.

| KURE-v1 청킹 | 새 반복 수 | 문서 Hit@1/3/5 · MRR@5 | 청크 Hit@5 · MRR@5 | Context P@5 / R@5 | 평균 ms ± 회차 표준편차 | 통합 p95 ms | 과거 대비 Top-5 변경 / 새 5회 내부 변경 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| section_heading_800_ov120_v1 | 5 | 0.895/0.950/0.955 · 0.920417 | 0.880 · 0.758417 | 0.756750 / 0.878173 | 19.202 ± 0.474 | 21.545 | 100/1000 / 0/1000 |
| fixed_800_ov120_v1 | 5 | 0.890/0.950/0.960 · 0.918667 | 0.925 · 0.859833 | 0.855417 / 0.909766 | 14.873 ± 1.180 | 18.957 | 15/1000 / 0/1000 |
| section_heading_500_ov120_v1 | 5 | 0.905/0.955/0.960 · 0.927917 | 0.875 · 0.761000 | 0.758500 / 0.866751 | 20.486 ± 2.673 | 25.105 | 85/1000 / 0/1000 |
| section_heading_800_ov0_v1 | 5 | 0.900/0.955/0.960 · 0.925417 | 0.880 · 0.762000 | 0.760333 / 0.878173 | 23.343 ± 0.149 | 27.415 | 90/1000 / 0/1000 |

### 과거 실행과 새 Index 실행의 품질 비교

새 5회 내부의 Top-5 변경은 0/4,000건, 질문별 평가 결과 변경은 0/4,000건이다. 과거 실행과 모든 품질 지표가 같은 조건은 0/4개다. 아래 표는 과거 기록을 덮어쓰지 않고 나란히 비교한 값이다. 차이는 재생성 Index·현재 실행 환경을 포함한 차이이며 모델 자체 성능 변화로 단정하지 않는다.

| 기준 실행 | 문서 Hit@5 과거 → 신규 | 청크 Hit@5 과거 → 신규 | Context P@5 과거 → 신규 | Context R@5 과거 → 신규 |
| --- | --- | --- | --- | --- |
| exp_full_kure_200_context_v1 | 0.960 → 0.955 | 0.885 → 0.880 | 0.762000 → 0.756750 | 0.883249 → 0.878173 |
| exp_full_kure_200_fixed_800_ov120_v2 | 0.965 → 0.960 | 0.930 → 0.925 | 0.860417 → 0.855417 | 0.914842 → 0.909766 |
| exp_full_kure_200_section_500_ov120_v1 | 0.960 → 0.960 | 0.870 → 0.875 | 0.757917 → 0.758500 | 0.859137 → 0.866751 |
| exp_full_kure_200_section_800_ov0_v1 | 0.960 → 0.960 | 0.880 → 0.880 | 0.760083 → 0.760333 | 0.878173 → 0.878173 |



### KURE-v1 실제 추가 실행별 기록

기존 실행 행은 유지하고 아래 신규 20개 ID만 추가한다. 상세 Hit@1/3과 질문별 변화는 비교 CSV 및 원본 지표에 있다.

| 실제 실행 ID | 문서 Hit@5 / MRR@5 | 청크 Hit@5 / MRR@5 | Context P@5 / R@5 | 평균 / p95 / 최대 ms | 상태 / Index | 근거 |
| --- | --- | --- | --- | --- | --- | --- |
| exp_full_kure_200_context_v2 | 0.955 / 0.920417 | 0.880 / 0.758417 | 0.756750 / 0.878173 | 18.813 / 21.197 / 26.556 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_context_v2/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_context_v2/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_context_v2/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_context_v2/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_context_v2/repeat_protocol.json) |
| exp_full_kure_200_context_v3 | 0.955 / 0.920417 | 0.880 / 0.758417 | 0.756750 / 0.878173 | 18.692 / 20.319 / 26.763 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_context_v3/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_context_v3/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_context_v3/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_context_v3/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_context_v3/repeat_protocol.json) |
| exp_full_kure_200_context_v4 | 0.955 / 0.920417 | 0.880 / 0.758417 | 0.756750 / 0.878173 | 19.851 / 21.865 / 24.014 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_context_v4/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_context_v4/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_context_v4/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_context_v4/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_context_v4/repeat_protocol.json) |
| exp_full_kure_200_context_v5 | 0.955 / 0.920417 | 0.880 / 0.758417 | 0.756750 / 0.878173 | 19.192 / 21.175 / 27.025 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_context_v5/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_context_v5/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_context_v5/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_context_v5/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_context_v5/repeat_protocol.json) |
| exp_full_kure_200_context_v6 | 0.955 / 0.920417 | 0.880 / 0.758417 | 0.756750 / 0.878173 | 19.462 / 22.321 / 26.303 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_context_v6/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_context_v6/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_context_v6/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_context_v6/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_context_v6/repeat_protocol.json) |
| exp_full_kure_200_fixed_800_ov120_v3 | 0.960 / 0.918667 | 0.925 / 0.859833 | 0.855417 / 0.909766 | 16.389 / 20.899 / 36.441 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_fixed_800_ov120_v3/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_fixed_800_ov120_v3/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_fixed_800_ov120_v3/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_fixed_800_ov120_v3/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_fixed_800_ov120_v3/repeat_protocol.json) |
| exp_full_kure_200_fixed_800_ov120_v4 | 0.960 / 0.918667 | 0.925 / 0.859833 | 0.855417 / 0.909766 | 15.001 / 18.598 / 22.794 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_fixed_800_ov120_v4/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_fixed_800_ov120_v4/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_fixed_800_ov120_v4/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_fixed_800_ov120_v4/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_fixed_800_ov120_v4/repeat_protocol.json) |
| exp_full_kure_200_fixed_800_ov120_v5 | 0.960 / 0.918667 | 0.925 / 0.859833 | 0.855417 / 0.909766 | 15.544 / 19.096 / 23.304 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_fixed_800_ov120_v5/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_fixed_800_ov120_v5/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_fixed_800_ov120_v5/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_fixed_800_ov120_v5/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_fixed_800_ov120_v5/repeat_protocol.json) |
| exp_full_kure_200_fixed_800_ov120_v6 | 0.960 / 0.918667 | 0.925 / 0.859833 | 0.855417 / 0.909766 | 13.962 / 17.419 / 26.276 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_fixed_800_ov120_v6/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_fixed_800_ov120_v6/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_fixed_800_ov120_v6/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_fixed_800_ov120_v6/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_fixed_800_ov120_v6/repeat_protocol.json) |
| exp_full_kure_200_fixed_800_ov120_v7 | 0.960 / 0.918667 | 0.925 / 0.859833 | 0.855417 / 0.909766 | 13.469 / 15.910 / 19.731 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_fixed_800_ov120_v7/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_fixed_800_ov120_v7/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_fixed_800_ov120_v7/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_fixed_800_ov120_v7/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_fixed_800_ov120_v7/repeat_protocol.json) |
| exp_full_kure_200_section_500_ov120_v2 | 0.960 / 0.927917 | 0.875 / 0.761000 | 0.758500 / 0.866751 | 16.637 / 18.756 / 20.990 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_section_500_ov120_v2/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_section_500_ov120_v2/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_section_500_ov120_v2/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_section_500_ov120_v2/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_section_500_ov120_v2/repeat_protocol.json) |
| exp_full_kure_200_section_500_ov120_v3 | 0.960 / 0.927917 | 0.875 / 0.761000 | 0.758500 / 0.866751 | 18.767 / 22.824 / 34.398 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_section_500_ov120_v3/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_section_500_ov120_v3/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_section_500_ov120_v3/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_section_500_ov120_v3/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_section_500_ov120_v3/repeat_protocol.json) |
| exp_full_kure_200_section_500_ov120_v4 | 0.960 / 0.927917 | 0.875 / 0.761000 | 0.758500 / 0.866751 | 22.647 / 27.477 / 39.740 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_section_500_ov120_v4/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_section_500_ov120_v4/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_section_500_ov120_v4/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_section_500_ov120_v4/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_section_500_ov120_v4/repeat_protocol.json) |
| exp_full_kure_200_section_500_ov120_v5 | 0.960 / 0.927917 | 0.875 / 0.761000 | 0.758500 / 0.866751 | 22.603 / 26.071 / 32.094 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_section_500_ov120_v5/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_section_500_ov120_v5/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_section_500_ov120_v5/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_section_500_ov120_v5/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_section_500_ov120_v5/repeat_protocol.json) |
| exp_full_kure_200_section_500_ov120_v6 | 0.960 / 0.927917 | 0.875 / 0.761000 | 0.758500 / 0.866751 | 21.774 / 24.938 / 28.116 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_section_500_ov120_v6/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_section_500_ov120_v6/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_section_500_ov120_v6/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_section_500_ov120_v6/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_section_500_ov120_v6/repeat_protocol.json) |
| exp_full_kure_200_section_800_ov0_v2 | 0.960 / 0.925417 | 0.880 / 0.762000 | 0.760333 / 0.878173 | 23.172 / 26.430 / 29.683 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_section_800_ov0_v2/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_section_800_ov0_v2/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_section_800_ov0_v2/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_section_800_ov0_v2/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_section_800_ov0_v2/repeat_protocol.json) |
| exp_full_kure_200_section_800_ov0_v3 | 0.960 / 0.925417 | 0.880 / 0.762000 | 0.760333 / 0.878173 | 23.379 / 26.255 / 29.527 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_section_800_ov0_v3/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_section_800_ov0_v3/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_section_800_ov0_v3/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_section_800_ov0_v3/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_section_800_ov0_v3/repeat_protocol.json) |
| exp_full_kure_200_section_800_ov0_v4 | 0.960 / 0.925417 | 0.880 / 0.762000 | 0.760333 / 0.878173 | 23.552 / 28.107 / 39.334 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_section_800_ov0_v4/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_section_800_ov0_v4/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_section_800_ov0_v4/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_section_800_ov0_v4/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_section_800_ov0_v4/repeat_protocol.json) |
| exp_full_kure_200_section_800_ov0_v5 | 0.960 / 0.925417 | 0.880 / 0.762000 | 0.760333 / 0.878173 | 23.226 / 26.819 / 31.151 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_section_800_ov0_v5/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_section_800_ov0_v5/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_section_800_ov0_v5/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_section_800_ov0_v5/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_section_800_ov0_v5/repeat_protocol.json) |
| exp_full_kure_200_section_800_ov0_v6 | 0.960 / 0.925417 | 0.880 / 0.762000 | 0.760333 / 0.878173 | 23.384 / 29.078 / 43.970 | SUCCESS / 재생성본 재사용 | [Manifest](../experiments/exp_full_kure_200_section_800_ov0_v6/experiment_manifest.json) · [지표](../experiments/exp_full_kure_200_section_800_ov0_v6/metrics_summary.json) · [검색 원본](../experiments/exp_full_kure_200_section_800_ov0_v6/retrieval_results.jsonl) · [YAML](../experiments/exp_full_kure_200_section_800_ov0_v6/experiment_config.yaml) · [측정·재생성 조건](../experiments/exp_full_kure_200_section_800_ov0_v6/repeat_protocol.json) |

### Index 재생성 효율

아래 시간은 신규 반복 전에 Index를 준비한 1회 비용이다. 측정 5회는 준비된 Index를 재사용했으므로 이 값을 각 회차의 생성 비용으로 반복 합산하지 않는다. 순차 작업 중의 준비 비용 기록이며, 독립 프로세스·동일 메모리 상태로 반복 측정한 Index 생성 벤치마크는 아니다.

| 과거 기준 → 새 Index 첫 측정 실행 | record 수 | 재생성 초 | 현재 용량 MiB | 근거 |
| --- | --- | --- | --- | --- |
| exp_full_kure_200_context_v1 → exp_full_kure_200_context_v2 | 25829 | 242.545 | 332.700 | [재생성 기록](../experiments/repeated_kure_v1_eval_200_v1/exp_full_kure_200_context_v1_index_reconstruction.json) |
| exp_full_kure_200_fixed_800_ov120_v2 → exp_full_kure_200_fixed_800_ov120_v3 | 3462 | 115.439 | 65.230 | [재생성 기록](../experiments/repeated_kure_v1_eval_200_v1/exp_full_kure_200_fixed_800_ov120_v2_index_reconstruction.json) |
| exp_full_kure_200_section_500_ov120_v1 → exp_full_kure_200_section_500_ov120_v2 | 26059 | 218.695 | 332.639 | [재생성 기록](../experiments/repeated_kure_v1_eval_200_v1/exp_full_kure_200_section_500_ov120_v1_index_reconstruction.json) |
| exp_full_kure_200_section_800_ov0_v1 → exp_full_kure_200_section_800_ov0_v2 | 25825 | 677.732 | 332.148 | [재생성 기록](../experiments/repeated_kure_v1_eval_200_v1/exp_full_kure_200_section_800_ov0_v1_index_reconstruction.json) |

### 전체 모델 비교표에 옮길 자료

[검증](../experiments/repeated_kure_v1_eval_200_v1/verification.json) · [실행 계획·상태](../experiments/repeated_kure_v1_eval_200_v1/plan.json)

기존 1차 보고서의 미실행 표시는 해당 단계의 이력으로 보존하며 현재 상태는 이 추가 완료 기록을 따른다. 통합 집계 대상은 기존 비교용 기준 10회와 신규 반복 50회를 합한 60회다. 별도 비교 CSV는 요청에 따라 삭제했으며 기존 원본 결과는 보존했다.
