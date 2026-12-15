"""Versioned, JSON-serializable boundaries for Generation collaborators."""
from __future__ import annotations

from pathlib import Path
import json

from jsonschema import Draft202012Validator

from src.common.io import load_json
from src.experiments.contracts import ContractError

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas/generation.schema.json"


def validate_generation_payload(kind: str, payload: dict) -> None:
    try:
        json.dumps(payload, allow_nan=False)
    except (TypeError, ValueError):
        raise ContractError("Generation payload must contain finite JSON-compatible values") from None
    schema = load_json(SCHEMA_PATH)
    validator = Draft202012Validator({"$ref": f"#/$defs/{kind}", **schema})
    errors = sorted(validator.iter_errors(payload), key=lambda e: str(list(e.path)))
    if errors:
        # Never interpolate values: invalid payloads may contain credentials.
        paths = [".".join(map(str, e.absolute_path)) or "$" for e in errors]
        raise ContractError(f"Invalid Generation {kind} fields: {', '.join(paths)}")


def validate_generation_request(payload: dict) -> None:
    validate_generation_payload("request", payload)


def validate_generation_result(payload: dict) -> None:
    validate_generation_payload("result", payload)
