"""Versioned, JSON-serializable boundaries for Generation collaborators."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import json

from jsonschema import Draft202012Validator

from src.common.io import load_json
from src.experiments.contracts import ContractError

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas/generation.schema.json"


def _validate_json_compatibility(payload: dict) -> None:
    try:
        json.dumps(payload, allow_nan=False)
    except (TypeError, ValueError):
        raise ContractError("Generation payload must contain finite JSON-compatible values") from None


def _validate_against_schema(kind: str, payload: dict, schema: dict) -> None:
    validator = Draft202012Validator({"$ref": f"#/$defs/{kind}", **schema})
    errors = sorted(validator.iter_errors(payload), key=lambda e: str(list(e.path)))
    if errors:
        # Never interpolate values: invalid payloads may contain credentials.
        paths = [".".join(map(str, e.absolute_path)) or "$" for e in errors]
        raise ContractError(f"Invalid Generation {kind} fields: {', '.join(paths)}")


def validate_final_context_message_binding(payload: dict) -> None:
    """Require every persisted final Context body to occur verbatim in messages.

    The Prompt Builder owns formatting, but it must derive both fields from the
    same post-truncation Context objects. Exact substring matching deliberately
    rejects normalised, restored, or otherwise different stored bodies.
    """
    message_contents = [message["content"] for message in payload["messages"]]
    for index, context in enumerate(payload["contexts"]):
        if not any(context["text"] in content for content in message_contents):
            raise ContractError(
                "Invalid Generation context/message binding: "
                f"contexts.{index}.text is not present verbatim in messages"
            )


def validate_generation_payload(kind: str, payload: dict) -> None:
    _validate_json_compatibility(payload)
    schema = load_json(SCHEMA_PATH)
    _validate_against_schema(kind, payload, schema)
    if kind in {"prompt", "request"}:
        validate_final_context_message_binding(payload)


def validate_generation_request(payload: dict) -> None:
    validate_generation_payload("request", payload)


def validate_generation_result(payload: dict) -> None:
    validate_generation_payload("result", payload)


def validate_generation_result_for_evaluation(payload: dict) -> None:
    """Validate current results or legacy v1.0 results for compatibility.

    Generation v1.1 is strict. The evaluator alone may read v1.0 artifacts
    whose Context text is absent/null/blank so it can emit the established
    ``not_evaluated/final_context_missing`` result without retrieval fallback.
    """
    if payload.get("schema_version") != "1.0":
        validate_generation_result(payload)
        return

    _validate_json_compatibility(payload)
    schema = load_json(SCHEMA_PATH)
    legacy_context = deepcopy(schema["$defs"]["context"])
    legacy_context["required"].remove("text")
    legacy_context["properties"]["text"] = {"type": ["string", "null"]}
    legacy_result = deepcopy(schema["$defs"]["result"])
    legacy_result["properties"]["schema_version"] = {"const": "1.0"}
    legacy_result["properties"]["contexts"]["items"] = legacy_context
    schema["$defs"]["legacy_result"] = legacy_result
    _validate_against_schema("legacy_result", payload, schema)
