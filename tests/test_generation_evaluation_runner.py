from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from src.common.io import read_jsonl, sha256_file, write_jsonl
from src.evaluation.generation_evaluation_contracts import (
    validate_evaluation_error,
    validate_evaluation_manifest,
    validate_evaluation_result,
    validate_evaluation_summary,
)
from src.evaluation.judge_client import JudgeError, MockJudgeClient, RawJudgeResponse
from src.experiments.contracts import ContractError
from src.experiments.generation_evaluation_runner import (
    ERRORS_NAME,
    MANIFEST_NAME,
    RESULTS_NAME,
    SUMMARY_NAME,
    run_generation_evaluation,
    validate_generation_evaluation_config_pair,
)

ANSWER = "청년에게 월 10만원을 지원합니다."
CONTEXT_TEXT = "이 정책은 청년에게 월 10만원을 지원합니다."


def _question(query_id: str) -> dict:
    return {
        "query_id": query_id,
        "query": f"{query_id}의 지원 금액은 얼마인가요?",
        "reference_answer": "청년에게 월 10만원을 지원합니다.",
    }


def _contexts(query_id: str, count: int = 3) -> list[dict]:
    return [
        {
            "rank": rank,
            "chunk_id": f"{query_id}-chunk-{rank}",
            "document_id": f"{query_id}-doc-{rank}",
            "title": "정책",
            "url": None,
            "text": CONTEXT_TEXT if rank == 1 else f"추가 최종 Context {rank}",
        }
        for rank in range(1, count + 1)
    ]


def _generation(query_id: str, *, context_count: int = 3, **changes) -> dict:
    row = {
        "schema_version": "1.0",
        "run_id": "generation-run-1",
        "experiment_id": "generation-k01-v1",
        "query_id": query_id,
        "model": "generator-model",
        "requested_model": "generator-model",
        "provider": "openai",
        "is_mock": False,
        "generation_config": {
            "options": {},
            "supported_options": [],
            "timeout_seconds": 10,
            "max_retries": 1,
        },
        "prompt_version": "generation-v1",
        "retrieval_run_id": "retrieval-run-1",
        "contexts": _contexts(query_id, context_count),
        "answer": ANSWER,
        "input_tokens": 10,
        "output_tokens": 5,
        "generation_latency_ms": 2.5,
        "response_id": f"generation-{query_id}",
        "status": "success",
        "error": None,
    }
    row.update(changes)
    return row


def _fact(query_id: str) -> dict:
    return {
        "query_id": query_id,
        "fact_id": f"fact-{query_id}",
        "fact_text": "월 10만원을 지원한다.",
        "review_status": "approved",
    }


def _reference(query_id: str) -> dict:
    return {
        "query_id": query_id,
        "set_id": f"reference-{query_id}-v1",
        "units": [
            {
                "unit_id": f"unit-{query_id}",
                "unit_text": "월 10만원을 지원한다.",
                "importance": "critical",
            }
        ],
    }


def _answer_payload(query_id: str) -> dict:
    start = ANSWER.index("월 10만원")
    return {
        "reference_units": [
            {
                "unit_id": f"unit-{query_id}",
                "unit_text": "월 10만원을 지원한다.",
                "importance": "critical",
                "verdict": "correct",
                "answer_evidence": {
                    "quote": "월 10만원",
                    "start_char": start,
                    "end_char": start + len("월 10만원"),
                },
                "reason": "금액이 일치한다.",
            }
        ]
    }


def _faith_payload(query_id: str) -> dict:
    start = CONTEXT_TEXT.index("월 10만원")
    return {
        "claims": [
            {
                "claim_id": "claim-1",
                "claim_text": "청년에게 월 10만원을 지원한다.",
                "answer_source": {
                    "quote": ANSWER,
                    "start_char": 0,
                    "end_char": len(ANSWER),
                },
                "verdict": "supported",
                "duplicate_of": None,
                "reason": "최종 Context가 지원한다.",
                "supporting_contexts": [
                    {
                        "rank": 1,
                        "chunk_id": f"{query_id}-chunk-1",
                        "document_id": f"{query_id}-doc-1",
                        "quote": "월 10만원",
                        "start_char": start,
                        "end_char": start + len("월 10만원"),
                    }
                ],
            }
        ],
        "excluded_spans": [],
    }


def _fact_payload(query_id: str) -> dict:
    start = ANSWER.index("월 10만원")
    return {
        "fact_verdicts": [
            {
                "fact_id": f"fact-{query_id}",
                "verdict": "satisfied",
                "answer_evidence": {
                    "quote": "월 10만원",
                    "start_char": start,
                    "end_char": start + len("월 10만원"),
                },
                "reason": "필수 사실을 포함한다.",
            }
        ]
    }


def _raw(payload: dict, response_id: str) -> RawJudgeResponse:
    return RawJudgeResponse(
        output_text=json.dumps(payload, ensure_ascii=False),
        model="judge-model-snapshot",
        input_tokens=10,
        output_tokens=5,
        response_id=response_id,
    )


def _responses(query_ids: list[str]) -> list[RawJudgeResponse]:
    rows: list[RawJudgeResponse] = []
    for query_id in query_ids:
        rows.extend(
            [
                _raw(_answer_payload(query_id), f"answer-{query_id}"),
                _raw(_faith_payload(query_id), f"faith-{query_id}"),
                _raw(_fact_payload(query_id), f"fact-{query_id}"),
            ]
        )
    return rows


def _policy() -> dict:
    return {
        "version": "test-policy-v1",
        "critical_weight": 2.0,
        "supporting_weight": 1.0,
        "correct_credit": 1.0,
        "partial_credit": 0.5,
        "missing_credit": 0.0,
        "contradicted_credit": 0.0,
        "critical_contradiction_cap": 0.25,
        "fully_correct_min_score": 1.0,
        "partially_correct_min_score": 0.5,
    }


def _evaluator_config(max_calls: int | None = 100) -> dict:
    return {
        "provider": "mock",
        "model": "team-selected-test-model",
        "prompts": {
            "answer_correctness_version": "answer-correctness-v1",
            "faithfulness_version": "faithfulness-v1",
            "required_facts_recall_version": "required-facts-recall-v1",
        },
        "options": {},
        "supported_options": [],
        "timeout_seconds": 10,
        "max_retries": 1,
        "invalid_response_retries": 0,
        "max_concurrency": 1,
        "budget": {
            "max_calls": max_calls,
            "max_input_tokens": None,
            "max_output_tokens": None,
            "max_cost_usd": None,
        },
    }


def _write_inputs(
    root: Path,
    query_ids: list[str],
    *,
    generations: list[dict] | None = None,
    context_count: int = 3,
) -> tuple[dict, dict[str, Path]]:
    root.mkdir(parents=True, exist_ok=True)
    paths = {
        "generation_results_path": root / "generation_results.jsonl",
        "eval_questions_path": root / "eval_questions.jsonl",
        "required_facts_path": root / "required_facts.jsonl",
        "reference_units_path": root / "reference_units.jsonl",
    }
    write_jsonl(
        paths["generation_results_path"],
        generations or [_generation(query_id, context_count=context_count) for query_id in query_ids],
    )
    write_jsonl(paths["eval_questions_path"], [_question(query_id) for query_id in query_ids])
    write_jsonl(paths["required_facts_path"], [_fact(query_id) for query_id in query_ids])
    write_jsonl(paths["reference_units_path"], [_reference(query_id) for query_id in query_ids])
    config = {
        "schema_version": "generation-evaluation-runner-1.0",
        "evaluation_run_id": "evaluation-run-1",
        "inputs": {name: str(path) for name, path in paths.items()},
        "output_root": str(root / "outputs"),
        "expected_question_count": len(query_ids),
        "comparison": {
            "comparison_group_id": "generation-comparison-v1",
            "variant_id": "K01" if context_count == 3 else "K02",
            "context_top_k": context_count,
            "reference_unit_set_id": "reference-collection-v1",
            "reference_unit_set_sha256": sha256_file(paths["reference_units_path"]),
        },
        "evaluator": _evaluator_config(),
        "answer_correctness_policy": _policy(),
        "natural_language_abstention_policy": {
            "version": "test-abstention-v1",
            "type": "exact_match",
            "exact_answers": ["답변할 수 없습니다."],
            "case_sensitive": False,
            "strip": True,
        },
        "pricing": {
            "input_cost_per_million_usd": 1.0,
            "output_cost_per_million_usd": 2.0,
        },
    }
    return config, paths


def _artifact_paths(result: dict) -> tuple[Path, Path, Path, Path]:
    output = Path(result["output_dir"])
    return (
        output / RESULTS_NAME,
        output / SUMMARY_NAME,
        output / MANIFEST_NAME,
        output / ERRORS_NAME,
    )


def test_five_question_file_run_and_artifact_consistency(tmp_path: Path) -> None:
    query_ids = [f"q-{index:03d}" for index in range(1, 6)]
    config, paths = _write_inputs(tmp_path / "case", query_ids)
    source_hash = sha256_file(paths["generation_results_path"])
    client = MockJudgeClient(_responses(query_ids))

    run = run_generation_evaluation(config, judge_client=client)
    results_path, summary_path, manifest_path, errors_path = _artifact_paths(run)
    results = read_jsonl(results_path)
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors = read_jsonl(errors_path)

    assert run["status"] == "completed"
    assert len(results) == 5 and errors == [] and len(client.calls) == 15
    assert all(row["evaluation_status"] == "completed" for row in results)
    for row in results:
        validate_evaluation_result(row)
    validate_evaluation_summary(summary)
    validate_evaluation_manifest(manifest)
    assert summary["actual_generation_result_count"] == 5
    for metric in summary["metrics"].values():
        assert metric["mean_score"] == 1.0
        assert metric["mean_score_query_count"] == 5
        assert metric["evaluation_coverage"] == 1.0
    assert summary["judge_usage"]["judge_call_count"] == 15
    assert summary["judge_usage"]["input_tokens"] == 150
    assert summary["judge_usage"]["output_tokens"] == 75
    assert summary["judge_usage"]["estimated_cost_usd"] == pytest.approx(0.0003)
    assert summary["judge_is_mock"] is True
    assert manifest["judge_is_mock"] is True
    assert manifest["outputs"]["results"]["sha256"] == sha256_file(results_path)
    assert manifest["outputs"]["summary"]["sha256"] == sha256_file(summary_path)
    assert manifest["outputs"]["errors"]["sha256"] == sha256_file(errors_path)
    assert sha256_file(paths["generation_results_path"]) == source_hash


def test_missing_generation_query_is_recorded_as_partial_coverage(tmp_path: Path) -> None:
    query_ids = ["q-001", "q-002", "q-003"]
    generations = [_generation("q-001"), _generation("q-003")]
    config, _ = _write_inputs(
        tmp_path / "missing", query_ids, generations=generations
    )
    run = run_generation_evaluation(
        config, judge_client=MockJudgeClient(_responses(["q-001", "q-003"]))
    )
    summary = run["summary"]
    assert summary["coverage"] == "partial"
    assert summary["missing_query_ids"] == ["q-002"]
    assert summary["actual_generation_result_count"] == 2


@pytest.mark.parametrize("target", ["generation", "question"])
def test_duplicate_query_id_is_rejected_before_output(
    tmp_path: Path, target: str
) -> None:
    config, paths = _write_inputs(tmp_path / target, ["q-001", "q-002"])
    path = (
        paths["generation_results_path"]
        if target == "generation"
        else paths["eval_questions_path"]
    )
    rows = read_jsonl(path)
    write_jsonl(path, [rows[0], rows[0]])
    if target == "question":
        config["comparison"]["reference_unit_set_sha256"] = sha256_file(
            paths["reference_units_path"]
        )
    with pytest.raises(ContractError, match="Duplicate query_id"):
        run_generation_evaluation(config, judge_client=MockJudgeClient([]))
    assert not (Path(config["output_root"]) / config["evaluation_run_id"]).exists()


def test_runner_rejects_unselected_judge_model(tmp_path: Path) -> None:
    config, _ = _write_inputs(tmp_path / "model", ["q-001"])
    config["evaluator"]["model"] = None

    with pytest.raises(ContractError, match="model must be explicitly selected"):
        run_generation_evaluation(config, judge_client=MockJudgeClient([]))


def test_runner_rejects_judge_provider_mismatch_before_output(tmp_path: Path) -> None:
    config, _ = _write_inputs(tmp_path / "provider-mismatch", ["q-001"])
    config["evaluator"]["provider"] = "openai"

    with pytest.raises(ContractError, match="does not match evaluator.provider"):
        run_generation_evaluation(config, judge_client=MockJudgeClient([]))

    assert not (Path(config["output_root"]) / config["evaluation_run_id"]).exists()

    assert not (Path(config["output_root"]) / config["evaluation_run_id"]).exists()


def test_metric_error_is_saved_and_other_metrics_continue(tmp_path: Path) -> None:
    config, _ = _write_inputs(tmp_path / "error", ["q-001"])
    client = MockJudgeClient(
        [
            JudgeError("rate_limit", "Rate limit after retries.", retryable=True),
            _raw(_faith_payload("q-001"), "faith-q-001"),
            _raw(_fact_payload("q-001"), "fact-q-001"),
        ]
    )
    run = run_generation_evaluation(config, judge_client=client)
    results_path, _, _, errors_path = _artifact_paths(run)
    result = read_jsonl(results_path)[0]
    error = read_jsonl(errors_path)[0]

    assert run["status"] == "completed_with_errors"
    assert result["evaluation_status"] == "partial"
    assert result["metrics"]["answer_correctness"]["status"] == "error"
    assert result["metrics"]["faithfulness"]["status"] == "evaluated"
    assert result["evaluation_errors"] == [
        {"error_id": error["error_id"], "metric": "answer_correctness"}
    ]
    validate_evaluation_error(error)
    assert run["summary"]["metrics"]["answer_correctness"]["error_count"] == 1
    assert run["summary"]["metrics"]["faithfulness"]["mean_score_query_count"] == 1


def test_mock_error_abstention_and_natural_abstention_avoid_calls(tmp_path: Path) -> None:
    query_ids = ["q-001", "q-002", "q-003", "q-004"]
    generations = [
        _generation("q-001"),
        _generation("q-002", is_mock=True),
        _generation(
            "q-003",
            status="error",
            answer=None,
            response_id=None,
            error={"code": "timeout", "message": "Timeout", "retryable": True},
        ),
        _generation("q-004", answer="답변할 수 없습니다."),
    ]
    config, _ = _write_inputs(
        tmp_path / "skips", query_ids, generations=generations
    )
    client = MockJudgeClient(_responses(["q-001"]))
    run = run_generation_evaluation(config, judge_client=client)
    results = read_jsonl(Path(run["results_path"]))
    by_id = {row["query_id"]: row for row in results}
    assert len(client.calls) == 3
    assert by_id["q-002"]["metrics"]["faithfulness"]["status_reason"] == "mock_excluded"
    assert by_id["q-003"]["metrics"]["faithfulness"]["status_reason"] == "generation_error"
    assert by_id["q-004"]["answer_disposition"] == "natural_language_abstention"


def test_interrupt_then_resume_does_not_repeat_judge_calls(tmp_path: Path) -> None:
    query_ids = ["q-001", "q-002", "q-003"]
    config, _ = _write_inputs(tmp_path / "resume", query_ids)
    client = MockJudgeClient(_responses(query_ids))

    def interrupt(processed: int, _total: int, _query_id: str) -> None:
        if processed == 1:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_generation_evaluation(
            config, judge_client=client, progress_callback=interrupt
        )
    output = Path(config["output_root"]) / config["evaluation_run_id"]
    assert len(read_jsonl(output / RESULTS_NAME)) == 1
    interrupted_manifest = json.loads((output / MANIFEST_NAME).read_text(encoding="utf-8"))
    assert interrupted_manifest["status"] == "interrupted"
    assert interrupted_manifest["active_query_id"] is None
    assert len(client.calls) == 3

    resumed = run_generation_evaluation(config, judge_client=client, resume=True)
    assert resumed["status"] == "completed"
    assert len(read_jsonl(output / RESULTS_NAME)) == 3
    assert len(client.calls) == 9


def test_judge_call_cap_stops_before_next_query(tmp_path: Path) -> None:
    query_ids = ["q-001", "q-002"]
    config, _ = _write_inputs(tmp_path / "budget", query_ids)
    config["evaluator"] = _evaluator_config(max_calls=3)
    client = MockJudgeClient(_responses(query_ids))
    run = run_generation_evaluation(config, judge_client=client)
    output = Path(run["output_dir"])

    assert run["status"] == "interrupted"
    assert run["processed_query_count"] == 1
    assert run["pending_query_ids"] == ["q-002"]
    assert len(client.calls) == 3
    assert len(read_jsonl(output / RESULTS_NAME)) == 1
    assert read_jsonl(output / ERRORS_NAME)[0]["code"] == "budget_limit_reached"
    assert not (output / SUMMARY_NAME).exists()


def test_no_call_question_is_saved_after_call_cap_is_reached(tmp_path: Path) -> None:
    query_ids = ["q-001", "q-002"]
    generations = [_generation("q-001"), _generation("q-002", is_mock=True)]
    config, _ = _write_inputs(
        tmp_path / "budget-skip", query_ids, generations=generations
    )
    config["evaluator"] = _evaluator_config(max_calls=3)
    client = MockJudgeClient(_responses(["q-001"]))

    run = run_generation_evaluation(config, judge_client=client)

    assert run["status"] == "completed"
    assert len(client.calls) == 3
    assert len(read_jsonl(Path(run["results_path"]))) == 2


def test_existing_output_is_not_overwritten(tmp_path: Path) -> None:
    config, _ = _write_inputs(tmp_path / "overwrite", ["q-001"])
    first_client = MockJudgeClient(_responses(["q-001"]))
    run_generation_evaluation(config, judge_client=first_client)
    second_client = MockJudgeClient(_responses(["q-001"]))
    with pytest.raises(FileExistsError):
        run_generation_evaluation(config, judge_client=second_client)
    assert second_client.calls == []


def test_resume_rejects_changed_input_hash(tmp_path: Path) -> None:
    config, paths = _write_inputs(tmp_path / "changed", ["q-001"])
    run_generation_evaluation(
        config, judge_client=MockJudgeClient(_responses(["q-001"]))
    )
    rows = read_jsonl(paths["eval_questions_path"])
    rows[0]["query"] = "변경된 질문"
    write_jsonl(paths["eval_questions_path"], rows)
    with pytest.raises(ContractError, match="inputs or evaluation settings changed"):
        run_generation_evaluation(config, judge_client=MockJudgeClient([]), resume=True)


def test_completed_resume_rejects_tampered_output(tmp_path: Path) -> None:
    config, _ = _write_inputs(tmp_path / "tampered-output", ["q-001"])
    run = run_generation_evaluation(
        config, judge_client=MockJudgeClient(_responses(["q-001"]))
    )
    summary_path = Path(run["summary_path"])
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["quality_score"] = 0.5
    summary_path.write_text(json.dumps(summary), encoding="utf-8")

    with pytest.raises(ContractError, match="summary artifact changed"):
        run_generation_evaluation(config, judge_client=MockJudgeClient([]), resume=True)


def test_resume_rejects_changed_judge_execution_mode(tmp_path: Path) -> None:
    config, _ = _write_inputs(tmp_path / "judge-mode", ["q-001"])
    client = MockJudgeClient(_responses(["q-001"]))
    run_generation_evaluation(config, judge_client=client)
    changed_mode = MockJudgeClient([])
    changed_mode.is_mock = False

    with pytest.raises(ContractError, match="Judge execution mode changed"):
        run_generation_evaluation(config, judge_client=changed_mode, resume=True)


def test_k01_k02_same_conditions_are_validated(tmp_path: Path) -> None:
    query_ids = ["q-001"]
    k01, paths = _write_inputs(tmp_path / "pair", query_ids, context_count=3)
    k02 = deepcopy(k01)
    k02_generation = tmp_path / "pair" / "generation_results_k02.jsonl"
    write_jsonl(k02_generation, [_generation("q-001", context_count=5)])
    k02["evaluation_run_id"] = "evaluation-run-2"
    k02["inputs"]["generation_results_path"] = str(k02_generation)
    k02["comparison"] = {
        **k02["comparison"],
        "variant_id": "K02",
        "context_top_k": 5,
    }
    validate_generation_evaluation_config_pair(k01, k02)

    k02["answer_correctness_policy"]["partial_credit"] = 0.25
    with pytest.raises(ContractError, match="policy differs"):
        validate_generation_evaluation_config_pair(k01, k02)

    k02 = deepcopy(k01)
    k02["comparison"] = {
        **k02["comparison"],
        "variant_id": "K02",
        "context_top_k": 5,
    }
    k02["pricing"]["input_cost_per_million_usd"] = 3.0
    with pytest.raises(ContractError, match="pricing differs"):
        validate_generation_evaluation_config_pair(k01, k02)
