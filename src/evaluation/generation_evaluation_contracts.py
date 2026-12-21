"""Contracts and semantic validation for Generation Evaluation artifacts.

JSON Schema owns shape/type validation.  This module owns cross-field rules and
checks evidence against the exact answer/context strings supplied to a judge.
It deliberately contains no scoring runner or model calls.
"""
from __future__ import annotations

from copy import deepcopy
import json
import math
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from jsonschema import Draft202012Validator

from src.common.io import load_json
from src.experiments.contracts import ContractError

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas/generation_evaluation.schema.json"

METRIC_NAMES = ("answer_correctness", "faithfulness", "required_facts_recall")
PAYLOAD_KINDS = {
    "evaluator_input",
    "result",
    "summary",
    "manifest",
    "error",
    "answer_correctness_judge",
    "faithfulness_judge",
    "required_facts_recall_judge",
    "answer_correctness_metric",
    "faithfulness_metric",
    "required_facts_recall_metric",
}


def get_generation_evaluation_schema(kind: str) -> dict[str, Any]:
    """Return a standalone schema for one public contract definition."""
    if kind not in PAYLOAD_KINDS:
        raise ContractError(f"Unknown Generation Evaluation payload kind: {kind}")
    schema = load_json(SCHEMA_PATH)
    definitions = schema["$defs"]
    selected: dict[str, Any] = {}

    def collect(node: Any) -> None:
        if isinstance(node, dict):
            reference = node.get("$ref", "")
            prefix = "#/$defs/"
            if isinstance(reference, str) and reference.startswith(prefix):
                name = reference[len(prefix):]
                if name not in selected:
                    selected[name] = deepcopy(definitions[name])
                    collect(selected[name])
            for value in node.values():
                collect(value)
        elif isinstance(node, list):
            for value in node:
                collect(value)

    selected[kind] = deepcopy(definitions[kind])
    collect(selected[kind])
    return {"$ref": f"#/$defs/{kind}", "$defs": selected}


def _fail(message: str) -> None:
    raise ContractError(message)


def _assert_finite_json(payload: Any) -> None:
    try:
        json.dumps(payload, allow_nan=False)
    except (TypeError, ValueError):
        raise ContractError(
            "Generation Evaluation payload must contain finite JSON-compatible values"
        ) from None


def validate_generation_evaluation_payload(kind: str, payload: Mapping[str, Any]) -> None:
    """Validate one named definition from generation_evaluation.schema.json."""
    if kind not in PAYLOAD_KINDS:
        raise ContractError(f"Unknown Generation Evaluation payload kind: {kind}")
    _assert_finite_json(payload)
    validator = Draft202012Validator(get_generation_evaluation_schema(kind))
    errors = sorted(validator.iter_errors(payload), key=lambda error: str(list(error.path)))
    if errors:
        # Never interpolate values: malformed judge output can contain user data.
        paths = [".".join(map(str, error.absolute_path)) or "$" for error in errors]
        raise ContractError(
            f"Invalid Generation Evaluation {kind} fields: {', '.join(paths)}"
        )


def _require_unique(values: Iterable[str], label: str) -> None:
    seen: set[str] = set()
    for value in values:
        if value in seen:
            _fail(f"Duplicate {label}")
        seen.add(value)


def _normalise_quote(source: str, evidence: dict[str, Any], label: str) -> None:
    """Verify a quote and repair offsets only when its occurrence is unambiguous."""
    if not isinstance(source, str):
        _fail(f"{label} source must be a string")
    quote = evidence["quote"]
    start = evidence["start_char"]
    end = evidence["end_char"]
    if start < end <= len(source) and source[start:end] == quote:
        return

    occurrences: list[int] = []
    cursor = 0
    while True:
        found = source.find(quote, cursor)
        if found < 0:
            break
        occurrences.append(found)
        cursor = found + 1
    if len(occurrences) != 1:
        _fail(f"{label} quote must occur exactly once when offsets are not exact")
    evidence["start_char"] = occurrences[0]
    evidence["end_char"] = occurrences[0] + len(quote)


def _normalise_optional_answer_evidence(
    answer: str, evidence: dict[str, Any] | None, label: str
) -> None:
    if evidence is not None:
        _normalise_quote(answer, evidence, label)


def _require_evidence_for_verdict(
    verdict: str, evidence: dict[str, Any] | None, *, missing_verdict: str, label: str
) -> None:
    if verdict == missing_verdict and evidence is not None:
        _fail(f"{label} missing verdict cannot have answer evidence")
    if verdict != missing_verdict and evidence is None:
        _fail(f"{label} non-missing verdict requires answer evidence")


def validate_answer_correctness_judge_response(
    payload: Mapping[str, Any],
    *,
    answer: str,
    expected_reference_units: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Validate and offset-normalise an Answer Correctness judge response.

    ``expected_reference_units`` is the frozen unit/weight set shared by K01 and
    K02.  The judge cannot add, remove, reorder, or reweight those units.
    """
    validate_generation_evaluation_payload("answer_correctness_judge", payload)
    result = deepcopy(dict(payload))
    units = result["reference_units"]
    _require_unique((unit["unit_id"] for unit in units), "unit_id")

    actual = [
        (unit["unit_id"], unit["unit_text"], unit["importance"])
        for unit in units
    ]
    expected = [
        (unit["unit_id"], unit["unit_text"], unit["importance"])
        for unit in expected_reference_units
    ]
    if actual != expected:
        _fail("Judge reference units do not match the frozen reference unit set")

    for unit in units:
        evidence = unit["answer_evidence"]
        _require_evidence_for_verdict(
            unit["verdict"], evidence, missing_verdict="missing", label="Reference unit"
        )
        _normalise_optional_answer_evidence(answer, evidence, "Reference unit evidence")
    return result


def _index_contexts(contexts: Sequence[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    indexed: dict[str, Mapping[str, Any]] = {}
    ranks: set[int] = set()
    for context in contexts:
        for field in ("rank", "chunk_id", "document_id", "text"):
            if field not in context:
                _fail(f"Final context is missing required field: {field}")
        if (
            not isinstance(context["rank"], int)
            or isinstance(context["rank"], bool)
            or context["rank"] < 1
        ):
            _fail("Final context rank must be a positive integer")
        for field in ("chunk_id", "document_id"):
            if not isinstance(context[field], str) or not context[field].strip():
                _fail(f"Final context {field} must be a non-empty string")
        if not isinstance(context["text"], str) or not context["text"].strip():
            _fail("Final context text must be a non-empty string")
        chunk_id = context["chunk_id"]
        rank = context["rank"]
        if chunk_id in indexed:
            _fail("Duplicate final context chunk_id")
        if rank in ranks:
            _fail("Duplicate final context rank")
        indexed[chunk_id] = context
        ranks.add(rank)
    return indexed


def validate_faithfulness_judge_response(
    payload: Mapping[str, Any],
    *,
    answer: str,
    contexts: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Validate claims only against the final contexts actually sent to the LLM."""
    validate_generation_evaluation_payload("faithfulness_judge", payload)
    result = deepcopy(dict(payload))
    context_by_chunk = _index_contexts(contexts)
    claims = result["claims"]
    _require_unique((claim["claim_id"] for claim in claims), "claim_id")
    claim_ids = {claim["claim_id"] for claim in claims}

    for span in result["excluded_spans"]:
        _normalise_quote(answer, span, "Excluded span")

    for claim in claims:
        evidence = claim["answer_source"]
        if evidence is None:
            _fail("Every Faithfulness claim requires an answer_source")
        _normalise_quote(answer, evidence, "Claim answer_source")
        verdict = claim["verdict"]
        duplicate_of = claim["duplicate_of"]
        supporting_contexts = claim["supporting_contexts"]

        if verdict == "duplicate":
            if duplicate_of not in claim_ids or duplicate_of == claim["claim_id"]:
                _fail("Duplicate claim must reference a different existing claim_id")
            if supporting_contexts:
                _fail("Duplicate claim cannot contain supporting contexts")
        elif duplicate_of is not None:
            _fail("Only a duplicate claim may set duplicate_of")

        if verdict in {"supported", "contradicted"} and not supporting_contexts:
            _fail("Supported or contradicted claim requires context evidence")
        if verdict in {"unsupported", "duplicate"} and supporting_contexts:
            _fail("Unsupported or duplicate claim cannot contain context evidence")

        seen_evidence: set[tuple[str, str]] = set()
        for context_evidence in supporting_contexts:
            chunk_id = context_evidence["chunk_id"]
            source_context = context_by_chunk.get(chunk_id)
            if source_context is None:
                _fail("Context evidence references a chunk outside the final contexts")
            if (
                context_evidence["rank"] != source_context["rank"]
                or context_evidence["document_id"] != source_context["document_id"]
            ):
                _fail("Context evidence metadata does not match the final context")
            evidence_key = (chunk_id, context_evidence["quote"])
            if evidence_key in seen_evidence:
                _fail("Duplicate context evidence in claim")
            seen_evidence.add(evidence_key)
            _normalise_quote(
                source_context["text"], context_evidence, "Supporting context evidence"
            )

    claim_by_id = {claim["claim_id"]: claim for claim in claims}
    for claim in claims:
        if claim["verdict"] == "duplicate":
            target = claim_by_id[claim["duplicate_of"]]
            if target["verdict"] == "duplicate":
                _fail("Duplicate claim must reference a non-duplicate canonical claim")
    return result


def validate_required_facts_recall_judge_response(
    payload: Mapping[str, Any],
    *,
    answer: str,
    expected_fact_ids: Sequence[str],
) -> dict[str, Any]:
    """Validate a judge response against the complete approved fact-id set."""
    validate_generation_evaluation_payload("required_facts_recall_judge", payload)
    result = deepcopy(dict(payload))
    verdicts = result["fact_verdicts"]
    actual_ids = [verdict["fact_id"] for verdict in verdicts]
    _require_unique(actual_ids, "fact_id")
    _require_unique(expected_fact_ids, "expected fact_id")
    if set(actual_ids) != set(expected_fact_ids) or len(actual_ids) != len(expected_fact_ids):
        _fail("Judge fact_ids do not match the complete approved fact-id set")

    for verdict in verdicts:
        evidence = verdict["answer_evidence"]
        _require_evidence_for_verdict(
            verdict["verdict"], evidence, missing_verdict="missing", label="Required fact"
        )
        _normalise_optional_answer_evidence(answer, evidence, "Required fact evidence")
    return result


def _check_metric_envelope(metric_name: str, metric: Mapping[str, Any]) -> None:
    status = metric["status"]
    if status == "evaluated":
        if metric["score"] is None or metric["status_reason"] is not None:
            _fail(f"Evaluated {metric_name} must have a score and no status_reason")
        if metric["error_id"] is not None or metric["judge"] is None:
            _fail(f"Evaluated {metric_name} must have judge metadata and no error_id")
    elif status == "not_evaluated":
        if metric["score"] is not None or metric["status_reason"] is None:
            _fail(f"Not-evaluated {metric_name} must have null score and a status_reason")
        if metric["error_id"] is not None or metric["judge"] is not None:
            _fail(f"Not-evaluated {metric_name} cannot have error or judge metadata")
    else:
        if metric["score"] is not None or metric["status_reason"] != "evaluator_error":
            _fail(f"Errored {metric_name} must have null score and evaluator_error reason")
        if metric["error_id"] is None:
            _fail(f"Errored {metric_name} requires error_id")


def _close(left: float, right: float) -> bool:
    return math.isclose(left, right, rel_tol=0.0, abs_tol=1e-12)


def _validate_answer_correctness_metric(metric: Mapping[str, Any]) -> None:
    if metric["status"] == "evaluated":
        if metric["label"] is None or metric["raw_score"] is None or not metric["reference_units"]:
            _fail("Evaluated Answer Correctness requires label, raw_score, and reference_units")
        _require_unique((unit["unit_id"] for unit in metric["reference_units"]), "unit_id")
    elif any(metric[field] is not None for field in ("label", "raw_score", "reference_units")):
        _fail("Unevaluated Answer Correctness detail fields must be null")


def _validate_faithfulness_metric(metric: Mapping[str, Any]) -> None:
    detail_fields = (
        "claim_count", "supported_claim_count", "unsupported_claim_count",
        "excluded_span_count", "supported_claims", "unsupported_claims", "excluded_spans",
    )
    if metric["status"] != "evaluated":
        if any(metric[field] is not None for field in detail_fields):
            _fail("Unevaluated Faithfulness detail fields must be null")
        return
    if any(metric[field] is None for field in detail_fields):
        _fail("Evaluated Faithfulness detail fields cannot be null")
    if metric["claim_count"] <= 0:
        _fail("Faithfulness with no verifiable claims must be not_evaluated")
    supported = metric["supported_claims"]
    unsupported = metric["unsupported_claims"]
    all_claims = [*supported, *unsupported]
    _require_unique((claim["claim_id"] for claim in all_claims), "claim_id")
    if any(claim["verdict"] != "supported" for claim in supported):
        _fail("supported_claims may contain only supported verdicts")
    if any(claim["verdict"] == "supported" for claim in unsupported):
        _fail("unsupported_claims cannot contain supported verdicts")
    if metric["supported_claim_count"] != len(supported):
        _fail("supported_claim_count does not match supported_claims")
    if metric["unsupported_claim_count"] != len(unsupported):
        _fail("unsupported_claim_count does not match unsupported_claims")
    if metric["claim_count"] != len(all_claims):
        _fail("claim_count does not match evaluated claims")
    if metric["excluded_span_count"] != len(metric["excluded_spans"]):
        _fail("excluded_span_count does not match excluded_spans")
    expected_score = len(supported) / len(all_claims)
    if not _close(metric["score"], expected_score):
        _fail("Faithfulness score does not match supported/total claim ratio")


def _validate_required_facts_metric(metric: Mapping[str, Any]) -> None:
    list_fields = ("fact_verdicts", "matched_required_facts", "missing_required_facts")
    if metric["status"] != "evaluated":
        if metric["satisfied_required_fact_count"] is not None:
            _fail("Unevaluated Required Facts Recall satisfied count must be null")
        if any(metric[field] is not None for field in list_fields):
            _fail("Unevaluated Required Facts Recall fact lists must be null")
        return
    if any(metric[field] is None for field in (
        "approved_required_fact_count", "pending_required_fact_count",
        "satisfied_required_fact_count", *list_fields,
    )):
        _fail("Evaluated Required Facts Recall detail fields cannot be null")
    if metric["approved_required_fact_count"] <= 0:
        _fail("Zero approved facts must be not_evaluated")
    if metric["pending_required_fact_count"] != 0:
        _fail("Required Facts Recall cannot be evaluated while facts are pending")
    verdicts = metric["fact_verdicts"]
    matched = metric["matched_required_facts"]
    missing = metric["missing_required_facts"]
    _require_unique((fact["fact_id"] for fact in verdicts), "fact_id")
    if len(verdicts) != metric["approved_required_fact_count"]:
        _fail("fact_verdicts count does not match approved fact count")
    if any(fact["verdict"] != "satisfied" for fact in matched):
        _fail("matched_required_facts may contain only satisfied facts")
    if any(fact["verdict"] == "satisfied" for fact in missing):
        _fail("missing_required_facts cannot contain satisfied facts")
    verdict_ids = {fact["fact_id"] for fact in verdicts}
    partition_ids = [fact["fact_id"] for fact in [*matched, *missing]]
    _require_unique(partition_ids, "partitioned fact_id")
    if set(partition_ids) != verdict_ids:
        _fail("Matched and missing facts must partition fact_verdicts")
    if metric["satisfied_required_fact_count"] != len(matched):
        _fail("Satisfied fact count does not match matched facts")
    expected_score = len(matched) / len(verdicts)
    if not _close(metric["score"], expected_score):
        _fail("Required Facts Recall score does not match satisfied/approved fact ratio")


def validate_evaluation_metric(
    metric_name: str, payload: Mapping[str, Any]
) -> None:
    """Validate one calculated metric before it is placed in a result artifact."""
    validators = {
        "answer_correctness": _validate_answer_correctness_metric,
        "faithfulness": _validate_faithfulness_metric,
        "required_facts_recall": _validate_required_facts_metric,
    }
    validator = validators.get(metric_name)
    if validator is None:
        _fail(f"Unknown Generation Evaluation metric: {metric_name}")
    validate_generation_evaluation_payload(f"{metric_name}_metric", payload)
    _check_metric_envelope(metric_name, payload)
    validator(payload)


def validate_evaluation_result(payload: Mapping[str, Any]) -> None:
    """Validate a per-question artifact, including status/score consistency."""
    validate_generation_evaluation_payload("result", payload)
    metrics = payload["metrics"]
    for name in METRIC_NAMES:
        _check_metric_envelope(name, metrics[name])
    _validate_answer_correctness_metric(metrics["answer_correctness"])
    _validate_faithfulness_metric(metrics["faithfulness"])
    _validate_required_facts_metric(metrics["required_facts_recall"])

    statuses = [metrics[name]["status"] for name in METRIC_NAMES]
    if all(status == "evaluated" for status in statuses):
        expected_status = "completed"
    elif any(status == "evaluated" for status in statuses):
        expected_status = "partial"
    elif any(status == "error" for status in statuses):
        expected_status = "error"
    else:
        expected_status = "not_evaluated"
    if payload["evaluation_status"] != expected_status:
        _fail("Overall evaluation_status does not match metric statuses")

    expected_reasons = {
        metric["status_reason"] for metric in metrics.values() if metric["status_reason"]
    }
    if set(payload["evaluation_status_reasons"]) != expected_reasons:
        _fail("Overall evaluation_status_reasons do not match metric reasons")

    generation_status = payload["generation_status"]
    if generation_status == "error":
        if payload["generation_error"] is None:
            _fail("Generation error result requires generation_error details")
        if any(metric["status_reason"] != "generation_error" for metric in metrics.values()):
            _fail("Generation error must leave every metric not_evaluated")
    elif payload["generation_error"] is not None:
        _fail("Non-error Generation result cannot contain generation_error details")

    if generation_status == "abstained" and any(
        metric["status_reason"] != "abstained" for metric in metrics.values()
    ):
        _fail("API abstention must leave every metric not_evaluated with abstained reason")
    if generation_status == "success" and payload["is_mock"] and any(
        metric["status_reason"] != "mock_excluded" for metric in metrics.values()
    ):
        _fail("Mock result must leave every metric not_evaluated")
    if (
        generation_status == "success"
        and not payload["is_mock"]
        and payload["answer_disposition"] == "natural_language_abstention"
        and any(
        metric["status_reason"] != "natural_language_abstention" for metric in metrics.values()
        )
    ):
        _fail("Natural-language abstention must leave every metric not_evaluated")

    error_refs = payload["evaluation_errors"]
    _require_unique((error["error_id"] for error in error_refs), "evaluation error_id")
    expected_errors = {
        (metric["error_id"], name)
        for name, metric in metrics.items()
        if metric["error_id"] is not None
    }
    actual_errors = {(error["error_id"], error["metric"]) for error in error_refs}
    if actual_errors != expected_errors:
        _fail("evaluation_errors do not match metric error references")


def validate_evaluator_input(payload: Mapping[str, Any]) -> None:
    validate_generation_evaluation_payload("evaluator_input", payload)


def _sum_counts(counts: Mapping[str, int]) -> int:
    return sum(counts.values())


def validate_evaluation_summary(payload: Mapping[str, Any]) -> None:
    validate_generation_evaluation_payload("summary", payload)
    actual = payload["actual_generation_result_count"]
    for field in ("generation_status_counts", "mock_counts", "answer_disposition_counts", "evaluation_status_counts"):
        if _sum_counts(payload[field]) != actual:
            _fail(f"{field} must sum to actual_generation_result_count")
    for name, metric in payload["metrics"].items():
        total = metric["evaluated_count"] + metric["not_evaluated_count"] + metric["error_count"]
        if total != actual:
            _fail(f"{name} status counts must sum to actual_generation_result_count")
        if metric["mean_score_query_count"] != metric["evaluated_count"]:
            _fail(f"{name} mean score denominator must equal evaluated_count")
        if (metric["evaluated_count"] == 0) != (metric["mean_score"] is None):
            _fail(f"{name} mean_score nullability does not match evaluated_count")
        if "evaluation_coverage" in metric:
            expected_coverage = metric["evaluated_count"] / actual if actual else 0.0
            if not _close(metric["evaluation_coverage"], expected_coverage):
                _fail(f"{name} evaluation_coverage does not match evaluated/actual")
    full = (
        actual == payload["expected_question_count"]
        and not payload["missing_query_ids"]
        and not payload["extra_query_ids"]
    )
    if payload["coverage"] != ("full" if full else "partial"):
        _fail("Summary coverage does not match question counts and missing/extra IDs")
    reconciled_count = (
        payload["expected_question_count"]
        - len(payload["missing_query_ids"])
        + len(payload["extra_query_ids"])
    )
    if actual != reconciled_count:
        _fail("Actual question count does not reconcile with missing and extra IDs")
    if payload["non_mock_success_count"] > actual - payload["mock_counts"]["mock"]:
        _fail("non_mock_success_count exceeds live result count")
    if "judge_usage" in payload:
        usage = payload["judge_usage"]
        if usage["successful_call_count"] + usage["failed_call_count"] != usage["judge_call_count"]:
            _fail("Judge successful and failed calls must sum to judge_call_count")
        if usage["token_measured_call_count"] + usage["token_unmeasured_call_count"] != usage["successful_call_count"]:
            _fail("Judge token coverage counts must sum to successful_call_count")
        if usage["known_attempt_count"] < usage["successful_call_count"]:
            _fail("Judge known_attempt_count cannot be smaller than successful calls")
        if usage["known_validation_retry_count"] != (
            usage["known_attempt_count"] - usage["successful_call_count"]
        ):
            _fail("Judge known validation retry count is inconsistent")


def validate_evaluation_manifest(payload: Mapping[str, Any]) -> None:
    validate_generation_evaluation_payload("manifest", payload)
    if payload["processed_query_count"] + len(payload["pending_query_ids"]) > payload["actual_generation_result_count"]:
        _fail("Processed and pending query counts exceed actual Generation results")
    reconciled_count = (
        payload["expected_question_count"]
        - len(payload["missing_query_ids"])
        + len(payload["extra_query_ids"])
    )
    if payload["actual_generation_result_count"] != reconciled_count:
        _fail("Manifest question count does not reconcile with missing and extra IDs")
    required_facts = payload["inputs"]["required_facts"]
    if required_facts["approved_row_count"] + required_facts["pending_row_count"] > required_facts["row_count"]:
        _fail("Approved and pending required-fact rows exceed total rows")
    comparison = payload["comparison"]
    if (
        comparison["reference_unit_set_id"] != payload["reference_unit_set_id"]
        or comparison["reference_unit_set_sha256"] != payload["reference_unit_set_sha256"]
    ):
        _fail("Manifest comparison reference-unit identity is inconsistent")
    active_query_id = payload.get("active_query_id")
    if active_query_id is not None and active_query_id not in payload["pending_query_ids"]:
        _fail("Manifest active_query_id must remain in pending_query_ids")
    if "judge_usage" in payload:
        usage = payload["judge_usage"]
        if usage["successful_call_count"] + usage["failed_call_count"] != usage["judge_call_count"]:
            _fail("Manifest Judge call counts are inconsistent")
    reference_units = payload["inputs"].get("reference_units")
    if reference_units is not None and reference_units["sha256"] != payload["reference_unit_set_sha256"]:
        _fail("ReferenceUnitSet input hash does not match Manifest identity")


def validate_evaluation_error(payload: Mapping[str, Any]) -> None:
    validate_generation_evaluation_payload("error", payload)
    if payload["error_scope"] == "metric":
        if payload["metric"] is None or payload["query_id"] is None:
            _fail("Metric error requires metric and query_id")
    elif payload["metric"] is not None:
        _fail("Only metric-scoped errors may set metric")
