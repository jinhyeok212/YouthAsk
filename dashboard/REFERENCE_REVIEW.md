# YouthAsk 대시보드 레퍼런스 검토

검토일: 2026-11-03

## 검토 범위

웹 검색으로 실험 추적·LLM 평가·BI 대시보드의 공식 자료를 찾고, 정상 응답을 확인한 **중복 없는 공식 문서 101개**의 본문·제목·구성을 검토했다. 100개의 서비스를 직접 사용했다는 뜻은 아니다. 주요 화면 이미지는 별도로 확인했으며, API 설명만 있는 자료·실패한 URL·미러 사이트는 최종 목록에서 제외했다.

대표 화면 9개는 Opik의 기록 목록·상세, Langfuse의 지표 대시보드, Metabase의 카드 배치·텍스트·그래프·숫자 표현이다. Braintrust의 강의 표지 이미지는 화면 사례 수에 포함하지 않았다. 공식 스크린샷을 제품에 복제하지 않고 자체 Streamlit 화면으로 구현했다. Evidently 2개 자료는 구버전 화면 구성만 참고했다.

## 이번 구현에 적용한 결정

| 참고한 흐름 | YouthAsk 적용 |
| --- | --- |
| 요약과 세부 설정의 분리 | 실험 개요 / 전체 지표 / 질문별 분석 / 실험 설정 / 지표 안내 |
| 핵심 점수의 시각적 위계 | 청크 Hit·문서 Hit·청크 MRR·정상 처리 수를 먼저 표시 |
| 요약에서 사례로 이동 | 미성공·실행 오류를 구분하고 버튼으로 해당 질문 필터를 열기 |
| 시간 요약과 개별 기록의 병치 | 평균·p95와 질문별 실제 시간 그래프를 함께 표시 |
| 공통 필터의 범위 표시 | Hit@k 선택은 해당 Hit와 사례 필터에 적용하고 MRR 범위는 유지 |
| 출처와 분모의 보존 | 공식 점수·전체 질문 분모·오류 수·모든 기존 설정·지표 설명 유지 |

없는 이전 실험과 증감률, 임의의 합격 점수, 비용, 원인 판정은 추가하지 않았다. 현재 한 실행만 있으므로 실험 간 산점도와 추이·회귀 비교는 후속 범위로 남겼다.

## 도구별 검토 수

| 도구 | 자료 수 |
| --- | ---: |
| ClearML | 12 |
| Opik | 10 |
| Langfuse | 15 |
| Braintrust | 6 |
| Metabase | 24 |
| Comet | 13 |
| LangSmith | 12 |
| MLflow | 4 |
| Evidently (legacy) | 2 |
| Grafana | 3 |

## 전체 자료와 적용 판단

반영은 이번 화면에 적용한 원칙, 후속은 데이터나 기능을 확장할 때 참고할 항목, 제외는 현재 데이터에 맞지 않아 사용하지 않은 표현이다.

| 번호 | 도구 | 공식 자료 | 검토 판단 |
| ---: | --- | --- | --- |
| 1 | ClearML | [Comparing Tasks](https://www.clear.ml/docs/latest/docs/webapp/webapp_exp_comparing/) | 후속: 같은 조건의 실험을 나란히 비교하고 바뀐 설정을 강조한다. |
| 2 | ClearML | [WebApp](https://www.clear.ml/docs/latest/docs/webapp/webapp_overview/) | 반영: 사이드바에서 목적별 화면을 이동하고 현재 실험을 항상 확인한다. |
| 3 | ClearML | [ClearML Applications](https://www.clear.ml/docs/latest/docs/webapp/applications/apps_overview/) | 후속: 실행 작업과 분석 화면을 구분한다. 현재 화면에 실행 버튼을 추가하지 않는다. |
| 4 | ClearML | [Model Endpoints](https://www.clear.ml/docs/latest/docs/webapp/webapp_model_endpoints/) | 후속: 실행 상태와 품질 점수를 다른 정보로 취급한다. |
| 5 | ClearML | [Datasets Page](https://www.clear.ml/docs/latest/docs/webapp/datasets/webapp_dataset_page/) | 반영: 평가 데이터의 범위와 개수를 결과와 함께 명시한다. |
| 6 | ClearML | [Projects Page](https://www.clear.ml/docs/latest/docs/webapp/webapp_projects_page/) | 후속: 여러 실험이 생기면 프로젝트 단위로 탐색한다. |
| 7 | ClearML | [Project Overview](https://www.clear.ml/docs/latest/docs/webapp/webapp_project_overview/) | 반영: 개요에는 주요 수치와 설명을 우선 배치한다. |
| 8 | ClearML | [Project Workloads](https://www.clear.ml/docs/latest/docs/webapp/webapp_project_workloads/) | 반영: 실행 자원·시간 정보는 검색 품질과 다른 영역에서 읽는다. |
| 9 | ClearML | [The Task Table](https://www.clear.ml/docs/latest/docs/webapp/webapp_exp_table/) | 반영: 질문 ID와 수치가 있는 표에서 개별 기록으로 이동한다. |
| 10 | ClearML | [Tracking Tasks and Visualizing Results](https://www.clear.ml/docs/latest/docs/webapp/webapp_exp_track_visual/) | 반영: 결과·설정·원본 기록을 구분해 정보 밀도를 낮춘다. |
| 11 | ClearML | [The Model Table](https://www.clear.ml/docs/latest/docs/webapp/webapp_model_table/) | 후속: 모델 목록과 실험 결과 목록을 혼동하지 않는다. |
| 12 | ClearML | [Reports](https://www.clear.ml/docs/latest/docs/webapp/webapp_reports/) | 반영: 그래프 옆에 데이터로 확인 가능한 해석을 짧게 쓴다. |
| 13 | Opik | [Evaluation Overview](https://www.comet.com/docs/opik/evaluation/overview/) | 반영: 저장된 평가와 실제 관측 기록을 연결해 읽는다. |
| 14 | Opik | [Cost Intelligence](https://www.comet.com/docs/opik/cost-intelligence/overview/) | 제외: 현재 결과에 비용·토큰 기록이 없어 비용 카드를 만들지 않는다. |
| 15 | Opik | [Getting started with Evaluation](https://www.comet.com/docs/opik/evaluation/getting-started/) | 반영: 평가 결과를 저장한 뒤 분석 화면에서 확인하는 흐름을 유지한다. |
| 16 | Opik | [Evaluation Concepts](https://www.comet.com/docs/opik/evaluation/concepts/) | 반영: 점수와 실행 성공 여부를 구별해 표시한다. |
| 17 | Opik | [Building Test Suites](https://www.comet.com/docs/opik/evaluation/advanced/building-test-suites/) | 후속: 반복해서 나타나는 미성공 사례를 회귀 테스트로 관리한다. |
| 18 | Opik | [Observability Overview](https://www.comet.com/docs/opik/tracing/overview/) | 반영: 질문별 목록과 실제 검색 기록 상세를 연결한다. |
| 19 | Opik | [Development Overview](https://www.comet.com/docs/opik/development/overview/) | 후속: 실행 조건과 결과를 연결하되 실험 실행 기능은 분리한다. |
| 20 | Opik | [Annotation Queues](https://www.comet.com/docs/opik/evaluation/annotation_queues/) | 후속: 수동 검토 결과를 별도 기록하는 방식으로 확장한다. |
| 21 | Langfuse | [Metrics](https://langfuse.com/docs/metrics/overview/) | 반영: 요약 수치·개별 기록·분포를 함께 살펴본다. |
| 22 | Langfuse | [Evaluation Overview](https://langfuse.com/docs/evaluation/overview/) | 반영: 저장된 평가와 실제 관측 기록을 연결해 읽는다. |
| 23 | Langfuse | [Custom Dashboards](https://langfuse.com/docs/metrics/features/custom-dashboards/) | 반영: 품질과 시간 패널을 구분하고 한정된 핵심 지표만 전면에 둔다. |
| 24 | Langfuse | [Observability & Application Tracing](https://langfuse.com/docs/observability/overview/) | 반영: 요약 결과에서 실제 질문 기록으로 이동한다. |
| 25 | Braintrust | [How to analyze your eval results](https://www.braintrust.dev/foundations/how-to-analyze-your-eval-results/) | 반영: 요약만 보여주지 않고 조건 필터와 사례 확인 경로를 제공한다. |
| 26 | Braintrust | [Comparing experiments](https://www.braintrust.dev/foundations/comparing-experiments/) | 후속: 비교 가능한 여러 실행이 있을 때 개선·퇴행 사례를 확인한다. |
| 27 | Braintrust | [Playgrounds vs experiments](https://www.braintrust.dev/foundations/playgrounds-vs-experiments/) | 반영: 저장된 실험 기록 조회와 일회성 실행 도구의 역할을 구분한다. |
| 28 | Braintrust | [How to read a trace](https://www.braintrust.dev/foundations/how-to-read-a-trace/) | 반영: 질문 원문·검색 순서·반환 ID를 상세 화면에 모은다. |
| 29 | Braintrust | [Analyzing multi-turn traces](https://www.braintrust.dev/foundations/analyzing-multi-turn-traces/) | 후속: 다중 턴 기록이 있을 때 대화 전체와 턴별 품질을 나눈다. |
| 30 | Braintrust | [Analyzing production logs](https://www.braintrust.dev/foundations/analyzing-production-logs/) | 후속: 질문 메타데이터가 제공되면 실패 유형과 분야별로 집계한다. |
| 31 | Metabase | [Introduction to dashboards](https://www.metabase.com/docs/latest/dashboards/introduction/) | 반영: 관련 카드와 그래프를 목적별로 묶어 배치한다. |
| 32 | Metabase | [Filtering](https://www.metabase.com/docs/latest/questions/query-builder/filters/) | 반영: 질문 내용·ID 검색으로 실제 기록을 좁힌다. |
| 33 | Metabase | [Visualization overview](https://www.metabase.com/docs/latest/questions/visualizations/visualizing-results/) | 반영: 요약은 그래프, 정확한 개별 수치는 표로 제공한다. |
| 34 | Metabase | [Box plots](https://www.metabase.com/docs/latest/questions/visualizations/box-plot/) | 후속: 표본이 충분해지면 검색 시간 분포를 요약하는 데 검토한다. |
| 35 | Metabase | [Detail](https://www.metabase.com/docs/latest/questions/visualizations/detail/) | 반영: 질문 하나의 수치와 검색 기록을 모아 보여준다. |
| 36 | Metabase | [Funnel charts](https://www.metabase.com/docs/latest/questions/visualizations/funnel/) | 제외: Hit@k는 단계별 전환율이 아니므로 퍼널로 표현하지 않는다. |
| 37 | Metabase | [Gauge chart](https://www.metabase.com/docs/latest/questions/visualizations/gauge/) | 제외: 합의된 합격 기준이 없어 임의의 위험·우수 구간을 표시하지 않는다. |
| 38 | Metabase | [Line charts, bar charts, and area charts](https://www.metabase.com/docs/latest/questions/visualizations/line-bar-and-area-charts/) | 반영: 문서·청크는 묶음 막대, 개별 시간은 질문별 막대로 표현한다. |
| 39 | Metabase | [Numbers](https://www.metabase.com/docs/latest/questions/visualizations/numbers/) | 반영: 핵심 수치는 큰 글자, 분모와 지표 이름은 보조 설명으로 둔다. |
| 40 | Metabase | [Pie and sunburst charts](https://www.metabase.com/docs/latest/questions/visualizations/pie-or-donut-chart/) | 제외: 문서 Hit와 청크 Hit는 전체의 부분 합이 아니므로 원형 차트를 쓰지 않는다. |
| 41 | Comet | [Single Experiment page](https://www.comet.com/docs/v2/guides/comet-ui/experiment-management/single-experiment-page/) | 반영: 한 실행 안에서 품질·질문·설정을 목적별로 탐색한다. |
| 42 | Comet | [Visualizations: Overview](https://www.comet.com/docs/v2/guides/comet-ui/experiment-management/visualizations/overview/) | 반영: 데이터 형태에 맞는 그래프를 선택하고 없는 결과를 만들지 않는다. |
| 43 | Comet | [Line chart](https://www.comet.com/docs/v2/guides/comet-ui/experiment-management/visualizations/line-chart/) | 후속: 실제 반복 실행 또는 시간 기록이 있을 때 추이를 표시한다. |
| 44 | Comet | [Bar Chart](https://www.comet.com/docs/v2/guides/comet-ui/experiment-management/visualizations/bar-chart/) | 반영: 같은 축에서 평가 지점별 문서·청크 성능을 비교한다. |
| 45 | Comet | [Data Panel](https://www.comet.com/docs/v2/guides/comet-ui/experiment-management/visualizations/data-panel/) | 반영: 질문별 점수와 원본 검색 기록을 표로 확인한다. |
| 46 | LangSmith | [Analyze an experiment](https://docs.langchain.com/langsmith/analyze-an-experiment/) | 반영: 요약 점수에서 행별 결과와 기록 상세로 이동한다. |
| 47 | LangSmith | [How to compare experiment results](https://docs.langchain.com/langsmith/compare-experiment-results/) | 후속: 실험 간 비교와 개선·퇴행 판정은 여러 결과 확보 후 구현한다. |
| 48 | LangSmith | [How to filter experiments in the UI](https://docs.langchain.com/langsmith/filter-experiments-ui/) | 반영: 필터의 적용 범위를 명시하고 고정된 MRR과 구분한다. |
| 49 | LangSmith | [Monitor projects with dashboards](https://docs.langchain.com/langsmith/dashboards/) | 반영: 품질·지연시간·오류를 별도 관점으로 묶는다. |
| 50 | LangSmith | [Filter traces (ClickHouse)](https://docs.langchain.com/langsmith/filter-traces-in-application/) | 반영: 실행 오류와 정답 근거 미성공을 서로 다른 필터로 제공한다. |
| 51 | LangSmith | [Evaluation types](https://docs.langchain.com/langsmith/evaluation-types/) | 반영: 소규모 오프라인 연동 점검과 운영 성능 검증을 구분한다. |
| 52 | LangSmith | [Use annotation queues](https://docs.langchain.com/langsmith/annotation-queues/) | 후속: 미성공 사례를 사람이 검토할 수 있는 작업 흐름을 준비한다. |
| 53 | MLflow | [MLflow Tracking](https://mlflow.org/docs/latest/ml/tracking/) | 반영: 실험 ID·데이터·적용 설정을 결과와 함께 보존한다. |
| 54 | MLflow | [Evaluating LLMs and Agents with MLflow](https://mlflow.org/docs/latest/genai/eval-monitor/) | 반영: 평가 요약과 개별 질문 결과를 함께 확인한다. |
| 55 | MLflow | [MLflow Tracing for LLM and Agent Observability](https://mlflow.org/docs/latest/genai/tracing/) | 반영: 기록된 검색 단계만 표시하고 기록하지 않은 원인은 추정하지 않는다. |
| 56 | MLflow | [Evaluation Quickstart](https://mlflow.org/docs/latest/genai/eval-monitor/quickstart/) | 반영: 실제 저장 결과를 읽고 화면 수치를 원본과 대조한다. |
| 57 | Langfuse | [Datasets](https://langfuse.com/docs/evaluation/experiments/datasets/) | 반영: 평가셋 버전·질문 수·정답 기준의 출처를 유지한다. |
| 58 | Langfuse | [Score Analytics](https://langfuse.com/docs/evaluation/scores/score-analytics/) | 반영: 평균 점수만으로 끝내지 않고 질문별 수치를 확인한다. |
| 59 | Langfuse | [Sessions](https://langfuse.com/docs/observability/features/sessions/) | 후속: 세션 기록이 없는 현재 결과에는 대화 재생 기능을 만들지 않는다. |
| 60 | Langfuse | [Metadata](https://langfuse.com/docs/observability/features/metadata/) | 반영: 저장된 설정만 표시하고 없는 버전 정보는 정보 없음으로 둔다. |
| 61 | Langfuse | [Environments](https://langfuse.com/docs/observability/features/environments/) | 후속: 여러 환경 데이터가 연결되면 공통 환경 필터를 제공한다. |
| 62 | Metabase | [Dashboard filters and parameters](https://www.metabase.com/docs/latest/dashboards/filters/) | 반영: 저장된 Hit@k 항목 중 하나를 선택해 요약·질문 필터에 적용한다. |
| 63 | Metabase | [Dashboard interactivity](https://www.metabase.com/docs/latest/dashboards/interactive/) | 반영: 개요의 버튼에서 해당 조건의 질문 목록으로 이동한다. |
| 64 | Metabase | [Tables](https://www.metabase.com/docs/latest/questions/visualizations/table/) | 반영: 개별 기록은 표로 제공하고 필터와 상세 확인을 연결한다. |
| 65 | Metabase | [Progress bars](https://www.metabase.com/docs/latest/questions/visualizations/progress-bar/) | 제외: 합의된 목표가 없어 임의의 달성률을 추가하지 않는다. |
| 66 | Metabase | [Treemaps](https://www.metabase.com/docs/latest/questions/visualizations/treemap/) | 제외: 계층별 구성비 데이터가 없는 현재 실행에 사용하지 않는다. |
| 67 | Metabase | [Trend](https://www.metabase.com/docs/latest/questions/visualizations/trend/) | 후속: 이전 실험이나 기간 기준이 없으면 증감 배지를 표시하지 않는다. |
| 68 | Metabase | [Pivot tables](https://www.metabase.com/docs/latest/questions/visualizations/pivot-table/) | 후속: 질문 유형·정책 분야 메타데이터가 연결되면 교차 집계한다. |
| 69 | Metabase | [Tooltips](https://www.metabase.com/docs/latest/questions/visualizations/tooltips/) | 반영: 그래프에서도 백분율·분모·질문 ID를 확인할 수 있게 한다. |
| 70 | Metabase | [Format text with Markdown](https://www.metabase.com/docs/latest/dashboards/markdown/) | 반영: 그래프 제목과 해석을 분리하고 설명의 위계를 정한다. |
| 71 | Evidently (legacy) | [Dashboard overview](https://docs-old.evidentlyai.com/user-guide/dashboard/dashboard_overview/) | 반영: 개요와 상세 패널 분리 참고. 구버전 자료이며 API를 도입하지 않는다. |
| 72 | Evidently (legacy) | [Adding Panels](https://docs-old.evidentlyai.com/user-guide/dashboard/design_dashboard_api/) | 반영: 목적별 화면·패널 분리 참고. 구버전 설정 코드를 사용하지 않는다. |
| 73 | Opik | [Manage datasets](https://www.comet.com/docs/opik/evaluation/advanced/manage_datasets/) | 후속: 평가셋 변경 이력과 버전별 실험 연결을 준비한다. |
| 74 | Opik | [Dashboard results](https://www.comet.com/docs/opik/development/optimization-runs/optimization/dashboard_results/) | 반영: 요약 점수에서 해당 사례와 실제 기록으로 내려간다. |
| 75 | Grafana | [Stat](https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/visualizations/stat/) | 반영: 주요 값·단위·보조 설명의 시각적 위계를 정한다. |
| 76 | Grafana | [Table](https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/visualizations/table/) | 반영: 개별 기록은 표로 제공하고 필터와 상세 확인을 연결한다. |
| 77 | Grafana | [Logs](https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/visualizations/logs/) | 반영: 실행 오류를 별도 상태로 표시하고 실제 메시지를 확인한다. |
| 78 | Comet | [Comet Platform](https://www.comet.com/docs/v2/guides/comet-ui/overview/) | 반영: 실험·프로젝트·모델을 구분하고 현재 실행을 명시한다. |
| 79 | Comet | [Overview](https://www.comet.com/docs/v2/guides/comet-ui/experiment-management/project-pages/overview/) | 후속: 여러 실험이 생기면 프로젝트 수준 개요를 구성한다. |
| 80 | Comet | [Project Panels page](https://www.comet.com/docs/v2/guides/comet-ui/experiment-management/project-pages/project-panels-page/) | 반영: 관련 그래프를 같은 패널 영역으로 묶어 탐색 부담을 줄인다. |
| 81 | Comet | [Scatter Chart](https://www.comet.com/docs/v2/guides/comet-ui/experiment-management/visualizations/scatter-chart/) | 후속: 여러 실험 결과가 생기면 검색 시간과 성공률을 비교한다. |
| 82 | Comet | [Parallel Coordinates Chart](https://www.comet.com/docs/v2/guides/comet-ui/experiment-management/visualizations/parallel-coordinate-chart/) | 후속: 충분한 실험과 다변량 설정이 쌓인 뒤 검토한다. |
| 83 | Comet | [Scalar Chart](https://www.comet.com/docs/v2/guides/comet-ui/experiment-management/visualizations/scalar-chart/) | 반영: 핵심 수치 카드의 단위와 집계 범위를 명확히 쓴다. |
| 84 | Comet | [Logged Curve](https://www.comet.com/docs/v2/guides/comet-ui/experiment-management/visualizations/logged-curve/) | 후속: 실제 학습·반복 기록이 있을 때만 연속 추이를 표시한다. |
| 85 | Comet | [Curated Custom Python Panels](https://www.comet.com/docs/v2/guides/comet-ui/experiment-management/visualizations/comet-panels/) | 후속: 질문 데이터 형태에 맞춘 전문 분석 패널로 확장한다. |
| 86 | LangSmith | [Set up LLM-as-a-judge online evaluators](https://docs.langchain.com/langsmith/online-evaluations-llm-as-judge/) | 후속: 판단 기준·필터·표본 설정을 결과와 함께 보이도록 한다. |
| 87 | LangSmith | [Set up decision model online evaluators](https://docs.langchain.com/langsmith/online-evaluations-decision-models/) | 후속: 여러 판정 방식의 결과를 한 점수로 혼동하지 않는다. |
| 88 | LangSmith | [Set up multi-turn online evaluators](https://docs.langchain.com/langsmith/online-evaluations-multi-turn/) | 후속: 다중 턴 평가를 현재 단일 질문 평가와 구분한다. |
| 89 | LangSmith | [Set up online code evaluators](https://docs.langchain.com/langsmith/online-evaluations-code/) | 후속: 평가 규칙과 적용 대상을 설정 화면에 함께 기록한다. |
| 90 | LangSmith | [Set up composite online evaluators](https://docs.langchain.com/langsmith/online-evaluations-composite/) | 후속: 복합 점수를 도입하면 구성 요소를 확인할 수 있게 한다. |
| 91 | Langfuse | [Core Concepts](https://langfuse.com/docs/evaluation/core-concepts/) | 반영: 평가 기준과 점수의 의미를 안내 화면에 유지한다. |
| 92 | Langfuse | [Scores](https://langfuse.com/docs/evaluation/scores/overview/) | 반영: 저장된 점수와 사람이 작성한 해석을 구분한다. |
| 93 | Langfuse | [Manual Scores via UI](https://langfuse.com/docs/evaluation/evaluation-methods/scores-via-ui/) | 후속: 사람이 매긴 점수를 자동 평가 점수와 별도로 표시한다. |
| 94 | Langfuse | [LLM-as-a-Judge](https://langfuse.com/docs/evaluation/evaluation-methods/llm-as-a-judge/) | 후속: 현재 검색 정답 평가와 생성 답변 평가를 다른 영역으로 구분한다. |
| 95 | Langfuse | [Code evaluators](https://langfuse.com/docs/evaluation/evaluation-methods/code-evaluators/) | 후속: 평가 코드 버전과 지표 정의를 함께 추적한다. |
| 96 | Langfuse | [Annotation Queues](https://langfuse.com/docs/evaluation/evaluation-methods/annotation-queues/) | 후속: 미성공 사례를 사람이 검토할 수 있는 작업 흐름을 준비한다. |
| 97 | Metabase | [Dashboard heading and text cards](https://www.metabase.com/docs/latest/dashboards/dashboard-markdown/) | 반영: 지표 숫자와 해석 문장을 카드 안에서 함께 읽는다. |
| 98 | Metabase | [Linked filters](https://www.metabase.com/docs/latest/dashboards/linked-filters/) | 후속: 질문 메타데이터 연결 후 필터 간 관계를 명확히 한다. |
| 99 | Metabase | [Charts with multiple series](https://www.metabase.com/docs/latest/dashboards/multiple-series/) | 반영: 정책 문서와 근거 청크를 같은 축의 다른 계열로 비교한다. |
| 100 | Metabase | [Actions on dashboards](https://www.metabase.com/docs/latest/dashboards/actions/) | 반영: 실제로 동작하는 질문 상세 이동 버튼을 제공한다. |
| 101 | Metabase | [Dashboards overview](https://www.metabase.com/docs/latest/dashboards/start/) | 반영: 개요·전체 수치·개별 사례·설정을 목적별로 구분한다. |
