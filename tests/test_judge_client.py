from __future__ import annotations

import json

import httpx
import openai
import pytest

from src.evaluation.judge_client import (
    JudgeError,
    MockJudgeClient,
    OpenAIJudgeClient,
    RawJudgeResponse,
    judge_config_sha256,
    validate_judge_config_pair,
)
from src.evaluation.judge_prompts import (
    build_answer_correctness_prompt,
    build_faithfulness_prompt,
    build_reference_unit_set,
    build_required_facts_recall_prompt,
)


ANSWER = "Benefit is 100."
CONTEXTS = [{
    "rank": 1,
    "chunk_id": "chunk-1",
    "document_id": "doc-1",
    "text": "Policy says benefit is 100.",
}]


def _config(**changes) -> dict:
    config = {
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
        "invalid_response_retries": 1,
        "max_concurrency": 1,
    }
    config.update(changes)
    return config


def _units():
    return build_reference_unit_set(
        "reference-v1",
        [{"unit_id": "amount", "unit_text": "The benefit is 100.", "importance": "critical"}],
    )


def _answer_prompt():
    return build_answer_correctness_prompt(
        question="How much?",
        reference_answer="The benefit is 100.",
        reference_units=_units(),
        generated_answer=ANSWER,
    )


def _answer_payload() -> dict:
    return {
        "reference_units": [{
            "unit_id": "amount",
            "unit_text": "The benefit is 100.",
            "importance": "critical",
            "verdict": "correct",
            "answer_evidence": {"quote": "100", "start_char": 11, "end_char": 14},
            "reason": "The amount matches.",
        }]
    }


def _faith_prompt():
    return build_faithfulness_prompt(generated_answer=ANSWER, contexts=CONTEXTS)


def _faith_payload(*, quote: str = "benefit is 100") -> dict:
    return {
        "claims": [{
            "claim_id": "claim-1",
            "claim_text": "Benefit is 100.",
            "answer_source": {"quote": ANSWER, "start_char": 0, "end_char": len(ANSWER)},
            "verdict": "supported",
            "duplicate_of": None,
            "reason": "The final Context supports the claim.",
            "supporting_contexts": [{
                "rank": 1,
                "chunk_id": "chunk-1",
                "document_id": "doc-1",
                "quote": quote,
                "start_char": 12,
                "end_char": 26,
            }],
        }],
        "excluded_spans": [],
    }


def _raw(payload, **changes) -> RawJudgeResponse:
    values = {
        "output_text": json.dumps(payload),
        "model": "judge-model-snapshot",
        "input_tokens": 20,
        "output_tokens": 10,
        "response_id": "resp-1",
    }
    values.update(changes)
    return RawJudgeResponse(**values)


def test_normal_judge_response_and_metadata() -> None:
    client = MockJudgeClient([_raw(_answer_payload())])
    result = client.judge(
        _answer_prompt(),
        config=_config(),
        answer=ANSWER,
        expected_reference_units=_units().units,
    )
    assert result.payload == _answer_payload()
    assert result.model == "judge-model-snapshot"
    assert (result.input_tokens, result.output_tokens, result.attempt_count) == (20, 10, 1)
    assert result.metadata()["prompt_sha256"] == result.prompt_sha256
    assert len(result.prompt_sha256) == len(result.rendered_prompt_sha256) == 64


def test_invalid_json_retries_then_succeeds() -> None:
    client = MockJudgeClient([
        RawJudgeResponse("not-json", input_tokens=2, output_tokens=1),
        _raw(_answer_payload(), input_tokens=3, output_tokens=2),
    ])
    result = client.judge(
        _answer_prompt(), config=_config(), answer=ANSWER,
        expected_reference_units=_units().units,
    )
    assert result.attempt_count == 2
    assert (result.input_tokens, result.output_tokens) == (5, 3)
    assert len(client.calls) == 2
    assert all(call["network_max_retries"] == 1 for call in client.calls)


def test_invalid_json_retry_exhaustion_is_sanitised() -> None:
    secret = "private-response-content"
    client = MockJudgeClient([RawJudgeResponse(secret), RawJudgeResponse(secret)])
    with pytest.raises(JudgeError) as error:
        client.judge(
            _answer_prompt(), config=_config(), answer=ANSWER,
            expected_reference_units=_units().units,
        )
    assert error.value.code == "invalid_judge_response"
    assert secret not in str(error.value)
    assert len(client.calls) == 2


def test_schema_violation_is_rejected() -> None:
    client = MockJudgeClient([_raw({"reference_units": [{"unit_id": "amount"}]})])
    with pytest.raises(JudgeError, match="schema"):
        client.judge(
            _answer_prompt(), config=_config(invalid_response_retries=0), answer=ANSWER,
            expected_reference_units=_units().units,
        )


def test_context_quote_not_in_final_context_is_rejected() -> None:
    client = MockJudgeClient([_raw(_faith_payload(quote="not in context"))])
    with pytest.raises(JudgeError) as error:
        client.judge(
            _faith_prompt(), config=_config(invalid_response_retries=0),
            answer=ANSWER, contexts=CONTEXTS,
        )
    assert error.value.code == "invalid_judge_response"


def test_missing_model_fails_before_call() -> None:
    client = MockJudgeClient([_raw(_answer_payload())])
    with pytest.raises(JudgeError, match="evaluator.model"):
        client.judge(
            _answer_prompt(), config=_config(model=None), answer=ANSWER,
            expected_reference_units=_units().units,
        )
    assert client.calls == []


def test_missing_token_usage_remains_null() -> None:
    client = MockJudgeClient([
        _raw(_answer_payload(), input_tokens=None, output_tokens=None)
    ])
    result = client.judge(
        _answer_prompt(), config=_config(), answer=ANSWER,
        expected_reference_units=_units().units,
    )
    assert result.input_tokens is None and result.output_tokens is None


def test_prompt_version_mismatch_fails_before_call() -> None:
    config = _config()
    config["prompts"]["answer_correctness_version"] = "different-v1"
    client = MockJudgeClient([_raw(_answer_payload())])
    with pytest.raises(JudgeError, match="Prompt version"):
        client.judge(
            _answer_prompt(), config=config, answer=ANSWER,
            expected_reference_units=_units().units,
        )
    assert client.calls == []


def test_prompt_and_validation_inputs_must_match() -> None:
    client = MockJudgeClient([_raw(_answer_payload())])
    with pytest.raises(JudgeError, match="answer does not match"):
        client.judge(
            _answer_prompt(), config=_config(), answer="Different answer",
            expected_reference_units=_units().units,
        )
    assert client.calls == []


def test_k01_k02_judge_config_fingerprint() -> None:
    k01 = _config()
    k02 = _config()
    assert validate_judge_config_pair(k01, k02) == judge_config_sha256(k01)
    k02["options"] = {"temperature": 0}
    k02["supported_options"] = ["temperature"]
    with pytest.raises(JudgeError, match="identical Judge configuration"):
        validate_judge_config_pair(k01, k02)


def test_required_fact_ids_are_checked() -> None:
    prompt = build_required_facts_recall_prompt(
        generated_answer=ANSWER,
        approved_required_facts=[{"fact_id": "fact-1", "fact_text": "The benefit is 100."}],
    )
    payload = {"fact_verdicts": [{
        "fact_id": "fact-extra",
        "verdict": "missing",
        "answer_evidence": None,
        "reason": "Missing.",
    }]}
    client = MockJudgeClient([_raw(payload)])
    with pytest.raises(JudgeError):
        client.judge(
            prompt, config=_config(invalid_response_retries=0), answer=ANSWER,
            expected_fact_ids=["fact-1"],
        )


def _sdk_client(handler):
    return openai.OpenAI(
        api_key="offline-test-placeholder",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def _response_body(payload: dict, **changes) -> dict:
    body = {
        "id": "resp-offline",
        "object": "response",
        "created_at": 0,
        "model": "judge-model-snapshot",
        "status": "completed",
        "output": [{
            "type": "message",
            "id": "msg-offline",
            "role": "assistant",
            "status": "completed",
            "content": [{
                "type": "output_text",
                "text": json.dumps(payload),
                "annotations": [],
            }],
        }],
        "usage": {
            "input_tokens": 20,
            "output_tokens": 10,
            "total_tokens": 30,
            "input_tokens_details": {"cached_tokens": 0},
            "output_tokens_details": {"reasoning_tokens": 0},
        },
    }
    body.update(changes)
    return body


def test_openai_client_sends_strict_schema_without_live_api() -> None:
    captured = []

    def handler(request):
        captured.append(json.loads(request.content))
        return httpx.Response(200, json=_response_body(_answer_payload()))

    config = _config(
        options={"max_output_tokens": 300, "reasoning_effort": "low", "text_verbosity": "low"},
        supported_options=["max_output_tokens", "reasoning_effort", "text_verbosity"],
    )
    with _sdk_client(handler) as sdk:
        result = OpenAIJudgeClient(sdk_client=sdk).judge(
            _answer_prompt(), config=config, answer=ANSWER,
            expected_reference_units=_units().units,
        )
    request = captured[0]
    assert request["model"] == "team-selected-judge-model"
    assert request["store"] is False
    assert request["text"]["format"]["type"] == "json_schema"
    assert request["text"]["format"]["strict"] is True
    assert request["text"]["verbosity"] == "low"
    assert request["reasoning"] == {"effort": "low"}
    assert request["max_output_tokens"] == 300
    assert result.provider == "openai"


def test_sdk_network_retry_is_separate_from_validation_attempt() -> None:
    calls = []

    def handler(_):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(
                500,
                headers={"retry-after-ms": "1"},
                json={"error": {"message": "private", "type": "server_error"}},
            )
        return httpx.Response(200, json=_response_body(_answer_payload()))

    with _sdk_client(handler) as sdk:
        result = OpenAIJudgeClient(sdk_client=sdk).judge(
            _answer_prompt(), config=_config(invalid_response_retries=0), answer=ANSWER,
            expected_reference_units=_units().units,
        )
    assert len(calls) == 2
    assert result.attempt_count == 1


def test_openai_error_does_not_expose_provider_message() -> None:
    secret = "private-provider-error"

    def handler(_):
        return httpx.Response(
            400,
            json={"error": {"message": secret, "type": "invalid_request_error"}},
        )

    with _sdk_client(handler) as sdk:
        with pytest.raises(JudgeError) as error:
            OpenAIJudgeClient(sdk_client=sdk).judge(
                _answer_prompt(), config=_config(max_retries=0), answer=ANSWER,
                expected_reference_units=_units().units,
            )
    assert error.value.code == "request_error"
    assert secret not in str(error.value)
