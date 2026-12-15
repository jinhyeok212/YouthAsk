"""OpenAI Responses adapter and offline test double; no prompt construction."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

OPTION_NAMES = {"max_output_tokens", "temperature", "top_p", "reasoning_effort", "text_verbosity"}


class LLMError(RuntimeError):
    def __init__(self, code: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.code, self.retryable = code, retryable


@dataclass
class LLMResponse:
    answer: str = ""
    model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    response_id: str | None = None
    status: str = "completed"
    refused: bool = False


class LLMClient(Protocol):
    provider: str
    is_mock: bool

    def generate(self, messages: list[dict], model: str | None, generation_config: dict) -> LLMResponse: ...


def load_api_key(env_path: Path | None = None) -> str:
    from dotenv import load_dotenv

    load_dotenv(env_path or Path(__file__).resolve().parents[2] / ".env", override=False)
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise LLMError("configuration_error", "OPENAI_API_KEY is required for a live OpenAI request.")
    return key


def request_options(generation_config: dict) -> dict:
    options = generation_config["options"]
    allowed = set(generation_config["supported_options"])
    if set(options) - allowed or allowed - OPTION_NAMES:
        raise LLMError("unsupported_option", "Generation options must be explicitly supported by the selected model.")
    result = {k: v for k, v in options.items() if k not in {"reasoning_effort", "text_verbosity"}}
    if "reasoning_effort" in options:
        result["reasoning"] = {"effort": options["reasoning_effort"]}
    if "text_verbosity" in options:
        result["text"] = {"verbosity": options["text_verbosity"]}
    return result


class OpenAIClient:
    provider, is_mock = "openai", False

    def __init__(self, *, sdk_client=None):
        # Injection is for transport-level offline tests. Normal calls use the official SDK.
        self._sdk = sdk_client

    def generate(self, messages: list[dict], model: str | None, generation_config: dict) -> LLMResponse:
        if not model or not model.strip():
            raise LLMError("configuration_error", "generation.model must be set in YAML for a live OpenAI request.")
        options = request_options(generation_config)
        import openai

        owned = self._sdk is None
        sdk = self._sdk or openai.OpenAI(
            api_key=load_api_key(),
            timeout=generation_config["timeout_seconds"],
            max_retries=generation_config["max_retries"],
        )
        try:
            response = sdk.with_options(
                timeout=generation_config["timeout_seconds"],
                max_retries=generation_config["max_retries"],
            ).responses.create(model=model, input=messages, store=False, **options)
            usage = response.usage
            refused = any(
                part.type == "refusal"
                for item in response.output if item.type == "message"
                for part in item.content
            )
            return LLMResponse(
                answer=response.output_text, model=response.model,
                input_tokens=usage.input_tokens if usage else None,
                output_tokens=usage.output_tokens if usage else None,
                response_id=response.id, status=response.status, refused=refused,
            )
        except openai.APITimeoutError:
            raise LLMError("timeout", "OpenAI request timed out after bounded SDK retries.", True) from None
        except openai.AuthenticationError:
            raise LLMError("authentication_error", "OpenAI authentication failed; check OPENAI_API_KEY.") from None
        except openai.PermissionDeniedError:
            raise LLMError("permission_error", "OpenAI model or project access denied.") from None
        except openai.RateLimitError:
            raise LLMError("rate_limit", "OpenAI rate limit reached after bounded SDK retries.", True) from None
        except openai.APIConnectionError:
            raise LLMError("connection_error", "OpenAI connection failed after bounded SDK retries.", True) from None
        except openai.APIStatusError as exc:
            retryable = exc.status_code in {408, 409} or exc.status_code >= 500
            raise LLMError("service_error" if retryable else "request_error", f"OpenAI HTTP {exc.status_code}.", retryable) from None
        finally:
            if owned:
                sdk.close()


class MockClient:
    provider, is_mock = "openai", True

    def __init__(self, response: LLMResponse | None = None, error: LLMError | None = None):
        self.response = response or LLMResponse(answer="Mock answer for interface verification.")
        self.error = error

    def generate(self, messages: list[dict], model: str | None, generation_config: dict) -> LLMResponse:
        request_options(generation_config)
        if self.error:
            raise self.error
        return self.response
