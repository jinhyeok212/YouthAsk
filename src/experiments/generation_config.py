"""Separate Generation configuration validation; Retrieval validation is unchanged."""
from copy import deepcopy
from pathlib import Path

import yaml

from src.experiments.config_validator import ConfigValidationError, validate_semantics
from src.rag.generation_contracts import validate_generation_payload
from src.rag.llm_client import request_options

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class _UniqueKeyLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        self.flatten_mapping(node)
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            try:
                if key in seen:
                    raise yaml.constructor.ConstructorError(None, None, "Duplicate YAML key", key_node.start_mark)
                seen.add(key)
            except TypeError:
                raise yaml.constructor.ConstructorError(None, None, "Invalid YAML mapping key", key_node.start_mark) from None
        return super().construct_mapping(node, deep=deep)


def validate_generation_config(config: dict) -> None:
    validate_generation_payload("config", config)
    validate_semantics(config)
    request_options(config["generation"]["config"])


def load_generation_config(path: str | Path) -> dict:
    file = Path(path)
    try:
        with (file if file.is_absolute() else PROJECT_ROOT / file).open(encoding="utf-8-sig") as stream:
            config = yaml.load(stream, Loader=_UniqueKeyLoader)
    except yaml.YAMLError as exc:
        # Parser messages can embed the source line; do not expose configuration values.
        mark = getattr(exc, "problem_mark", None)
        location = f" near line {mark.line + 1}, column {mark.column + 1}" if mark else ""
        raise ConfigValidationError(f"Invalid Generation YAML{location}") from None
    validate_generation_config(config)
    return config


def validate_generation_pair(k01: dict, k02: dict) -> None:
    """Fail if comparison controls drift, including a model/options mismatch."""
    for config in (k01, k02):
        validate_generation_config(config)
    if k01["experiment_id"] == k02["experiment_id"]:
        raise ConfigValidationError("K01/K02 must use distinct experiment_id values")
    if (k01["generation"]["context_top_k"], k02["generation"]["context_top_k"]) != (3, 5):
        raise ConfigValidationError("K01/K02 must pass 3/5 contexts from the same Top-5 retrieval")
    left, right = deepcopy(k01), deepcopy(k02)
    for config in (left, right):
        config.pop("experiment_id")
        config["generation"].pop("context_top_k")
    if left != right:
        raise ConfigValidationError("K01/K02 controls differ beyond experiment_id and context_top_k")
