"""Resumable file runner for question-level Generation Evaluation artifacts."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
import logging
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any, Callable, Mapping, Sequence

from src.common.io import load_yaml, read_jsonl, sha256_file, utc_now_iso
from src.evaluation.generation_evaluation_contracts import (
    validate_evaluation_error,
    validate_evaluation_manifest,
    validate_evaluation_result,
    validate_evaluation_summary,
    validate_evaluator_input,
)
from src.evaluation.generation_evaluator import (
    AnswerDispositionClassifier,
    AnswerDispositionDecision,
    EvaluationStopRequested,
    GenerationEvaluator,
    MetricEvaluationFailure,
)
from src.evaluation.generation_metrics import (
    AnswerCorrectnessPolicy,
    metric_policy_metadata,
)
from src.evaluation.judge_client import (
    JudgeClient,
    JudgeError,
    JudgeResult,
    MockJudgeClient,
    OpenAIJudgeClient,
    RawJudgeResponse,
    judge_config_sha256,
    validate_judge_config_pair,
)
from src.evaluation.judge_prompts import ReferenceUnitSet, build_reference_unit_set
from src.experiments.contracts import ContractError
from src.rag.generation_contracts import validate_generation_result_for_evaluation

logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[2]

RESULTS_NAME = "generation_evaluation_results.jsonl"
SUMMARY_NAME = "generation_evaluation_summary.json"
MANIFEST_NAME = "generation_evaluation_manifest.json"
ERRORS_NAME = "generation_evaluation_errors.jsonl"


class EvaluationBudgetReached(EvaluationStopRequested):
    """The configured run budget cannot safely start another evaluation."""


def _canonical_json(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError):
        raise ContractError("Evaluation configuration must be finite JSON data") from None


def _sha256_json(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value)).hexdigest()


def _resolve_path(value: Any) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ContractError("Evaluation artifact paths must be non-empty strings")
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def _write_state(path: Path, payload: Mapping[str, Any]) -> None:
    """Atomically replace a complete JSON state snapshot."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            json.dump(payload, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _append_jsonl(stream, payload: Mapping[str, Any]) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, allow_nan=False) + "\n")
    stream.flush()
    os.fsync(stream.fileno())


def _git_value(*args: str) -> str | None:
    try:
        return subprocess.check_output(
            ["git", *args], cwd=PROJECT_ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _git_dirty() -> bool | None:
    value = _git_value("status", "--porcelain")
    return None if value is None else bool(value)


def load_generation_evaluation_config(path: str | Path) -> dict[str, Any]:
    """Load a YAML runner config without choosing a Judge model or policy."""
    config = load_yaml(path)
    config["_runtime"] = {"config_path": str(Path(path).resolve())}
    validate_generation_evaluation_config(config)
    return config


def _public_config(config: Mapping[str, Any]) -> dict[str, Any]:
    return {key: deepcopy(value) for key, value in config.items() if key != "_runtime"}


def _policy_from_config(config: Mapping[str, Any]) -> AnswerCorrectnessPolicy:
    raw = config.get("answer_correctness_policy")
    if not isinstance(raw, Mapping):
        raise ContractError("answer_correctness_policy must be explicitly configured")
    try:
        return AnswerCorrectnessPolicy(**dict(raw))
    except TypeError:
        raise ContractError("Answer Correctness policy fields are incomplete or unsupported") from None


def _validate_natural_policy(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise ContractError("natural_language_abstention_policy is required")
    required = {"version", "type", "exact_answers", "case_sensitive", "strip"}
    if set(raw) != required:
        raise ContractError("Natural-language abstention policy fields are invalid")
    if not isinstance(raw["version"], str) or not raw["version"].strip():
        raise ContractError("Natural-language abstention policy version is required")
    if raw["type"] != "exact_match":
        raise ContractError("Only explicitly configured exact_match abstention policy is supported")
    if not isinstance(raw["exact_answers"], list) or any(
        not isinstance(value, str) or not value.strip() for value in raw["exact_answers"]
    ):
        raise ContractError("exact_answers must contain non-empty strings")
    if len(set(raw["exact_answers"])) != len(raw["exact_answers"]):
        raise ContractError("Duplicate exact abstention answers are not allowed")
    if type(raw["case_sensitive"]) is not bool or type(raw["strip"]) is not bool:
        raise ContractError("Abstention normalization flags must be booleans")
    return deepcopy(dict(raw))


def build_answer_disposition_classifier(
    policy: Mapping[str, Any],
) -> AnswerDispositionClassifier:
    """Build a deterministic classifier from an external exact-match policy."""
    policy = _validate_natural_policy(policy)

    def normalise(value: str) -> str:
        result = value.strip() if policy["strip"] else value
        return result if policy["case_sensitive"] else result.casefold()

    abstentions = {normalise(value) for value in policy["exact_answers"]}

    def classify(answer: str) -> AnswerDispositionDecision:
        if normalise(answer) in abstentions:
            return AnswerDispositionDecision(
                "natural_language_abstention",
                f"External abstention policy {policy['version']} matched the complete answer.",
            )
        return AnswerDispositionDecision(
            "substantive_answer",
            f"External abstention policy {policy['version']} did not match the complete answer.",
        )

    return classify


def _validate_pricing(raw: Any) -> dict[str, float | None]:
    if not isinstance(raw, Mapping) or set(raw) != {
        "input_cost_per_million_usd",
        "output_cost_per_million_usd",
    }:
        raise ContractError("pricing must explicitly define input and output rates")
    result: dict[str, float | None] = {}
    for name, value in raw.items():
        if value is None:
            result[name] = None
        elif isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise ContractError("Judge pricing rates must be null or non-negative numbers")
        else:
            result[name] = float(value)
    return result


def validate_generation_evaluation_config(config: Mapping[str, Any]) -> None:
    public = _public_config(config)
    required = {
        "schema_version",
        "evaluation_run_id",
        "inputs",
        "output_root",
        "expected_question_count",
        "comparison",
        "evaluator",
        "answer_correctness_policy",
        "natural_language_abstention_policy",
        "pricing",
    }
    if set(public) != required or public.get("schema_version") != "generation-evaluation-runner-1.0":
        raise ContractError("Generation Evaluation runner config fields or schema_version are invalid")
    inputs = public["inputs"]
    if not isinstance(inputs, Mapping) or set(inputs) != {
        "generation_results_path",
        "eval_questions_path",
        "required_facts_path",
        "reference_units_path",
    }:
        raise ContractError("Runner inputs are incomplete")
    for value in inputs.values():
        _resolve_path(value)
    _resolve_path(public["output_root"])
    _policy_from_config(public)
    natural_policy = _validate_natural_policy(public["natural_language_abstention_policy"])
    pricing = _validate_pricing(public["pricing"])

    validate_evaluator_input(
        {
            "schema_version": "generation-evaluation-input-1.0",
            "evaluation_run_id": public["evaluation_run_id"],
            "generation_results_path": inputs["generation_results_path"],
            "eval_questions_path": inputs["eval_questions_path"],
            "required_facts_path": inputs["required_facts_path"],
            "output_root": public["output_root"],
            "expected_question_count": public["expected_question_count"],
            "comparison": public["comparison"],
            "evaluator": public["evaluator"],
        }
    )
    for field in ("provider", "model"):
        value = public["evaluator"].get(field)
        if not isinstance(value, str) or not value.strip():
            raise ContractError(
                f"evaluator.{field} must be explicitly selected before a Runner execution"
            )
    budget = public["evaluator"].get("budget") or {}
    if budget.get("max_cost_usd") is not None and any(value is None for value in pricing.values()):
        raise ContractError("A cost cap requires explicit non-null input and output pricing")
    if not natural_policy["version"].replace("-", "").replace("_", "").replace(".", "").isalnum():
        raise ContractError("Natural-language abstention policy version must be a safe identifier")


def _unique_rows(rows: Sequence[Mapping[str, Any]], label: str) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    for row in rows:
        query_id = row.get("query_id")
        if not isinstance(query_id, str) or not query_id.strip():
            raise ContractError(f"{label} row requires a non-empty query_id")
        if query_id in indexed:
            raise ContractError(f"Duplicate query_id in {label}")
        indexed[query_id] = deepcopy(dict(row))
    return indexed


def _load_reference_units(rows: Sequence[Mapping[str, Any]]) -> dict[str, ReferenceUnitSet]:
    indexed = _unique_rows(rows, "ReferenceUnitSet")
    result: dict[str, ReferenceUnitSet] = {}
    for query_id, row in indexed.items():
        if set(row) != {"query_id", "set_id", "units"}:
            raise ContractError("ReferenceUnitSet rows require only query_id, set_id, and units")
        units = row["units"]
        if not isinstance(units, list):
            raise ContractError("ReferenceUnitSet units must be an array")
        result[query_id] = build_reference_unit_set(row["set_id"], units)
    return result


def _load_inputs(config: Mapping[str, Any]) -> dict[str, Any]:
    paths = {name: _resolve_path(value) for name, value in config["inputs"].items()}
    for path in paths.values():
        if not path.is_file():
            raise ContractError(f"Evaluation input file does not exist: {path}")
    generation_rows = read_jsonl(paths["generation_results_path"])
    question_rows = read_jsonl(paths["eval_questions_path"])
    fact_rows = read_jsonl(paths["required_facts_path"])
    reference_rows = read_jsonl(paths["reference_units_path"])

    generation = _unique_rows(generation_rows, "Generation results")
    questions = _unique_rows(question_rows, "evaluation questions")
    references = _load_reference_units(reference_rows)
    if len(questions) != config["expected_question_count"]:
        raise ContractError("Evaluation question count does not match expected_question_count")
    for row in generation.values():
        validate_generation_result_for_evaluation(row)
    identifiers = {
        (row["run_id"], row["experiment_id"], row["retrieval_run_id"])
        for row in generation.values()
    }
    if len(identifiers) != 1:
        raise ContractError("Generation run identifiers are inconsistent")
    if not generation:
        raise ContractError("Generation results cannot be empty")

    question_ids = set(questions)
    generation_ids = set(generation)
    extra = [query_id for query_id in generation if query_id not in question_ids]
    if extra:
        raise ContractError("Generation results contain query_id absent from evaluation questions")
    if set(references) != question_ids:
        raise ContractError("ReferenceUnitSet query_ids must exactly match evaluation questions")

    facts_by_query: dict[str, list[dict[str, Any]]] = {}
    fact_ids: set[tuple[str, str]] = set()
    for row in fact_rows:
        query_id = row.get("query_id")
        fact_id = row.get("fact_id")
        if query_id not in question_ids:
            raise ContractError("Required fact query_id is absent from evaluation questions")
        if not isinstance(fact_id, str) or not fact_id.strip():
            raise ContractError("Required fact requires a non-empty fact_id")
        key = (query_id, fact_id)
        if key in fact_ids:
            raise ContractError("Duplicate fact_id within required facts query")
        fact_ids.add(key)
        facts_by_query.setdefault(query_id, []).append(deepcopy(dict(row)))

    hashes = {name: sha256_file(path) for name, path in paths.items()}
    reference_hash = hashes["reference_units_path"]
    comparison = config["comparison"]
    if comparison["reference_unit_set_sha256"] != reference_hash:
        raise ContractError("Comparison ReferenceUnitSet SHA-256 does not match the input file")
    run_id, experiment_id, retrieval_run_id = next(iter(identifiers))
    missing = [query_id for query_id in questions if query_id not in generation]
    return {
        "paths": paths,
        "hashes": hashes,
        "generation": generation,
        "questions": questions,
        "facts_by_query": facts_by_query,
        "fact_rows": fact_rows,
        "references": references,
        "query_order": list(generation),
        "missing_query_ids": missing,
        "extra_query_ids": [],
        "run_id": run_id,
        "experiment_id": experiment_id,
        "retrieval_run_id": retrieval_run_id,
    }


class _JudgeUsageTracker:
    def __init__(
        self,
        client: JudgeClient,
        *,
        budget: Mapping[str, Any],
        pricing: Mapping[str, float | None],
        initial: Mapping[str, Any] | None = None,
    ):
        self.client = client
        self.provider = client.provider
        self.is_mock = client.is_mock
        self.budget = deepcopy(dict(budget))
        self.pricing = deepcopy(dict(pricing))
        state = initial or {}
        self.call_count = int(state.get("judge_call_count", 0))
        self.successful = int(state.get("successful_call_count", 0))
        self.failed = int(state.get("failed_call_count", 0))
        self.attempts = int(state.get("known_attempt_count", 0))
        self.input_tokens = int(state.get("input_tokens", 0))
        self.output_tokens = int(state.get("output_tokens", 0))
        self.measured = int(state.get("token_measured_call_count", 0))
        self.unmeasured = int(state.get("token_unmeasured_call_count", 0))

    def can_start(self, planned_calls: int) -> bool:
        # A skipped question consumes no Judge budget and must still be written to
        # the result artifact even when a previous call reached a token/cost cap.
        if planned_calls == 0:
            return True
        max_calls = self.budget.get("max_calls")
        if max_calls is not None and self.call_count + planned_calls > max_calls:
            return False
        if self.budget.get("max_input_tokens") is not None and self.input_tokens >= self.budget["max_input_tokens"]:
            return False
        if self.budget.get("max_output_tokens") is not None and self.output_tokens >= self.budget["max_output_tokens"]:
            return False
        max_cost = self.budget.get("max_cost_usd")
        cost = self._cost()
        if max_cost is not None and cost is not None and cost >= max_cost:
            return False
        return True

    def judge(self, *args, **kwargs) -> JudgeResult:
        max_calls = self.budget.get("max_calls")
        if max_calls is not None and self.call_count >= max_calls:
            raise EvaluationBudgetReached("Judge call limit reached")
        self.call_count += 1
        try:
            result = self.client.judge(*args, **kwargs)
        except Exception:
            self.failed += 1
            raise
        self.successful += 1
        self.attempts += result.attempt_count
        if result.input_tokens is None or result.output_tokens is None:
            self.unmeasured += 1
        else:
            self.measured += 1
            self.input_tokens += result.input_tokens
            self.output_tokens += result.output_tokens
        return result

    def _cost(self) -> float | None:
        input_rate = self.pricing["input_cost_per_million_usd"]
        output_rate = self.pricing["output_cost_per_million_usd"]
        if input_rate is None or output_rate is None:
            return None
        return (
            self.input_tokens * input_rate + self.output_tokens * output_rate
        ) / 1_000_000

    def snapshot(self) -> dict[str, Any]:
        cost = self._cost()
        return {
            "judge_call_count": self.call_count,
            "successful_call_count": self.successful,
            "failed_call_count": self.failed,
            "known_attempt_count": self.attempts,
            "known_validation_retry_count": self.attempts - self.successful,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "token_measured_call_count": self.measured,
            "token_unmeasured_call_count": self.unmeasured,
            "estimated_cost_usd": cost,
            "cost_complete": cost is not None and self.unmeasured == 0 and self.failed == 0,
        }


def _planned_calls(
    *,
    generation: Mapping[str, Any],
    question: Mapping[str, Any],
    facts: Sequence[Mapping[str, Any]] | None,
    classifier: AnswerDispositionClassifier,
    expected_context_count: int,
) -> int:
    if generation["status"] != "success" or generation["is_mock"]:
        return 0
    decision = classifier(generation["answer"])
    if decision.disposition == "natural_language_abstention":
        return 0
    calls = int(isinstance(question.get("reference_answer"), str) and bool(question["reference_answer"].strip()))
    contexts = generation["contexts"]
    if len(contexts) == expected_context_count and all(
        isinstance(context.get("text"), str) and context["text"].strip()
        for context in contexts
    ):
        calls += 1
    if facts is not None:
        statuses = [fact.get("review_status") for fact in facts]
        if statuses and all(status == "approved" for status in statuses):
            calls += 1
    return calls


def _artifact(path: Path, row_count: int) -> dict[str, Any]:
    return {"path": str(path), "sha256": sha256_file(path), "row_count": row_count}


def _input_manifest(inputs: Mapping[str, Any]) -> dict[str, Any]:
    paths, hashes = inputs["paths"], inputs["hashes"]
    fact_rows = inputs["fact_rows"]
    pending_ids = sorted({
        row["query_id"] for row in fact_rows if row.get("review_status") == "pending"
    })
    return {
        "generation_results": {
            "path": str(paths["generation_results_path"]),
            "sha256": hashes["generation_results_path"],
            "row_count": len(inputs["generation"]),
        },
        "eval_questions": {
            "path": str(paths["eval_questions_path"]),
            "sha256": hashes["eval_questions_path"],
            "row_count": len(inputs["questions"]),
        },
        "required_facts": {
            "path": str(paths["required_facts_path"]),
            "sha256": hashes["required_facts_path"],
            "row_count": len(fact_rows),
            "approved_row_count": sum(row.get("review_status") == "approved" for row in fact_rows),
            "pending_row_count": sum(row.get("review_status") == "pending" for row in fact_rows),
            "pending_query_ids": pending_ids,
        },
        "reference_units": {
            "path": str(paths["reference_units_path"]),
            "sha256": hashes["reference_units_path"],
            "row_count": len(inputs["references"]),
        },
    }


def _run_signature(config: Mapping[str, Any], inputs: Mapping[str, Any]) -> str:
    public = _public_config(config)
    return _sha256_json(
        {
            "config": public,
            "input_paths": {name: str(path) for name, path in inputs["paths"].items()},
            "input_hashes": inputs["hashes"],
            "answer_correctness_policy_sha256": _policy_from_config(config).sha256,
            "evaluator_config_sha256": judge_config_sha256(config["evaluator"]),
            "natural_language_abstention_policy_sha256": _sha256_json(
                config["natural_language_abstention_policy"]
            ),
        }
    )


def _manifest(
    config: Mapping[str, Any],
    inputs: Mapping[str, Any],
    signature: str,
    *,
    judge_is_mock: bool,
) -> dict[str, Any]:
    policy = _policy_from_config(config)
    natural = config["natural_language_abstention_policy"]
    return {
        "schema_version": "generation-evaluation-manifest-1.0",
        "evaluation_run_id": config["evaluation_run_id"],
        "run_id": inputs["run_id"],
        "experiment_id": inputs["experiment_id"],
        "retrieval_run_id": inputs["retrieval_run_id"],
        "judge_is_mock": judge_is_mock,
        "status": "running",
        "metric_contract_version": "generation-evaluation-metrics-v1",
        "natural_language_abstention_policy_version": natural["version"],
        "score_range": {"minimum": 0, "maximum": 1, "unevaluated_value": None},
        "faithfulness_evidence_policy": {
            "source": "generation_results.contexts[].text",
            "fallback_to_retrieval": False,
            "fallback_to_chunk_store": False,
            "requires_all_context_text": True,
        },
        "evaluator": deepcopy(config["evaluator"]),
        "evaluator_config_sha256": judge_config_sha256(config["evaluator"]),
        "reference_unit_set_id": config["comparison"]["reference_unit_set_id"],
        "reference_unit_set_sha256": inputs["hashes"]["reference_units_path"],
        "inputs": _input_manifest(inputs),
        "comparison": deepcopy(config["comparison"]),
        "expected_question_count": config["expected_question_count"],
        "actual_generation_result_count": len(inputs["generation"]),
        "missing_query_ids": deepcopy(inputs["missing_query_ids"]),
        "extra_query_ids": [],
        "processed_query_count": 0,
        "pending_query_ids": deepcopy(inputs["query_order"]),
        "started_at_utc": utc_now_iso(),
        "finished_at_utc": None,
        "git_commit": _git_value("rev-parse", "HEAD"),
        "git_dirty": _git_dirty(),
        "answer_correctness_policy": metric_policy_metadata(policy)["answer_correctness"],
        "natural_language_abstention_policy_sha256": _sha256_json(natural),
        "run_signature_sha256": signature,
        "active_query_id": None,
        "judge_usage": _JudgeUsageTracker(
            _NoopJudgeClient(), budget={}, pricing=config["pricing"]
        ).snapshot(),
    }


class _NoopJudgeClient:
    provider, is_mock = "noop", True

    def judge(self, *args, **kwargs):
        raise AssertionError("Noop Judge cannot be called")


def _error_record(
    failure: MetricEvaluationFailure,
    *,
    config: Mapping[str, Any],
    inputs: Mapping[str, Any],
    query_id: str,
) -> dict[str, Any]:
    code = failure.code if failure.code.replace("-", "").replace("_", "").isalnum() else "evaluator_error"
    row = {
        "schema_version": "generation-evaluation-error-1.0",
        "error_id": failure.error_id,
        "evaluation_run_id": config["evaluation_run_id"],
        "run_id": inputs["run_id"],
        "experiment_id": inputs["experiment_id"],
        "retrieval_run_id": inputs["retrieval_run_id"],
        "query_id": query_id,
        "error_scope": "metric",
        "metric": failure.metric,
        "stage": "metric_evaluation",
        "code": code,
        "message": failure.message,
        "retryable": failure.retryable,
        "created_at_utc": utc_now_iso(),
    }
    validate_evaluation_error(row)
    return row


def _budget_error(config: Mapping[str, Any], inputs: Mapping[str, Any]) -> dict[str, Any]:
    error_id = "evalerr-" + hashlib.sha256(
        f"{config['evaluation_run_id']}\x00budget".encode()
    ).hexdigest()[:20]
    row = {
        "schema_version": "generation-evaluation-error-1.0",
        "error_id": error_id,
        "evaluation_run_id": config["evaluation_run_id"],
        "run_id": inputs["run_id"],
        "experiment_id": inputs["experiment_id"],
        "retrieval_run_id": inputs["retrieval_run_id"],
        "query_id": None,
        "error_scope": "run",
        "metric": None,
        "stage": "budget_guard",
        "code": "budget_limit_reached",
        "message": "The configured Judge budget cannot safely start the next query.",
        "retryable": False,
        "created_at_utc": utc_now_iso(),
    }
    validate_evaluation_error(row)
    return row


def build_evaluation_summary(
    results: Sequence[Mapping[str, Any]],
    *,
    config: Mapping[str, Any],
    inputs: Mapping[str, Any],
    usage: Mapping[str, Any],
    judge_is_mock: bool,
) -> dict[str, Any]:
    actual = len(inputs["generation"])
    if len(results) != actual:
        raise ContractError("A final Summary requires one evaluation result per Generation row")
    metric_summaries: dict[str, Any] = {}
    for name in ("answer_correctness", "faithfulness", "required_facts_recall"):
        metrics = [row["metrics"][name] for row in results]
        evaluated_scores = [metric["score"] for metric in metrics if metric["status"] == "evaluated"]
        metric_summaries[name] = {
            "evaluated_count": len(evaluated_scores),
            "not_evaluated_count": sum(metric["status"] == "not_evaluated" for metric in metrics),
            "error_count": sum(metric["status"] == "error" for metric in metrics),
            "mean_score": (
                sum(evaluated_scores) / len(evaluated_scores) if evaluated_scores else None
            ),
            "mean_score_query_count": len(evaluated_scores),
            "evaluation_coverage": len(evaluated_scores) / actual if actual else 0.0,
        }
    reason_counts: dict[str, int] = {}
    for row in results:
        for metric in row["metrics"].values():
            reason = metric["status_reason"]
            if reason is not None:
                reason_counts[reason] = reason_counts.get(reason, 0) + 1
    summary = {
        "schema_version": "generation-evaluation-summary-1.0",
        "evaluation_run_id": config["evaluation_run_id"],
        "run_id": inputs["run_id"],
        "experiment_id": inputs["experiment_id"],
        "retrieval_run_id": inputs["retrieval_run_id"],
        "judge_is_mock": judge_is_mock,
        "expected_question_count": config["expected_question_count"],
        "actual_generation_result_count": actual,
        "coverage": "full" if not inputs["missing_query_ids"] else "partial",
        "missing_query_ids": deepcopy(inputs["missing_query_ids"]),
        "extra_query_ids": [],
        "generation_status_counts": {
            status: sum(row["generation_status"] == status for row in results)
            for status in ("success", "error", "abstained")
        },
        "mock_counts": {
            "mock": sum(row["is_mock"] for row in results),
            "live": sum(not row["is_mock"] for row in results),
        },
        "non_mock_success_count": sum(
            row["generation_status"] == "success" and not row["is_mock"] for row in results
        ),
        "answer_disposition_counts": {
            disposition: sum(row["answer_disposition"] == disposition for row in results)
            for disposition in (
                "substantive_answer",
                "natural_language_abstention",
                "non_answer",
                "not_applicable",
            )
        },
        "evaluation_status_counts": {
            status: sum(row["evaluation_status"] == status for row in results)
            for status in ("completed", "partial", "not_evaluated", "error")
        },
        "metrics": metric_summaries,
        "reason_counts": reason_counts,
        "quality_score": None,
        "comparison": deepcopy(config["comparison"]),
        "judge_usage": deepcopy(dict(usage)),
    }
    validate_evaluation_summary(summary)
    return summary


def _verify_input_hashes(inputs: Mapping[str, Any]) -> None:
    for name, path in inputs["paths"].items():
        if sha256_file(path) != inputs["hashes"][name]:
            raise ContractError("An evaluation input file changed during the run")


def _read_existing_results(path: Path, expected_run_id: str) -> list[dict[str, Any]]:
    rows = read_jsonl(path) if path.exists() else []
    seen: set[str] = set()
    for row in rows:
        validate_evaluation_result(row)
        if row["evaluation_run_id"] != expected_run_id:
            raise ContractError("Existing result belongs to a different evaluation_run_id")
        if row["query_id"] in seen:
            raise ContractError("Duplicate query_id in existing evaluation results")
        seen.add(row["query_id"])
    return rows


def _verify_completed_outputs(
    manifest: Mapping[str, Any],
    *,
    results_path: Path,
    summary_path: Path,
    errors_path: Path,
    result_count: int,
    error_count: int,
) -> None:
    """Reject a completed resume when a persisted output was altered."""
    outputs = manifest.get("outputs")
    if not isinstance(outputs, Mapping):
        raise ContractError("Completed evaluation Manifest is missing output artifacts")
    expected = {
        "results": (results_path, result_count),
        "summary": (summary_path, 1),
        "errors": (errors_path, error_count),
    }
    for name, (path, row_count) in expected.items():
        artifact = outputs.get(name)
        if not isinstance(artifact, Mapping):
            raise ContractError(f"Completed evaluation Manifest is missing {name} output")
        if artifact.get("path") != str(path) or artifact.get("row_count") != row_count:
            raise ContractError(f"Completed evaluation {name} metadata changed")
        if not path.is_file() or artifact.get("sha256") != sha256_file(path):
            raise ContractError(f"Completed evaluation {name} artifact changed")


def run_generation_evaluation(
    config: Mapping[str, Any],
    *,
    judge_client: JudgeClient,
    resume: bool = False,
    answer_disposition_classifier: AnswerDispositionClassifier | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> dict[str, Any]:
    """Run or safely resume one file-based Generation Evaluation execution."""
    validate_generation_evaluation_config(config)
    config = _public_config(config)
    provider = getattr(judge_client, "provider", None)
    is_mock = getattr(judge_client, "is_mock", None)
    if not isinstance(provider, str) or not provider.strip() or type(is_mock) is not bool:
        raise ContractError("Judge Client must expose a non-empty provider and boolean is_mock")
    if provider != config["evaluator"]["provider"]:
        raise ContractError(
            "Judge Client provider does not match evaluator.provider; refusing ambiguous artifacts"
        )
    inputs = _load_inputs(config)
    signature = _run_signature(config, inputs)
    policy = _policy_from_config(config)
    classifier = answer_disposition_classifier or build_answer_disposition_classifier(
        config["natural_language_abstention_policy"]
    )
    output_root = _resolve_path(config["output_root"])
    output_dir = output_root / config["evaluation_run_id"]
    manifest_path = output_dir / MANIFEST_NAME
    results_path = output_dir / RESULTS_NAME
    summary_path = output_dir / SUMMARY_NAME
    errors_path = output_dir / ERRORS_NAME

    if output_dir.exists() and not resume:
        raise FileExistsError(f"Evaluation output directory already exists: {output_dir}")
    if not output_dir.exists():
        output_dir.mkdir(parents=True, exist_ok=False)
        results_path.open("x", encoding="utf-8").close()
        errors_path.open("x", encoding="utf-8").close()
        manifest = _manifest(config, inputs, signature, judge_is_mock=is_mock)
        validate_evaluation_manifest(manifest)
        _write_state(manifest_path, manifest)
        results: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
    else:
        if not manifest_path.is_file():
            raise ContractError("Cannot resume without an evaluation Manifest")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        validate_evaluation_manifest(manifest)
        if manifest["judge_is_mock"] != is_mock:
            raise ContractError("Resume rejected because the Judge execution mode changed")
        if manifest.get("run_signature_sha256") != signature:
            raise ContractError("Resume rejected because inputs or evaluation settings changed")
        results = _read_existing_results(results_path, config["evaluation_run_id"])
        errors = read_jsonl(errors_path) if errors_path.exists() else []
        for row in errors:
            validate_evaluation_error(row)
        processed_ids = {row["query_id"] for row in results}
        active = manifest.get("active_query_id")
        if active is not None and active not in processed_ids:
            raise ContractError(
                "Resume would risk duplicate Judge calls for an unfinished active query"
            )
        if manifest["status"] in {"completed", "completed_with_errors"}:
            _verify_completed_outputs(
                manifest,
                results_path=results_path,
                summary_path=summary_path,
                errors_path=errors_path,
                result_count=len(results),
                error_count=len(errors),
            )
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            validate_evaluation_summary(summary)
            return _run_result(output_dir, summary, manifest)

    processed = {row["query_id"] for row in results}
    if not processed.issubset(inputs["generation"]):
        raise ContractError("Existing results contain query_ids outside current Generation input")
    initial_usage = manifest.get("judge_usage")
    budget = config["evaluator"].get("budget") or {}
    tracked_client = _JudgeUsageTracker(
        judge_client,
        budget=budget,
        pricing=config["pricing"],
        initial=initial_usage,
    )
    evaluator = GenerationEvaluator(
        judge_client=tracked_client,
        judge_config=config["evaluator"],
        answer_correctness_policy=policy,
        answer_disposition_classifier=classifier,
        expected_context_count=config["comparison"]["context_top_k"],
    )
    error_ids = {row["error_id"] for row in errors}
    manifest["status"] = "running"
    manifest["finished_at_utc"] = None
    manifest["active_query_id"] = None
    manifest["processed_query_count"] = len(results)
    manifest["pending_query_ids"] = [
        query_id for query_id in inputs["query_order"] if query_id not in processed
    ]
    manifest["judge_usage"] = tracked_client.snapshot()
    validate_evaluation_manifest(manifest)
    _write_state(manifest_path, manifest)

    try:
        with results_path.open("a", encoding="utf-8") as result_stream, errors_path.open(
            "a", encoding="utf-8"
        ) as error_stream:
            for query_id in inputs["query_order"]:
                if query_id in processed:
                    continue
                generation = inputs["generation"][query_id]
                question = inputs["questions"][query_id]
                facts = inputs["facts_by_query"].get(query_id)
                planned = _planned_calls(
                    generation=generation,
                    question=question,
                    facts=facts,
                    classifier=classifier,
                    expected_context_count=config["comparison"]["context_top_k"],
                )
                if not tracked_client.can_start(planned):
                    raise EvaluationBudgetReached("Configured Judge budget reached")

                manifest["active_query_id"] = query_id
                validate_evaluation_manifest(manifest)
                _write_state(manifest_path, manifest)
                outcome = evaluator.evaluate_with_failures(
                    generation_result=generation,
                    evaluation_question=question,
                    required_facts=facts,
                    reference_unit_set=inputs["references"][query_id],
                    evaluation_run_id=config["evaluation_run_id"],
                )
                for failure in outcome.failures:
                    error = _error_record(
                        failure, config=config, inputs=inputs, query_id=query_id
                    )
                    if error["error_id"] not in error_ids:
                        _append_jsonl(error_stream, error)
                        errors.append(error)
                        error_ids.add(error["error_id"])
                _append_jsonl(result_stream, outcome.result)
                results.append(outcome.result)
                processed.add(query_id)
                manifest["active_query_id"] = None
                manifest["processed_query_count"] = len(results)
                manifest["pending_query_ids"] = [
                    value for value in inputs["query_order"] if value not in processed
                ]
                manifest["judge_usage"] = tracked_client.snapshot()
                validate_evaluation_manifest(manifest)
                _write_state(manifest_path, manifest)
                logger.info(
                    "Generation Evaluation progress: %s/%s (%s)",
                    len(results),
                    len(inputs["query_order"]),
                    query_id,
                )
                if progress_callback is not None:
                    progress_callback(len(results), len(inputs["query_order"]), query_id)

        _verify_input_hashes(inputs)
        summary = build_evaluation_summary(
            results,
            config=config,
            inputs=inputs,
            usage=tracked_client.snapshot(),
            judge_is_mock=is_mock,
        )
        _write_state(summary_path, summary)
        manifest["status"] = "completed_with_errors" if errors else "completed"
        manifest["finished_at_utc"] = utc_now_iso()
        manifest["active_query_id"] = None
        manifest["judge_usage"] = tracked_client.snapshot()
        manifest["outputs"] = {
            "results": _artifact(results_path, len(results)),
            "summary": _artifact(summary_path, 1),
            "errors": _artifact(errors_path, len(errors)),
        }
        validate_evaluation_manifest(manifest)
        _write_state(manifest_path, manifest)
        return _run_result(output_dir, summary, manifest)
    except EvaluationBudgetReached:
        budget_error = _budget_error(config, inputs)
        if budget_error["error_id"] not in error_ids:
            with errors_path.open("a", encoding="utf-8") as stream:
                _append_jsonl(stream, budget_error)
            errors.append(budget_error)
        manifest["status"] = "interrupted"
        manifest["finished_at_utc"] = utc_now_iso()
        manifest["active_query_id"] = None
        manifest["processed_query_count"] = len(results)
        manifest["pending_query_ids"] = [
            query_id for query_id in inputs["query_order"] if query_id not in processed
        ]
        manifest["judge_usage"] = tracked_client.snapshot()
        validate_evaluation_manifest(manifest)
        _write_state(manifest_path, manifest)
        return {
            "output_dir": str(output_dir),
            "status": "interrupted",
            "processed_query_count": len(results),
            "pending_query_ids": deepcopy(manifest["pending_query_ids"]),
            "manifest_path": str(manifest_path),
        }
    except (Exception, KeyboardInterrupt) as exc:
        manifest["status"] = "interrupted" if isinstance(exc, KeyboardInterrupt) else "failed"
        manifest["finished_at_utc"] = utc_now_iso()
        manifest["processed_query_count"] = len(results)
        manifest["pending_query_ids"] = [
            query_id for query_id in inputs["query_order"] if query_id not in processed
        ]
        manifest["judge_usage"] = tracked_client.snapshot()
        try:
            validate_evaluation_manifest(manifest)
            _write_state(manifest_path, manifest)
        except (OSError, ContractError):
            logger.exception("Unable to update Generation Evaluation failure Manifest")
        raise


def _run_result(
    output_dir: Path, summary: Mapping[str, Any], manifest: Mapping[str, Any]
) -> dict[str, Any]:
    manifest_path = output_dir / MANIFEST_NAME
    return {
        "output_dir": str(output_dir),
        "status": manifest["status"],
        "summary": deepcopy(dict(summary)),
        "results_path": str(output_dir / RESULTS_NAME),
        "summary_path": str(output_dir / SUMMARY_NAME),
        "manifest_path": str(manifest_path),
        "manifest_sha256": sha256_file(manifest_path),
        "errors_path": str(output_dir / ERRORS_NAME),
    }


def validate_generation_evaluation_config_pair(
    k01: Mapping[str, Any], k02: Mapping[str, Any]
) -> None:
    """Require K01/K02 to share every evaluation condition except Generation input."""
    validate_generation_evaluation_config(k01)
    validate_generation_evaluation_config(k02)
    c1, c2 = k01["comparison"], k02["comparison"]
    if {c1["variant_id"], c2["variant_id"]} != {"K01", "K02"}:
        raise ContractError("Comparison pair must contain K01 and K02")
    if c1["comparison_group_id"] != c2["comparison_group_id"]:
        raise ContractError("K01 and K02 comparison_group_id differs")
    for field in ("reference_unit_set_id", "reference_unit_set_sha256"):
        if c1[field] != c2[field]:
            raise ContractError("K01 and K02 ReferenceUnitSet identity differs")
    validate_judge_config_pair(k01["evaluator"], k02["evaluator"])
    if _policy_from_config(k01).sha256 != _policy_from_config(k02).sha256:
        raise ContractError("K01 and K02 Answer Correctness policy differs")
    if _sha256_json(k01["natural_language_abstention_policy"]) != _sha256_json(
        k02["natural_language_abstention_policy"]
    ):
        raise ContractError("K01 and K02 abstention policy differs")
    if _sha256_json(k01["pricing"]) != _sha256_json(k02["pricing"]):
        raise ContractError("K01 and K02 Judge pricing differs")
    if k01["expected_question_count"] != k02["expected_question_count"]:
        raise ContractError("K01 and K02 expected question count differs")
    for field in ("eval_questions_path", "required_facts_path", "reference_units_path"):
        if sha256_file(_resolve_path(k01["inputs"][field])) != sha256_file(
            _resolve_path(k02["inputs"][field])
        ):
            raise ContractError(f"K01 and K02 {field} content differs")


def _load_mock_responses(path: str | Path) -> MockJudgeClient:
    responses: list[RawJudgeResponse | JudgeError] = []
    for row in read_jsonl(path):
        if "error" in row:
            error = row["error"]
            responses.append(
                JudgeError(error["code"], error["message"], error.get("retryable", False))
            )
            continue
        payload = row.get("payload")
        if not isinstance(payload, Mapping):
            raise ContractError("Mock Judge response row requires payload or error")
        responses.append(
            RawJudgeResponse(
                output_text=json.dumps(payload, ensure_ascii=False),
                model=row.get("model"),
                input_tokens=row.get("input_tokens"),
                output_tokens=row.get("output_tokens"),
                response_id=row.get("response_id"),
                status=row.get("status", "completed"),
                refused=row.get("refused", False),
            )
        )
    return MockJudgeClient(responses)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="Generation Evaluation runner YAML")
    parser.add_argument("--resume", action="store_true")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="Explicitly allow OpenAI Judge calls")
    mode.add_argument("--mock-responses", help="Offline MockJudgeClient response JSONL")
    args = parser.parse_args(argv)
    try:
        config = load_generation_evaluation_config(args.config)
        client: JudgeClient = (
            OpenAIJudgeClient()
            if args.live
            else _load_mock_responses(args.mock_responses)
        )
        result = run_generation_evaluation(config, judge_client=client, resume=args.resume)
    except (ContractError, JudgeError, OSError, ValueError) as exc:
        parser.exit(2, f"Generation Evaluation error: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] in {"completed", "completed_with_errors"} else 1
