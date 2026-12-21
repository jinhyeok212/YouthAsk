from copy import deepcopy

import pytest

from src.evaluation.generation_evaluation_contracts import validate_evaluation_metric
from src.evaluation.generation_metrics import (
    AnswerCorrectnessPolicy,
    calculate_answer_correctness,
    calculate_faithfulness,
    calculate_required_facts_recall,
    metric_policy_metadata,
    validate_answer_correctness_comparison,
)
from src.evaluation.judge_prompts import build_reference_unit_set
from src.experiments.contracts import ContractError


def _judge_metadata() -> dict:
    return {
        "provider": "test-provider",
        "model": "test-model",
        "prompt_version": "metric-test-v1",
        "prompt_sha256": "a" * 64,
        "response_id": None,
        "input_tokens": None,
        "output_tokens": None,
        "latency_ms": 1.25,
        "attempt_count": 1,
    }


def _test_policy(**overrides) -> AnswerCorrectnessPolicy:
    values = {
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
    values.update(overrides)
    return AnswerCorrectnessPolicy(**values)


def _reference_units():
    return build_reference_unit_set(
        "reference-q1-v1",
        [
            {
                "unit_id": "unit-amount",
                "unit_text": "월 10만원을 지급한다.",
                "importance": "critical",
            },
            {
                "unit_id": "unit-target",
                "unit_text": "지원 대상은 청년이다.",
                "importance": "supporting",
            },
        ],
    )


ANSWER = "청년에게 월 10만원을 지급합니다."


def _answer_judge(amount: str, target: str) -> dict:
    evidence = {
        "unit-amount": {"quote": "월 10만원", "start_char": 0, "end_char": 1},
        "unit-target": {"quote": "청년", "start_char": 0, "end_char": 2},
    }
    units = []
    for source, verdict in zip(_reference_units().units, (amount, target)):
        units.append(
            {
                **source,
                "verdict": verdict,
                "answer_evidence": None if verdict == "missing" else evidence[source["unit_id"]],
                "reason": f"test verdict: {verdict}",
            }
        )
    return {"reference_units": units}


@pytest.mark.parametrize(
    "verdicts, expected_score, expected_label",
    [
        (("correct", "correct"), 1.0, "fully_correct"),
        (("partial", "correct"), 2 / 3, "partially_correct"),
        (("missing", "missing"), 0.0, "incorrect"),
        (("correct", "missing"), 2 / 3, "partially_correct"),
    ],
)
def test_answer_correctness_full_partial_wrong_and_missing(
    verdicts, expected_score, expected_label
) -> None:
    metric = calculate_answer_correctness(
        _answer_judge(*verdicts),
        answer=ANSWER,
        reference_units=_reference_units(),
        policy=_test_policy(),
        judge_metadata=_judge_metadata(),
    )

    assert metric["raw_score"] == pytest.approx(expected_score)
    assert metric["score"] == pytest.approx(expected_score)
    assert metric["label"] == expected_label
    assert [unit["verdict"] for unit in metric["reference_units"]] == list(verdicts)
    assert all(unit["reason"] for unit in metric["reference_units"])
    validate_evaluation_metric("answer_correctness", metric)


def test_answer_correctness_critical_contradiction_cap_preserves_raw_score() -> None:
    metric = calculate_answer_correctness(
        _answer_judge("contradicted", "correct"),
        answer=ANSWER,
        reference_units=_reference_units(),
        policy=_test_policy(),
        judge_metadata=_judge_metadata(),
    )

    assert metric["raw_score"] == pytest.approx(1 / 3)
    assert metric["score"] == pytest.approx(0.25)
    assert metric["label"] == "incorrect"


def test_answer_correctness_policy_changes_weight_and_cap() -> None:
    payload = _answer_judge("contradicted", "correct")
    baseline = calculate_answer_correctness(
        payload,
        answer=ANSWER,
        reference_units=_reference_units(),
        policy=_test_policy(),
        judge_metadata=_judge_metadata(),
    )
    changed_policy = _test_policy(
        version="test-policy-v2",
        critical_weight=1.0,
        supporting_weight=3.0,
        critical_contradiction_cap=None,
    )
    changed = calculate_answer_correctness(
        payload,
        answer=ANSWER,
        reference_units=_reference_units(),
        policy=changed_policy,
        judge_metadata=_judge_metadata(),
    )

    assert baseline["score"] == pytest.approx(0.25)
    assert changed["raw_score"] == pytest.approx(0.75)
    assert changed["score"] == pytest.approx(0.75)
    assert baseline != changed
    assert metric_policy_metadata(_test_policy())["answer_correctness"]["policy_sha256"]


def test_answer_correctness_k01_k02_must_share_units_and_policy() -> None:
    units = _reference_units()
    validate_answer_correctness_comparison(units, units, _test_policy(), _test_policy())
    with pytest.raises(ContractError):
        validate_answer_correctness_comparison(
            units,
            build_reference_unit_set(
                "reference-q1-other",
                [{"unit_id": "unit-x", "unit_text": "다른 단위", "importance": "critical"}],
            ),
            _test_policy(),
            _test_policy(),
        )
    with pytest.raises(ContractError):
        validate_answer_correctness_comparison(
            units, units, _test_policy(), _test_policy(partial_credit=0.25)
        )


FAITH_ANSWER = "A 정책은 월 10만원을 지급합니다. 신청은 온라인입니다."


def _contexts() -> list[dict]:
    return [
        {
            "rank": 1,
            "chunk_id": "chunk-1",
            "document_id": "doc-1",
            "text": "A 정책은 대상 청년에게 월 10만원을 지급합니다.",
        }
    ]


def _claim(
    claim_id: str,
    claim_text: str,
    answer_quote: str,
    verdict: str,
    *,
    duplicate_of: str | None = None,
) -> dict:
    contexts = []
    if verdict in {"supported", "contradicted"}:
        contexts = [
            {
                "rank": 1,
                "chunk_id": "chunk-1",
                "document_id": "doc-1",
                "quote": "월 10만원",
                "start_char": 0,
                "end_char": 1,
            }
        ]
    return {
        "claim_id": claim_id,
        "claim_text": claim_text,
        "answer_source": {"quote": answer_quote, "start_char": 0, "end_char": 1},
        "verdict": verdict,
        "duplicate_of": duplicate_of,
        "reason": f"test verdict: {verdict}",
        "supporting_contexts": contexts,
    }


def test_faithfulness_unsupported_extra_claim_and_duplicate_are_handled() -> None:
    payload = {
        "claims": [
            _claim("claim-1", "월 10만원 지급", "월 10만원", "supported"),
            _claim("claim-2", "온라인 신청", "신청은 온라인입니다", "unsupported"),
            _claim(
                "claim-3", "월 10만원 지급(중복)", "월 10만원", "duplicate", duplicate_of="claim-1"
            ),
        ],
        "excluded_spans": [],
    }

    metric = calculate_faithfulness(
        payload,
        answer=FAITH_ANSWER,
        contexts=_contexts(),
        judge_metadata=_judge_metadata(),
    )

    assert metric["score"] == pytest.approx(0.5)
    assert metric["claim_count"] == 2
    assert [claim["claim_id"] for claim in metric["supported_claims"]] == ["claim-1"]
    assert [claim["claim_id"] for claim in metric["unsupported_claims"]] == ["claim-2"]
    evidence = metric["supported_claims"][0]["supporting_contexts"][0]
    assert (evidence["chunk_id"], evidence["rank"], evidence["quote"]) == (
        "chunk-1",
        1,
        "월 10만원",
    )
    assert _contexts()[0]["text"][evidence["start_char"] : evidence["end_char"]] == evidence["quote"]


def test_faithfulness_all_supported() -> None:
    payload = {
        "claims": [
            _claim("claim-1", "월 10만원 지급", "월 10만원", "supported"),
            _claim("claim-2", "월 10만원 지원", "지급합니다", "supported"),
        ],
        "excluded_spans": [],
    }
    metric = calculate_faithfulness(
        payload, answer=FAITH_ANSWER, contexts=_contexts(), judge_metadata=_judge_metadata()
    )
    assert metric["score"] == 1.0
    assert metric["unsupported_claims"] == []


def test_faithfulness_zero_supported_is_real_zero() -> None:
    payload = {
        "claims": [_claim("claim-1", "온라인 신청", "신청은 온라인입니다", "unsupported")],
        "excluded_spans": [],
    }
    metric = calculate_faithfulness(
        payload, answer=FAITH_ANSWER, contexts=_contexts(), judge_metadata=_judge_metadata()
    )
    assert metric["status"] == "evaluated"
    assert metric["score"] == 0.0
    assert metric["supported_claim_count"] == 0


def test_faithfulness_no_verifiable_claims_is_null() -> None:
    payload = {
        "claims": [],
        "excluded_spans": [
            {
                "quote": FAITH_ANSWER,
                "start_char": 0,
                "end_char": len(FAITH_ANSWER),
                "reason": "No independently verifiable factual claim.",
            }
        ],
    }
    metric = calculate_faithfulness(
        payload, answer=FAITH_ANSWER, contexts=_contexts(), judge_metadata=_judge_metadata()
    )
    assert metric["status"] == "not_evaluated"
    assert metric["status_reason"] == "no_verifiable_claims"
    assert metric["score"] is None
    assert metric["judge"] is None


def test_faithfulness_rejects_invalid_claim_relation_and_context_quote() -> None:
    unknown_duplicate = {
        "claims": [
            _claim("claim-1", "중복", "월 10만원", "duplicate", duplicate_of="unknown")
        ],
        "excluded_spans": [],
    }
    with pytest.raises(ContractError):
        calculate_faithfulness(
            unknown_duplicate,
            answer=FAITH_ANSWER,
            contexts=_contexts(),
            judge_metadata=_judge_metadata(),
        )

    duplicate_ids = {
        "claims": [
            _claim("claim-1", "첫 주장", "월 10만원", "supported"),
            _claim("claim-1", "중복 ID", "신청은 온라인입니다", "unsupported"),
        ],
        "excluded_spans": [],
    }
    with pytest.raises(ContractError):
        calculate_faithfulness(
            duplicate_ids,
            answer=FAITH_ANSWER,
            contexts=_contexts(),
            judge_metadata=_judge_metadata(),
        )

    invalid_quote = {
        "claims": [_claim("claim-1", "월 20만원 지급", "월 10만원", "supported")],
        "excluded_spans": [],
    }
    invalid_quote["claims"][0]["supporting_contexts"][0]["quote"] = "월 20만원"
    with pytest.raises(ContractError):
        calculate_faithfulness(
            invalid_quote,
            answer=FAITH_ANSWER,
            contexts=_contexts(),
            judge_metadata=_judge_metadata(),
        )


FACT_ANSWER = "청년에게 월 10만원을 지원합니다. 신청은 방문 접수입니다."


def _approved_facts() -> list[dict]:
    return [
        {"fact_id": "fact-amount", "fact_text": "월 10만원 지원", "review_status": "approved"},
        {"fact_id": "fact-method", "fact_text": "온라인 신청", "review_status": "approved"},
    ]


def _fact_verdict(fact_id: str, verdict: str) -> dict:
    quote_by_id = {"fact-amount": "월 10만원", "fact-method": "방문 접수"}
    return {
        "fact_id": fact_id,
        "verdict": verdict,
        "answer_evidence": (
            None
            if verdict == "missing"
            else {"quote": quote_by_id[fact_id], "start_char": 0, "end_char": 1}
        ),
        "reason": f"test verdict: {verdict}",
    }


def test_required_facts_recall_counts_only_satisfied() -> None:
    payload = {
        "fact_verdicts": [
            _fact_verdict("fact-method", "contradicted"),
            _fact_verdict("fact-amount", "satisfied"),
        ]
    }
    metric = calculate_required_facts_recall(
        payload,
        answer=FACT_ANSWER,
        approved_required_facts=_approved_facts(),
        pending_required_facts=[],
        judge_metadata=_judge_metadata(),
    )

    assert metric["score"] == pytest.approx(0.5)
    assert metric["satisfied_required_fact_count"] == 1
    assert [fact["fact_id"] for fact in metric["fact_verdicts"]] == [
        "fact-amount",
        "fact-method",
    ]
    assert [fact["fact_id"] for fact in metric["matched_required_facts"]] == ["fact-amount"]
    assert [fact["fact_id"] for fact in metric["missing_required_facts"]] == ["fact-method"]


def test_required_facts_partial_missing_and_contradicted_receive_zero() -> None:
    for verdict in ("partial", "missing", "contradicted"):
        payload = {
            "fact_verdicts": [
                _fact_verdict("fact-amount", verdict),
                _fact_verdict("fact-method", verdict),
            ]
        }
        metric = calculate_required_facts_recall(
            payload,
            answer=FACT_ANSWER,
            approved_required_facts=_approved_facts(),
            pending_required_facts=[],
            judge_metadata=_judge_metadata(),
        )
        assert metric["score"] == 0.0
        assert metric["matched_required_facts"] == []


def test_required_facts_pending_is_null_even_with_approved_facts() -> None:
    metric = calculate_required_facts_recall(
        None,
        answer=FACT_ANSWER,
        approved_required_facts=_approved_facts(),
        pending_required_facts=[
            {"fact_id": "fact-pending", "fact_text": "검토 중 사실", "review_status": "pending"}
        ],
        judge_metadata=None,
    )
    assert metric["status"] == "not_evaluated"
    assert metric["status_reason"] == "required_facts_unreviewed"
    assert metric["score"] is None
    assert metric["approved_required_fact_count"] == 2
    assert metric["pending_required_fact_count"] == 1


def test_required_facts_zero_approved_is_null() -> None:
    metric = calculate_required_facts_recall(
        None,
        answer=FACT_ANSWER,
        approved_required_facts=[],
        pending_required_facts=[],
        judge_metadata=None,
    )
    assert metric["status"] == "not_evaluated"
    assert metric["status_reason"] == "no_approved_required_facts"
    assert metric["score"] is None


@pytest.mark.parametrize(
    "ids",
    [
        ["fact-amount", "fact-amount"],
        ["fact-amount"],
        ["fact-amount", "fact-extra"],
    ],
)
def test_required_facts_rejects_duplicate_missing_and_extra_judge_ids(ids) -> None:
    payload = {"fact_verdicts": [_fact_verdict(fact_id, "missing") for fact_id in ids]}
    with pytest.raises(ContractError):
        calculate_required_facts_recall(
            payload,
            answer=FACT_ANSWER,
            approved_required_facts=_approved_facts(),
            pending_required_facts=[],
            judge_metadata=_judge_metadata(),
        )


def test_all_metric_calculations_are_deterministic() -> None:
    arguments = {
        "answer": ANSWER,
        "reference_units": _reference_units(),
        "policy": _test_policy(),
        "judge_metadata": _judge_metadata(),
    }
    payload = _answer_judge("partial", "correct")
    first = calculate_answer_correctness(deepcopy(payload), **arguments)
    second = calculate_answer_correctness(deepcopy(payload), **arguments)
    assert first == second
