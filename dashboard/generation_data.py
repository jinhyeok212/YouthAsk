"""Draft Generation result contract and read-only, coverage-aware aggregation."""

from dataclasses import dataclass
import json
import math
from pathlib import Path

SCHEMA_VERSION = "generation_dashboard_draft_v1"
METRICS = {
    "answer_correctness": "답변 정확성",
    "faithfulness": "근거 충실도",
    "required_facts_recall": "필수 사실 포함률",
    "answer_relevancy": "질문 관련성",
}
REQUIRED_METRICS = tuple(METRICS)[:3]
COMPARISON_FIELDS = (
    "question_set_id",
    "retrieval_snapshot_id",
    "embedding_model",
    "llm_model",
    "prompt_version",
    "temperature",
    "top_p",
    "max_output_tokens",
    "evaluator_version",
)


class GenerationError(ValueError):
    pass


@dataclass
class GenerationRun:
    manifest: dict
    rows: list[dict]
    folder: Path

    @property
    def experiment_id(self):
        return self.manifest["experiment_id"]

    @property
    def by_query(self):
        return {row["query_id"]: row for row in self.rows}


def _object(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise GenerationError(f"{path.name}을 읽을 수 없습니다.") from exc
    if not isinstance(value, dict):
        raise GenerationError(f"{path.name}은 JSON 객체여야 합니다.")
    return value


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _number(value, maximum=None):
    return (
        type(value) in (int, float)
        and math.isfinite(value)
        and value >= 0
        and (maximum is None or value <= maximum)
    )


def _integer(value, minimum=0):
    return type(value) is int and value >= minimum


def evaluation_status(metrics):
    states = [metrics[key]["status"] for key in REQUIRED_METRICS]
    if all(state == "evaluated" for state in states):
        return "completed"
    if "evaluated" in states:
        return "partial"
    return "failed" if "failed" in states else "not_evaluated"


def load_generation_run(folder):
    folder = Path(folder)
    manifest = _object(folder / "generation_manifest.json")
    if manifest.get("schema_version") != SCHEMA_VERSION:
        raise GenerationError(
            "지원하는 Generation 규격이 아닙니다. 규격 버전 또는 변환이 필요합니다."
        )
    if not _text(manifest.get("experiment_id")) or manifest.get("data_kind") not in (
        "mock",
        "actual",
    ):
        raise GenerationError(
            "generation_manifest.json의 experiment_id와 data_kind(mock/actual)를 확인하세요."
        )
    condition = manifest.get("condition_id")
    if condition not in ("K01", "K02"):
        raise GenerationError("generation_manifest.json의 condition_id는 K01 또는 K02여야 합니다.")
    if not _integer(manifest.get("context_count"), minimum=1):
        raise GenerationError(
            "generation_manifest.json의 context_count는 정수여야 합니다. K01은 3, K02는 5로 입력하세요. 3.0이나 문자열은 사용할 수 없습니다."
        )
    if manifest["context_count"] != {"K01": 3, "K02": 5}[condition]:
        raise GenerationError(
            "generation_manifest.json의 context_count: K01은 3, K02는 5여야 합니다."
        )
    if not _integer(manifest.get("retrieval_max_k"), minimum=1) or manifest["retrieval_max_k"] != 5:
        raise GenerationError(
            "generation_manifest.json의 retrieval_max_k는 두 조건 모두 정수 5여야 합니다."
        )
    comparison = manifest.get("comparison")
    if not isinstance(comparison, dict) or any(
        key not in comparison or comparison[key] is None for key in COMPARISON_FIELDS
    ):
        raise GenerationError("동일 조건을 확인할 비교 설정이 부족합니다.")
    for key in COMPARISON_FIELDS:
        value = comparison[key]
        if key in ("temperature", "top_p"):
            if not _number(value, maximum=1 if key == "top_p" else None):
                raise GenerationError(
                    f"generation_manifest.json의 comparison.{key}: 0 이상의 유한한 숫자{'(0~1)' if key == 'top_p' else ''}를 입력하세요."
                )
        elif key == "max_output_tokens":
            if not _integer(value, minimum=1):
                raise GenerationError(
                    "generation_manifest.json의 comparison.max_output_tokens는 1 이상의 정수여야 합니다."
                )
        elif not _text(value):
            raise GenerationError(
                f"generation_manifest.json의 comparison.{key}는 비어 있지 않은 문자열이어야 합니다."
            )
    try:
        rows = [
            json.loads(line)
            for line in (folder / "generation_results.jsonl")
            .read_text(encoding="utf-8-sig")
            .splitlines()
            if line.strip()
        ]
    except (OSError, UnicodeError, ValueError) as exc:
        raise GenerationError("generation_results.jsonl을 읽을 수 없습니다.") from exc
    if (
        not rows
        or type(manifest.get("query_count")) is not int
        or manifest["query_count"] != len(rows)
    ):
        raise GenerationError(
            "generation_manifest.json의 query_count는 결과 행 수와 같은 양의 정수여야 합니다."
        )
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise GenerationError("질문별 결과는 JSON 객체여야 합니다.")
        qid = row.get("query_id")
        if not _text(qid) or qid in seen:
            raise GenerationError("질문 ID 누락·중복이 있습니다.")
        seen.add(qid)
        if (
            row.get("experiment_id") != manifest["experiment_id"]
            or row.get("data_kind") != manifest["data_kind"]
        ):
            raise GenerationError(f"{qid}: 다른 실험 또는 mock/actual 데이터가 섞여 있습니다.")
        if not _text(row.get("question")) or not _text(row.get("reference_answer")):
            raise GenerationError(f"{qid}: 질문과 참고 정답이 필요합니다.")
        retrieved, context = row.get("retrieved_contexts"), row.get("context")
        if (
            not isinstance(retrieved, list)
            or len(retrieved) != 5
            or any(
                not isinstance(c, dict)
                or not all(_text(c.get(key)) for key in ("chunk_id", "document_id", "text"))
                for c in retrieved
            )
        ):
            raise GenerationError(f"{qid}: 검색된 청크 5개의 ID·본문이 필요합니다.")
        if (
            any(not _integer(c.get("rank"), minimum=1) for c in retrieved)
            or [c.get("rank") for c in retrieved] != [1, 2, 3, 4, 5]
            or len({c["chunk_id"] for c in retrieved}) != 5
        ):
            raise GenerationError(
                f"{qid}: retrieved_contexts.rank는 1~5의 정수이며 청크 ID는 중복되지 않아야 합니다."
            )
        if not _integer(row.get("context_count"), minimum=1):
            raise GenerationError(
                f"{qid}: context_count는 Manifest와 같은 정수 {manifest['context_count']}여야 합니다."
            )
        if (
            context != retrieved[: manifest["context_count"]]
            or row.get("context_count") != manifest["context_count"]
        ):
            raise GenerationError(f"{qid}: LLM 전달 근거가 조건별 검색 결과 앞부분과 다릅니다.")
        if row.get("generation_status") not in ("success", "failed"):
            raise GenerationError(f"{qid}: generation_status는 success 또는 failed여야 합니다.")
        generated = row["generation_status"] == "success"
        if generated and (
            not _text(row.get("generated_answer"))
            or row.get("answer_status") not in ("answered", "abstained")
        ):
            raise GenerationError(
                f"{qid}: generated_answer 문자열과 answer_status(answered/abstained)를 확인하세요."
            )
        if not generated and (
            row.get("generated_answer") is not None
            or row.get("answer_status") != "not_generated"
            or not _text(row.get("generation_error"))
        ):
            raise GenerationError(f"{qid}: 생성 실패는 답변 null과 오류 사유를 기록해야 합니다.")
        latency = row.get("generation_latency_ms")
        if (generated and not _number(latency)) or (latency is not None and not _number(latency)):
            raise GenerationError(f"{qid}: 생성 시간은 유효한 ms 값이어야 합니다.")
        for key in ("input_tokens", "output_tokens"):
            if row.get(key) is not None and (type(row[key]) is not int or row[key] < 0):
                raise GenerationError(f"{qid}: 토큰 수는 음수가 아닌 정수 또는 null이어야 합니다.")
        metrics = row.get("metrics")
        if not isinstance(metrics, dict) or any(key not in metrics for key in REQUIRED_METRICS):
            raise GenerationError(f"{qid}: 필수 평가 지표 상태가 필요합니다.")
        for key, metric in metrics.items():
            if not isinstance(metric, dict) or metric.get("status") not in (
                "evaluated",
                "failed",
                "not_evaluated",
            ):
                raise GenerationError(f"{qid}/{key}: 지표별 평가 상태를 확인하세요.")
            if not _text(metric.get("reason")):
                raise GenerationError(f"{qid}/{key}: 평가 사유를 기록해야 합니다.")
            if metric["status"] == "evaluated":
                if not generated or not _number(metric.get("value"), maximum=1):
                    raise GenerationError(
                        f"{qid}/{key}: 평가 완료 점수는 0~1이어야 하며 생성 답변이 필요합니다."
                    )
            elif metric.get("value") is not None or not _text(metric.get("reason")):
                raise GenerationError(
                    f"{qid}/{key}: 미평가·평가 실패는 null과 사유를 기록해야 합니다."
                )
        if row.get("evaluation_status") != evaluation_status(metrics):
            raise GenerationError(f"{qid}: 전체 평가 상태와 지표별 상태가 다릅니다.")
        for key in ("failure_types", "required_facts", "covered_fact_ids", "missing_fact_ids"):
            if not isinstance(row.get(key), list):
                raise GenerationError(f"{qid}: {key} 목록이 필요합니다.")
        if any(not _text(code) for code in row["failure_types"]) or not _text(
            row.get("evaluation_reason")
        ):
            raise GenerationError(f"{qid}: 확인 유형과 평가 사유는 문자열이어야 합니다.")
        facts = row["required_facts"]
        if any(
            not isinstance(fact, dict)
            or not _text(fact.get("fact_id"))
            or not _text(fact.get("text"))
            for fact in facts
        ):
            raise GenerationError(f"{qid}: 필수 사실의 ID·내용을 확인하세요.")
        ids = {fact["fact_id"] for fact in facts}
        if len(ids) != len(facts) or any(
            not isinstance(fid, str) or fid not in ids
            for fid in row["covered_fact_ids"] + row["missing_fact_ids"]
        ):
            raise GenerationError(f"{qid}: 필수 사실 연결 ID가 올바르지 않습니다.")
        covered, missing = set(row["covered_fact_ids"]), set(row["missing_fact_ids"])
        if covered & missing:
            raise GenerationError(f"{qid}: 같은 사실을 포함과 누락으로 중복 표시할 수 없습니다.")
        recall = metrics["required_facts_recall"]
        if recall["status"] == "evaluated":
            if (
                not ids
                or covered | missing != ids
                or not math.isclose(recall["value"], len(covered) / len(ids), abs_tol=1e-8)
            ):
                raise GenerationError(f"{qid}: 필수 사실 포함률과 사실별 결과가 다릅니다.")
        elif covered or missing:
            raise GenerationError(f"{qid}: 미평가 사실을 포함·누락으로 표시할 수 없습니다.")
    return GenerationRun(manifest, rows, folder)


def discover_generation_runs(root):
    root = Path(root)
    folders = (
        [root]
        if (root / "generation_manifest.json").is_file()
        else sorted(
            p.parent for p in root.glob("*/generation_manifest.json") if p.parent.name != ".staging"
        )
    )
    runs, errors = [], []
    for folder in folders:
        try:
            runs.append(load_generation_run(folder))
        except GenerationError as exc:
            errors.append(f"{folder.name}: {exc}")
    ids = [run.experiment_id for run in runs]
    if len(set(ids)) != len(ids):
        raise GenerationError("실험 ID가 중복됩니다. 출처가 다른 결과를 같은 ID로 합치지 않습니다.")
    return runs, errors


def metric_values(run, key):
    return {
        r["query_id"]: r["metrics"][key]["value"]
        for r in run.rows
        if r["metrics"].get(key, {}).get("status") == "evaluated"
    }


def metric_summary(run, key):
    values = metric_values(run, key)
    return (sum(values.values()) / len(values) if values else None), len(values)


def comparison_problems(left, right):
    keys = left.manifest["comparison"].keys() | right.manifest["comparison"].keys()
    problems = [
        f"비교 설정 차이: {key}"
        for key in sorted(keys)
        if left.manifest["comparison"].get(key) != right.manifest["comparison"].get(key)
    ]
    if left.manifest["data_kind"] != right.manifest["data_kind"]:
        problems.append("Mock과 실제 실험을 직접 비교할 수 없습니다.")
    if left.manifest["condition_id"] == right.manifest["condition_id"]:
        problems.append("K01과 K02를 각각 선택하세요.")
    for qid in left.by_query.keys() & right.by_query.keys():
        a, b = left.by_query[qid], right.by_query[qid]
        if any(
            a.get(key) != b.get(key)
            for key in ("question", "reference_answer", "required_facts", "retrieved_contexts")
        ):
            problems.append(f"{qid}: 질문·정답·필수 사실 또는 검색 Top-5가 다릅니다.")
    return problems


def paired_metric(left, right, key):
    if comparison_problems(left, right):
        return None, None, 0
    a, b = metric_values(left, key), metric_values(right, key)
    ids = a.keys() & b.keys()
    if not ids:
        return None, None, 0
    return sum(a[q] for q in ids) / len(ids), sum(b[q] for q in ids) / len(ids), len(ids)
