"""Independent, small Generation runs from already prepared Prompt Builder rows."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
import logging
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from importlib.metadata import PackageNotFoundError, version

from src.common.io import utc_now_iso
from src.experiments.contracts import ContractError
from src.experiments.generation_config import PROJECT_ROOT, load_generation_config, validate_generation_config
from src.rag.generation_contracts import validate_generation_payload, validate_generation_request
from src.rag.generator import Generator
from src.rag.llm_client import LLMError, MockClient, OpenAIClient, load_api_key

logger = logging.getLogger(__name__)


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def load_generation_prompts(path: str | Path) -> list[dict]:
    rows = []
    with Path(path).open(encoding="utf-8-sig") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line, object_pairs_hook=_unique_json_object)
                validate_generation_payload("prompt", row)
            except ValueError:
                raise ContractError(f"Invalid Generation prompt JSONL at line {line_number}") from None
            rows.append(row)
    return rows


def _write_state(path: Path, payload: dict) -> None:
    """Publish a complete snapshot; a failed write leaves the last snapshot intact."""
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=f".{path.name}.", suffix=".tmp", delete=False) as file:
            temp_path = Path(file.name)
            json.dump(payload, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())
        temp_path.replace(path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def _counts(results: list[dict]) -> dict:
    return {f"{status}_count": sum(r["status"] == status for r in results)
            for status in ("success", "error", "abstained")}


def _token_summary(results: list[dict]) -> dict:
    summary = {}
    for field in ("input_tokens", "output_tokens"):
        known = [r[field] for r in results if r[field] is not None]
        summary[field] = sum(known) if len(known) == len(results) else None
        summary[f"known_{field}"] = sum(known) if known else None
        summary[f"{field}_measured_query_count"] = len(known)
        summary[f"{field}_unmeasured_query_count"] = len(results) - len(known)
    return summary


def _package_version(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def _git_dirty() -> bool | None:
    try:
        return bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=PROJECT_ROOT, text=True))
    except (OSError, subprocess.CalledProcessError):
        return None


def _git_commit() -> str | None:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT, text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def build_generation_request(
    config: dict,
    prompt: dict,
    run_id: str,
    *,
    allow_empty_contexts: bool = False,
) -> dict:
    validate_generation_payload("prompt", prompt)
    generation = config["generation"]
    if prompt["retrieval_run_id"] != config["retrieval"]["run_id"]:
        raise ContractError("Prompt retrieval_run_id does not match configuration")
    if generation["prompt_version"] and prompt["prompt_version"] != generation["prompt_version"]:
        raise ContractError("Prompt version does not match configuration")
    context_count = len(prompt["contexts"])
    if context_count == 0 and not allow_empty_contexts:
        raise ContractError("Empty contexts are allowed only for an explicit standalone Mock smoke test")
    if context_count and context_count != generation["context_top_k"]:
        raise ContractError("Prompt must contain the configured number of contexts")
    ranks = [c["rank"] for c in prompt["contexts"]]
    ids = [c["chunk_id"] for c in prompt["contexts"]]
    if ranks != list(range(1, len(ranks) + 1)) or len(set(ids)) != len(ids):
        raise ContractError("Prompt contexts must have unique chunk IDs in retrieval rank order")
    request = {
        **deepcopy(prompt), "run_id": run_id, "experiment_id": config["experiment_id"],
        "model": generation["model"], "generation_config": deepcopy(generation["config"]),
    }
    validate_generation_request(request)
    return request


def run_generation(config: dict, prompts: list[dict], *, run_id: str | None = None,
                   output_root: str | Path | None = None, live: bool = False,
                   client=None, limit: int | None = None) -> dict:
    """One to five prompts. Full 200-question integration belongs to the later Runner."""
    validate_generation_config(config)
    if not prompts or (limit is None and len(prompts) > 5):
        raise ContractError("Standalone Generation accepts 1 to 5 prepared prompts")
    if limit is not None and (type(limit) is not int or not 1 <= limit <= 5):
        raise ContractError("Generation limit must be an integer from 1 to 5")
    expected_count = config["evaluation"]["expected_question_count"]
    if len(prompts) > expected_count:
        raise ContractError("Generation input count exceeds expected_question_count")
    if live and not config["generation"]["model"]:
        raise ContractError("generation.model must be set in YAML for live OpenAI requests")
    run_id = run_id or config["experiment_id"]
    source_requests = [
        build_generation_request(
            config,
            prompt,
            run_id,
            allow_empty_contexts=not live,
        )
        for prompt in prompts
    ]
    requests = source_requests[:limit] if limit is not None else source_requests
    if len({r["query_id"] for r in source_requests}) != len(source_requests):
        raise ContractError("Duplicate query_id in Generation run")
    if len({r["prompt_version"] for r in source_requests}) != 1:
        raise ContractError("A run must use a single prompt_version")
    if live:
        load_api_key()
    client = client or (OpenAIClient() if live else MockClient())
    if live == client.is_mock:
        raise ContractError("Client mock/live mode does not match requested execution mode")
    if client.provider != "openai" or type(client.is_mock) is not bool:
        raise ContractError("Invalid Generation client metadata")
    root = Path(output_root or config["output"]["root"])
    if not root.is_absolute():
        root = PROJECT_ROOT / root
    out = root / run_id
    # Exclusive reservation BEFORE any billable call; never overwrite an existing run.
    out.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema_version": "1.0", "run_id": run_id, "experiment_id": config["experiment_id"],
        "status": "running", "is_mock": client.is_mock, "config": deepcopy(config),
        "retrieval_run_id": config["retrieval"]["run_id"],
        "prompt_version": requests[0]["prompt_version"],
        "git_commit": _git_commit(), "git_dirty": _git_dirty(),
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "openai": _package_version("openai"), "python-dotenv": _package_version("python-dotenv")},
        "started_at_utc": utc_now_iso(), "finished_at_utc": None,
        "input_sha256": hashlib.sha256(json.dumps(requests, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
        "source_input_sha256": hashlib.sha256(json.dumps(source_requests, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
        "input_query_count": len(source_requests),
        "selected_query_ids": [r["query_id"] for r in requests],
        "excluded_query_ids": [r["query_id"] for r in source_requests[len(requests):]],
        "processed_query_ids": [], "pending_query_ids": [r["query_id"] for r in requests],
        "processed_query_count": 0, "counts": _counts([]),
    }
    _write_state(out / "generation_manifest.json", manifest)
    results = []
    phase, active_query_id = "opening_artifacts", None
    try:
        # Persist each completed answer before issuing the next potentially billable call.
        with (out / "generation_results.jsonl").open("x", encoding="utf-8") as result_file, \
             (out / "generation_errors.jsonl").open("x", encoding="utf-8") as error_file:
            generator = Generator(client)
            for request in requests:
                phase, active_query_id = "generating", request["query_id"]
                result = generator.generate(request)
                line = json.dumps(result, ensure_ascii=False, allow_nan=False) + "\n"
                phase = "saving_result"
                result_file.write(line)
                result_file.flush()
                os.fsync(result_file.fileno())
                results.append(result)
                if result["status"] == "error":
                    phase = "saving_error"
                    error_file.write(line)
                    error_file.flush()
                active_query_id = None
                manifest.update(processed_query_count=len(results), counts=_counts(results),
                                processed_query_ids=[r["query_id"] for r in results],
                                pending_query_ids=[r["query_id"] for r in requests[len(results):]])
                phase = "saving_progress"
                _write_state(out / "generation_manifest.json", manifest)
        errors = [r for r in results if r["status"] == "error"]
        summary = {
            "run_id": run_id, "experiment_id": config["experiment_id"], "is_mock": client.is_mock,
            "query_count": len(results), "expected_question_count": config["evaluation"]["expected_question_count"],
            "coverage": "full" if len(results) == expected_count else "partial",
            "evaluation_status": "not_evaluated", "quality_score": None,
            **_counts(results),
            "input_query_count": len(source_requests), "excluded_query_count": len(source_requests) - len(requests),
            "excluded_query_ids": manifest["excluded_query_ids"],
            "mean_generation_latency_ms": sum(r["generation_latency_ms"] for r in results) / len(results),
            **_token_summary(results),
        }
        phase = "saving_summary"
        _write_state(out / "generation_summary.json", summary)
        manifest.update(status="completed" if not errors else "completed_with_errors",
                        finished_at_utc=utc_now_iso(), counts={k: summary[k] for k in ("success_count", "error_count", "abstained_count")})
        phase = "finalizing_manifest"
        _write_state(out / "generation_manifest.json", manifest)
        return {"output_dir": str(out), "summary": summary}
    except (Exception, KeyboardInterrupt) as exc:
        manifest.update(status="interrupted" if isinstance(exc, KeyboardInterrupt) else "failed", finished_at_utc=utc_now_iso(),
                        processed_query_count=len(results),
                        processed_query_ids=[r["query_id"] for r in results],
                        pending_query_ids=[r["query_id"] for r in requests[len(results):]],
                        active_query_id=active_query_id, failure_stage=phase, counts=_counts(results))
        try:
            _write_state(out / "generation_manifest.json", manifest)
        except OSError:
            logger.error("Unable to update Generation failure manifest; saved result rows remain authoritative.")
        raise


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--prompts", required=True, help="Prepared Prompt Builder JSONL, no evaluation labels")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mock", action="store_true", help="Default; never calls an API")
    mode.add_argument("--live", action="store_true", help="Explicit opt-in to a paid OpenAI request")
    parser.add_argument("--limit", type=int, choices=range(1, 6), default=1)
    parser.add_argument("--run-id")
    parser.add_argument("--output-root")
    args = parser.parse_args(argv)
    try:
        config = load_generation_config(args.config)
        prompts = load_generation_prompts(args.prompts)
        if len(prompts) > args.limit:
            print(f"Generation selection: {args.limit}/{len(prompts)} queries; {len(prompts) - args.limit} excluded by --limit (a started run records their IDs).", file=sys.stderr)
        result = run_generation(config, prompts, run_id=args.run_id, output_root=args.output_root, live=args.live, limit=args.limit)
    except (ValueError, OSError, LLMError) as exc:
        parser.exit(2, f"Generation error: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["summary"]["error_count"] else 0
