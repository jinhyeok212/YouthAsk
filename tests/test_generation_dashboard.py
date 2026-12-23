"""Generation fixture, coverage, pairing and screen behavior checks; no paid APIs."""

from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

from dashboard.generation_data import (
    GenerationError,
    comparison_problems,
    discover_generation_runs,
    load_generation_run,
    metric_summary,
    paired_metric,
)
from scripts.create_generation_mock import write_mock_runs

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def mock_runs(tmp_path):
    write_mock_runs(tmp_path)
    return discover_generation_runs(tmp_path)[0]


def rewrite(run, rows):
    (run.folder / "generation_results.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
    )


def test_mock_cases_have_identical_inputs_and_only_context_count_changes(mock_runs):
    left, right = mock_runs
    assert len(left.rows) == len(right.rows) == 10
    assert not comparison_problems(left, right)
    assert all(row["data_kind"] == "mock" for run in mock_runs for row in run.rows)
    assert all(
        len(row["context"]) == run.manifest["context_count"]
        for run in mock_runs
        for row in run.rows
    )
    assert {r["mock_case"] for r in left.rows} >= {
        "normal",
        "omission",
        "incorrect_fact",
        "unsupported_claim",
        "abstention",
        "api_error",
        "evaluation_error",
        "partial_evaluation",
        "true_zero",
    }


def test_zero_is_included_and_evaluation_failure_is_excluded(mock_runs):
    left, right = mock_runs
    mean, n = metric_summary(left, "answer_correctness")
    assert n == 7
    assert mean == pytest.approx(3.75 / 7)
    assert left.by_query["mock_q010"]["metrics"]["answer_correctness"]["value"] == 0
    assert left.by_query["mock_q008"]["metrics"]["answer_correctness"]["value"] is None
    a, b, n = paired_metric(left, right, "answer_correctness")
    assert n == 6
    assert a == pytest.approx(2.75 / 6)
    assert b == pytest.approx(5 / 6)


@pytest.mark.parametrize(
    "change,match",
    [
        ("failed_zero", "null"),
        ("bool_score", "0~1"),
        ("nan_score", "0~1"),
        ("mixed_id", "다른 실험"),
        ("wrong_context", "전달 근거"),
        ("wrong_fact", "필수 사실"),
        ("duplicate_query", "중복"),
        ("negative_tokens", "토큰"),
    ],
)
def test_invalid_results_are_rejected(mock_runs, change, match):
    run = mock_runs[0]
    rows = deepcopy(run.rows)
    if change == "failed_zero":
        rows[7]["metrics"]["answer_correctness"]["value"] = 0
    elif change == "bool_score":
        rows[0]["metrics"]["answer_correctness"]["value"] = True
    elif change == "nan_score":
        rows[0]["metrics"]["answer_correctness"]["value"] = float("nan")
    elif change == "mixed_id":
        rows[0]["experiment_id"] = "another_run"
    elif change == "wrong_context":
        rows[0]["context"] = rows[0]["retrieved_contexts"][:5]
    elif change == "wrong_fact":
        rows[0]["metrics"]["required_facts_recall"]["value"] = 0.5
    elif change == "duplicate_query":
        rows[1]["query_id"] = rows[0]["query_id"]
    elif change == "negative_tokens":
        rows[0]["input_tokens"] = -1
    rewrite(run, rows)
    with pytest.raises(GenerationError, match=match):
        load_generation_run(run.folder)


def test_abstention_and_api_error_are_different(mock_runs):
    run = mock_runs[0]
    assert run.by_query["mock_q006"]["generation_status"] == "success"
    assert run.by_query["mock_q006"]["answer_status"] == "abstained"
    assert run.by_query["mock_q007"]["generation_status"] == "failed"
    assert run.by_query["mock_q007"]["generated_answer"] is None
    assert run.by_query["mock_q007"]["missing_fact_ids"] == []


@pytest.mark.parametrize(
    "field", ["prompt_version", "temperature", "llm_model", "evaluator_version"]
)
def test_incompatible_runs_do_not_produce_paired_differences(mock_runs, field):
    left, right = mock_runs
    right.manifest["comparison"][field] = "different"
    assert comparison_problems(left, right)
    assert paired_metric(left, right, "faithfulness") == (None, None, 0)


def test_different_retrieved_context_or_reference_blocks_comparison(mock_runs):
    left, right = mock_runs
    right.rows[0]["reference_answer"] = "different reference"
    assert any("mock_q001" in message for message in comparison_problems(left, right))


def app_for(monkeypatch, root):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(
        sys, "argv", ["app.py", "--view", "generation", "--generation-results", str(root)]
    )
    return AppTest.from_file(str(ROOT / "dashboard/app.py"), default_timeout=60).run()


def test_four_generation_pages_and_metric_specific_pair_counts(mock_runs, monkeypatch):
    app = app_for(monkeypatch, mock_runs[0].folder.parent)
    assert not app.exception
    assert app.sidebar.radio[0].options == ["전체 요약", "실험 비교", "답변 상세", "실패 분석"]
    assert any("MOCK" in item.value for item in app.warning)
    assert app.metric[0].value == "53.6%"
    assert any("평가 완료 7/10" in item.value for item in app.caption)
    app.sidebar.radio[0].set_value("실험 비교").run()
    assert not app.exception
    assert len(app.get("plotly_chart")) == 3
    frame = next(frame.value for frame in app.dataframe if "공통 평가 질문" in frame.value.columns)
    assert frame.iloc[0]["공통 평가 질문"] == 6
    app.sidebar.radio[0].set_value("답변 상세").run()
    assert not app.exception
    app.selectbox(key="generation_query_id").set_value("mock_q010").run()
    assert not app.exception
    assert all(
        "0.0%" in frame.value["점수·상태"].tolist()
        for frame in app.dataframe
        if "점수·상태" in frame.value.columns
    )
    app.sidebar.radio[0].set_value("실패 분석").run()
    app.selectbox(key="generation_failure_type").set_value("평가 오류").run()
    assert not app.exception
    assert any(
        "mock_q008" in frame.value["질문 ID"].tolist()
        for frame in app.dataframe
        if "질문 ID" in frame.value.columns
    )
    app.button(key="generation_open_detail").click().run()
    assert not app.exception
    assert app.sidebar.radio[0].value == "답변 상세"


def test_generation_missing_input_does_not_silently_use_demo_data(tmp_path, monkeypatch):
    app = app_for(monkeypatch, tmp_path / "missing")
    assert not app.exception
    assert any("Generation 결과가 없습니다" in item.value for item in app.info)
    assert not app.metric


@pytest.mark.parametrize(
    "path,value,field",
    [
        (("context_count",), 3.0, "context_count"),
        (("context_count",), "3", "context_count"),
        (("context_count",), True, "context_count"),
        (("context_count",), None, "context_count"),
        (("retrieval_max_k",), 5.0, "retrieval_max_k"),
        (("condition_id",), {}, "condition_id"),
        (("data_kind",), ["mock"], "data_kind"),
        (("query_count",), "10", "query_count"),
        (("comparison", "temperature"), False, "temperature"),
        (("comparison", "top_p"), "1", "top_p"),
        (("comparison", "max_output_tokens"), 512.0, "max_output_tokens"),
    ],
)
def test_manifest_bad_field_types_report_the_field_instead_of_crashing(
    mock_runs, path, value, field
):
    run = mock_runs[0]
    manifest = deepcopy(run.manifest)
    target = manifest
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    (run.folder / "generation_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(GenerationError, match=field):
        load_generation_run(run.folder)


@pytest.mark.parametrize(
    "field,value,match",
    [
        ("context_count", 3.0, "context_count"),
        ("context_count", "3", "context_count"),
        ("generation_status", {}, "generation_status"),
        ("answer_status", ["answered"], "answer_status"),
    ],
)
def test_question_bad_types_report_the_question_and_field(mock_runs, field, value, match):
    run = mock_runs[0]
    rows = deepcopy(run.rows)
    rows[0][field] = value
    rewrite(run, rows)
    with pytest.raises(GenerationError, match=f"mock_q001.*{match}"):
        load_generation_run(run.folder)


def test_float_rank_and_non_scalar_metric_status_are_rejected(mock_runs):
    run = mock_runs[0]
    rows = deepcopy(run.rows)
    rows[0]["retrieved_contexts"][0]["rank"] = 1.0
    rewrite(run, rows)
    with pytest.raises(GenerationError, match="retrieved_contexts.rank"):
        load_generation_run(run.folder)
    rows = deepcopy(run.rows)
    rows[0]["metrics"]["faithfulness"]["status"] = {"value": "evaluated"}
    rewrite(run, rows)
    with pytest.raises(GenerationError, match="평가 상태"):
        load_generation_run(run.folder)


def test_bad_manifest_remains_a_visible_warning_with_other_valid_runs(mock_runs, monkeypatch):
    bad = mock_runs[0]
    manifest = deepcopy(bad.manifest)
    manifest["context_count"] = 3.0
    (bad.folder / "generation_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    app = app_for(monkeypatch, bad.folder.parent)
    assert not app.exception
    assert any("context_count" in item.value and "정수" in item.value for item in app.warning)
    assert app.sidebar.selectbox(key="generation_run").value == mock_runs[1].experiment_id
    assert app.metric[0].value == "87.5%"


def test_answer_findings_use_recorded_reasons_and_keep_unevaluated_separate(mock_runs):
    from dashboard.generation_views import answer_findings

    rows = mock_runs[0].by_query
    assert answer_findings(rows["mock_q001"]) == []
    assert (
        answer_findings(rows["mock_q006"]) == []
    )  # Abstention is not an invented quality failure.
    assert answer_findings(rows["mock_q007"]) == []  # API error already has its own banner.
    missed = answer_findings(rows["mock_q003"])
    assert any(
        "누락 1개" in label and "필수 사실 2개 중 1개 포함" in reason for label, reason in missed
    )
    assert any("재학증명서가 필요합니다." in reason for _, reason in missed)
    evaluation_failed = answer_findings(rows["mock_q008"])
    assert len(evaluation_failed) == 1
    assert "평가 실패" in evaluation_failed[0][0]
    assert "MOCK_EVALUATOR_TIMEOUT" in evaluation_failed[0][1]
    assert not any("누락" in label for label, _ in evaluation_failed)
    row = deepcopy(rows["mock_q010"])
    row["failure_types"] = []
    assert any("0점 평가" in label for label, _ in answer_findings(row))


def test_average_scope_explanation_and_failed_answer_expansion(mock_runs, monkeypatch):
    app = app_for(monkeypatch, mock_runs[0].folder.parent)
    assert not app.exception
    assert any(
        "개별 실험 평균" in item.value and "평균이 달라질 수" in item.value for item in app.caption
    )
    app.sidebar.radio[0].set_value("실험 비교").run()
    assert not app.exception
    assert any("개요와 집계 대상이 다릅니다" in item.value for item in app.caption)
    app.sidebar.radio[0].set_value("답변 상세").run()
    assert not app.exception
    normal = [item for item in app.expander if item.label == "필수 사실 포함·누락 보기"]
    assert len(normal) == 2 and not any(item.proto.expanded for item in normal)
    app.selectbox(key="generation_query_id").set_value("mock_q003").run()
    assert not app.exception
    facts = [item for item in app.expander if item.label == "필수 사실 포함·누락 보기"]
    assert facts[0].proto.expanded and not facts[1].proto.expanded
    messages = [item.value for item in app.markdown]
    assert next(i for i, text in enumerate(messages) if "먼저 확인할 내용" in text) < next(
        i
        for i, text in enumerate(messages)
        if 'class="evidence-text"' in text
        and "신분증 사본이 필요합니다." in text
        and "재학증명서" not in text
    )
    assert next(i for i, text in enumerate(messages) if "누락 · 재학증명서" in text) < next(
        i for i, text in enumerate(messages) if "포함 · 신분증" in text
    )
    app.selectbox(key="generation_query_id").set_value("mock_q008").run()
    assert not app.exception
    failed = [item for item in app.expander if item.label == "필수 사실 포함·누락 보기"]
    assert not any(item.proto.expanded for item in failed)
    assert "평가 실패" in " ".join(item.value for item in app.markdown)
