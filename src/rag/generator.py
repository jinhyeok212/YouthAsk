"""Generate from prepared messages; preserve provenance for evaluators/dashboard."""
from __future__ import annotations

from copy import deepcopy
import logging
from time import perf_counter

from src.rag.generation_contracts import validate_generation_request, validate_generation_result
from src.experiments.contracts import ContractError
from src.rag.llm_client import LLMClient, LLMError

logger = logging.getLogger(__name__)


class Generator:
    def __init__(self, client: LLMClient):
        self.client = client

    def generate(self, request: dict) -> dict:
        validate_generation_request(request)
        result = {key: deepcopy(request[key]) for key in (
            "run_id", "experiment_id", "query_id", "model", "prompt_version",
            "retrieval_run_id", "contexts", "generation_config",
        )}
        result.update(
            schema_version="1.1", provider=self.client.provider, is_mock=self.client.is_mock,
            requested_model=request["model"], answer=None, input_tokens=None, output_tokens=None,
            response_id=None, status="error", error=None, generation_latency_ms=None,
        )
        fallback = deepcopy(result)
        start = perf_counter()
        try:
            response = self.client.generate(
                deepcopy(request["messages"]),
                request["model"],
                deepcopy(request["generation_config"]),
            )
            result.update(model=response.model or request["model"], response_id=response.response_id,
                          input_tokens=response.input_tokens, output_tokens=response.output_tokens)
            if response.status != "completed":
                if isinstance(response.answer, str) and response.answer.strip():
                    result["partial_answer"] = response.answer
                raise LLMError("incomplete_response", "OpenAI did not complete the response.")
            elif response.refused:
                result.update(status="abstained")
            elif not response.answer.strip():
                raise LLMError("empty_response", "LLM returned an empty answer.")
            else:
                result.update(answer=response.answer.strip(), status="success")
        except LLMError as exc:
            result["error"] = {"code": exc.code, "message": str(exc), "retryable": exc.retryable}
        except Exception:
            # Provider exceptions may embed prompts, headers or keys. Do not persist their text.
            result["error"] = {"code": "client_error", "message": "Unexpected LLM client error.", "retryable": False}
        finally:
            result["generation_latency_ms"] = (perf_counter() - start) * 1000
        try:
            validate_generation_result(result)
        except ContractError:
            # A malformed provider response is a per-query failure, not a reason to
            # discard this query or stop processing the remaining validated input.
            invalid = result
            result = fallback
            result["generation_latency_ms"] = invalid["generation_latency_ms"]
            result["error"] = {"code": "invalid_response", "message": "LLM response violates the Generation contract.", "retryable": False}
            for field in ("model", "response_id"):
                if isinstance(invalid[field], str) and invalid[field].strip():
                    result[field] = invalid[field]
            for field in ("input_tokens", "output_tokens"):
                if type(invalid[field]) is int and invalid[field] >= 0:
                    result[field] = invalid[field]
            partial_answer = invalid.get("partial_answer") or invalid["answer"]
            if isinstance(partial_answer, str) and partial_answer.strip():
                result["partial_answer"] = partial_answer
            validate_generation_result(result)
        logger.info("Generation completed status=%s mock=%s", result["status"], result["is_mock"])
        return result
