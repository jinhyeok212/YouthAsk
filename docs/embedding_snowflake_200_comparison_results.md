# Snowflake Arctic L v2.0 KO 임베딩 모델 비교 결과

실제 결과에서 작성(2026-12-03). KURE-v1(M01)과 Snowflake(M02)는 main에 있는 RTX 4060 실행 결과를 그대로 사용했다. M02는 다른 PC(CPU)에서 한 번 더 실행해 결과가 같은지 확인했다(M02-R).

## 한눈에 보는 결과

### 무엇을 시험했나

청년 정책 질문 200개를 검색 시스템에 넣고, **정답 정책 문서를 얼마나 정확히 찾아오는지** 두 임베딩 모델로 비교했다. 임베딩 모델은 질문과 문서의 뜻을 숫자로 바꿔 비슷한 것끼리 찾게 해 주는 부품이다.

- 지금 쓰는 모델: **KURE-v1**
- 새로 시험한 모델: **Snowflake**
- 정책 문서, 질문, 정답, 문서를 자르는 방식은 모두 같게 하고 **모델만 바꿨다**.

### 결과 요약

| 질문 200개 중 | KURE-v1 | Snowflake |
| --- | ---: | ---: |
| 첫 번째 검색 결과가 바로 정답 문서 | 179개 | **182개** |
| 상위 5개 결과 안에 정답 문서가 있음 | 193개 | 193개 |
| 첫 번째 결과가 정답 내용이 담긴 바로 그 부분 | 164개 | **166개** |
| 상위 5개 안에 정답 부분이 있음 | 186개 | 186개 |
| 끝내 정답을 못 찾은 질문 | 18개 | **15개** |

### 그래서 무슨 뜻인가

1. **Snowflake가 조금 낫지만 차이는 아주 작다.** 정답을 1등으로 올리는 질문이 200개 중 2~3개 더 많다. 상위 5개 안에 정답을 넣는 능력은 똑같다.
2. **이 결과만으로 모델을 바꾸자고 결론 내리기는 이르다.** 3문제 차이는 질문이 조금만 바뀌어도 뒤집힐 수 있다. KURE-v3 결과까지 보고 함께 판단한다.
3. **속도도 비슷하다.** 같은 그래픽카드(RTX 4060)에서 질문 하나 검색에 KURE-v1은 평균 약 16ms, Snowflake는 약 15ms 걸렸다(1,000ms = 1초). 검색용 색인을 만드는 시간도 둘 다 약 2분이다.
4. **다른 PC에서 다시 돌려도 결과가 똑같았다.** 그래픽카드 없는 PC에서 Snowflake를 한 번 더 실행했더니 질문 200개의 검색 순위가 모두 같았다. 결과를 믿을 수 있다는 뜻이다. 다만 그래픽카드가 없으면 색인 만드는 데 약 1시간 40분이 걸렸다.
5. **두 모델 모두 못 찾는 질문이 5개 있다.** 모델을 바꿔도 해결되지 않는다. 문서를 자르는 방식이나 질문, 문서 내용 쪽을 따로 살펴봐야 한다.

### 팀이 알아야 할 것

Windows에서 저장소를 받으면 파일 줄바꿈 형식이 자동으로 바뀌어, 실험이 "정답 데이터가 바뀌었다"며 시작 전에 멈출 수 있다. 재현 실행(M02-R)에서 한 번 멈췄고, 파일을 원래 형식으로 되돌려 해결했다. 저장소 설정(`.gitattributes`)으로 줄바꿈을 고정하면 재발을 막을 수 있다(6장 참고).

### 용어 풀이 (아래 상세 표를 볼 때)

| 용어 | 뜻 |
| --- | --- |
| Hit@1 / Hit@3 / Hit@5 | 상위 1개 / 3개 / 5개 결과 안에 정답이 있는 질문의 비율. 0.910이면 200개 중 182개 |
| 문서 / 청크 | 문서 = 정책 문서 한 건. 청크 = 문서를 800자 단위로 자른 조각. 청크 지표는 "정답 내용이 담긴 정확한 조각"을 찾았는지 본다 |
| MRR | 정답이 평균적으로 몇 등에 나오는지를 0~1 점수로 바꾼 값. 1등이면 1점, 2등이면 0.5점, 3등이면 0.33점. 높을수록 좋다 |
| Context Precision / Recall | 답변에 필요한 사실들을 검색 결과가 얼마나 정확하게(Precision), 빠짐없이(Recall) 가져왔는지 |
| 검색 시간(ms) | 질문 하나를 검색하는 데 걸린 시간. 1,000ms = 1초 |

---

## 1. 실행 목록

| 계획 ID | 실제 실행 ID | 모델 | 방식/크기/겹침 | 실행 상태 |
| --- | --- | --- | --- | --- |
| M01 (기준) | exp_full_kure_200_fixed_800_ov120_v2 | KURE-v1 | fixed/800/120 | SUCCESS (RTX 4060) |
| M02 | exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1 | Snowflake Arctic L v2.0 KO | fixed/800/120 | SUCCESS (RTX 4060, main 기록) |
| M02-R (재현) | 같은 실행 ID, 별도 PC | Snowflake Arctic L v2.0 KO | fixed/800/120 | SUCCESS (CPU, 저장소에 올리지 않음) |

M02-R은 M02와 같은 설정을 다른 PC(CPU)에서 다시 실행한 것이다. 검색 품질 지표 전부와 200개 질문 각각의 문서·청크 첫 정답 순위가 M02와 완전히 같았다(200/200). 다른 것은 실행 시간뿐이다. 아래 품질 표의 M02 값은 두 실행에 공통이다.

- M02 설정: `configs/experiments/exp_model_snowflake_arctic_l_v2_ko_eval200.yaml`
- M02 모델: `dragonkue/snowflake-arctic-embed-l-v2.0-ko`, revision `55ec6e9358a56d56af759bc8372e970caf8c305f`, 1024차원, normalize=true, float32, batch 32
- 질문에만 `query: ` 접두어를 붙이고 문서는 원문 그대로 인코딩했다(`embedding_model_experiments.md`의 입력 계약).

## 2. 같은 조건인지 확인

두 실행은 모델만 다르고 아래 입력이 모두 같다.

| 항목 | M01 KURE-v1 | M02 Snowflake |
| --- | --- | --- |
| 문서 수 / dataset SHA256 | 2,728 / `99ac3eba5a1f…` | 2,728 / `99ac3eba5a1f…` |
| 청크 수 / chunk SHA256 | 3,462 / `d202b62d263f…` | 3,462 / `d202b62d263f…` |
| 질문 / document qrels / chunk qrels | 200 / 200문항 / 240행 | 200 / 200문항 / 240행 |
| Context 평가 | context_eval_200_v1, k=5 | context_eval_200_v1, k=5 |
| 검색 | Chroma / cosine / Top-5 | Chroma / cosine / Top-5 |
| Index 레코드 수 | 3,462 | 3,462 (청크 수와 일치) |

## 3. 검색 품질

| 계획 | 문서 Hit@1/3/5 | 문서 성공/N | 문서 MRR@5 | 청크 Hit@1/3/5 | 청크 성공/N | 청크 MRR@5 | 오류 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| M01 KURE-v1 | 0.895/0.955/0.965 | 193/200 | 0.923667 | 0.820/0.910/0.930 | 186/200 | 0.864833 | 0 |
| M02 Snowflake | **0.910/0.960**/0.965 | 193/200 | **0.932917** | **0.830/0.925**/0.930 | 186/200 | **0.872917** | 0 |

| 계획 | Context Precision@5 | 평가 수 | Context Recall@5 | 평가 수 |
| --- | --- | --- | --- | --- |
| M01 KURE-v1 | 0.860417 | 200/200 | 0.914842 부분 평가 | 197/200 |
| M02 Snowflake | **0.868333** | 200/200 | **0.920341** 부분 평가 | 197/200 |

### 질문별 비교

| 지표 | Snowflake만 맞힘 | KURE-v1만 맞힘 | 둘 다 맞힘 | 둘 다 틀림 |
| --- | ---: | ---: | ---: | ---: |
| 문서 Hit@1 | 6 | 3 | 176 | 15 |
| 청크 Hit@1 | 7 | 5 | 159 | 29 |
| 청크 Hit@5 | 4 | 4 | 182 | 10 |

### 해석

- Snowflake는 Top-1/Top-3과 MRR에서 조금 높고, Top-5 성공 수는 문서 193/200, 청크 186/200으로 KURE-v1과 같다. 정답을 상위 5위 안에 넣는 능력은 비슷하고, 1위로 올리는 쪽에서 약간 낫다.
- 문서 Hit@1 차이 0.015는 200문항 중 3문항이다. 질문별로는 6:3이다. 질문 구성에 따라 뒤집힐 수 있는 작은 차이로 해석한다.
- 이 결과만으로 모델 교체를 결정하지 않는다. KURE-v3 결과와 함께 비교해 판단한다.

## 4. 효율

| 계획 | 청크/Index 수 | Index 생성 초 | 재사용 | 용량MiB | 검색 평균/p95/최대 ms | 실행 장치 |
| --- | --- | --- | --- | --- | --- | --- |
| M01 KURE-v1 | 3462/3462 | 재사용 (원본 C01 123.0483) | True | 65.2372 | 16.1796/17.0281/132.7094 | RTX 4060 |
| M02 Snowflake | 3462/3462 | 118.7698 | False | 약 65.2 | 14.8872/21.3059/29.4710 | RTX 4060 |
| M02-R Snowflake (참고) | 3462/3462 | 5895.0239 | False | 65.2766 | 135.3223/212.6489/688.9670 | CPU |

- 같은 RTX 4060 기준으로 두 모델의 속도는 비슷하다. Index 생성은 KURE-v1 원본 C01 123초, Snowflake 119초다. 검색 평균은 Snowflake가 약 1ms 빠르고, p95는 KURE-v1이 약 4ms 빠르다.
- M01은 Index를 재사용한 실행이라 생성 시간은 같은 Index를 처음 만든 C01 값을 적었다.
- 두 모델 모두 1024차원이라 Index 용량은 거의 같다.
- M02-R(CPU)은 GPU 실행보다 Index 생성이 약 50배, 검색이 약 9배 느렸다. 그래픽카드 없는 PC에서 돌릴 때 참고한다.

## 5. 실패 사례

### M02 Snowflake 실패 15건

| query_id | 실패 유형 | 문서 첫 정답 순위 | 청크 첫 정답 순위 | KURE-v1 결과 | 질문 |
| --- | --- | --- | --- | --- | --- |
| oy_eval_repair_q0007 | DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 3 | - | DOCUMENT_MISS_TOP5 | 대구에서 신산업 분야 창업경진대회에 참여하려는 청년 창업기업이 확인해야 할 정책 문서는 무엇인가요? |
| oy_eval_v2r_q0086 | DOCUMENT_MISS_TOP5 | - | - | DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 울산에서 정책 참여 기회를 찾는 청년을 위한 청년참여 관련 지원을 찾을 때 확인해야 할 정책 문서는 무엇인가요? |
| oy_eval_v2r_q0090 | DOCUMENT_MISS_TOP5 | - | - | DOCUMENT_MISS_TOP5 | 인천에서 대학생 또는 졸업생을 위한 청년참여 관련 지원을 신청할 때 어떤 서류를 준비해야 하나요? |
| oy_eval200_new_0005 | DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 1 | - | LOW_RANK_RELEVANT_CHUNK | 「광산청년온가 입주자 모집 안내」에 신청할 때 제출해야 하는 서류는 무엇인가요? |
| oy_eval200_new_0009 | DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 1 | - | DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 「충청북도 현장형 청년인턴」에 신청할 때 제출해야 하는 서류는 무엇인가요? |
| oy_eval200_new_0024 | DOCUMENT_MISS_TOP5 | - | - | DOCUMENT_MISS_TOP5 | 2025년 제주 「청년 이사비 지원」에 신청할 때 제출해야 하는 서류는 무엇인가요? |
| oy_eval200_new_0042 | DOCUMENT_MISS_TOP5 | - | - | DOCUMENT_MISS_TOP5 | 농림축산식품부의 2025년 「청년농업인 영농정착지원사업」 안내에서 제시하는 온라인 신청 경로는 무엇인가요? |
| oy_eval200_new_0065 | DOCUMENT_MISS_TOP5 | - | - | DOCUMENT_MISS_TOP5 | 2026년 「전세보증금반환보증 보증료 지원사업」의 공통 자격 중 보증 효력, 임차보증금 상한, 무주택 여부와 소득 요건은 무엇인가요? |
| oy_eval200_new_0072 | DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 1 | - | DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 「(복지부) 26년 정신건강 심리상담 바우처사업」에 신청하려면 어떤 방법으로 접수해야 하나요? |
| oy_eval200_new_0080 | DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 1 | - | DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 2025년 경상북도 청년 신혼부부 월세 지원사업에 신청할 때 제출해야 하는 서류는 무엇인가요? |
| oy_eval200_new_0090 | DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 1 | - | LOW_RANK_RELEVANT_CHUNK | 「취업후상환학자금_생활비」에 신청할 때 제출해야 하는 서류는 무엇인가요? |
| oy_eval200_new_0102 | DOCUMENT_MISS_TOP5 | - | - | 성공 | 2025년 「청년미래적금 운영」의 신청 기간은 언제인가요? |
| oy_eval200_new_0110 | DOCUMENT_MISS_TOP5 | - | - | DOCUMENT_MISS_TOP5 | 2026년 인천 서구 청년월세 지원사업의 청약통장 가입, 소득·재산 기준 및 전입신고 조건은 무엇인가요? |
| oy_eval200_new_0112 | LOW_RANK_RELEVANT_CHUNK | 1 | 4 | DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 「서울시 청년수당」에 신청하려면 어떤 방법으로 접수해야 하나요? |
| oy_eval200_new_0120 | DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 4 | - | 성공 | 2026년 인천광역시 「청년 주택임차보증금 이자 지원 사업 모집」에서 안내하는 추가 신청 자격은 무엇인가요? |

### KURE-v1만 실패한 5건 (Snowflake는 성공)

| query_id | KURE-v1 실패 유형 | 질문 |
| --- | --- | --- |
| oy_eval_repair_q0056 | LOW_RANK_RELEVANT_CHUNK | 경기에서 창업지원주택 같은 청년 창업자 주거 지원을 찾을 때 확인해야 할 정책 문서는 무엇인가요? |
| oy_eval200_new_0023 | DOCUMENT_MISS_TOP5 | 2025년 「대학생 글로벌 해외연수」의 신청 기간은 언제인가요? |
| oy_eval200_new_0077 | LOW_RANK_RELEVANT_CHUNK | 「학자금 대출 신용 회복 지원」에 신청하려면 어떤 방법으로 접수해야 하나요? |
| oy_eval200_new_0100 | DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 2026년 인천 미추홀구 청년월세 지원사업의 소득·재산 기준과 전입신고 조건은 무엇인가요? |
| oy_eval200_new_0109 | DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 「청년법조인 국제법무 전문인력 양성」에 신청할 때 제출해야 하는 서류는 무엇인가요? |

### 실패 요약

| 실패 유형 | M01 KURE-v1 | M02 Snowflake |
| --- | ---: | ---: |
| DOCUMENT_MISS_TOP5 | 7 | 7 |
| DOCUMENT_HIT_BUT_CHUNK_MISS_TOP5 | 7 | 7 |
| LOW_RANK_RELEVANT_CHUNK | 4 | 1 |
| 합계 | 18 | 15 |

두 모델 모두 실패한 질문이 13건이다. 그중 문서를 Top-5 안에 못 찾은 5건(q0090, 0024, 0042, 0065, 0110)은 모델과 무관하게 반복된다. 청킹·질문·문서 쪽 원인을 따로 확인할 대상이다.

## 6. 실행 중 발견한 문제 — Windows 줄바꿈과 qrels 출처 검사

M02-R 첫 실행은 Index 생성 전에 `ChunkQrelsReviewRequired`(검수 대상 407건)로 중단됐다. 정답 데이터가 바뀐 것이 아니라 줄바꿈 변환 때문이었다.

- Windows git 설정 `core.autocrlf=true` 상태로 파일을 받으면 `qrels.jsonl` 등 일반 git 파일의 줄바꿈이 LF에서 CRLF로 바뀐다.
- 내용은 같지만 바이트가 달라 SHA256이 바뀐다.
  - meta에 기록된 원본 해시: `7bbbeb3c…`(git 원본 LF와 일치)
  - CRLF 파일 해시: `b1ae7ce4…`
- 그 결과 chunk qrels 출처 검사(PR #26)가 "원본 정답 근거 변경(source_changed)"으로 판단하고 평가를 막았다. 확정 qrels와 meta는 보존됐다.

조치: 입력 파일 11개를 줄바꿈만 LF로 되돌렸다. 되돌린 결과가 git 원본 바이트와 정확히 일치하는 것을 확인한 뒤 재실행했다. 내용이 다른 파일은 없었다.

**팀 조치 필요**: 같은 설정을 쓰는 Windows 팀원은 같은 지점에서 멈출 수 있다. 저장소 `.gitattributes`에 `*.jsonl text eol=lf`, `*.json text eol=lf`를 추가해 줄바꿈을 고정하는 것을 권고한다.

## 7. 비교 시 반드시 기록할 제약

- 문서·청크·질문·qrels·필수사실·Top-5/cosine·오류 정책은 M01과 같다. 다른 것은 임베딩 모델과 모델별 입력 계약(질문 `query: ` 접두어)뿐이다.
- Recall은 원문 문제로 197/200 부분 평가다. M01과 같은 3문항이 미평가다.
- M01은 RTX 4060(Python 3.12, torch 2.11+cu128, commit `7897b1b`), M02는 RTX 4060(Python 3.11, torch 2.14.1+cu126, commit `ab13913`)에서 실행했다. 같은 GPU 모델이지만 Python·torch 버전이 달라 시간 차이 몇 ms는 오차 범위로 본다.
- M02-R은 CPU(Python 3.11, torch 2.15)에서 main `ab13913`에 임베딩 모델 비교 변경 파일을 덮어쓴 상태로 실행했다. git 저장소가 아닌 폴더라 `git_commit` 기록이 없고, 결과 폴더는 M02와 실행 ID가 같아 저장소에 올리지 않았다.

## 8. 아직 확인하지 않은 항목

`embedding_model_experiments.md`의 최종 확인 항목 중 아래는 이번에 확인하지 않았다.

- 같은 설정으로 두 번째 실행 시 `index_reused: true`
- 저장된 vector의 NaN/Inf, zero vector, norm≈1.0 직접 점검
- KURE-v3 비교. main에 `exp_full_kure_v3_200_*` 결과가 있지만 이 문서에는 포함하지 않았다.
- Snowflake section 청킹 결과(`exp_full_snowflake_arctic_l_v2_ko_200_section_*`). main에 있지만 이 문서는 fixed/800/120만 다룬다.

## 9. 산출물 위치

- 실행 결과(M02): `experiments/exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1/`
  - `metrics_summary.json`, `metrics_by_query.jsonl`, `failure_cases.csv`, `retrieval_results.jsonl`, `experiment_manifest.json`, `index_manifest.json`, `environment.json`
- 기준 결과(M01): `experiments/exp_full_kure_200_fixed_800_ov120_v2/`
- Index: `indexes/chroma/index_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1/`(Git 제외, 전달 방법은 `docs/local_index_sharing.md`)
