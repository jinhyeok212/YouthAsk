"""Artifact consistency and rendered UI tests; fixtures are synthetic test data."""

import json
from pathlib import Path
import sys

import pytest

from dashboard.app import ResultError, load_results

ROOT = Path(__file__).resolve().parents[1]


def write_json(folder, name, data):
    (folder / name).write_text(json.dumps(data), encoding="utf-8")


def write_rows(folder, name, rows):
    (folder / name).write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


@pytest.fixture
def bundle(tmp_path):
    config = {
        "experiment_id": "test_run",
        "dataset": {"version": "test_docs"},
        "evaluation": {"version": "test_eval", "ks": [1, 3, 5]},
        "retrieval": {"evaluation_max_k": 5},
        "chunking": {"size": 800, "overlap": 0},
        "embedding": {"normalize": False},
    }
    manifest = {
        "experiment_id": "test_run",
        "status": "PARTIAL_SUCCESS",
        "evaluation": {"ks": [1, 3, 5]},
        "retrieval": {"evaluation_max_k": 5},
        "index": {"index_count": 5, "reused": False},
    }
    rows = [
        {
            "query_id": "q1",
            "runtime_error": None,
            "document_first_relevant_rank": 1,
            "chunk_first_relevant_rank": 3,
            "document_mrr": 1,
            "chunk_mrr": 1 / 3,
            "document_hit_at_1": 1,
            "document_hit_at_3": 1,
            "document_hit_at_5": 1,
            "chunk_hit_at_1": 0,
            "chunk_hit_at_3": 1,
            "chunk_hit_at_5": 1,
        },
        {
            "query_id": "q2",
            "runtime_error": "test error",
            "document_first_relevant_rank": None,
            "chunk_first_relevant_rank": None,
            "document_mrr": 0,
            "chunk_mrr": 0,
            "document_hit_at_1": 0,
            "document_hit_at_3": 0,
            "document_hit_at_5": 0,
            "chunk_hit_at_1": 0,
            "chunk_hit_at_3": 0,
            "chunk_hit_at_5": 0,
        },
    ]
    summary = {
        "evaluation_query_count": 2,
        "retrieval_failure_count": 1,
        "evaluation_ks": [1, 3, 5],
        "document_hit_at_1": 0.5,
        "document_hit_at_3": 0.5,
        "document_hit_at_5": 0.5,
        "chunk_hit_at_1": 0,
        "chunk_hit_at_3": 0.5,
        "chunk_hit_at_5": 0.5,
        "document_mrr": 0.5,
        "chunk_mrr": 1 / 6,
        "average_retrieval_latency_ms": 12.34567,
        "p95_retrieval_latency_ms": 12.34567,
    }
    traces = [
        {"query_id": "q1", "results": [{"rank": i} for i in range(1, 6)]},
        {"query_id": "q2", "results": [], "error": "test error"},
    ]
    for name, data in [
        ("resolved_config.json", config),
        ("experiment_manifest.json", manifest),
        ("metrics_summary.json", summary),
    ]:
        write_json(tmp_path, name, data)
    write_rows(tmp_path, "metrics_by_query.jsonl", rows)
    write_rows(tmp_path, "retrieval_results.jsonl", traces)
    return tmp_path


def test_saved_scores_counts_and_mrr_scope(bundle):
    result = load_results(bundle)
    assert result.summary["chunk_mrr"] == 1 / 6
    assert result.counts["chunk_hit_at_5"] == 1
    assert result.counts["chunk_hit_at_1"] == 0
    assert result.mrr_label == "MRR@5"
    assert result.incomplete_results == 0


def test_query_file_missing_keeps_official_scores_without_guessing_counts(bundle):
    (bundle / "metrics_by_query.jsonl").unlink()
    result = load_results(bundle)
    assert result.summary["chunk_hit_at_5"] == 0.5
    assert result.counts == {}
    assert result.warnings


def test_missing_trace_does_not_guess_mrr_scope(bundle):
    (bundle / "retrieval_results.jsonl").unlink()
    assert load_results(bundle).mrr_k is None


def test_mixed_experiment_files_are_rejected(bundle):
    write_json(bundle, "resolved_config.json", {"experiment_id": "other_run"})
    with pytest.raises(ResultError, match="실험 ID"):
        load_results(bundle)


def test_duplicate_query_ids_are_rejected(bundle):
    rows = [
        json.loads(line) for line in (bundle / "metrics_by_query.jsonl").read_text().splitlines()
    ]
    rows[1]["query_id"] = rows[0]["query_id"]
    write_rows(bundle, "metrics_by_query.jsonl", rows)
    with pytest.raises(ResultError, match="질문 수·ID"):
        load_results(bundle)


@pytest.mark.parametrize("value", [-0.1, 1.1, float("nan"), float("inf"), True, "0.5"])
def test_invalid_scores_are_rejected(bundle, value):
    summary = json.loads((bundle / "metrics_summary.json").read_text())
    summary["chunk_hit_at_5"] = value
    write_json(bundle, "metrics_summary.json", summary)
    with pytest.raises(ResultError, match="0~1"):
        load_results(bundle)


def test_disagreement_with_official_summary_is_rejected(bundle):
    summary = json.loads((bundle / "metrics_summary.json").read_text())
    summary["chunk_hit_at_5"] = 1
    write_json(bundle, "metrics_summary.json", summary)
    with pytest.raises(ResultError, match="공식 요약"):
        load_results(bundle)


def test_missing_metric_is_not_filled_with_zero(bundle):
    summary = json.loads((bundle / "metrics_summary.json").read_text())
    del summary["chunk_hit_at_5"]
    write_json(bundle, "metrics_summary.json", summary)
    result = load_results(bundle)
    assert "chunk_hit_at_5" not in result.summary
    assert "chunk_hit_at_5" not in result.counts


def test_short_results_are_separate_from_official_runtime_errors(bundle):
    traces = [
        {"query_id": "q1", "results": [{"rank": i} for i in range(1, 5)]},
        {"query_id": "q2", "results": [], "error": "test error"},
    ]
    write_rows(bundle, "retrieval_results.jsonl", traces)
    result = load_results(bundle)
    assert result.incomplete_results == 1
    assert result.summary["retrieval_failure_count"] == 1


def test_trace_beyond_declared_depth_is_rejected(bundle):
    write_rows(
        bundle,
        "retrieval_results.jsonl",
        [
            {"query_id": "q1", "results": [{}] * 6},
            {"query_id": "q2", "results": [], "error": "test error"},
        ],
    )
    with pytest.raises(ResultError, match="평가 범위"):
        load_results(bundle)


def test_malformed_search_item_is_rejected_before_drilldown(bundle):
    write_rows(
        bundle,
        "retrieval_results.jsonl",
        [
            {"query_id": "q1", "results": ["invalid search item"]},
            {"query_id": "q2", "results": [], "error": "test error"},
        ],
    )
    with pytest.raises(ResultError, match="평가 범위"):
        load_results(bundle)


def run_app(monkeypatch, folder):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(sys, "argv", ["app.py"])
    monkeypatch.setenv("YOUTHASK_RESULTS_DIR", str(folder))
    monkeypatch.setenv("YOUTHASK_SMOKE_TEST", "1")
    return AppTest.from_file(str(ROOT / "dashboard/app.py"), default_timeout=60).run()


def test_rendered_cards_charts_and_smoke_notice(bundle, monkeypatch):
    app = run_app(monkeypatch, bundle)
    assert not app.exception
    assert not app.error
    assert len(app.get("plotly_chart")) == 1
    assert app.sidebar.radio[0].options == [
        "실험 개요",
        "전체 지표",
        "질문별 분석",
        "실험 설정",
        "지표 안내",
    ]
    assert any("소규모 연동 점검" in item.value for item in app.markdown)
    values = [(metric.label, metric.value) for metric in app.metric]
    assert app.metric[0].label == "상위 5개 근거 성공률"
    assert ("상위 5개 근거 성공률", "50.0%") in values
    assert ("청크 MRR@5", "0.17") in values
    assert ("평균 검색 시간", "12.3 ms") in values
    hit_chart = json.loads(app.get("plotly_chart")[0].proto.spec)
    assert hit_chart["data"][0]["text"] == ["50.0%"] * 3
    assert "%{y:.1%}" in hit_chart["data"][0]["hovertemplate"]
    app.sidebar.radio[0].set_value("전체 지표").run()
    assert not app.exception
    mrr_chart = json.loads(app.get("plotly_chart")[1].proto.spec)
    assert mrr_chart["data"][0]["text"] == ["0.50", "0.17"]
    assert "%{y:.2f}" in mrr_chart["data"][0]["hovertemplate"]


def test_missing_results_shows_error_without_metrics(tmp_path, monkeypatch):
    app = run_app(monkeypatch, tmp_path / "missing")
    assert not app.exception
    assert app.error
    assert not app.metric


def test_all_runtime_errors_do_not_display_zero_latency(bundle, monkeypatch):
    summary = json.loads((bundle / "metrics_summary.json").read_text())
    summary["retrieval_failure_count"] = 2
    for key in summary:
        if "_hit_at_" in key or key.endswith("_mrr") or key.endswith("_ms"):
            summary[key] = 0
    write_json(bundle, "metrics_summary.json", summary)
    (bundle / "metrics_by_query.jsonl").unlink()
    write_rows(
        bundle,
        "retrieval_results.jsonl",
        [{"query_id": f"q{i}", "results": [], "error": "test error"} for i in [1, 2]],
    )
    app = run_app(monkeypatch, bundle)
    assert not app.exception
    times = [
        metric.value for metric in app.metric if metric.label in ("평균 검색 시간", "p95 검색 시간")
    ]
    assert times == ["측정 불가"] * 2


def test_long_latency_uses_seconds_without_changing_source(bundle, monkeypatch):
    summary = json.loads((bundle / "metrics_summary.json").read_text())
    summary["average_retrieval_latency_ms"] = 4222.4129625
    summary["p95_retrieval_latency_ms"] = 21772.1885
    write_json(bundle, "metrics_summary.json", summary)
    before = (bundle / "metrics_summary.json").read_bytes()
    app = run_app(monkeypatch, bundle)
    assert not app.exception
    values = [(metric.label, metric.value) for metric in app.metric]
    assert ("평균 검색 시간", "4.2초") in values
    assert ("p95 검색 시간", "21.8초") in values
    assert (bundle / "metrics_summary.json").read_bytes() == before


def test_previous_information_remains_accessible(bundle, monkeypatch):
    app = run_app(monkeypatch, bundle)
    app.sidebar.radio[0].set_value("전체 지표").run()
    assert not app.exception
    for label in ["Hit@1", "Hit@3", "Hit@5", "MRR@5"]:
        assert sum(metric.label == label for metric in app.metric) == 2
    app.sidebar.radio[0].set_value("실험 설정").run()
    assert not app.exception
    values = [(metric.label, metric.value) for metric in app.metric]
    assert ("평가 질문 수", "2개") in values
    assert ("정상 처리", "1개") in values
    assert ("검색 실행 오류", "1개") in values
    labels = set()
    for frame in app.dataframe:
        if "항목" in frame.value.columns:
            labels.update(frame.value["항목"])
    assert {
        "실험 ID",
        "실험명",
        "데이터 구분",
        "실행 상태",
        "공식 상태",
        "결과 저장 시각",
        "데이터 조회 시각",
        "데이터셋 버전",
        "평가셋 버전",
        "검색 대상 문서 수",
        "청크 크기",
        "겹침 크기",
        "분할 단위",
        "모델명",
        "리비전",
        "벡터 차원",
        "정규화",
        "인덱스 버전",
        "컬렉션명",
        "저장된 청크 수",
        "재사용",
        "거리 계산",
        "평가 검색 개수",
        "Hit 평가 지점",
        "MRR 범위",
        "점수 분모",
        "오류 처리 설정",
        "평균 검색 시간",
        "p95 검색 시간",
        "측정 범위",
        "제외 범위",
        "워밍업 분리",
        "코드 버전",
    } <= labels
    app.sidebar.radio[0].set_value("지표 안내").run()
    assert not app.exception
    assert "실험 비교·후보 선정 기준" in [item.label for item in app.expander]


def test_overview_opens_actual_runtime_error_record(bundle, monkeypatch):
    app = run_app(monkeypatch, bundle)
    app.button[0].click().run()
    assert not app.exception
    assert app.sidebar.radio[0].value == "질문별 분석"
    assert app.selectbox[0].value == "실행 오류"
    assert app.dataframe[0].value["질문 ID"].tolist() == ["q2"]
    assert any(item.value == "test error" for item in app.error)


def test_query_search_and_hit_selector_do_not_recompute_mrr(bundle, monkeypatch):
    app = run_app(monkeypatch, bundle)
    app.session_state["hit_k"] = 1
    app.run()
    assert not app.exception
    assert app.metric[0].label == "상위 1개 근거 성공률"
    assert app.metric[0].value == "0.0%"
    assert ("청크 MRR@5", "0.17") in [(metric.label, metric.value) for metric in app.metric]
    chart = json.loads(app.get("plotly_chart")[0].proto.spec)
    assert chart["data"][0]["marker"]["opacity"] == [1, 0.55, 0.55]
    assert "MRR@5" in " ".join(item.value for item in app.caption)
    app.sidebar.radio[0].set_value("질문별 분석").run()
    app.text_input[0].set_value("q1").run()
    assert not app.exception
    assert app.dataframe[0].value["질문 ID"].tolist() == ["q1"]
    assert app.dataframe[0].value["청크 RR"].tolist() == ["0.33"]


def test_saved_latency_distribution_keeps_slow_first_query(bundle, monkeypatch):
    rows = [
        json.loads(line) for line in (bundle / "metrics_by_query.jsonl").read_text().splitlines()
    ]
    rows[0]["retrieval_latency_ms"] = 21772.1885
    write_rows(bundle, "metrics_by_query.jsonl", rows)
    app = run_app(monkeypatch, bundle)
    assert not app.exception
    assert len(app.get("plotly_chart")) == 2
    chart = json.loads(app.get("plotly_chart")[1].proto.spec)
    assert chart["data"][0]["y"] == [21.7721885]
    assert chart["data"][0]["text"] == ["21.8"]
    assert "%{y:.1f}" in chart["data"][0]["hovertemplate"]


def test_missing_question_rows_does_not_offer_invented_failures(bundle, monkeypatch):
    (bundle / "metrics_by_query.jsonl").unlink()
    app = run_app(monkeypatch, bundle)
    assert not app.exception
    assert app.button[0].disabled
    app.sidebar.radio[0].set_value("질문별 분석").run()
    assert not app.exception
    assert not app.dataframe
    assert any("metrics_by_query.jsonl" in item.value for item in app.info)


def test_takeaway_precedes_scores_and_opens_error_questions(bundle, monkeypatch):
    app = run_app(monkeypatch, bundle)
    assert not app.exception
    assert any("검색 실행 오류가 1개" in item.value for item in app.markdown)
    assert app.button[0].label == "오류 질문 확인"
    assert len(app.metric) == 5  # three quality cards and two timing metrics
    assert "정상 처리 질문" not in [m.label for m in app.metric]
    app.button[0].click().run()
    assert not app.exception
    assert app.selectbox[0].value == "실행 오류"


def test_question_table_starts_with_three_columns_and_retains_details(bundle, monkeypatch):
    app = run_app(monkeypatch, bundle)
    app.sidebar.radio[0].set_value("질문별 분석").run()
    assert not app.exception
    assert list(app.dataframe[0].proto.column_order) == ["질문", "검색 결과", "검색 시간"]
    app.checkbox[0].check().run()
    assert not app.exception
    assert not list(app.dataframe[0].proto.column_order)
    assert {"질문 ID", "청크 RR", "청크 첫 정답 순위", "처리 상태"} <= set(
        app.dataframe[0].value.columns
    )


def test_takeaway_uses_counts_and_never_guesses_from_percentages():
    from dashboard.app import ResultData, overview_takeaway

    data = ResultData(
        {},
        {},
        {"evaluation_query_count": 8, "retrieval_failure_count": 0},
        [1, 3, 5],
        counts={"document_hit_at_5": 8, "chunk_hit_at_5": 7},
    )
    message, action, target = overview_takeaway(data, 5)
    assert "정답 정책은 8개, 정답 근거는 7개" in message
    assert "근거를 놓친 1개" in message
    assert target == "근거 미성공"
    data.counts = {}
    data.summary["chunk_hit_at_5"] = 0.875
    message, action, target = overview_takeaway(data, 5)
    assert "기록이 필요" in message
    assert "7개" not in message
    assert target == "전체"
