# eval_200_v1 검색 시간 반복 측정

담당: 현수. 구 `final_47` 결과는 사용하지 않고 `eval_200_v1`의 200문항 전체를 측정한다.

## 고정 조건

- 측정 범위: 질문 임베딩 시작부터 Vector DB 검색 응답 반환 완료까지
- 평가 질문: `data/evaluation/eval_200_v1/eval_questions.jsonl`의 200문항
- 검색 깊이: Top-5
- 모델 비교 청킹: fixed/800/120, 3,462개 청크
- 장비: 동일한 Intel Core i5-1035G4 CPU / 8 logical processors. 현재 실행 환경에서 CUDA는 비활성
- 워밍업: `retrieval.warmup_query_count: 5`
- 반복: 모델별 정상 실행 3회
- 오류 실행: 결과를 보존하고 대표값 계산에서 제외

워밍업 5문항은 공식 측정 전에 별도로 실행한다. 이후 같은 질문을 포함한 200문항 전체를 다시 측정하므로 품질 지표와 평가 질문 수는 변하지 않는다.

## 새 실행 ID

| 모델 | 기존 진단 실행 | 워밍업 반복 실행 ID |
| --- | --- | --- |
| KURE-v1 | `exp_full_kure_200_fixed_800_ov120_v2` | `exp_full_kure_200_fixed_800_ov120_v3`, `_v4`, `_v5` |
| Snowflake Arctic L v2.0 KO | `exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1` | 같은 이름 계열의 `_v2`, `_v3`, `_v4` — CPU 반복 완료 |
| KURE-v3 | `exp_full_kure_v3_200_fixed_800_ov120_v1` | 같은 이름 계열의 `_v2`, `_v3`, `_v4` — CPU 반복 완료 |

각 반복 YAML은 해당 모델의 기존 완료 YAML에서 다음 항목만 변경한다.

```yaml
experiment_id: <위 표의 새 실행 ID>
experiment_name: <새 실행 ID와 대응하는 이름>
base_experiment_id: <바로 전 실행 ID>

retrieval:
  evaluation_max_k: 5
  context_top_k: 3
  warmup_query_count: 5
```

데이터셋·질문·qrels·청크·Embedding revision·Index 설정은 기존 모델 실행과 동일하게 유지하고 기존 Index를 재사용한다. 완료된 YAML이나 결과 폴더는 수정하지 않는다.

## 실행과 확인

```powershell
.\.venv\Scripts\python.exe run_experiment.py --config <새 YAML 경로> --validate-only
.\.venv\Scripts\python.exe run_experiment.py --config <새 YAML 경로> --dry-run
.\.venv\Scripts\python.exe run_experiment.py --config <새 YAML 경로>
```

각 실행에서 다음을 확인한다.

- `metrics_summary.json`: `evaluation_query_count=200`, `retrieval_failure_count=0`
- `experiment_manifest.json`: 모델 revision, fixed/800/120, Top-5, `warmup_query_count=5`, Index 재사용 여부
- `environment.json`: 실제 CPU/CUDA 상태 및 Python·라이브러리 버전
- `retrieval_results.jsonl`: 200행과 질문별 `retrieval_latency_ms`
- 품질 지표와 Top-5 결과가 같은 모델의 기준 실행과 일관되는지 확인

정상 3회가 모이면 실행별 평균과 p95의 중앙값을 각각 대표 평균·대표 p95로 기록하고, 실행별 p95 최소~최대 범위를 함께 기록한다.
