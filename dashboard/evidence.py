"""Read-only joins between saved retrieval results and their recorded gold inputs."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import hashlib
from html import escape
import json
from pathlib import Path, PureWindowsPath
import re


@dataclass
class EvidenceData:
    questions: dict[str, dict] = field(default_factory=dict)
    document_gold: dict[str, set[str]] = field(default_factory=dict)
    chunk_gold: dict[str, set[str]] = field(default_factory=dict)
    chunk_qrels: dict[str, list[dict]] = field(default_factory=dict)
    documents: dict[str, dict] = field(default_factory=dict)
    chunks: dict[str, dict] = field(default_factory=dict)
    facts: dict[str, dict[str, dict]] = field(default_factory=dict)
    sources: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def resolve_source(value: str, folder: Path, root: Path) -> Path | None:
    """Relocate the recorded repository suffix; never search by basename."""
    normalized = value.replace("\\", "/")
    path = Path(value)
    candidates = [path] if path.is_absolute() else [folder / path, root / path]
    # An absolute Windows path may have been written on another team member's PC.
    if PureWindowsPath(value).is_absolute() or path.is_absolute():
        for marker in ("/data/", "/smoke_checks/"):
            if marker in normalized:
                candidates.append(root / (marker[1:] + normalized.split(marker, 1)[1]))
    return next((p.resolve() for p in candidates if p.is_file()), None)


@lru_cache(maxsize=12)
def _read_source(
    path: str,
    modified_ns: int,
    size: int,
    expected_hash: str | None,
    identity: str,
    wanted: tuple[str, ...],
) -> tuple[tuple[dict, ...], str]:
    """Cache by file revision; stream bulky corpora and retain only linked records."""
    selected = set(wanted)
    rows, seen = [], set()
    digest = hashlib.sha256()
    lf_digest, crlf_digest = hashlib.sha256(), hashlib.sha256()
    with Path(path).open("rb") as stream:
        for raw in stream:
            digest.update(raw)
            normalized = raw.replace(b"\r\n", b"\n")
            lf_digest.update(normalized)
            crlf_digest.update(normalized.replace(b"\n", b"\r\n"))
            if not raw.strip():
                continue
            row = json.loads(raw.decode("utf-8-sig"))
            if not isinstance(row, dict):
                raise ValueError("JSONL 행은 객체여야 합니다")
            key = row.get(identity)
            if key not in selected:
                continue
            if identity != "query_id" and key in seen:
                raise ValueError("원본 ID가 중복됩니다")
            seen.add(key)
            rows.append(row)
    proof = "원본 해시 미기록 · ID 대조"
    if expected_hash:
        if digest.hexdigest() == expected_hash:
            proof = "SHA256 일치"
        elif expected_hash in {lf_digest.hexdigest(), crlf_digest.hexdigest()}:
            proof = "SHA256 일치 · LF/CRLF 줄바꿈 차이만 확인"
        else:
            raise ValueError("실행에 기록된 SHA256과 현재 파일이 다릅니다")
    return tuple(rows), proof


def load_evidence(data, folder: Path, root: Path) -> EvidenceData:
    evidence = EvidenceData()
    config, manifest = data.config, data.manifest
    evaluation = config.get("evaluation", {})
    context = manifest.get("evaluation", {}).get("context_metrics") or {}
    context_inputs = context.get("inputs", {})
    specs = {
        "questions_path": evaluation.get("questions_path"),
        "document_qrels_path": evaluation.get("document_qrels_path"),
        "chunk_qrels_path": evaluation.get("chunk_qrels_path")
        or manifest.get("chunking", {}).get("chunk_qrels_path"),
        "document_path": config.get("dataset", {}).get("document_path")
        or manifest.get("dataset", {}).get("document_path"),
        "chunk_path": config.get("chunking", {}).get("chunk_path")
        or manifest.get("chunking", {}).get("chunk_path"),
        "required_facts_path": evaluation.get("context_metrics", {}).get("required_facts_path"),
    }
    hashes = {
        "document_path": manifest.get("dataset", {}).get("sha256"),
        "chunk_path": manifest.get("chunking", {}).get("chunk_sha256"),
    }
    query_ids = {row["query_id"] for row in data.query_rows}
    traces = {row["query_id"]: row for row in data.retrieval_rows}

    def read(name, identity="query_id", wanted=None):
        proof = context_inputs.get(name) or {}
        value = specs.get(name) or proof.get("path")
        if not value:
            return []
        if not isinstance(value, str):
            evidence.warnings.append(f"{name}: 원본 파일 경로 형식을 확인해야 합니다.")
            return []
        path = resolve_source(value, folder, root)
        if path is None:
            evidence.warnings.append(f"{name}: 기록된 원본 파일을 현재 환경에서 찾을 수 없습니다.")
            return []
        expected = proof.get("sha256") or hashes.get(name)
        try:
            stat = path.stat()
            rows, verification = _read_source(
                str(path),
                stat.st_mtime_ns,
                stat.st_size,
                expected,
                identity,
                tuple(sorted(query_ids if wanted is None else wanted)),
            )
        except (OSError, UnicodeError, ValueError, TypeError) as exc:
            evidence.warnings.append(f"{path.name}: {exc}. 해당 정답·본문 연결을 보류합니다.")
            return []
        evidence.sources.append({"파일": name, "연결 경로": str(path), "확인": verification})
        return list(rows)

    for row in read("questions_path"):
        qid = row["query_id"]
        if qid in evidence.questions:
            evidence.warnings.append(f"질문 ID 중복: {qid}. 참고 정답 연결을 보류합니다.")
            evidence.questions = {}
            break
        saved_query = traces.get(qid, {}).get("query")
        if saved_query and row.get("query") != saved_query:
            evidence.warnings.append(f"질문 원문 불일치: {qid}. 해당 참고 정답 연결을 보류합니다.")
            continue
        evidence.questions[qid] = row

    def gold_rows(name, identity):
        grouped, seen = {}, set()
        for row in read(name):
            if not isinstance(row.get(identity), str) or not isinstance(
                row.get("relevance", 1), (int, float)
            ):
                evidence.warnings.append(f"{name}: 정답 ID·관련도 형식을 확인해야 합니다.")
                return {}
            if row.get("relevance", 1) <= 0:
                continue
            key = (row["query_id"], row[identity])
            if key in seen:
                evidence.warnings.append(f"{name}: 중복 정답 매핑이 있어 연결을 보류합니다.")
                return {}
            seen.add(key)
            version = row.get("chunking_version")
            if (
                identity == "chunk_id"
                and version
                and version != config.get("chunking", {}).get("version")
            ):
                evidence.warnings.append("정답 청크의 청킹 버전이 실험과 달라 연결을 보류합니다.")
                return {}
            grouped.setdefault(row["query_id"], []).append(row)
        return grouped

    doc_rows = gold_rows("document_qrels_path", "document_id")
    chunk_rows = gold_rows("chunk_qrels_path", "chunk_id")
    for scope, grouped, identity in (
        ("document", doc_rows, "document_id"),
        ("chunk", chunk_rows, "chunk_id"),
    ):
        target = evidence.document_gold if scope == "document" else evidence.chunk_gold
        for qid, rows in grouped.items():
            ids = {row[identity] for row in rows}
            metric = next((row for row in data.query_rows if row["query_id"] == qid), {})
            retrieved = traces.get(qid, {}).get("results", [])
            rank_key = f"{scope}_first_relevant_rank"
            actual = next(
                (i for i, row in enumerate(retrieved, 1) if row.get(identity) in ids), None
            )
            complete_ids = retrieved and all(
                isinstance(row.get(identity), str) for row in retrieved
            )
            if (
                complete_ids
                and not metric.get("runtime_error")
                and rank_key in metric
                and actual != metric[rank_key]
            ):
                evidence.warnings.append(
                    f"{qid}: {scope} 정답 매핑과 저장된 정답 순위가 달라 연결을 보류합니다."
                )
                continue
            if scope == "document":
                recorded = evidence.questions.get(qid, {}).get("ground_truth_document_ids")
                if recorded is not None and set(recorded) != ids:
                    evidence.warnings.append(f"{qid}: 질문과 qrels의 정답 정책이 다릅니다.")
                    evidence.questions.pop(qid, None)
                    continue
            target[qid] = ids
            if scope == "chunk":
                evidence.chunk_qrels[qid] = rows

    wanted_docs = set().union(*evidence.document_gold.values()) if evidence.document_gold else set()
    wanted_chunks = set().union(*evidence.chunk_gold.values()) if evidence.chunk_gold else set()
    for trace in traces.values():
        for row in trace.get("results", []):
            if row.get("document_id"):
                wanted_docs.add(row["document_id"])
            if row.get("chunk_id"):
                wanted_chunks.add(row["chunk_id"])
    chunks = read("chunk_path", "chunk_id", wanted_chunks)
    version = config.get("chunking", {}).get("version")
    if any(row.get("chunking_version") and row["chunking_version"] != version for row in chunks):
        evidence.warnings.append("본문 청크의 청킹 버전이 실험과 달라 본문 연결을 보류합니다.")
    else:
        evidence.chunks = {row["chunk_id"]: row for row in chunks}
    for row in chunks:
        if row.get("document_id"):
            wanted_docs.add(row["document_id"])
    evidence.documents = {
        row["document_id"]: row for row in read("document_path", "document_id", wanted_docs)
    }
    for row in read("required_facts_path"):
        qid, fid = row["query_id"], row.get("fact_id")
        sources = row.get("source_evidence", [])
        if (
            not isinstance(fid, str)
            or not isinstance(sources, list)
            or any(not isinstance(r, dict) for r in sources)
        ):
            evidence.warnings.append(
                f"{qid}: 필수 사실 형식이 올바르지 않아 해당 연결을 보류합니다."
            )
            continue
        if row.get("context_version") and row["context_version"] != context.get("version"):
            evidence.warnings.append(f"{qid}: 필수 사실의 평가 버전이 달라 연결을 보류합니다.")
            continue
        evidence.facts.setdefault(qid, {})[fid] = row
    return evidence


@dataclass(frozen=True)
class Diagnosis:
    code: str
    label: str
    explanation: str
    next_step: str


def diagnose(row: dict, k: int) -> Diagnosis:
    if row.get("runtime_error"):
        return Diagnosis(
            "runtime",
            "실행 오류",
            "검색 실행 중 오류가 발생해 정상 결과를 확인할 수 없습니다.",
            "아래 오류 기록을 확인하고 실행 환경과 입력을 점검하세요.",
        )
    doc, chunk = row.get(f"document_hit_at_{k}"), row.get(f"chunk_hit_at_{k}")
    if doc == 0 and chunk == 0:
        return Diagnosis(
            "document_miss",
            "정답 정책 미검색",
            f"상위 {k}개 검색 결과에 정답 정책이 없습니다.",
            "정답 정책의 제목·내용을 실제 검색된 다른 정책과 비교하세요.",
        )
    if doc == 1 and chunk == 0:
        return Diagnosis(
            "chunk_miss",
            "정책은 찾았지만 근거 미검색",
            f"정답 정책은 상위 {k}개에 있지만 정답 근거 청크는 포함되지 않았습니다.",
            "같은 정책에서 반환된 청크와 아래 정답 근거를 비교하세요.",
        )
    if doc == 1 and chunk == 1:
        rank = row.get("chunk_first_relevant_rank")
        if type(rank) is int and 3 < rank <= k:
            return Diagnosis(
                "low_rank",
                "정답 근거 낮은 순위",
                f"정답 근거를 {rank}위에서 찾았습니다. 상위 {k}개 기준으로는 검색 성공입니다.",
                "정답 근거보다 앞선 청크들이 질문에 더 잘 맞는지 비교하세요.",
            )
        return Diagnosis(
            "success",
            "정답 근거 검색 성공",
            f"상위 {k}개에 정답 정책과 정답 근거가 모두 포함됐습니다.",
            "참고 정답과 검색된 근거 내용을 대조해 필요한 조건도 포함됐는지 확인하세요.",
        )
    return Diagnosis(
        "unknown",
        "평가 정보 확인 필요",
        "문서·청크의 질문별 평가 정보가 없거나 서로 맞지 않습니다.",
        "연결한 실험 결과와 정답 파일을 확인하세요.",
    )


def official_failure_label(code) -> str:
    if not code:
        return "기록된 실패 유형 없음"
    if code == "RUNTIME_ERROR":
        return "실행 오류"
    if code == "LOW_RANK_RELEVANT_CHUNK":
        return "정답 근거 낮은 순위"
    if re.fullmatch(r"DOCUMENT_MISS_TOP\d+", str(code)):
        return "정답 정책 미검색"
    if re.fullmatch(r"DOCUMENT_HIT_BUT_CHUNK_MISS_TOP\d+", str(code)):
        return "정책은 찾았지만 근거 미검색"
    return str(code)


def fact_states(row: dict, facts: dict[str, dict]) -> list[dict]:
    """Use saved coverage only; never infer a zero for an unevaluated question."""
    required = row.get("required_fact_ids")
    supported, missing = row.get("supported_fact_ids"), row.get("missing_fact_ids")
    evaluated = row.get("context_recall_status") == "evaluated"
    valid = all(
        isinstance(value, list) and all(isinstance(x, str) for x in value)
        for value in (required, supported, missing)
    )
    if valid:
        valid = (
            set(required) == set(supported) | set(missing)
            and not set(supported) & set(missing)
            and set(required) <= set(facts)
        )
        if valid:
            valid = all(facts[fid].get("review_status") == "approved" for fid in required)
    return [
        {
            "fact": fact,
            "state": (
                ("포함" if fid in supported else "누락")
                if evaluated and valid
                else "미평가·확인 필요"
            ),
        }
        for fid, fact in facts.items()
    ]


def highlighted(text: str, quotes: list[str]) -> str:
    """Highlight literal source quotes only; escape all supplied text and markup."""
    exact = sorted(
        {q for q in quotes if isinstance(q, str) and q and q in text}, key=len, reverse=True
    )
    if not exact:
        return escape(text)
    pattern = re.compile("|".join(re.escape(q) for q in exact))
    parts, cursor = [], 0
    for match in pattern.finditer(text):
        parts.extend(
            [escape(text[cursor : match.start()]), "<mark>" + escape(match.group()) + "</mark>"]
        )
        cursor = match.end()
    parts.append(escape(text[cursor:]))
    return "".join(parts)
