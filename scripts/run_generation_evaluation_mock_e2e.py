"""Build and verify an offline K01/K02 Generation Evaluation E2E smoke run.

This script never constructs an OpenAI client.  It writes synthetic Generation
fixtures and deterministic MockJudgeClient responses under smoke_checks/ so the
artifacts cannot be confused with production experiment output.
"""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.common.io import read_jsonl, sha256_file
from src.evaluation.generation_evaluation_contracts import (
    validate_evaluation_error,
    validate_evaluation_manifest,
    validate_evaluation_result,
    validate_evaluation_summary,
)
from src.experiments.generation_evaluation_runner import (
    ERRORS_NAME,
    MANIFEST_NAME,
    RESULTS_NAME,
    SUMMARY_NAME,
    load_generation_evaluation_config,
    validate_generation_evaluation_config_pair,
)


DEFAULT_OUTPUT = (
    PROJECT_ROOT
    / "smoke_checks"
    / "generation_evaluation"
    / "mock_e2e_20261222_v3"
)
QUESTION_SOURCE = (
    PROJECT_ROOT / "data" / "evaluation" / "eval_200_v1" / "eval_questions.jsonl"
)
FACT_SOURCE = (
    PROJECT_ROOT
    / "data"
    / "evaluation"
    / "eval_200_v1"
    / "context_eval_200_v1"
    / "required_facts.jsonl"
)

CASES = [
    ("oy_eval_repair_q0007", "fully_evaluated_correct"),
    ("oy_eval_repair_q0012", "partial_answer"),
    ("oy_eval_repair_q0021", "zero_score_wrong_answer"),
    ("oy_eval_repair_q0024", "generation_error"),
    ("oy_eval_repair_q0027", "api_abstention"),
    ("oy_eval_repair_q0033", "final_context_text_missing"),
    ("oy_eval200_new_0021", "pending_required_fact"),
    ("oy_eval_repair_q0034", "mock_generation_excluded"),
    ("oy_eval_repair_q0042", "natural_language_abstention"),
    ("oy_eval_repair_q0045", "answer_correctness_judge_error"),
]
CASE_BY_QUERY = dict(CASES)
NATURAL_ABSTENTION = "확인할 수 없습니다."
JUDGE_MODEL = "mock-judge-e2e-v1"


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _write_jsonl(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def _by_query(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    return {row["query_id"]: deepcopy(dict(row)) for row in rows}


def _answer_for(
    query_id: str,
    question: Mapping[str, Any],
    facts: Sequence[Mapping[str, Any]],
) -> str:
    case = CASE_BY_QUERY[query_id]
    if case == "zero_score_wrong_answer":
        return "지원 금액은 월 999만원이며 누구나 제한 없이 신청할 수 있습니다."
    if case == "natural_language_abstention":
        return NATURAL_ABSTENTION
    approved = [fact["fact_text"] for fact in facts if fact["review_status"] == "approved"]
    pending = [fact["fact_text"] for fact in facts if fact["review_status"] == "pending"]
    if case == "partial_answer":
        return f"일부 정보만 답변합니다: {approved[0]}"
    if approved or pending:
        return " ".join([*approved, *pending])
    return str(question["reference_answer"])


def _contexts(query_id: str, answer: str | None, count: int) -> list[dict[str, Any]]:
    contexts: list[dict[str, Any]] = []
    for rank in range(1, count + 1):
        context = {
            "rank": rank,
            "chunk_id": f"{query_id}-e2e-chunk-{rank}",
            "document_id": f"{query_id}-e2e-document-{rank}",
            "title": "MOCK E2E 합성 최종 Context",
            "url": None,
            "text": (
                f"{answer} [Mock E2E final context rank {rank}]"
                if answer
                else f"Mock E2E final context rank {rank}"
            ),
        }
        contexts.append(context)
    if CASE_BY_QUERY[query_id] == "final_context_text_missing":
        contexts[-1].pop("text")
    if CASE_BY_QUERY[query_id] == "zero_score_wrong_answer":
        for context in contexts:
            context["text"] = "최종 Context에는 999만원 또는 무제한 신청이라는 근거가 없습니다."
    return contexts


def _generation_row(
    query_id: str,
    question: Mapping[str, Any],
    facts: Sequence[Mapping[str, Any]],
    *,
    variant: str,
    context_count: int,
) -> dict[str, Any]:
    case = CASE_BY_QUERY[query_id]
    answer = _answer_for(query_id, question, facts)
    status = "success"
    error = None
    response_id: str | None = f"synthetic-response-{variant.lower()}-{query_id}"
    if case == "generation_error":
        status, answer, response_id = "error", None, None
        error = {
            "code": "synthetic_generation_error",
            "message": "Offline E2E synthetic Generation failure.",
            "retryable": False,
        }
    elif case == "api_abstention":
        status, answer, response_id = "abstained", None, None

    return {
        "schema_version": "1.0",
        "run_id": f"synthetic_generation_{variant.lower()}_mock_e2e_20261222_v3",
        "experiment_id": f"synthetic_generation_{variant.lower()}_mockjudge_e2e_v3",
        "query_id": query_id,
        "model": "synthetic-fixture-model-not-api",
        "requested_model": "synthetic-fixture-model-not-api",
        "provider": "openai",
        "is_mock": case == "mock_generation_excluded",
        "generation_config": {
            "options": {},
            "supported_options": [],
            "timeout_seconds": 10,
            "max_retries": 0,
        },
        "prompt_version": "synthetic-e2e-prompt-v1",
        "retrieval_run_id": "exp_full_kure_v3_200_fixed_800_ov120_v1",
        "contexts": _contexts(query_id, answer, context_count),
        "answer": answer,
        "input_tokens": 100 if status == "success" else None,
        "output_tokens": 30 if status == "success" else None,
        "generation_latency_ms": 1.0,
        "response_id": response_id,
        "status": status,
        "error": error,
    }


def _answer_evidence(answer: str) -> dict[str, Any]:
    return {"quote": answer, "start_char": 0, "end_char": len(answer)}


def _answer_payload(
    query_id: str,
    answer: str,
    reference_unit: Mapping[str, Any],
) -> dict[str, Any]:
    case = CASE_BY_QUERY[query_id]
    verdict = {
        "partial_answer": "partial",
        "zero_score_wrong_answer": "contradicted",
    }.get(case, "correct")
    return {
        "reference_units": [
            {
                **deepcopy(dict(reference_unit)),
                "verdict": verdict,
                "answer_evidence": _answer_evidence(answer),
                "reason": f"Deterministic Mock Judge verdict: {verdict}.",
            }
        ]
    }


def _faith_payload(
    query_id: str, answer: str, context: Mapping[str, Any]
) -> dict[str, Any]:
    verdict = "unsupported" if CASE_BY_QUERY[query_id] == "zero_score_wrong_answer" else "supported"
    supporting = []
    if verdict == "supported":
        supporting = [
            {
                "rank": context["rank"],
                "chunk_id": context["chunk_id"],
                "document_id": context["document_id"],
                "quote": answer,
                "start_char": 0,
                "end_char": len(answer),
            }
        ]
    return {
        "claims": [
            {
                "claim_id": "claim-1",
                "claim_text": answer,
                "answer_source": _answer_evidence(answer),
                "verdict": verdict,
                "duplicate_of": None,
                "reason": f"Deterministic Mock Judge verdict: {verdict}.",
                "supporting_contexts": supporting,
            }
        ],
        "excluded_spans": [],
    }


def _facts_payload(
    query_id: str,
    answer: str,
    facts: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    case = CASE_BY_QUERY[query_id]
    verdict = {
        "partial_answer": "partial",
        "zero_score_wrong_answer": "missing",
    }.get(case, "satisfied")
    return {
        "fact_verdicts": [
            {
                "fact_id": fact["fact_id"],
                "verdict": verdict,
                "answer_evidence": (
                    None if verdict == "missing" else _answer_evidence(answer)
                ),
                "reason": f"Deterministic Mock Judge verdict: {verdict}.",
            }
            for fact in facts
            if fact["review_status"] == "approved"
        ]
    }


def _raw_response(payload: Mapping[str, Any], response_id: str) -> dict[str, Any]:
    return {
        "payload": deepcopy(dict(payload)),
        "model": JUDGE_MODEL,
        "input_tokens": 11,
        "output_tokens": 7,
        "response_id": response_id,
        "status": "completed",
        "refused": False,
    }


def _mock_responses(
    generations: Sequence[Mapping[str, Any]],
    facts_by_query: Mapping[str, Sequence[Mapping[str, Any]]],
    references: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    responses: list[dict[str, Any]] = []
    for generation in generations:
        query_id = generation["query_id"]
        case = CASE_BY_QUERY[query_id]
        if generation["status"] != "success" or generation["is_mock"]:
            continue
        if case == "natural_language_abstention":
            continue
        answer = generation["answer"]
        if case == "answer_correctness_judge_error":
            responses.append(
                {
                    "error": {
                        "code": "mock_judge_failure",
                        "message": "Offline E2E injected Answer Correctness Judge failure.",
                        "retryable": False,
                    }
                }
            )
        else:
            responses.append(
                _raw_response(
                    _answer_payload(
                        query_id, answer, references[query_id]["units"][0]
                    ),
                    f"mock-answer-{query_id}",
                )
            )

        contexts = generation["contexts"]
        if all(isinstance(context.get("text"), str) and context["text"].strip() for context in contexts):
            responses.append(
                _raw_response(
                    _faith_payload(query_id, answer, contexts[0]),
                    f"mock-faith-{query_id}",
                )
            )

        facts = facts_by_query[query_id]
        if facts and all(fact["review_status"] == "approved" for fact in facts):
            responses.append(
                _raw_response(
                    _facts_payload(query_id, answer, facts),
                    f"mock-facts-{query_id}",
                )
            )
    return responses


def _runner_config(
    *,
    base: Path,
    variant: str,
    context_top_k: int,
    generation_path: Path,
    questions_path: Path,
    facts_path: Path,
    references_path: Path,
) -> dict[str, Any]:
    return {
        "schema_version": "generation-evaluation-runner-1.0",
        "evaluation_run_id": f"mock_evaluation_{variant.lower()}_e2e_20261222_v3",
        "inputs": {
            "generation_results_path": str(generation_path),
            "eval_questions_path": str(questions_path),
            "required_facts_path": str(facts_path),
            "reference_units_path": str(references_path),
        },
        "output_root": str(base / "artifacts"),
        "expected_question_count": len(CASES),
        "comparison": {
            "comparison_group_id": "mock_generation_evaluation_e2e_20261222_v3",
            "variant_id": variant,
            "context_top_k": context_top_k,
            "reference_unit_set_id": "mock_e2e_reference_units_20261222_v3",
            "reference_unit_set_sha256": sha256_file(references_path),
        },
        "evaluator": {
            "provider": "mock",
            "model": JUDGE_MODEL,
            "prompts": {
                "answer_correctness_version": "answer-correctness-v1",
                "faithfulness_version": "faithfulness-v1",
                "required_facts_recall_version": "required-facts-recall-v1",
            },
            "options": {},
            "supported_options": [],
            "timeout_seconds": 10,
            "max_retries": 0,
            "invalid_response_retries": 0,
            "max_concurrency": 1,
            "budget": {
                "max_calls": 100,
                "max_input_tokens": None,
                "max_output_tokens": None,
                "max_cost_usd": None,
            },
        },
        "answer_correctness_policy": {
            "version": "mock-e2e-policy-v1",
            "critical_weight": 2.0,
            "supporting_weight": 1.0,
            "correct_credit": 1.0,
            "partial_credit": 0.5,
            "missing_credit": 0.0,
            "contradicted_credit": 0.0,
            "critical_contradiction_cap": 0.25,
            "fully_correct_min_score": 1.0,
            "partially_correct_min_score": 0.5,
        },
        "natural_language_abstention_policy": {
            "version": "mock-e2e-exact-abstention-v1",
            "type": "exact_match",
            "exact_answers": [NATURAL_ABSTENTION],
            "case_sensitive": False,
            "strip": True,
        },
        "pricing": {
            "input_cost_per_million_usd": 0.0,
            "output_cost_per_million_usd": 0.0,
        },
    }


def prepare(base: Path) -> tuple[Path, Path]:
    base.mkdir(parents=True, exist_ok=False)
    inputs = base / "inputs"
    configs = base / "configs"
    inputs.mkdir()
    configs.mkdir()

    selected_ids = [query_id for query_id, _case in CASES]
    questions_by_id = _by_query(read_jsonl(QUESTION_SOURCE))
    all_facts = read_jsonl(FACT_SOURCE)
    missing = [query_id for query_id in selected_ids if query_id not in questions_by_id]
    if missing:
        raise RuntimeError(f"Missing evaluation questions: {missing}")
    questions = [questions_by_id[query_id] for query_id in selected_ids]
    facts = [row for row in all_facts if row["query_id"] in set(selected_ids)]
    facts_by_query: dict[str, list[dict[str, Any]]] = {query_id: [] for query_id in selected_ids}
    for fact in facts:
        facts_by_query[fact["query_id"]].append(fact)
    if any(not facts_by_query[query_id] for query_id in selected_ids):
        raise RuntimeError("Every E2E question must have required-fact input")

    references = [
        {
            "query_id": query_id,
            "set_id": f"mock-e2e-reference-{index:02d}-v1",
            "units": [
                {
                    "unit_id": f"unit-{index:02d}",
                    "unit_text": questions_by_id[query_id]["reference_answer"],
                    "importance": "critical",
                }
            ],
        }
        for index, query_id in enumerate(selected_ids, 1)
    ]
    references_by_id = _by_query(references)

    questions_path = inputs / "eval_questions.selected_10.jsonl"
    facts_path = inputs / "required_facts.selected_10.jsonl"
    references_path = inputs / "reference_units.selected_10.jsonl"
    _write_jsonl(questions_path, questions)
    _write_jsonl(facts_path, facts)
    _write_jsonl(references_path, references)

    config_paths: list[Path] = []
    for variant, context_count in (("K01", 3), ("K02", 5)):
        generations = [
            _generation_row(
                query_id,
                questions_by_id[query_id],
                facts_by_query[query_id],
                variant=variant,
                context_count=context_count,
            )
            for query_id in selected_ids
        ]
        generation_path = inputs / f"generation_results.{variant.lower()}.synthetic.jsonl"
        responses_path = inputs / f"mock_judge_responses.{variant.lower()}.jsonl"
        _write_jsonl(generation_path, generations)
        _write_jsonl(
            responses_path,
            _mock_responses(generations, facts_by_query, references_by_id),
        )
        config = _runner_config(
            base=base,
            variant=variant,
            context_top_k=context_count,
            generation_path=generation_path,
            questions_path=questions_path,
            facts_path=facts_path,
            references_path=references_path,
        )
        config_path = configs / f"generation_evaluation_{variant.lower()}.mock.json"
        _write_json(config_path, config)
        config_paths.append(config_path)

    validate_generation_evaluation_config_pair(
        load_generation_evaluation_config(config_paths[0]),
        load_generation_evaluation_config(config_paths[1]),
    )
    notice = (
        "# MOCK-ONLY Generation Evaluation E2E\n\n"
        "이 디렉터리는 2026-12-22 오프라인 통합 테스트 전용입니다. Generation 입력은 합성 "
        "fixture이고 Judge provider/model은 mock/mock-judge-e2e-v1입니다. 실제 OpenAI 응답이나 "
        "품질 실험 결과로 사용하면 안 됩니다. 원본 평가 질문과 required facts에서 선택한 "
        "10문항만 사용합니다.\n"
    )
    (base / "MOCK_ONLY_NOTICE.md").write_text(notice, encoding="utf-8")
    return config_paths[0], config_paths[1]


def _run_cli(config_path: Path, response_path: Path) -> None:
    subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "run_generation_evaluation.py"),
            "--config",
            str(config_path),
            "--mock-responses",
            str(response_path),
        ],
        cwd=PROJECT_ROOT,
        check=True,
    )


EXPECTED_SCORES = {
    "oy_eval_repair_q0007": (1.0, 1.0, 1.0),
    "oy_eval_repair_q0012": (0.5, 1.0, 0.0),
    "oy_eval_repair_q0021": (0.0, 0.0, 0.0),
    "oy_eval_repair_q0024": (None, None, None),
    "oy_eval_repair_q0027": (None, None, None),
    "oy_eval_repair_q0033": (1.0, None, 1.0),
    "oy_eval200_new_0021": (1.0, 1.0, None),
    "oy_eval_repair_q0034": (None, None, None),
    "oy_eval_repair_q0042": (None, None, None),
    "oy_eval_repair_q0045": (None, 1.0, 1.0),
}
METRICS = ("answer_correctness", "faithfulness", "required_facts_recall")
EXPECTED_MEANS = {
    "answer_correctness": (0.7, 5),
    "faithfulness": (0.8, 5),
    "required_facts_recall": (0.6, 5),
}


def _verify_variant(base: Path, config: Mapping[str, Any]) -> dict[str, Any]:
    output = base / "artifacts" / config["evaluation_run_id"]
    paths = {
        "results": output / RESULTS_NAME,
        "summary": output / SUMMARY_NAME,
        "manifest": output / MANIFEST_NAME,
        "errors": output / ERRORS_NAME,
    }
    if not all(path.is_file() for path in paths.values()):
        raise AssertionError(f"Missing output artifact under {output}")
    results = read_jsonl(paths["results"])
    errors = read_jsonl(paths["errors"])
    summary = json.loads(paths["summary"].read_text(encoding="utf-8"))
    manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    for row in results:
        validate_evaluation_result(row)
    for row in errors:
        validate_evaluation_error(row)
    validate_evaluation_summary(summary)
    validate_evaluation_manifest(manifest)
    if len(results) != len(CASES) or len(errors) != 1:
        raise AssertionError("Unexpected result/error row count")

    by_query = _by_query(results)
    for query_id, scores in EXPECTED_SCORES.items():
        actual = tuple(by_query[query_id]["metrics"][name]["score"] for name in METRICS)
        if actual != scores:
            raise AssertionError(f"Unexpected scores for {query_id}: {actual}")
    if by_query["oy_eval_repair_q0021"]["metrics"]["answer_correctness"]["score"] != 0.0:
        raise AssertionError("A real zero score was not preserved")
    if by_query["oy_eval_repair_q0033"]["metrics"]["faithfulness"]["score"] is not None:
        raise AssertionError("Missing final Context text must produce a null Faithfulness score")
    if by_query["oy_eval200_new_0021"]["metrics"]["required_facts_recall"]["score"] is not None:
        raise AssertionError("Pending required facts must produce a null recall score")

    for metric, (expected_mean, denominator) in EXPECTED_MEANS.items():
        values = [
            row["metrics"][metric]["score"]
            for row in results
            if row["metrics"][metric]["status"] == "evaluated"
        ]
        manual_mean = sum(values) / len(values)
        recorded = summary["metrics"][metric]
        if len(values) != denominator or manual_mean != expected_mean:
            raise AssertionError(f"Manual aggregate mismatch for {metric}")
        if recorded["mean_score"] != manual_mean or recorded["mean_score_query_count"] != len(values):
            raise AssertionError(f"Summary aggregate mismatch for {metric}")

    if summary["evaluation_status_counts"] != {
        "completed": 3,
        "partial": 3,
        "not_evaluated": 4,
        "error": 0,
    }:
        raise AssertionError("Unexpected overall evaluation status counts")
    usage = summary["judge_usage"]
    if (
        usage["judge_call_count"],
        usage["successful_call_count"],
        usage["failed_call_count"],
        usage["input_tokens"],
        usage["output_tokens"],
    ) != (16, 15, 1, 165, 105):
        raise AssertionError("Unexpected Mock Judge usage aggregate")
    if usage["estimated_cost_usd"] != 0.0 or usage["cost_complete"]:
        # Failed Judge calls make cost coverage incomplete even when Mock price is zero.
        raise AssertionError("Unexpected Mock Judge cost completeness")

    error = errors[0]
    error_result = by_query["oy_eval_repair_q0045"]
    if error["error_id"] != error_result["evaluation_errors"][0]["error_id"]:
        raise AssertionError("Error artifact does not match result error reference")
    if error["metric"] != "answer_correctness":
        raise AssertionError("Injected Judge failure affected the wrong metric")

    for name in ("results", "summary", "errors"):
        artifact = manifest["outputs"][name]
        if artifact["path"] != str(paths[name]) or artifact["sha256"] != sha256_file(paths[name]):
            raise AssertionError(f"Manifest {name} artifact metadata mismatch")
    if manifest["inputs"]["generation_results"]["sha256"] != sha256_file(
        config["inputs"]["generation_results_path"]
    ):
        raise AssertionError("Generation input changed during evaluation")
    if summary["quality_score"] is not None:
        raise AssertionError("quality_score must remain null")
    if summary["judge_is_mock"] is not True or manifest["judge_is_mock"] is not True:
        raise AssertionError("Mock E2E artifacts must explicitly record judge_is_mock=true")
    if any(
        metric["judge"] is not None and metric["judge"]["provider"] != "mock"
        for row in results
        for metric in row["metrics"].values()
    ):
        raise AssertionError("Non-Mock Judge metadata found in Mock E2E output")

    return {
        "evaluation_run_id": config["evaluation_run_id"],
        "result_count": len(results),
        "error_count": len(errors),
        "means": {
            metric: {
                "score": summary["metrics"][metric]["mean_score"],
                "denominator": summary["metrics"][metric]["mean_score_query_count"],
            }
            for metric in METRICS
        },
        "judge_usage": usage,
        "artifact_paths": {name: str(path) for name, path in paths.items()},
        "artifact_sha256": {name: sha256_file(path) for name, path in paths.items()},
    }


def verify(base: Path, config_paths: Sequence[Path]) -> dict[str, Any]:
    configs = [load_generation_evaluation_config(path) for path in config_paths]
    validate_generation_evaluation_config_pair(configs[0], configs[1])
    variants = [_verify_variant(base, config) for config in configs]
    result_rows = [
        _by_query(
            read_jsonl(base / "artifacts" / config["evaluation_run_id"] / RESULTS_NAME)
        )
        for config in configs
    ]
    eligible: dict[str, list[str]] = {}
    for metric in METRICS:
        eligible[metric] = [
            query_id
            for query_id, _case in CASES
            if all(rows[query_id]["metrics"][metric]["status"] == "evaluated" for rows in result_rows)
        ]
        for query_id in eligible[metric]:
            left = result_rows[0][query_id]["metrics"][metric]["score"]
            right = result_rows[1][query_id]["metrics"][metric]["score"]
            if left != right:
                raise AssertionError(f"K01/K02 score mismatch for {query_id}/{metric}")

    return {
        "schema_version": "generation-evaluation-mock-e2e-report-1.0",
        "mode": "offline_mock_only",
        "data_source": {
            "eval_questions": str(QUESTION_SOURCE),
            "eval_questions_sha256": sha256_file(QUESTION_SOURCE),
            "required_facts": str(FACT_SOURCE),
            "required_facts_sha256": sha256_file(FACT_SOURCE),
            "generation": "synthetic live-like fixtures; not OpenAI output",
            "judge_provider": "mock",
            "judge_model": JUDGE_MODEL,
        },
        "selected_cases": [
            {"query_id": query_id, "case": case} for query_id, case in CASES
        ],
        "expected_scores": {
            query_id: dict(zip(METRICS, scores))
            for query_id, scores in EXPECTED_SCORES.items()
        },
        "variants": variants,
        "comparison": {
            "same_conditions_validated": True,
            "eligible_query_ids_by_metric": eligible,
            "all_eligible_scores_equal": True,
        },
        "openai_api_called": False,
        "quality_score": None,
    }


def main(argv: Sequence[str] | None = None) -> int:
    output = Path(argv[0]).resolve() if argv else DEFAULT_OUTPUT
    k01_config, k02_config = prepare(output)
    _run_cli(k01_config, output / "inputs" / "mock_judge_responses.k01.jsonl")
    _run_cli(k02_config, output / "inputs" / "mock_judge_responses.k02.jsonl")
    report = verify(output, [k01_config, k02_config])
    _write_json(output / "e2e_verification.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
