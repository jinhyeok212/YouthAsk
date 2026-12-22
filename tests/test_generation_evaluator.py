from copy import deepcopy
import json

import pytest

from src.evaluation.generation_evaluation_contracts import validate_evaluation_result
from src.evaluation.generation_evaluator import (
    AnswerDispositionDecision,
    GenerationEvaluator,
    validate_generation_evaluator_pair,
)
from src.evaluation.generation_metrics import AnswerCorrectnessPolicy
from src.evaluation.judge_client import JudgeError, MockJudgeClient, RawJudgeResponse
from src.evaluation.judge_prompts import build_reference_unit_set
from src.experiments.contracts import ContractError

QUERY_ID = "q-001"
ANSWER = "청년에게 월 10만원을 지원합니다."
REFERENCE = "청년에게 월 10만원을 지원합니다."
CONTEXT_TEXT = "이 정책은 청년에게 월 10만원을 지원합니다."


def _generation_result(**changes) -> dict:
    result = {
        "schema_version": "1.0",
        "run_id": "generation-run-1",
        "experiment_id": "K01-fixed-800-120",
        "query_id": QUERY_ID,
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
        "contexts": [
            {
                "rank": 1,
                "chunk_id": "chunk-1",
                "document_id": "doc-1",
                "title": "정책",
                "url": None,
                "text": CONTEXT_TEXT,
            }
        ],
        "answer": ANSWER,
        "input_tokens": 20,
        "output_tokens": 10,
        "generation_latency_ms": 5.0,
        "response_id": "generation-response-1",
        "status": "success",
        "error": None,
    }
    result.update(changes)
    return result


def _question(reference_answer=REFERENCE) -> dict:
    return {
        "query_id": QUERY_ID,
        "query": "지원 금액은 얼마인가요?",
        "reference_answer": reference_answer,
    }


def _facts(status: str = "approved") -> list[dict]:
    return [
        {
            "query_id": QUERY_ID,
            "fact_id": "fact-amount",
            "fact_text": "월 10만원을 지원한다.",
            "review_status": status,
        }
    ]


def _units():
    return build_reference_unit_set(
        "reference-q001-v1",
        [
            {
                "unit_id": "unit-amount",
                "unit_text": "월 10만원을 지원한다.",
                "importance": "critical",
            }
        ],
    )


def _policy(version: str = "test-policy-v1") -> AnswerCorrectnessPolicy:
    return AnswerCorrectnessPolicy(
        version=version,
        critical_weight=2.0,
        supporting_weight=1.0,
        correct_credit=1.0,
        partial_credit=0.5,
        missing_credit=0.0,
        contradicted_credit=0.0,
        critical_contradiction_cap=0.25,
        fully_correct_min_score=1.0,
        partially_correct_min_score=0.5,
    )


def _config() -> dict:
    return {
        "provider": "openai",
        "model": "team-selected-judge-model",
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
    }


def _substantive(_: str) -> AnswerDispositionDecision:
    return AnswerDispositionDecision(
        "substantive_answer", "외부 테스트 정책이 실질 답변으로 분류했다."
    )


def _natural_abstention(_: str) -> AnswerDispositionDecision:
    return AnswerDispositionDecision(
        "natural_language_abstention", "외부 테스트 정책이 자연어 답변 보류로 분류했다."
    )


def _answer_payload() -> dict:
    start = ANSWER.index("월 10만원")
    return {
        "reference_units": [
            {
                "unit_id": "unit-amount",
                "unit_text": "월 10만원을 지원한다.",
                "importance": "critical",
                "verdict": "correct",
                "answer_evidence": {
                    "quote": "월 10만원",
                    "start_char": start,
                    "end_char": start + len("월 10만원"),
                },
                "reason": "금액과 지원 내용이 일치한다.",
            }
        ]
    }


def _faith_payload() -> dict:
    context_start = CONTEXT_TEXT.index("월 10만원")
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
                "reason": "최종 Context가 주장을 뒷받침한다.",
                "supporting_contexts": [
                    {
                        "rank": 1,
                        "chunk_id": "chunk-1",
                        "document_id": "doc-1",
                        "quote": "월 10만원",
                        "start_char": context_start,
                        "end_char": context_start + len("월 10만원"),
                    }
                ],
            }
        ],
        "excluded_spans": [],
    }


def _fact_payload() -> dict:
    start = ANSWER.index("월 10만원")
    return {
        "fact_verdicts": [
            {
                "fact_id": "fact-amount",
                "verdict": "satisfied",
                "answer_evidence": {
                    "quote": "월 10만원",
                    "start_char": start,
                    "end_char": start + len("월 10만원"),
                },
                "reason": "필수 금액 정보가 포함됐다.",
            }
        ]
    }


def _raw(payload: dict, response_id: str) -> RawJudgeResponse:
    return RawJudgeResponse(
        output_text=json.dumps(payload, ensure_ascii=False),
        model="judge-model-snapshot",
        input_tokens=20,
        output_tokens=10,
        response_id=response_id,
    )


def _responses() -> list[RawJudgeResponse]:
    return [
        _raw(_answer_payload(), "judge-answer"),
        _raw(_faith_payload(), "judge-faith"),
        _raw(_fact_payload(), "judge-fact"),
    ]


def _evaluator(
    client: MockJudgeClient,
    *,
    classifier=_substantive,
    policy: AnswerCorrectnessPolicy | None = None,
    expected_context_count: int | None = None,
) -> GenerationEvaluator:
    return GenerationEvaluator(
        judge_client=client,
        judge_config=_config(),
        answer_correctness_policy=policy or _policy(),
        answer_disposition_classifier=classifier,
        expected_context_count=expected_context_count,
    )


def _evaluate(
    evaluator: GenerationEvaluator,
    *,
    generation_result: dict | None = None,
    question: dict | None = None,
    facts: list[dict] | None = None,
) -> dict:
    return evaluator.evaluate(
        generation_result=generation_result or _generation_result(),
        evaluation_question=question or _question(),
        required_facts=_facts() if facts is None else facts,
        reference_unit_set=_units(),
        evaluation_run_id="evaluation-run-1",
    )


def test_all_metrics_are_evaluated_and_result_is_schema_valid() -> None:
    client = MockJudgeClient(_responses())
    result = _evaluate(_evaluator(client))

    assert result["evaluation_status"] == "completed"
    assert all(metric["status"] == "evaluated" for metric in result["metrics"].values())
    assert [result["metrics"][name]["score"] for name in (
        "answer_correctness", "faithfulness", "required_facts_recall"
    )] == [1.0, 1.0, 1.0]
    assert result["answer_correctness_policy"]["policy_version"] == "test-policy-v1"
    assert len(result["answer_correctness_policy"]["policy_sha256"]) == 64
    assert len(client.calls) == 3
    validate_evaluation_result(result)


def test_v11_generation_result_integrates_with_faithfulness() -> None:
    client = MockJudgeClient(_responses())
    result = _evaluate(
        _evaluator(client),
        generation_result=_generation_result(schema_version="1.1"),
    )

    faithfulness = result["metrics"]["faithfulness"]
    assert faithfulness["status"] == "evaluated"
    assert faithfulness["score"] == 1.0
    assert len(client.calls) == 3


def test_all_metrics_can_be_not_evaluated_without_judge_calls() -> None:
    client = MockJudgeClient([])
    result = _evaluate(
        _evaluator(client),
        generation_result=_generation_result(contexts=[]),
        question=_question(reference_answer=None),
        facts=[],
    )

    assert result["evaluation_status"] == "not_evaluated"
    assert result["metrics"]["answer_correctness"]["status_reason"] == "reference_answer_missing"
    assert result["metrics"]["faithfulness"]["status_reason"] == "final_context_missing"
    assert result["metrics"]["required_facts_recall"]["status_reason"] == "no_approved_required_facts"
    assert client.calls == []


def test_one_judge_error_does_not_stop_other_metrics() -> None:
    client = MockJudgeClient(
        [
            JudgeError("rate_limit", "Rate limit after retries.", retryable=True),
            _raw(_faith_payload(), "judge-faith"),
            _raw(_fact_payload(), "judge-fact"),
        ]
    )
    outcome = _evaluator(client).evaluate_with_failures(
        generation_result=_generation_result(),
        evaluation_question=_question(),
        required_facts=_facts(),
        reference_unit_set=_units(),
        evaluation_run_id="evaluation-run-1",
    )

    assert outcome.result["evaluation_status"] == "partial"
    assert outcome.result["metrics"]["answer_correctness"]["status"] == "error"
    assert outcome.result["metrics"]["faithfulness"]["status"] == "evaluated"
    assert outcome.result["metrics"]["required_facts_recall"]["status"] == "evaluated"
    assert outcome.failures[0].code == "rate_limit"
    assert outcome.failures[0].retryable is True
    assert outcome.result["evaluation_errors"] == [
        {"error_id": outcome.failures[0].error_id, "metric": "answer_correctness"}
    ]
    assert len(client.calls) == 3


def test_mock_generation_is_excluded_without_calls() -> None:
    client = MockJudgeClient([])
    result = _evaluate(
        _evaluator(client), generation_result=_generation_result(is_mock=True)
    )
    assert result["answer_disposition"] == "not_applicable"
    assert result["evaluation_status"] == "not_evaluated"
    assert {metric["status_reason"] for metric in result["metrics"].values()} == {
        "mock_excluded"
    }
    assert client.calls == []


@pytest.mark.parametrize(
    "generation, expected_reason",
    [
        (
            _generation_result(
                status="error",
                answer=None,
                response_id=None,
                error={"code": "timeout", "message": "Timeout", "retryable": True},
            ),
            "generation_error",
        ),
        (
            _generation_result(status="abstained", answer=None, response_id="refusal-1"),
            "abstained",
        ),
    ],
)
def test_generation_error_and_api_abstention_prevent_calls(
    generation, expected_reason
) -> None:
    client = MockJudgeClient([])
    result = _evaluate(_evaluator(client), generation_result=generation)
    assert result["evaluation_status"] == "not_evaluated"
    assert {metric["status_reason"] for metric in result["metrics"].values()} == {
        expected_reason
    }
    assert client.calls == []


def test_natural_language_abstention_policy_is_external_and_prevents_calls() -> None:
    client = MockJudgeClient([])
    result = _evaluate(_evaluator(client, classifier=_natural_abstention))
    assert result["answer_disposition"] == "natural_language_abstention"
    assert {metric["status_reason"] for metric in result["metrics"].values()} == {
        "natural_language_abstention"
    }
    assert client.calls == []


def test_missing_context_skips_only_faithfulness() -> None:
    client = MockJudgeClient(
        [_raw(_answer_payload(), "judge-answer"), _raw(_fact_payload(), "judge-fact")]
    )
    result = _evaluate(
        _evaluator(client), generation_result=_generation_result(contexts=[])
    )
    assert result["evaluation_status"] == "partial"
    assert result["metrics"]["answer_correctness"]["status"] == "evaluated"
    assert result["metrics"]["faithfulness"]["status_reason"] == "final_context_missing"
    assert result["metrics"]["required_facts_recall"]["status"] == "evaluated"
    assert len(client.calls) == 2


@pytest.mark.parametrize("legacy_text", ["missing", None, "", "   "])
def test_legacy_v1_context_body_missing_keeps_faithfulness_unevaluated(
    legacy_text,
) -> None:
    generation = _generation_result()
    if legacy_text == "missing":
        generation["contexts"][0].pop("text")
    else:
        generation["contexts"][0]["text"] = legacy_text
    client = MockJudgeClient(
        [_raw(_answer_payload(), "judge-answer"), _raw(_fact_payload(), "judge-fact")]
    )
    result = _evaluate(_evaluator(client), generation_result=generation)
    faithfulness = result["metrics"]["faithfulness"]
    assert faithfulness["status"] == "not_evaluated"
    assert faithfulness["status_reason"] == "final_context_missing"
    assert faithfulness["score"] is None
    assert len(client.calls) == 2


def test_pending_fact_skips_only_required_facts_recall() -> None:
    client = MockJudgeClient(
        [_raw(_answer_payload(), "judge-answer"), _raw(_faith_payload(), "judge-faith")]
    )
    result = _evaluate(_evaluator(client), facts=_facts("pending"))
    metric = result["metrics"]["required_facts_recall"]
    assert result["evaluation_status"] == "partial"
    assert metric["status_reason"] == "required_facts_unreviewed"
    assert metric["score"] is None
    assert len(client.calls) == 2


def test_zero_approved_facts_skips_only_required_facts_recall() -> None:
    client = MockJudgeClient(
        [_raw(_answer_payload(), "judge-answer"), _raw(_faith_payload(), "judge-faith")]
    )
    result = _evaluate(_evaluator(client), facts=[])
    metric = result["metrics"]["required_facts_recall"]
    assert result["evaluation_status"] == "partial"
    assert metric["status_reason"] == "no_approved_required_facts"
    assert metric["score"] is None
    assert len(client.calls) == 2


def test_no_verifiable_claims_is_not_an_error() -> None:
    client = MockJudgeClient(
        [
            _raw(_answer_payload(), "judge-answer"),
            _raw({"claims": [], "excluded_spans": []}, "judge-faith"),
            _raw(_fact_payload(), "judge-fact"),
        ]
    )
    result = _evaluate(_evaluator(client))
    metric = result["metrics"]["faithfulness"]
    assert result["evaluation_status"] == "partial"
    assert metric["status"] == "not_evaluated"
    assert metric["status_reason"] == "no_verifiable_claims"
    assert metric["score"] is None
    assert result["evaluation_errors"] == []
    assert len(client.calls) == 3


def test_missing_reference_skips_only_answer_correctness() -> None:
    client = MockJudgeClient(
        [_raw(_faith_payload(), "judge-faith"), _raw(_fact_payload(), "judge-fact")]
    )
    result = _evaluate(
        _evaluator(client), question=_question(reference_answer="   ")
    )
    assert result["evaluation_status"] == "partial"
    assert result["reference_answer"] is None
    assert result["metrics"]["answer_correctness"]["status_reason"] == "reference_answer_missing"
    assert result["metrics"]["faithfulness"]["status"] == "evaluated"
    assert result["metrics"]["required_facts_recall"]["status"] == "evaluated"
    assert len(client.calls) == 2


def test_required_facts_missing_skips_only_required_facts_recall() -> None:
    client = MockJudgeClient(
        [_raw(_answer_payload(), "judge-answer"), _raw(_faith_payload(), "judge-faith")]
    )
    evaluator = _evaluator(client)
    result = evaluator.evaluate(
        generation_result=_generation_result(),
        evaluation_question=_question(),
        required_facts=None,
        reference_unit_set=_units(),
        evaluation_run_id="evaluation-run-1",
    )
    assert result["evaluation_status"] == "partial"
    assert result["metrics"]["required_facts_recall"]["status_reason"] == "required_facts_missing"
    assert len(client.calls) == 2


def test_generation_inputs_remain_unchanged() -> None:
    generation = _generation_result()
    question = _question()
    facts = _facts()
    originals = deepcopy((generation, question, facts))
    _evaluate(
        _evaluator(MockJudgeClient(_responses())),
        generation_result=generation,
        question=question,
        facts=facts,
    )
    assert (generation, question, facts) == originals


def test_query_id_mismatch_fails_before_any_judge_call() -> None:
    client = MockJudgeClient(_responses())
    with pytest.raises(ContractError, match="query_id"):
        _evaluate(
            _evaluator(client),
            question={**_question(), "query_id": "different-query"},
        )
    assert client.calls == []


def test_expected_context_count_is_checked_for_faithfulness_only() -> None:
    client = MockJudgeClient(
        [_raw(_answer_payload(), "judge-answer"), _raw(_fact_payload(), "judge-fact")]
    )
    result = _evaluate(_evaluator(client, expected_context_count=3))
    assert result["metrics"]["faithfulness"]["status_reason"] == "final_context_missing"
    assert len(client.calls) == 2


def test_k01_and_k02_require_the_same_policy_units_and_judge_config() -> None:
    units = _units()
    k01 = _evaluator(MockJudgeClient([]), policy=_policy())
    k02 = _evaluator(MockJudgeClient([]), policy=_policy())
    validate_generation_evaluator_pair(
        k01, k02, k01_reference_units=units, k02_reference_units=units
    )

    different = _evaluator(MockJudgeClient([]), policy=_policy("test-policy-v2"))
    with pytest.raises(ContractError, match="same Answer Correctness policy"):
        validate_generation_evaluator_pair(
            k01, different, k01_reference_units=units, k02_reference_units=units
        )
