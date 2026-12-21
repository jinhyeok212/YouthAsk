from __future__ import annotations

from copy import deepcopy

import pytest

from src.evaluation.generation_evaluation_contracts import (
    validate_answer_correctness_judge_response,
    validate_evaluation_error,
    validate_evaluation_manifest,
    validate_evaluation_result,
    validate_evaluation_summary,
    validate_evaluator_input,
    validate_faithfulness_judge_response,
    validate_required_facts_recall_judge_response,
)
from src.experiments.contracts import ContractError


def _judge() -> dict:
    return {
        "provider": "test-provider",
        "model": "team-selected-model",
        "prompt_version": "metric-v1",
        "prompt_sha256": "d" * 64,
        "response_id": "response-1",
        "input_tokens": 10,
        "output_tokens": 5,
        "latency_ms": 20.0,
        "attempt_count": 1,
    }


def _reference_unit() -> dict:
    return {
        "unit_id": "unit-1",
        "unit_text": "월 최대 100만원을 지원한다.",
        "importance": "critical",
        "verdict": "correct",
        "answer_evidence": {"quote": "월 최대 100만원", "start_char": 0, "end_char": 10},
        "reason": "지원 금액이 일치한다.",
    }


def _answer_correctness() -> dict:
    return {
        "status": "evaluated",
        "status_reason": None,
        "score": 1.0,
        "reason": "모든 기준 의미 단위를 충족했다.",
        "label": "fully_correct",
        "raw_score": 1.0,
        "reference_units": [_reference_unit()],
        "error_id": None,
        "judge": _judge(),
    }


def _faithfulness() -> dict:
    return {
        "status": "evaluated",
        "status_reason": None,
        "score": 1.0,
        "reason": "평가 대상 주장이 모두 최종 Context에 근거한다.",
        "claim_count": 1,
        "supported_claim_count": 1,
        "unsupported_claim_count": 0,
        "excluded_span_count": 0,
        "supported_claims": [{
            "claim_id": "claim-1",
            "claim_text": "월 최대 100만원을 지원한다.",
            "verdict": "supported",
            "reason": "Context에 같은 내용이 있다.",
            "supporting_contexts": [{
                "rank": 1,
                "chunk_id": "chunk-1",
                "document_id": "doc-1",
                "quote": "월 최대 100만원",
                "start_char": 3,
                "end_char": 13,
            }],
        }],
        "unsupported_claims": [],
        "excluded_spans": [],
        "error_id": None,
        "judge": _judge(),
    }


def _required_facts() -> dict:
    fact = {
        "fact_id": "fact-1",
        "fact_text": "지원 금액은 월 최대 100만원이다.",
        "verdict": "satisfied",
        "reason": "답변에 명시되었다.",
    }
    return {
        "status": "evaluated",
        "status_reason": None,
        "score": 1.0,
        "reason": "승인된 필수 사실을 충족했다.",
        "approved_required_fact_count": 1,
        "pending_required_fact_count": 0,
        "satisfied_required_fact_count": 1,
        "fact_verdicts": [deepcopy(fact)],
        "matched_required_facts": [deepcopy(fact)],
        "missing_required_facts": [],
        "error_id": None,
        "judge": _judge(),
    }


def _result() -> dict:
    return {
        "schema_version": "generation-evaluation-1.0",
        "evaluation_run_id": "eval-run-1",
        "run_id": "generation-run-1",
        "experiment_id": "K01-fixed_800_ov120-k5",
        "retrieval_run_id": "retrieval-run-1",
        "query_id": "q-001",
        "query": "지원 금액은 얼마인가요?",
        "reference_answer": "월 최대 100만원을 지원합니다.",
        "generation_status": "success",
        "is_mock": False,
        "generation_error": None,
        "answer_disposition": "substantive_answer",
        "answer_disposition_reason": "정책 정보가 포함된 실질 답변이다.",
        "evaluation_status": "completed",
        "evaluation_status_reasons": [],
        "quality_score": None,
        "metrics": {
            "answer_correctness": _answer_correctness(),
            "faithfulness": _faithfulness(),
            "required_facts_recall": _required_facts(),
        },
        "evaluation_errors": [],
    }


def _not_evaluated_metric(name: str, reason: str) -> dict:
    common = {
        "status": "not_evaluated",
        "status_reason": reason,
        "score": None,
        "reason": "평가 제외 조건이다.",
        "error_id": None,
        "judge": None,
    }
    if name == "answer_correctness":
        return {**common, "label": None, "raw_score": None, "reference_units": None}
    if name == "faithfulness":
        return {
            **common,
            "claim_count": None,
            "supported_claim_count": None,
            "unsupported_claim_count": None,
            "excluded_span_count": None,
            "supported_claims": None,
            "unsupported_claims": None,
            "excluded_spans": None,
        }
    return {
        **common,
        "approved_required_fact_count": None,
        "pending_required_fact_count": None,
        "satisfied_required_fact_count": None,
        "fact_verdicts": None,
        "matched_required_facts": None,
        "missing_required_facts": None,
    }


def _set_all_not_evaluated(result: dict, reason: str) -> None:
    result["evaluation_status"] = "not_evaluated"
    result["evaluation_status_reasons"] = [reason]
    result["metrics"] = {
        name: _not_evaluated_metric(name, reason)
        for name in ("answer_correctness", "faithfulness", "required_facts_recall")
    }


def _comparison() -> dict:
    return {
        "comparison_group_id": "youthask-generation-v1",
        "variant_id": "K01",
        "context_top_k": 3,
        "reference_unit_set_id": "eval-200-reference-units-v1",
        "reference_unit_set_sha256": "a" * 64,
    }


def _evaluator() -> dict:
    return {
        "provider": None,
        "model": None,
        "prompts": {
            "answer_correctness_version": "ac-v1",
            "faithfulness_version": "faith-v1",
            "required_facts_recall_version": "rfr-v1",
        },
        "options": {},
        "supported_options": [],
        "timeout_seconds": 60,
        "max_retries": 2,
        "invalid_response_retries": 1,
        "max_concurrency": 1,
    }


def test_valid_result_passes() -> None:
    validate_evaluation_result(_result())


def test_missing_required_field_is_rejected() -> None:
    result = _result()
    del result["query_id"]
    with pytest.raises(ContractError):
        validate_evaluation_result(result)


def test_unknown_field_is_rejected() -> None:
    result = _result()
    result["unexpected"] = True
    with pytest.raises(ContractError):
        validate_evaluation_result(result)


def test_invalid_status_is_rejected() -> None:
    result = _result()
    result["metrics"]["faithfulness"]["status"] = "skipped"
    with pytest.raises(ContractError):
        validate_evaluation_result(result)


@pytest.mark.parametrize("score", [-0.01, 1.01])
def test_out_of_range_score_is_rejected(score: float) -> None:
    result = _result()
    result["metrics"]["answer_correctness"]["score"] = score
    with pytest.raises(ContractError):
        validate_evaluation_result(result)


@pytest.mark.parametrize("score", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_score_is_rejected(score: float) -> None:
    result = _result()
    result["metrics"]["answer_correctness"]["score"] = score
    with pytest.raises(ContractError):
        validate_evaluation_result(result)


def test_not_evaluated_metric_cannot_have_score() -> None:
    result = _result()
    result["metrics"]["faithfulness"] = _not_evaluated_metric(
        "faithfulness", "final_context_missing"
    )
    result["metrics"]["faithfulness"]["score"] = 0.0
    result["evaluation_status"] = "partial"
    result["evaluation_status_reasons"] = ["final_context_missing"]
    with pytest.raises(ContractError):
        validate_evaluation_result(result)


def test_partial_result_passes_with_independent_metrics() -> None:
    result = _result()
    result["metrics"]["faithfulness"] = _not_evaluated_metric(
        "faithfulness", "final_context_missing"
    )
    result["evaluation_status"] = "partial"
    result["evaluation_status_reasons"] = ["final_context_missing"]
    validate_evaluation_result(result)


def test_pending_fact_leaves_only_required_facts_recall_unevaluated() -> None:
    result = _result()
    metric = _not_evaluated_metric(
        "required_facts_recall", "required_facts_unreviewed"
    )
    metric["approved_required_fact_count"] = 2
    metric["pending_required_fact_count"] = 1
    result["metrics"]["required_facts_recall"] = metric
    result["evaluation_status"] = "partial"
    result["evaluation_status_reasons"] = ["required_facts_unreviewed"]
    validate_evaluation_result(result)


def test_mock_result_passes_and_is_not_scored() -> None:
    result = _result()
    result["is_mock"] = True
    _set_all_not_evaluated(result, "mock_excluded")
    validate_evaluation_result(result)


def test_generation_error_result_passes_and_is_not_scored() -> None:
    result = _result()
    result["generation_status"] = "error"
    result["generation_error"] = {
        "code": "provider_error",
        "message": "Generation failed.",
        "retryable": True,
    }
    result["answer_disposition"] = "not_applicable"
    _set_all_not_evaluated(result, "generation_error")
    validate_evaluation_result(result)


def test_faithfulness_bad_quote_is_rejected() -> None:
    payload = {
        "claims": [{
            "claim_id": "claim-1",
            "claim_text": "월 최대 100만원을 지원한다.",
            "answer_source": {"quote": "월 최대 100만원", "start_char": 0, "end_char": 10},
            "verdict": "supported",
            "duplicate_of": None,
            "reason": "Context 근거가 있다.",
            "supporting_contexts": [{
                "rank": 1,
                "chunk_id": "chunk-1",
                "document_id": "doc-1",
                "quote": "존재하지 않는 인용",
                "start_char": 0,
                "end_char": 10,
            }],
        }],
        "excluded_spans": [],
    }
    with pytest.raises(ContractError):
        validate_faithfulness_judge_response(
            payload,
            answer="월 최대 100만원을 지원합니다.",
            contexts=[{
                "rank": 1,
                "chunk_id": "chunk-1",
                "document_id": "doc-1",
                "text": "지원금은 월 최대 100만원입니다.",
            }],
        )


def test_duplicate_claim_id_is_rejected() -> None:
    claim = {
        "claim_id": "claim-1",
        "claim_text": "월 최대 100만원을 지원한다.",
        "answer_source": {"quote": "월 최대 100만원", "start_char": 0, "end_char": 10},
        "verdict": "unsupported",
        "duplicate_of": None,
        "reason": "최종 Context에서 근거를 찾지 못했다.",
        "supporting_contexts": [],
    }
    with pytest.raises(ContractError):
        validate_faithfulness_judge_response(
            {"claims": [deepcopy(claim), deepcopy(claim)], "excluded_spans": []},
            answer="월 최대 100만원을 지원합니다.",
            contexts=[],
        )


def test_unique_quote_repairs_untrusted_offsets() -> None:
    payload = {
        "fact_verdicts": [{
            "fact_id": "fact-1",
            "verdict": "satisfied",
            "answer_evidence": {"quote": "100만원", "start_char": 0, "end_char": 1},
            "reason": "금액이 명시되었다.",
        }]
    }
    normalised = validate_required_facts_recall_judge_response(
        payload,
        answer="지원금은 월 최대 100만원입니다.",
        expected_fact_ids=["fact-1"],
    )
    assert normalised["fact_verdicts"][0]["answer_evidence"]["start_char"] == 10
    assert normalised["fact_verdicts"][0]["answer_evidence"]["end_char"] == 15


@pytest.mark.parametrize(
    "fact_ids, expected_ids",
    [
        (["fact-1", "fact-1"], ["fact-1", "fact-2"]),
        (["fact-1"], ["fact-1", "fact-2"]),
        (["fact-1", "fact-2", "fact-3"], ["fact-1", "fact-2"]),
    ],
)
def test_fact_id_duplicate_missing_and_extra_are_rejected(
    fact_ids: list[str], expected_ids: list[str]
) -> None:
    payload = {
        "fact_verdicts": [{
            "fact_id": fact_id,
            "verdict": "missing",
            "answer_evidence": None,
            "reason": "답변에서 찾지 못했다.",
        } for fact_id in fact_ids]
    }
    with pytest.raises(ContractError):
        validate_required_facts_recall_judge_response(
            payload, answer="관련 내용이 없습니다.", expected_fact_ids=expected_ids
        )


def test_answer_correctness_enforces_frozen_reference_units() -> None:
    payload = {"reference_units": [_reference_unit()]}
    with pytest.raises(ContractError):
        validate_answer_correctness_judge_response(
            payload,
            answer="월 최대 100만원을 지원합니다.",
            expected_reference_units=[{
                "unit_id": "unit-1",
                "unit_text": "월 최대 90만원을 지원한다.",
                "importance": "critical",
            }],
        )


def test_evaluator_input_accepts_unselected_judge_model() -> None:
    payload = {
        "schema_version": "generation-evaluation-input-1.0",
        "evaluation_run_id": "eval-run-1",
        "generation_results_path": "experiments/generation/results.jsonl",
        "eval_questions_path": "data/evaluation/eval_questions.jsonl",
        "required_facts_path": "data/evaluation/required_facts.jsonl",
        "output_root": "experiments/evaluation/eval-run-1",
        "expected_question_count": 200,
        "comparison": _comparison(),
        "evaluator": _evaluator(),
    }
    validate_evaluator_input(payload)


def test_summary_cross_counts_pass() -> None:
    metric_summary = {
        "evaluated_count": 1,
        "not_evaluated_count": 0,
        "error_count": 0,
        "mean_score": 1.0,
        "mean_score_query_count": 1,
    }
    payload = {
        "schema_version": "generation-evaluation-summary-1.0",
        "evaluation_run_id": "eval-run-1",
        "run_id": "generation-run-1",
        "experiment_id": "K01-fixed_800_ov120-k5",
        "retrieval_run_id": "retrieval-run-1",
        "judge_is_mock": False,
        "expected_question_count": 1,
        "actual_generation_result_count": 1,
        "coverage": "full",
        "missing_query_ids": [],
        "extra_query_ids": [],
        "generation_status_counts": {"success": 1, "error": 0, "abstained": 0},
        "mock_counts": {"mock": 0, "live": 1},
        "non_mock_success_count": 1,
        "answer_disposition_counts": {
            "substantive_answer": 1,
            "natural_language_abstention": 0,
            "non_answer": 0,
            "not_applicable": 0,
        },
        "evaluation_status_counts": {
            "completed": 1, "partial": 0, "not_evaluated": 0, "error": 0
        },
        "metrics": {
            "answer_correctness": deepcopy(metric_summary),
            "faithfulness": deepcopy(metric_summary),
            "required_facts_recall": deepcopy(metric_summary),
        },
        "reason_counts": {},
        "quality_score": None,
        "comparison": _comparison(),
    }
    validate_evaluation_summary(payload)


def test_manifest_and_error_contracts_pass() -> None:
    artifact = {"path": "input.jsonl", "sha256": "b" * 64, "row_count": 1}
    manifest = {
        "schema_version": "generation-evaluation-manifest-1.0",
        "evaluation_run_id": "eval-run-1",
        "run_id": "generation-run-1",
        "experiment_id": "K01-fixed_800_ov120-k5",
        "retrieval_run_id": "retrieval-run-1",
        "judge_is_mock": False,
        "status": "completed",
        "metric_contract_version": "generation-metrics-v1",
        "natural_language_abstention_policy_version": "abstention-v1",
        "score_range": {"minimum": 0, "maximum": 1, "unevaluated_value": None},
        "faithfulness_evidence_policy": {
            "source": "generation_results.contexts[].text",
            "fallback_to_retrieval": False,
            "fallback_to_chunk_store": False,
            "requires_all_context_text": True,
        },
        "evaluator": _evaluator(),
        "evaluator_config_sha256": "c" * 64,
        "reference_unit_set_id": "eval-200-reference-units-v1",
        "reference_unit_set_sha256": "a" * 64,
        "inputs": {
            "generation_results": deepcopy(artifact),
            "eval_questions": deepcopy(artifact),
            "required_facts": {
                **artifact,
                "approved_row_count": 1,
                "pending_row_count": 0,
                "pending_query_ids": [],
            },
        },
        "comparison": _comparison(),
        "expected_question_count": 1,
        "actual_generation_result_count": 1,
        "missing_query_ids": [],
        "extra_query_ids": [],
        "processed_query_count": 1,
        "pending_query_ids": [],
        "started_at_utc": "2026-12-20T00:00:00Z",
        "finished_at_utc": "2026-12-20T00:01:00Z",
        "git_commit": None,
        "git_dirty": None,
    }
    validate_evaluation_manifest(manifest)

    error = {
        "schema_version": "generation-evaluation-error-1.0",
        "error_id": "err-1",
        "evaluation_run_id": "eval-run-1",
        "run_id": "generation-run-1",
        "experiment_id": "K01-fixed_800_ov120-k5",
        "retrieval_run_id": "retrieval-run-1",
        "query_id": "q-001",
        "error_scope": "metric",
        "metric": "faithfulness",
        "stage": "judge_response_validation",
        "code": "invalid_quote",
        "message": "Judge quote was not found in final Context.",
        "retryable": True,
        "created_at_utc": "2026-12-20T00:00:30Z",
    }
    validate_evaluation_error(error)
