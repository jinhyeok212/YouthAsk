"""OpenAI structured-output client for Generation Evaluation judges.

The client returns verdict data plus call metadata. It never calculates metric
scores. Network retries are delegated to the OpenAI SDK; invalid judge responses
use a separate, explicitly bounded retry loop.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from time import perf_counter
from typing import Any, Mapping, Protocol, Sequence

from src.evaluation.generation_evaluation_contracts import (
    get_generation_evaluation_schema,
    validate_answer_correctness_judge_response,
    validate_faithfulness_judge_response,
    validate_required_facts_recall_judge_response,
)
from src.evaluation.judge_prompts import JudgePrompt
from src.experiments.contracts import ContractError
from src.rag.llm_client import LLMError, load_api_key

JUDGE_OPTION_NAMES = {
    "max_output_tokens", "temperature", "top_p", "reasoning_effort", "text_verbosity"
}


class JudgeError(RuntimeError):
    """Sanitised Judge failure safe to persist in an evaluation error artifact."""

    def __init__(self, code: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True)
class RawJudgeResponse:
    output_text: str
    model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    response_id: str | None = None
    status: str = "completed"
    refused: bool = False


@dataclass(frozen=True)
class JudgeResult:
    payload: dict[str, Any]
    provider: str
    model: str
    prompt_version: str
    prompt_sha256: str
    rendered_prompt_sha256: str
    response_id: str | None
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: float
    attempt_count: int

    def metadata(self) -> dict[str, Any]:
        """Return the judge metadata shape accepted by the evaluation contract."""
        return {
            "provider": self.provider,
            "model": self.model,
            "prompt_version": self.prompt_version,
            "prompt_sha256": self.prompt_sha256,
            "response_id": self.response_id,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "latency_ms": self.latency_ms,
            "attempt_count": self.attempt_count,
        }


class JudgeClient(Protocol):
    provider: str
    is_mock: bool

    def judge(
        self,
        prompt: JudgePrompt,
        *,
        config: Mapping[str, Any],
        answer: str,
        expected_reference_units: Sequence[Mapping[str, Any]] | None = None,
        contexts: Sequence[Mapping[str, Any]] | None = None,
        expected_fact_ids: Sequence[str] | None = None,
    ) -> JudgeResult: ...


def judge_config_sha256(config: Mapping[str, Any]) -> str:
    """Fingerprint the non-secret Judge settings that K01 and K02 must share."""
    if "api_key" in config:
        raise JudgeError("configuration_error", "API keys cannot be stored in Judge config.")
    fields = (
        "provider", "model", "prompts", "options", "supported_options",
        "timeout_seconds", "max_retries", "invalid_response_retries", "max_concurrency",
        "budget",
    )
    public_config = {field: config[field] for field in fields if field in config}
    if isinstance(public_config.get("supported_options"), list):
        public_config["supported_options"] = sorted(public_config["supported_options"])
    try:
        encoded = json.dumps(
            public_config,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError):
        raise JudgeError(
            "configuration_error", "Judge config must contain finite JSON-compatible values."
        ) from None
    return hashlib.sha256(encoded).hexdigest()


def validate_judge_config_pair(
    k01_config: Mapping[str, Any], k02_config: Mapping[str, Any]
) -> str:
    """Require identical Judge model, prompts, options, and retry policy."""
    k01_hash = judge_config_sha256(k01_config)
    if k01_hash != judge_config_sha256(k02_config):
        raise JudgeError(
            "configuration_error", "K01 and K02 must use identical Judge configuration."
        )
    return k01_hash


def judge_request_options(config: Mapping[str, Any]) -> dict[str, Any]:
    """Map allow-listed evaluator options to Responses API request fields."""
    options = config.get("options")
    supported = config.get("supported_options")
    if not isinstance(options, Mapping) or not isinstance(supported, list):
        raise JudgeError("configuration_error", "Evaluator options configuration is invalid.")
    allowed = set(supported)
    if set(options) - allowed or allowed - JUDGE_OPTION_NAMES:
        raise JudgeError(
            "unsupported_option",
            "Evaluator options must be explicitly supported by the selected Judge model.",
        )
    result = {
        key: value
        for key, value in options.items()
        if key not in {"reasoning_effort", "text_verbosity"}
    }
    if "reasoning_effort" in options:
        result["reasoning"] = {"effort": options["reasoning_effort"]}
    if "text_verbosity" in options:
        result["text_verbosity"] = options["text_verbosity"]
    return result


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _parse_json_object(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Empty Judge response")
    value = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    if not isinstance(value, dict):
        raise ValueError("Judge response must be a JSON object")
    return value


def _token_value(value: Any) -> int | None:
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError("Invalid token usage")
    return value


class _ValidatedJudgeClient:
    provider = "unknown"
    is_mock = False

    def _request(
        self,
        *,
        prompt: JudgePrompt,
        model: str,
        config: Mapping[str, Any],
        response_schema: Mapping[str, Any],
        options: Mapping[str, Any],
    ) -> RawJudgeResponse:
        raise NotImplementedError

    def _validate_config(self, prompt: JudgePrompt, config: Mapping[str, Any]) -> str:
        judge_config_sha256(config)
        model = config.get("model")
        if not isinstance(model, str) or not model.strip():
            raise JudgeError(
                "configuration_error",
                "evaluator.model must be selected before a Judge request.",
            )
        prompts = config.get("prompts")
        version_key = f"{prompt.metric}_version"
        if not isinstance(prompts, Mapping) or prompts.get(version_key) != prompt.version:
            raise JudgeError(
                "configuration_error",
                "Judge Prompt version does not match evaluator configuration.",
            )
        for field in ("timeout_seconds", "max_retries", "invalid_response_retries"):
            if field not in config:
                raise JudgeError("configuration_error", "Evaluator retry configuration is incomplete.")
        if (
            not isinstance(config["timeout_seconds"], (int, float))
            or isinstance(config["timeout_seconds"], bool)
            or not 0 < config["timeout_seconds"] <= 300
        ):
            raise JudgeError("configuration_error", "timeout_seconds must be in (0, 300].")
        if (
            not isinstance(config["max_retries"], int)
            or isinstance(config["max_retries"], bool)
            or not 0 <= config["max_retries"] <= 5
        ):
            raise JudgeError("configuration_error", "max_retries must be between 0 and 5.")
        if (
            not isinstance(config["invalid_response_retries"], int)
            or isinstance(config["invalid_response_retries"], bool)
            or not 0 <= config["invalid_response_retries"] <= 2
        ):
            raise JudgeError(
                "configuration_error", "invalid_response_retries must be between 0 and 2."
            )
        return model

    def _validate_payload(
        self,
        prompt: JudgePrompt,
        payload: Mapping[str, Any],
        *,
        answer: str,
        expected_reference_units: Sequence[Mapping[str, Any]] | None,
        contexts: Sequence[Mapping[str, Any]] | None,
        expected_fact_ids: Sequence[str] | None,
    ) -> dict[str, Any]:
        if prompt.metric == "answer_correctness":
            if expected_reference_units is None:
                raise JudgeError("configuration_error", "Answer Correctness units are required.")
            return validate_answer_correctness_judge_response(
                payload, answer=answer, expected_reference_units=expected_reference_units
            )
        if prompt.metric == "faithfulness":
            if contexts is None:
                raise JudgeError("configuration_error", "Final Contexts are required.")
            return validate_faithfulness_judge_response(
                payload, answer=answer, contexts=contexts
            )
        if prompt.metric == "required_facts_recall":
            if expected_fact_ids is None:
                raise JudgeError("configuration_error", "Approved fact IDs are required.")
            return validate_required_facts_recall_judge_response(
                payload, answer=answer, expected_fact_ids=expected_fact_ids
            )
        raise JudgeError("configuration_error", "Unknown Judge metric.")

    def _validate_prompt_binding(
        self,
        prompt: JudgePrompt,
        *,
        answer: str,
        expected_reference_units: Sequence[Mapping[str, Any]] | None,
        contexts: Sequence[Mapping[str, Any]] | None,
        expected_fact_ids: Sequence[str] | None,
    ) -> None:
        try:
            rendered = json.dumps(
                prompt.messages,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError):
            raise JudgeError("configuration_error", "Judge Prompt is not JSON-compatible.") from None
        if hashlib.sha256(rendered).hexdigest() != prompt.rendered_sha256:
            raise JudgeError("configuration_error", "Judge Prompt was modified after construction.")
        try:
            data = json.loads(prompt.messages[-1]["content"])["EVALUATION_DATA"]
        except (KeyError, TypeError, json.JSONDecodeError):
            raise JudgeError("configuration_error", "Judge Prompt data envelope is invalid.") from None
        if data.get("GENERATED_ANSWER") != answer:
            raise JudgeError(
                "configuration_error", "Judge validation answer does not match Prompt input."
            )
        if prompt.metric == "answer_correctness":
            expected = [
                {
                    "unit_id": unit.get("unit_id"),
                    "unit_text": unit.get("unit_text"),
                    "importance": unit.get("importance"),
                }
                for unit in (expected_reference_units or [])
            ]
            if data.get("REFERENCE_UNITS") != expected:
                raise JudgeError(
                    "configuration_error", "Reference units do not match Prompt input."
                )
        elif prompt.metric == "faithfulness":
            expected = [
                {
                    "rank": context.get("rank"),
                    "chunk_id": context.get("chunk_id"),
                    "document_id": context.get("document_id"),
                    "text": context.get("text"),
                }
                for context in (contexts or [])
            ]
            if data.get("FINAL_CONTEXTS") != expected:
                raise JudgeError(
                    "configuration_error", "Final Contexts do not match Prompt input."
                )
        elif prompt.metric == "required_facts_recall":
            prompt_fact_ids = [fact["fact_id"] for fact in data.get("REQUIRED_FACTS", [])]
            if prompt_fact_ids != list(expected_fact_ids or []):
                raise JudgeError(
                    "configuration_error", "Required fact IDs do not match Prompt input."
                )

    def judge(
        self,
        prompt: JudgePrompt,
        *,
        config: Mapping[str, Any],
        answer: str,
        expected_reference_units: Sequence[Mapping[str, Any]] | None = None,
        contexts: Sequence[Mapping[str, Any]] | None = None,
        expected_fact_ids: Sequence[str] | None = None,
    ) -> JudgeResult:
        model = self._validate_config(prompt, config)
        self._validate_prompt_binding(
            prompt,
            answer=answer,
            expected_reference_units=expected_reference_units,
            contexts=contexts,
            expected_fact_ids=expected_fact_ids,
        )
        options = judge_request_options(config)
        response_schema = get_generation_evaluation_schema(prompt.schema_kind)
        max_attempts = config["invalid_response_retries"] + 1
        started = perf_counter()
        total_input = 0
        total_output = 0
        complete_usage = True

        for attempt in range(1, max_attempts + 1):
            raw = self._request(
                prompt=prompt,
                model=model,
                config=config,
                response_schema=response_schema,
                options=options,
            )
            if raw.refused:
                raise JudgeError("judge_refusal", "Judge refused the evaluation request.")
            try:
                input_tokens = _token_value(raw.input_tokens)
                output_tokens = _token_value(raw.output_tokens)
                if raw.model is not None and (
                    not isinstance(raw.model, str) or not raw.model.strip()
                ):
                    raise ValueError("Invalid Judge model metadata")
                if raw.response_id is not None and (
                    not isinstance(raw.response_id, str) or not raw.response_id.strip()
                ):
                    raise ValueError("Invalid Judge response ID")
                if input_tokens is None or output_tokens is None:
                    complete_usage = False
                else:
                    total_input += input_tokens
                    total_output += output_tokens
                if raw.status != "completed":
                    raise ValueError("Incomplete Judge response")
                parsed = _parse_json_object(raw.output_text)
                validated = self._validate_payload(
                    prompt,
                    parsed,
                    answer=answer,
                    expected_reference_units=expected_reference_units,
                    contexts=contexts,
                    expected_fact_ids=expected_fact_ids,
                )
            except (ContractError, json.JSONDecodeError, ValueError):
                if attempt < max_attempts:
                    continue
                raise JudgeError(
                    "invalid_judge_response",
                    "Judge response failed JSON, schema, or evidence validation.",
                ) from None

            return JudgeResult(
                payload=validated,
                provider=self.provider,
                model=raw.model or model,
                prompt_version=prompt.version,
                prompt_sha256=prompt.prompt_sha256,
                rendered_prompt_sha256=prompt.rendered_sha256,
                response_id=raw.response_id,
                input_tokens=total_input if complete_usage else None,
                output_tokens=total_output if complete_usage else None,
                latency_ms=(perf_counter() - started) * 1000,
                attempt_count=attempt,
            )
        raise AssertionError("Unreachable Judge retry state")


class OpenAIJudgeClient(_ValidatedJudgeClient):
    """OpenAI Responses API Judge with strict JSON Schema output."""

    provider, is_mock = "openai", False

    def __init__(self, *, sdk_client: Any = None):
        self._sdk = sdk_client

    def _request(
        self,
        *,
        prompt: JudgePrompt,
        model: str,
        config: Mapping[str, Any],
        response_schema: Mapping[str, Any],
        options: Mapping[str, Any],
    ) -> RawJudgeResponse:
        import openai

        if config.get("provider") not in {None, "openai"}:
            raise JudgeError(
                "configuration_error", "OpenAIJudgeClient requires evaluator.provider=openai."
            )
        owned = self._sdk is None
        if self._sdk is None:
            try:
                api_key = load_api_key()
            except LLMError:
                raise JudgeError(
                    "configuration_error", "OPENAI_API_KEY is required for a live Judge request."
                ) from None
            sdk = openai.OpenAI(
                api_key=api_key,
                timeout=config["timeout_seconds"],
                max_retries=config["max_retries"],
            )
        else:
            sdk = self._sdk
        text_config: dict[str, Any] = {
            "format": {
                "type": "json_schema",
                "name": prompt.schema_kind,
                "strict": True,
                "schema": deepcopy(dict(response_schema)),
            }
        }
        request_options = dict(options)
        verbosity = request_options.pop("text_verbosity", None)
        if verbosity is not None:
            text_config["verbosity"] = verbosity
        try:
            response = sdk.with_options(
                timeout=config["timeout_seconds"], max_retries=config["max_retries"]
            ).responses.create(
                model=model,
                input=prompt.as_messages(),
                store=False,
                text=text_config,
                **request_options,
            )
            usage = getattr(response, "usage", None)
            output = getattr(response, "output", []) or []
            refused = any(
                getattr(part, "type", None) == "refusal"
                for item in output
                if getattr(item, "type", None) == "message"
                for part in (getattr(item, "content", []) or [])
            )
            return RawJudgeResponse(
                output_text=getattr(response, "output_text", "") or "",
                model=getattr(response, "model", None),
                input_tokens=getattr(usage, "input_tokens", None) if usage else None,
                output_tokens=getattr(usage, "output_tokens", None) if usage else None,
                response_id=getattr(response, "id", None),
                status=getattr(response, "status", "unknown"),
                refused=refused,
            )
        except openai.APITimeoutError:
            raise JudgeError("timeout", "OpenAI Judge request timed out after bounded retries.", True) from None
        except openai.AuthenticationError:
            raise JudgeError("authentication_error", "OpenAI Judge authentication failed.") from None
        except openai.PermissionDeniedError:
            raise JudgeError("permission_error", "OpenAI Judge model or project access denied.") from None
        except openai.RateLimitError:
            raise JudgeError("rate_limit", "OpenAI Judge rate limit reached after bounded retries.", True) from None
        except openai.APIConnectionError:
            raise JudgeError("connection_error", "OpenAI Judge connection failed after bounded retries.", True) from None
        except openai.APIStatusError as exc:
            retryable = exc.status_code in {408, 409} or exc.status_code >= 500
            code = "service_error" if retryable else "request_error"
            raise JudgeError(code, f"OpenAI Judge HTTP {exc.status_code}.", retryable) from None
        finally:
            if owned:
                sdk.close()


class MockJudgeClient(_ValidatedJudgeClient):
    """Deterministic dependency-injected Judge for offline tests."""

    provider, is_mock = "mock", True

    def __init__(self, responses: Sequence[RawJudgeResponse | JudgeError]):
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def _request(
        self,
        *,
        prompt: JudgePrompt,
        model: str,
        config: Mapping[str, Any],
        response_schema: Mapping[str, Any],
        options: Mapping[str, Any],
    ) -> RawJudgeResponse:
        self.calls.append({
            "prompt": prompt,
            "model": model,
            "response_schema": deepcopy(dict(response_schema)),
            "options": deepcopy(dict(options)),
            "network_max_retries": config["max_retries"],
        })
        if not self._responses:
            raise JudgeError("mock_exhausted", "Mock Judge responses are exhausted.")
        response = self._responses.pop(0)
        if isinstance(response, JudgeError):
            raise response
        return response
