"""Deterministic score calculation for Generation Evaluation metrics.

This module consumes already-produced Judge verdicts.  It performs no network
calls and never trusts a Judge-provided aggregate score.  Every public scoring
function validates its Judge input and its schema-compatible metric output.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass
import hashlib
import json
import math
import re
from typing import Any, Mapping, Sequence

from src.evaluation.generation_evaluation_contracts import (
    validate_answer_correctness_judge_response,
    validate_evaluation_metric,
    validate_faithfulness_judge_response,
    validate_required_facts_recall_judge_response,
)
from src.evaluation.judge_prompts import ReferenceUnitSet, build_reference_unit_set
from src.experiments.contracts import ContractError

ANSWER_CORRECTNESS_FORMULA_VERSION = "answer-correctness-weighted-v1"
FAITHFULNESS_FORMULA_VERSION = "faithfulness-supported-ratio-v1"
REQUIRED_FACTS_RECALL_FORMULA_VERSION = "required-facts-satisfied-ratio-v1"
_POLICY_VERSION_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def _canonical_sha256(value: Any) -> str:
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError):
        raise ContractError("Metric policy must contain finite JSON-compatible values") from None
    return hashlib.sha256(encoded).hexdigest()


def _require_finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractError(f"{label} must be a number")
    result = float(value)
    if not math.isfinite(result):
        raise ContractError(f"{label} must be finite")
    return result


@dataclass(frozen=True)
class AnswerCorrectnessPolicy:
    """Explicit, externally supplied Answer Correctness scoring policy.

    There are intentionally no defaults: experimental weights, verdict credit,
    thresholds, and the contradiction cap have not been adopted as team-wide
    production policy yet.
    """

    version: str
    critical_weight: float
    supporting_weight: float
    correct_credit: float
    partial_credit: float
    missing_credit: float
    contradicted_credit: float
    critical_contradiction_cap: float | None
    fully_correct_min_score: float
    partially_correct_min_score: float

    def __post_init__(self) -> None:
        if not isinstance(self.version, str) or not _POLICY_VERSION_PATTERN.fullmatch(
            self.version
        ):
            raise ContractError("Answer Correctness policy version must be a safe identifier")

        for field in ("critical_weight", "supporting_weight"):
            if _require_finite_number(getattr(self, field), field) <= 0:
                raise ContractError(f"{field} must be greater than zero")

        for field in (
            "correct_credit",
            "partial_credit",
            "missing_credit",
            "contradicted_credit",
            "fully_correct_min_score",
            "partially_correct_min_score",
        ):
            value = _require_finite_number(getattr(self, field), field)
            if not 0 <= value <= 1:
                raise ContractError(f"{field} must be between zero and one")

        cap = self.critical_contradiction_cap
        if cap is not None:
            cap = _require_finite_number(cap, "critical_contradiction_cap")
            if not 0 <= cap <= 1:
                raise ContractError(
                    "critical_contradiction_cap must be null or between zero and one"
                )
        if self.partially_correct_min_score > self.fully_correct_min_score:
            raise ContractError(
                "partially_correct_min_score cannot exceed fully_correct_min_score"
            )

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def sha256(self) -> str:
        """Stable identity for recording and K01/K02 equality checks."""
        return _canonical_sha256(self.as_dict())

    def weight_for(self, importance: str) -> float:
        if importance == "critical":
            return self.critical_weight
        if importance == "supporting":
            return self.supporting_weight
        raise ContractError("Unsupported reference unit importance")

    def credit_for(self, verdict: str) -> float:
        credits = {
            "correct": self.correct_credit,
            "partial": self.partial_credit,
            "missing": self.missing_credit,
            "contradicted": self.contradicted_credit,
        }
        try:
            return credits[verdict]
        except KeyError:
            raise ContractError("Unsupported Answer Correctness verdict") from None


def metric_policy_metadata(policy: AnswerCorrectnessPolicy) -> dict[str, Any]:
    """Return version identities suitable for a future runner manifest."""
    return {
        "answer_correctness": {
            "formula_version": ANSWER_CORRECTNESS_FORMULA_VERSION,
            "policy_version": policy.version,
            "policy_sha256": policy.sha256,
        },
        "faithfulness": {"formula_version": FAITHFULNESS_FORMULA_VERSION},
        "required_facts_recall": {
            "formula_version": REQUIRED_FACTS_RECALL_FORMULA_VERSION
        },
    }


def validate_answer_correctness_comparison(
    k01_reference_units: ReferenceUnitSet,
    k02_reference_units: ReferenceUnitSet,
    k01_policy: AnswerCorrectnessPolicy,
    k02_policy: AnswerCorrectnessPolicy,
) -> None:
    """Require identical frozen units and scoring policy for a K01/K02 pair."""
    for unit_set in (k01_reference_units, k02_reference_units):
        _validate_reference_unit_set(unit_set)
    if (
        k01_reference_units.set_id != k02_reference_units.set_id
        or k01_reference_units.sha256 != k02_reference_units.sha256
        or k01_reference_units.units != k02_reference_units.units
    ):
        raise ContractError("K01 and K02 must use the same ReferenceUnitSet")
    if k01_policy.sha256 != k02_policy.sha256:
        raise ContractError("K01 and K02 must use the same Answer Correctness policy")


def _validate_reference_unit_set(unit_set: ReferenceUnitSet) -> None:
    if not isinstance(unit_set, ReferenceUnitSet):
        raise ContractError("Answer Correctness requires a frozen ReferenceUnitSet")
    rebuilt = build_reference_unit_set(unit_set.set_id, unit_set.units)
    if rebuilt.sha256 != unit_set.sha256:
        raise ContractError("ReferenceUnitSet was modified after it was frozen")


def _validated_metric(metric_name: str, metric: dict[str, Any]) -> dict[str, Any]:
    validate_evaluation_metric(metric_name, metric)
    return metric


def calculate_answer_correctness(
    judge_payload: Mapping[str, Any],
    *,
    answer: str,
    reference_units: ReferenceUnitSet,
    policy: AnswerCorrectnessPolicy,
    judge_metadata: Mapping[str, Any],
) -> dict[str, Any]:
    """Calculate weighted Answer Correctness and apply the configured cap."""
    _validate_reference_unit_set(reference_units)
    if not isinstance(policy, AnswerCorrectnessPolicy):
        raise ContractError("Answer Correctness requires an explicit scoring policy")
    validated = validate_answer_correctness_judge_response(
        judge_payload,
        answer=answer,
        expected_reference_units=reference_units.units,
    )

    total_weight = 0.0
    earned_weight = 0.0
    verdict_counts = {name: 0 for name in ("correct", "partial", "missing", "contradicted")}
    critical_contradiction = False
    for unit in validated["reference_units"]:
        weight = policy.weight_for(unit["importance"])
        total_weight += weight
        earned_weight += weight * policy.credit_for(unit["verdict"])
        verdict_counts[unit["verdict"]] += 1
        if unit["importance"] == "critical" and unit["verdict"] == "contradicted":
            critical_contradiction = True

    raw_score = earned_weight / total_weight
    score = raw_score
    cap_applied = False
    if critical_contradiction and policy.critical_contradiction_cap is not None:
        capped = min(score, policy.critical_contradiction_cap)
        cap_applied = capped < score
        score = capped

    if score >= policy.fully_correct_min_score:
        label = "fully_correct"
    elif score >= policy.partially_correct_min_score:
        label = "partially_correct"
    else:
        label = "incorrect"

    counts = ", ".join(f"{name}={count}" for name, count in verdict_counts.items())
    cap_note = "; critical contradiction cap applied" if cap_applied else ""
    metric = {
        "status": "evaluated",
        "status_reason": None,
        "score": score,
        "reason": f"Weighted reference-unit verdicts: {counts}{cap_note}.",
        "label": label,
        "raw_score": raw_score,
        "reference_units": deepcopy(validated["reference_units"]),
        "error_id": None,
        "judge": deepcopy(dict(judge_metadata)),
    }
    return _validated_metric("answer_correctness", metric)


def _evaluated_claim(claim: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "claim_id": claim["claim_id"],
        "claim_text": claim["claim_text"],
        "verdict": claim["verdict"],
        "reason": claim["reason"],
        "supporting_contexts": deepcopy(claim["supporting_contexts"]),
    }


def calculate_faithfulness(
    judge_payload: Mapping[str, Any],
    *,
    answer: str,
    contexts: Sequence[Mapping[str, Any]],
    judge_metadata: Mapping[str, Any],
) -> dict[str, Any]:
    """Calculate supported claims / non-duplicate verifiable claims."""
    validated = validate_faithfulness_judge_response(
        judge_payload, answer=answer, contexts=contexts
    )
    claims = [claim for claim in validated["claims"] if claim["verdict"] != "duplicate"]
    if not claims:
        metric = {
            "status": "not_evaluated",
            "status_reason": "no_verifiable_claims",
            "score": None,
            "reason": "No non-duplicate verifiable factual claims were identified.",
            "claim_count": None,
            "supported_claim_count": None,
            "unsupported_claim_count": None,
            "excluded_span_count": None,
            "supported_claims": None,
            "unsupported_claims": None,
            "excluded_spans": None,
            "error_id": None,
            "judge": None,
        }
        return _validated_metric("faithfulness", metric)

    supported = [_evaluated_claim(claim) for claim in claims if claim["verdict"] == "supported"]
    unsupported = [
        _evaluated_claim(claim) for claim in claims if claim["verdict"] != "supported"
    ]
    score = len(supported) / len(claims)
    metric = {
        "status": "evaluated",
        "status_reason": None,
        "score": score,
        "reason": (
            f"{len(supported)} of {len(claims)} non-duplicate verifiable claims "
            "are supported by the final contexts."
        ),
        "claim_count": len(claims),
        "supported_claim_count": len(supported),
        "unsupported_claim_count": len(unsupported),
        "excluded_span_count": len(validated["excluded_spans"]),
        "supported_claims": supported,
        "unsupported_claims": unsupported,
        "excluded_spans": deepcopy(validated["excluded_spans"]),
        "error_id": None,
        "judge": deepcopy(dict(judge_metadata)),
    }
    return _validated_metric("faithfulness", metric)


def _normalise_facts(
    facts: Sequence[Mapping[str, Any]], expected_status: str
) -> list[dict[str, str]]:
    normalised: list[dict[str, str]] = []
    seen: set[str] = set()
    for fact in facts:
        if fact.get("review_status") != expected_status:
            raise ContractError(f"Required fact must have review_status={expected_status}")
        fact_id = fact.get("fact_id")
        fact_text = fact.get("fact_text")
        if not isinstance(fact_id, str) or not fact_id.strip():
            raise ContractError("Required fact_id must be a non-empty string")
        if fact_id in seen:
            raise ContractError("Duplicate required fact_id")
        if not isinstance(fact_text, str) or not fact_text.strip():
            raise ContractError("Required fact_text must be a non-empty string")
        seen.add(fact_id)
        normalised.append({"fact_id": fact_id, "fact_text": fact_text})
    return normalised


def calculate_required_facts_recall(
    judge_payload: Mapping[str, Any] | None,
    *,
    answer: str,
    approved_required_facts: Sequence[Mapping[str, Any]],
    pending_required_facts: Sequence[Mapping[str, Any]],
    judge_metadata: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Calculate satisfied approved facts / all approved facts."""
    approved = _normalise_facts(approved_required_facts, "approved")
    pending = _normalise_facts(pending_required_facts, "pending")
    approved_ids = {fact["fact_id"] for fact in approved}
    if approved_ids.intersection(fact["fact_id"] for fact in pending):
        raise ContractError("Required fact_id cannot be both approved and pending")

    if pending:
        metric = {
            "status": "not_evaluated",
            "status_reason": "required_facts_unreviewed",
            "score": None,
            "reason": "Pending required facts prevent this metric from being evaluated.",
            "approved_required_fact_count": len(approved),
            "pending_required_fact_count": len(pending),
            "satisfied_required_fact_count": None,
            "fact_verdicts": None,
            "matched_required_facts": None,
            "missing_required_facts": None,
            "error_id": None,
            "judge": None,
        }
        return _validated_metric("required_facts_recall", metric)

    if not approved:
        metric = {
            "status": "not_evaluated",
            "status_reason": "no_approved_required_facts",
            "score": None,
            "reason": "No approved required facts are available.",
            "approved_required_fact_count": 0,
            "pending_required_fact_count": 0,
            "satisfied_required_fact_count": None,
            "fact_verdicts": None,
            "matched_required_facts": None,
            "missing_required_facts": None,
            "error_id": None,
            "judge": None,
        }
        return _validated_metric("required_facts_recall", metric)

    if judge_payload is None or judge_metadata is None:
        raise ContractError("Evaluated Required Facts Recall requires Judge output and metadata")
    validated = validate_required_facts_recall_judge_response(
        judge_payload,
        answer=answer,
        expected_fact_ids=[fact["fact_id"] for fact in approved],
    )
    verdict_by_id = {item["fact_id"]: item for item in validated["fact_verdicts"]}
    fact_verdicts = [
        {
            "fact_id": fact["fact_id"],
            "fact_text": fact["fact_text"],
            "verdict": verdict_by_id[fact["fact_id"]]["verdict"],
            "reason": verdict_by_id[fact["fact_id"]]["reason"],
        }
        for fact in approved
    ]
    matched = [fact for fact in fact_verdicts if fact["verdict"] == "satisfied"]
    missing = [fact for fact in fact_verdicts if fact["verdict"] != "satisfied"]
    score = len(matched) / len(approved)
    metric = {
        "status": "evaluated",
        "status_reason": None,
        "score": score,
        "reason": f"{len(matched)} of {len(approved)} approved required facts are satisfied.",
        "approved_required_fact_count": len(approved),
        "pending_required_fact_count": 0,
        "satisfied_required_fact_count": len(matched),
        "fact_verdicts": deepcopy(fact_verdicts),
        "matched_required_facts": deepcopy(matched),
        "missing_required_facts": deepcopy(missing),
        "error_id": None,
        "judge": deepcopy(dict(judge_metadata)),
    }
    return _validated_metric("required_facts_recall", metric)
