"""Question-level orchestration for Generation Evaluation.

The evaluator joins one Generation result with its evaluation inputs, runs the
three judges independently, calculates deterministic scores, and returns one
schema-validated result.  It performs no file I/O and owns no live API client.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import re
from typing import Any, Callable, Mapping, Sequence

from src.evaluation.generation_evaluation_contracts import validate_evaluation_result
from src.evaluation.generation_metrics import (
    AnswerCorrectnessPolicy,
    calculate_answer_correctness,
    calculate_faithfulness,
    calculate_required_facts_recall,
    metric_policy_metadata,
    validate_answer_correctness_comparison,
)
from src.evaluation.judge_client import JudgeClient, JudgeError
from src.evaluation.judge_prompts import (
    ReferenceUnitSet,
    build_answer_correctness_prompt,
    build_faithfulness_prompt,
    build_required_facts_recall_prompt,
)
from src.experiments.contracts import ContractError
from src.rag.generation_contracts import validate_generation_result_for_evaluation

_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_METRIC_NAMES = ("answer_correctness", "faithfulness", "required_facts_recall")


@dataclass(frozen=True)
class AnswerDispositionDecision:
    """Externally decided disposition for a successful, live answer."""

    disposition: str
    reason: str

    def __post_init__(self) -> None:
        if self.disposition not in {
            "substantive_answer",
            "natural_language_abstention",
        }:
            raise ContractError(
                "Answer disposition classifier must return substantive_answer or "
                "natural_language_abstention"
            )
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ContractError("Answer disposition decision requires a non-empty reason")


AnswerDispositionClassifier = Callable[[str], AnswerDispositionDecision]


class EvaluationStopRequested(RuntimeError):
    """Cooperative stop signal used by a file runner at safe budget boundaries."""


@dataclass(frozen=True)
class MetricEvaluationFailure:
    """Sanitised failure detail available to a future artifact runner."""

    error_id: str
    metric: str
    code: str
    message: str
    retryable: bool


@dataclass(frozen=True)
class QuestionEvaluationOutcome:
    """A validated result plus failures that can later become error artifacts."""

    result: dict[str, Any]
    failures: tuple[MetricEvaluationFailure, ...]


class GenerationEvaluator:
    """Integrate prompts, a dependency-injected Judge, and metric calculators."""

    def __init__(
        self,
        *,
        judge_client: JudgeClient,
        judge_config: Mapping[str, Any],
        answer_correctness_policy: AnswerCorrectnessPolicy,
        answer_disposition_classifier: AnswerDispositionClassifier,
        expected_context_count: int | None = None,
    ):
        if not callable(answer_disposition_classifier):
            raise ContractError("An external answer disposition classifier is required")
        if expected_context_count is not None and (
            not isinstance(expected_context_count, int)
            or isinstance(expected_context_count, bool)
            or not 1 <= expected_context_count <= 5
        ):
            raise ContractError("expected_context_count must be null or an integer from 1 to 5")
        if not hasattr(judge_client, "judge"):
            raise ContractError("judge_client must implement the JudgeClient protocol")
        if not isinstance(judge_config, Mapping):
            raise ContractError("judge_config must be a mapping")
        if not isinstance(answer_correctness_policy, AnswerCorrectnessPolicy):
            raise ContractError("An explicit AnswerCorrectnessPolicy is required")

        self._judge_client = judge_client
        self._judge_config = deepcopy(dict(judge_config))
        self._answer_correctness_policy = answer_correctness_policy
        self._answer_disposition_classifier = answer_disposition_classifier
        self._expected_context_count = expected_context_count

    @property
    def answer_correctness_policy(self) -> AnswerCorrectnessPolicy:
        return self._answer_correctness_policy

    @property
    def judge_config(self) -> dict[str, Any]:
        return deepcopy(self._judge_config)

    def evaluate(
        self,
        *,
        generation_result: Mapping[str, Any],
        evaluation_question: Mapping[str, Any],
        required_facts: Sequence[Mapping[str, Any]] | None,
        reference_unit_set: ReferenceUnitSet,
        evaluation_run_id: str,
    ) -> dict[str, Any]:
        """Return one schema-validated per-question evaluation result."""
        return self.evaluate_with_failures(
            generation_result=generation_result,
            evaluation_question=evaluation_question,
            required_facts=required_facts,
            reference_unit_set=reference_unit_set,
            evaluation_run_id=evaluation_run_id,
        ).result

    def evaluate_with_failures(
        self,
        *,
        generation_result: Mapping[str, Any],
        evaluation_question: Mapping[str, Any],
        required_facts: Sequence[Mapping[str, Any]] | None,
        reference_unit_set: ReferenceUnitSet,
        evaluation_run_id: str,
    ) -> QuestionEvaluationOutcome:
        """Return a result and sanitised metric failures without writing files."""
        generation = deepcopy(dict(generation_result))
        question_row = deepcopy(dict(evaluation_question))
        facts = None if required_facts is None else deepcopy(list(required_facts))

        self._validate_common_inputs(
            generation=generation,
            question_row=question_row,
            facts=facts,
            reference_unit_set=reference_unit_set,
            evaluation_run_id=evaluation_run_id,
        )

        query_id = generation["query_id"]
        reference_answer = question_row.get("reference_answer")
        if not isinstance(reference_answer, str) or not reference_answer.strip():
            reference_answer = None

        result = self._result_envelope(
            generation=generation,
            question_row=question_row,
            reference_answer=reference_answer,
            evaluation_run_id=evaluation_run_id,
        )

        global_reason = self._global_exclusion_reason(generation)
        if global_reason is not None:
            disposition, disposition_reason = self._excluded_disposition(generation, global_reason)
            result["answer_disposition"] = disposition
            result["answer_disposition_reason"] = disposition_reason
            result["metrics"] = {
                name: _not_evaluated_metric(name, global_reason)
                for name in _METRIC_NAMES
            }
            _finalise_status(result)
            validate_evaluation_result(result)
            return QuestionEvaluationOutcome(result, ())

        answer = generation["answer"]
        decision = self._answer_disposition_classifier(answer)
        if not isinstance(decision, AnswerDispositionDecision):
            raise ContractError(
                "Answer disposition classifier must return AnswerDispositionDecision"
            )
        result["answer_disposition"] = decision.disposition
        result["answer_disposition_reason"] = decision.reason
        if decision.disposition == "natural_language_abstention":
            result["metrics"] = {
                name: _not_evaluated_metric(name, "natural_language_abstention")
                for name in _METRIC_NAMES
            }
            _finalise_status(result)
            validate_evaluation_result(result)
            return QuestionEvaluationOutcome(result, ())

        failures: list[MetricEvaluationFailure] = []
        metrics: dict[str, dict[str, Any]] = {}

        if reference_answer is None:
            metrics["answer_correctness"] = _not_evaluated_metric(
                "answer_correctness", "reference_answer_missing"
            )
        else:
            metrics["answer_correctness"] = self._run_metric(
                "answer_correctness",
                evaluation_run_id=evaluation_run_id,
                run_id=generation["run_id"],
                query_id=query_id,
                failures=failures,
                operation=lambda: self._evaluate_answer_correctness(
                    question=question_row["query"],
                    reference_answer=reference_answer,
                    answer=answer,
                    reference_unit_set=reference_unit_set,
                ),
            )

        contexts = generation["contexts"]
        if not self._has_complete_final_contexts(contexts):
            metrics["faithfulness"] = _not_evaluated_metric(
                "faithfulness", "final_context_missing"
            )
        else:
            metrics["faithfulness"] = self._run_metric(
                "faithfulness",
                evaluation_run_id=evaluation_run_id,
                run_id=generation["run_id"],
                query_id=query_id,
                failures=failures,
                operation=lambda: self._evaluate_faithfulness(
                    answer=answer, contexts=contexts
                ),
            )

        if facts is None:
            metrics["required_facts_recall"] = _not_evaluated_metric(
                "required_facts_recall", "required_facts_missing"
            )
        else:
            metrics["required_facts_recall"] = self._run_metric(
                "required_facts_recall",
                evaluation_run_id=evaluation_run_id,
                run_id=generation["run_id"],
                query_id=query_id,
                failures=failures,
                operation=lambda: self._evaluate_required_facts(
                    answer=answer, required_facts=facts
                ),
            )

        result["metrics"] = metrics
        result["evaluation_errors"] = [
            {"error_id": failure.error_id, "metric": failure.metric}
            for failure in failures
        ]
        _finalise_status(result)
        validate_evaluation_result(result)
        return QuestionEvaluationOutcome(result, tuple(failures))

    def _validate_common_inputs(
        self,
        *,
        generation: dict[str, Any],
        question_row: dict[str, Any],
        facts: list[Mapping[str, Any]] | None,
        reference_unit_set: ReferenceUnitSet,
        evaluation_run_id: str,
    ) -> None:
        if not isinstance(evaluation_run_id, str) or not _ID_PATTERN.fullmatch(
            evaluation_run_id
        ):
            raise ContractError("evaluation_run_id must be a safe identifier")
        validate_generation_result_for_evaluation(generation)
        query_id = generation["query_id"]
        if question_row.get("query_id") != query_id:
            raise ContractError("Generation result and evaluation question query_id differ")
        if not isinstance(question_row.get("query"), str) or not question_row["query"].strip():
            raise ContractError("Evaluation question requires a non-empty query")
        if facts is not None:
            for fact in facts:
                if not isinstance(fact, Mapping) or fact.get("query_id") != query_id:
                    raise ContractError(
                        "Every required fact must match the Generation result query_id"
                    )
        validate_answer_correctness_comparison(
            reference_unit_set,
            reference_unit_set,
            self._answer_correctness_policy,
            self._answer_correctness_policy,
        )

    def _result_envelope(
        self,
        *,
        generation: Mapping[str, Any],
        question_row: Mapping[str, Any],
        reference_answer: str | None,
        evaluation_run_id: str,
    ) -> dict[str, Any]:
        policy = metric_policy_metadata(self._answer_correctness_policy)[
            "answer_correctness"
        ]
        return {
            "schema_version": "generation-evaluation-1.0",
            "evaluation_run_id": evaluation_run_id,
            "run_id": generation["run_id"],
            "experiment_id": generation["experiment_id"],
            "retrieval_run_id": generation["retrieval_run_id"],
            "query_id": generation["query_id"],
            "query": question_row["query"],
            "reference_answer": reference_answer,
            "generation_status": generation["status"],
            "is_mock": generation["is_mock"],
            "generation_error": deepcopy(generation["error"]),
            "answer_disposition": "not_applicable",
            "answer_disposition_reason": "Answer disposition has not been classified.",
            "evaluation_status": "not_evaluated",
            "evaluation_status_reasons": [],
            "quality_score": None,
            "answer_correctness_policy": deepcopy(policy),
            "metrics": {},
            "evaluation_errors": [],
        }

    @staticmethod
    def _global_exclusion_reason(generation: Mapping[str, Any]) -> str | None:
        if generation["status"] == "error":
            return "generation_error"
        if generation["status"] == "abstained":
            return "abstained"
        if generation["is_mock"]:
            return "mock_excluded"
        return None

    @staticmethod
    def _excluded_disposition(
        generation: Mapping[str, Any], reason: str
    ) -> tuple[str, str]:
        messages = {
            "generation_error": "Generation failed before a usable answer was produced.",
            "abstained": "The Generation API returned a refusal or abstention.",
            "mock_excluded": "Mock Generation output is excluded from evaluation.",
        }
        return "not_applicable", messages[reason]

    def _has_complete_final_contexts(
        self, contexts: Sequence[Mapping[str, Any]]
    ) -> bool:
        if not contexts:
            return False
        if self._expected_context_count is not None and len(contexts) != self._expected_context_count:
            return False
        return all(
            isinstance(context.get("text"), str) and bool(context["text"].strip())
            for context in contexts
        )

    def _prompt_version(self, metric: str) -> str:
        prompts = self._judge_config.get("prompts")
        version = prompts.get(f"{metric}_version") if isinstance(prompts, Mapping) else None
        if not isinstance(version, str) or not version.strip():
            raise ContractError(f"Judge config is missing the {metric} Prompt version")
        return version

    def _evaluate_answer_correctness(
        self,
        *,
        question: str,
        reference_answer: str,
        answer: str,
        reference_unit_set: ReferenceUnitSet,
    ) -> dict[str, Any]:
        prompt = build_answer_correctness_prompt(
            question=question,
            reference_answer=reference_answer,
            reference_units=reference_unit_set,
            generated_answer=answer,
            version=self._prompt_version("answer_correctness"),
        )
        judged = self._judge_client.judge(
            prompt,
            config=self._judge_config,
            answer=answer,
            expected_reference_units=reference_unit_set.units,
        )
        return calculate_answer_correctness(
            judged.payload,
            answer=answer,
            reference_units=reference_unit_set,
            policy=self._answer_correctness_policy,
            judge_metadata=judged.metadata(),
        )

    def _evaluate_faithfulness(
        self, *, answer: str, contexts: Sequence[Mapping[str, Any]]
    ) -> dict[str, Any]:
        prompt = build_faithfulness_prompt(
            generated_answer=answer,
            contexts=contexts,
            version=self._prompt_version("faithfulness"),
        )
        judged = self._judge_client.judge(
            prompt,
            config=self._judge_config,
            answer=answer,
            contexts=contexts,
        )
        return calculate_faithfulness(
            judged.payload,
            answer=answer,
            contexts=contexts,
            judge_metadata=judged.metadata(),
        )

    def _evaluate_required_facts(
        self, *, answer: str, required_facts: Sequence[Mapping[str, Any]]
    ) -> dict[str, Any]:
        approved: list[Mapping[str, Any]] = []
        pending: list[Mapping[str, Any]] = []
        for fact in required_facts:
            status = fact.get("review_status")
            if status == "approved":
                approved.append(fact)
            elif status == "pending":
                pending.append(fact)
            else:
                raise ContractError("Required fact review_status must be approved or pending")

        if pending or not approved:
            return calculate_required_facts_recall(
                None,
                answer=answer,
                approved_required_facts=approved,
                pending_required_facts=pending,
                judge_metadata=None,
            )

        prompt = build_required_facts_recall_prompt(
            generated_answer=answer,
            approved_required_facts=approved,
            version=self._prompt_version("required_facts_recall"),
        )
        fact_ids = [fact["fact_id"] for fact in approved]
        judged = self._judge_client.judge(
            prompt,
            config=self._judge_config,
            answer=answer,
            expected_fact_ids=fact_ids,
        )
        return calculate_required_facts_recall(
            judged.payload,
            answer=answer,
            approved_required_facts=approved,
            pending_required_facts=[],
            judge_metadata=judged.metadata(),
        )

    def _run_metric(
        self,
        metric: str,
        *,
        evaluation_run_id: str,
        run_id: str,
        query_id: str,
        failures: list[MetricEvaluationFailure],
        operation: Callable[[], dict[str, Any]],
    ) -> dict[str, Any]:
        try:
            return operation()
        except EvaluationStopRequested:
            raise
        except JudgeError as exc:
            code, message, retryable = exc.code, str(exc), exc.retryable
        except ContractError:
            code, message, retryable = (
                "contract_error",
                "Metric input or Judge output failed contract validation.",
                False,
            )
        except Exception:
            code, message, retryable = (
                "evaluator_error",
                "Unexpected metric evaluation failure.",
                False,
            )

        error_id = _metric_error_id(
            evaluation_run_id=evaluation_run_id,
            run_id=run_id,
            query_id=query_id,
            metric=metric,
            code=code,
        )
        failures.append(
            MetricEvaluationFailure(
                error_id=error_id,
                metric=metric,
                code=code,
                message=message,
                retryable=retryable,
            )
        )
        return _error_metric(metric, error_id)


def validate_generation_evaluator_pair(
    k01: GenerationEvaluator,
    k02: GenerationEvaluator,
    *,
    k01_reference_units: ReferenceUnitSet,
    k02_reference_units: ReferenceUnitSet,
) -> None:
    """Validate K01/K02 policy, ReferenceUnitSet, and Judge settings."""
    from src.evaluation.judge_client import validate_judge_config_pair

    validate_answer_correctness_comparison(
        k01_reference_units,
        k02_reference_units,
        k01.answer_correctness_policy,
        k02.answer_correctness_policy,
    )
    validate_judge_config_pair(k01.judge_config, k02.judge_config)


def _not_evaluated_metric(metric: str, reason: str) -> dict[str, Any]:
    common = {
        "status": "not_evaluated",
        "status_reason": reason,
        "score": None,
        "reason": f"Metric was not evaluated: {reason}.",
        "error_id": None,
        "judge": None,
    }
    if metric == "answer_correctness":
        return {
            **common,
            "label": None,
            "raw_score": None,
            "reference_units": None,
        }
    if metric == "faithfulness":
        return {
            **common,
            "claim_count": None,
            "supported_claim_count": None,
            "unsupported_claim_count": None,
            "excluded_span_count": None,
            "supported_claims": None,
            "unsupported_claims": None,
            "excluded_spans": None,
        }
    if metric == "required_facts_recall":
        return {
            **common,
            "approved_required_fact_count": None,
            "pending_required_fact_count": None,
            "satisfied_required_fact_count": None,
            "fact_verdicts": None,
            "matched_required_facts": None,
            "missing_required_facts": None,
        }
    raise ContractError("Unknown Generation Evaluation metric")


def _error_metric(metric: str, error_id: str) -> dict[str, Any]:
    result = _not_evaluated_metric(metric, "evaluator_error")
    result.update(
        {
            "status": "error",
            "score": None,
            "reason": "Metric evaluation failed; see the referenced evaluation error.",
            "error_id": error_id,
            "judge": None,
        }
    )
    return result


def _metric_error_id(
    *, evaluation_run_id: str, run_id: str, query_id: str, metric: str, code: str
) -> str:
    identity = "\x00".join((evaluation_run_id, run_id, query_id, metric, code))
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]
    return f"evalerr-{digest}"


def _finalise_status(result: dict[str, Any]) -> None:
    statuses = [result["metrics"][name]["status"] for name in _METRIC_NAMES]
    if all(status == "evaluated" for status in statuses):
        result["evaluation_status"] = "completed"
    elif any(status == "evaluated" for status in statuses):
        result["evaluation_status"] = "partial"
    elif any(status == "error" for status in statuses):
        result["evaluation_status"] = "error"
    else:
        result["evaluation_status"] = "not_evaluated"
    result["evaluation_status_reasons"] = list(
        dict.fromkeys(
            result["metrics"][name]["status_reason"]
            for name in _METRIC_NAMES
            if result["metrics"][name]["status_reason"] is not None
        )
    )
