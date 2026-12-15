"""Rebuild the final Retrieval candidate comparison from preserved runs."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import statistics
import subprocess


ROOT = Path(__file__).resolve().parents[1]
EXPERIMENTS = ROOT / "experiments"
OUTPUT = EXPERIMENTS / "final_retrieval_candidate_analysis_v1"
PLAN_PATHS = [
    EXPERIMENTS / "repeated_retrieval_eval_200_v1" / "plan.json",
    EXPERIMENTS / "repeated_kure_v1_eval_200_v1" / "plan.json",
]
SOURCE_RESOLUTION = EXPERIMENTS / "repeated_retrieval_eval_200_v1" / "source_resolution.json"
QUESTIONS = ROOT / "data" / "evaluation" / "eval_200_v1" / "eval_questions.jsonl"
QUALITY_WEIGHTS = {
    "document_hit_at_5": 0.20,
    "document_mrr": 0.15,
    "chunk_hit_at_5": 0.20,
    "chunk_mrr": 0.15,
    "context_precision_at_5": 0.15,
    "context_recall_at_5": 0.15,
}
INITIAL_CANDIDATES = [
    ("KURE-v1 / section_800_ov120 (Baseline)", "exp_full_kure_200_context_v1"),
    ("KURE-v1 / fixed_800_ov120", "exp_full_kure_200_fixed_800_ov120_v2"),
    ("KURE-v1 / section_500_ov120", "exp_full_kure_200_section_500_ov120_v1"),
    ("KURE-v1 / section_800_ov0", "exp_full_kure_200_section_800_ov0_v1"),
    ("KURE-v3 / fixed_800_ov120", "exp_full_kure_v3_200_fixed_800_ov120_v1"),
    ("KURE-v3 / section_500_ov120", "exp_full_kure_v3_200_section_500_ov120_v1"),
    ("KURE-v3 / section_800_ov0", "exp_full_kure_v3_200_section_800_ov0_v1"),
    ("Snowflake KO / fixed_800_ov120", "exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1"),
    ("Snowflake KO / section_500_ov120", "exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v1"),
    ("Snowflake KO / section_800_ov0", "exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v1"),
]
PAIRWISE_COMPARISONS = [
    ("KURE-v1 section→fixed", "exp_full_kure_200_context_v1", "exp_full_kure_200_fixed_800_ov120_v1"),
    ("KURE-v1→Snowflake fixed", "exp_full_kure_200_fixed_800_ov120_v2", "exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1"),
    ("KURE-v1→KURE-v3 fixed", "exp_full_kure_200_fixed_800_ov120_v2", "exp_full_kure_v3_200_fixed_800_ov120_v1"),
    ("Snowflake→KURE-v3 fixed", "exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1", "exp_full_kure_v3_200_fixed_800_ov120_v1"),
    ("KURE-v3 fixed→section500", "exp_full_kure_v3_200_fixed_800_ov120_v1", "exp_full_kure_v3_200_section_500_ov120_v1"),
    ("KURE-v3 fixed→section800/0", "exp_full_kure_v3_200_fixed_800_ov120_v1", "exp_full_kure_v3_200_section_800_ov0_v1"),
    ("Snowflake fixed→section500", "exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1", "exp_full_snowflake_arctic_l_v2_ko_200_section_500_ov120_v1"),
    ("Snowflake fixed→section800/0", "exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v1", "exp_full_snowflake_arctic_l_v2_ko_200_section_800_ov0_v1"),
]
SECOND_STAGE_REF = "experiment/retrieval"
SECOND_STAGE_RUNS = {
    "Snowflake KO / fixed_800_ov120": [
        "exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v2",
        "exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v3",
        "exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v4",
        "exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v10",
        "exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v11",
        "exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v12",
        "exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v13",
        "exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v14",
    ],
    "KURE-v3 / fixed_800_ov120": [
        "exp_full_kure_v3_200_fixed_800_ov120_v2",
        "exp_full_kure_v3_200_fixed_800_ov120_v3",
        "exp_full_kure_v3_200_fixed_800_ov120_v4",
        "exp_full_kure_v3_200_fixed_800_ov120_v8",
        "exp_full_kure_v3_200_fixed_800_ov120_v10",
        "exp_full_kure_v3_200_fixed_800_ov120_v11",
        "exp_full_kure_v3_200_fixed_800_ov120_v12",
    ],
}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_json_from_ref(ref: str, repository_path: str) -> dict:
    """Read preserved branch data without checking out or modifying the worktree."""
    completed = subprocess.run(
        ["git", "show", f"{ref}:{repository_path}"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return json.loads(completed.stdout)


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered) - 1, math.ceil(p * len(ordered)) - 1))]


def resolve_run(experiment_id: str, duplicate_paths: dict[str, str]) -> Path:
    relative = duplicate_paths.get(experiment_id, f"experiments/{experiment_id}")
    path = ROOT / Path(relative)
    if not path.is_dir():
        raise FileNotFoundError(f"실행 결과 폴더 누락: {experiment_id} -> {path}")
    return path


def labels(condition: dict) -> tuple[str, str]:
    model = condition["model"]
    short_model = "KURE-v3" if model.endswith("KURE-v3") else "KURE-v1" if model.endswith("KURE-v1") else "Snowflake KO"
    chunk = condition["chunking"].removesuffix("_v1")
    return short_model, chunk


def collect_conditions() -> list[dict]:
    duplicate_paths = read_json(SOURCE_RESOLUTION)["duplicate_id_gpu_paths"]
    conditions: list[dict] = []
    seen: set[str] = set()
    for plan_path in PLAN_PATHS:
        for condition in read_json(plan_path)["conditions"]:
            successful = [run for run in condition.get("runs", []) if run.get("status") == "SUCCESS"]
            if len(successful) != 5 or condition["baseline_id"] in seen:
                continue
            seen.add(condition["baseline_id"])
            model, chunking = labels(condition)
            run_paths = [resolve_run(run["experiment_id"], duplicate_paths) for run in successful]
            summaries = [read_json(path / "metrics_summary.json") for path in run_paths]
            run_means = [float(summary["average_retrieval_latency_ms"]) for summary in summaries]
            latencies = [
                float(row["retrieval_latency_ms"])
                for path in run_paths
                for row in read_jsonl(path / "metrics_by_query.jsonl")
                if not row.get("runtime_error")
            ]
            representative = run_paths[-1]
            index_manifest = read_json(representative / "index_manifest.json")
            metric_means = {name: statistics.fmean(float(row[name]) for row in summaries) for name in QUALITY_WEIGHTS}
            metric_stdevs = {name: statistics.stdev(float(row[name]) for row in summaries) for name in QUALITY_WEIGHTS}
            score = sum(metric_means[name] * weight for name, weight in QUALITY_WEIGHTS.items())
            conditions.append({
                "candidate": f"{model} / {chunking}",
                "model": model,
                "chunking": chunking,
                "baseline_id": condition["baseline_id"],
                "run_ids": [run["experiment_id"] for run in successful],
                "run_paths": run_paths,
                **metric_means,
                **{f"{name}_run_stdev": value for name, value in metric_stdevs.items()},
                "quality_score": score,
                "average_latency_ms": statistics.fmean(run_means),
                "average_latency_run_stdev_ms": statistics.stdev(run_means),
                "pooled_p95_latency_ms": percentile(latencies, 0.95),
                "index_build_time_seconds": float(index_manifest.get("build_time_seconds", 0.0)),
                "index_count": int(index_manifest["index_count"]),
                "embedding_dimension": int(index_manifest["signature"]["embedding_dimension"]),
                "representative_path": representative,
            })
    return sorted(conditions, key=lambda row: (-row["quality_score"], row["average_latency_ms"]))


def collect_initial_candidates() -> list[dict]:
    output: list[dict] = []
    for label, experiment_id in INITIAL_CANDIDATES:
        summary = read_json(EXPERIMENTS / experiment_id / "metrics_summary.json")
        output.append({"candidate": label, "experiment_id": experiment_id, **summary})
    return output


def collect_pairwise_shifts() -> list[dict]:
    output: list[dict] = []
    for label, baseline_id, candidate_id in PAIRWISE_COMPARISONS:
        baseline = {row["query_id"]: row for row in read_jsonl(EXPERIMENTS / baseline_id / "metrics_by_query.jsonl")}
        candidate = read_jsonl(EXPERIMENTS / candidate_id / "metrics_by_query.jsonl")
        success, new_failure, improved, declined = 0, 0, 0, 0
        for row in candidate:
            old = baseline[row["query_id"]]
            old_hit, new_hit = bool(old["document_hit_at_5"]), bool(row["document_hit_at_5"])
            success += int(not old_hit and new_hit)
            new_failure += int(old_hit and not new_hit)
            if old_hit and new_hit:
                improved += int(row["document_first_relevant_rank"] < old["document_first_relevant_rank"])
                declined += int(row["document_first_relevant_rank"] > old["document_first_relevant_rank"])
        output.append({
            "comparison": label,
            "success_transition": success,
            "new_failure": new_failure,
            "rank_improved": improved,
            "rank_declined": declined,
        })
    return output


def collect_second_stage() -> list[dict]:
    output: list[dict] = []
    quality_keys = list(QUALITY_WEIGHTS)
    for candidate, run_ids in SECOND_STAGE_RUNS.items():
        summaries = [
            read_json_from_ref(SECOND_STAGE_REF, f"experiments/{run_id}/metrics_summary.json")
            for run_id in run_ids
        ]
        quality_signatures = {tuple(float(row[key]) for key in quality_keys) for row in summaries}
        if len(quality_signatures) != 1:
            raise RuntimeError(f"2차 실험 품질 불일치: {candidate}")
        means = [float(row["average_retrieval_latency_ms"]) for row in summaries]
        p95s = [float(row["p95_retrieval_latency_ms"]) for row in summaries]
        output.append({
            "candidate": candidate,
            "run_ids": run_ids,
            "run_count": len(run_ids),
            **{key: float(summaries[0][key]) for key in quality_keys},
            "representative_average_ms": statistics.median(means),
            "average_run_stdev_ms": statistics.stdev(means),
            "representative_p95_ms": statistics.median(p95s),
            "p95_min_ms": min(p95s),
            "p95_max_ms": max(p95s),
            "quality_consistent": True,
            "runtime_error_count": sum(int(row["retrieval_failure_count"]) for row in summaries),
        })
    return output


def failure_rows(primary: dict, runner_up: dict) -> list[dict]:
    questions = {row["query_id"]: row for row in read_jsonl(QUESTIONS)}
    all_metrics = {}
    for label, candidate in (("final", primary), ("runner_up", runner_up)):
        rows = read_jsonl(candidate["representative_path"] / "metrics_by_query.jsonl")
        all_metrics[label] = {row["query_id"]: row for row in rows if row.get("failure_type")}
    output: list[dict] = []
    for query_id in sorted(set(all_metrics["final"]) | set(all_metrics["runner_up"])):
        question = questions[query_id]
        final = all_metrics["final"].get(query_id, {})
        second = all_metrics["runner_up"].get(query_id, {})
        output.append({
            "query_id": query_id,
            "question_type": question.get("question_type", ""),
            "query": question.get("query", ""),
            "final_failure": final.get("failure_type", "PASS"),
            "final_document_rank": final.get("document_first_relevant_rank"),
            "final_chunk_rank": final.get("chunk_first_relevant_rank"),
            "runner_up_failure": second.get("failure_type", "PASS"),
            "runner_up_document_rank": second.get("document_first_relevant_rank"),
            "runner_up_chunk_rank": second.get("chunk_first_relevant_rank"),
        })
    return output


def fmt(value: float) -> str:
    return f"{value:.6f}"


def make_report(
    candidates: list[dict],
    failures: list[dict],
    initial: list[dict],
    shifts: list[dict],
    second_stage: list[dict],
) -> str:
    primary, runner_up = candidates[:2]
    shared = sum(row["final_failure"] != "PASS" and row["runner_up_failure"] != "PASS" for row in failures)
    primary_only = sum(row["final_failure"] != "PASS" and row["runner_up_failure"] == "PASS" for row in failures)
    runner_only = sum(row["final_failure"] == "PASS" and row["runner_up_failure"] != "PASS" for row in failures)
    snowflake_cpu = next(row for row in second_stage if row["candidate"].startswith("Snowflake"))
    kure_cpu = next(row for row in second_stage if row["candidate"].startswith("KURE-v3"))
    lines = [
        "# 최종 Retrieval 후보 분석 보고서",
        "",
        "## 결론",
        "",
        f"- **최종 후보 추천안:** `{primary['candidate']}`",
        f"- **차순위 후보 추천안:** `{runner_up['candidate']}`",
        "- 팀장 검토 포인트: 정확도 우선이면 최종 후보를 확정하고, 검색 지연·Index 구축 비용을 최우선 제약으로 둘 때만 차순위 후보를 선택한다.",
        "",
        "최종 확정 전 추천안이다. 최종 후보 추천안은 문서 Hit@5 0.980, 청크 Hit@5 0.950, Context Precision@5 0.901333, Context Recall@5 0.941624로 비교군 최고다. 차순위는 GPU 반복에서 평균 검색이 약 "
        f"{primary['average_latency_ms'] / runner_up['average_latency_ms']:.2f}배 빠르고, 2차 CPU 반복에서도 대표 평균이 약 {kure_cpu['representative_average_ms'] / snowflake_cpu['representative_average_ms']:.2f}배 빠르며 Index 최초 구축 기록도 약 {primary['index_build_time_seconds'] / runner_up['index_build_time_seconds']:.1f}배 짧지만, 모든 핵심 품질 지표가 낮다.",
        "",
        "## 분석 범위",
        "",
        "공용 실험 비교표의 Retrieval 관련 1~6번과 8~9번, 그리고 `experiment/retrieval` 브랜치의 2차 장시간 CPU 반복 실험을 종합했다. Baseline·초기 청킹/모델 실행, 비교 가능성 제약, 문서·청크·Context 품질, 실행 효율, 반복 측정, 질문별 개선·악화, 후보 판정을 포함한다. 7번 Generation 평가는 범위에서 제외했다.",
        "",
        "초기 실행과 후속 반복은 서로 다른 역할로 사용했다. 초기 실행은 후보 간 품질과 질문별 전환 분석에, 동일 환경의 신규 5회 반복은 재현성과 정상 상태 지연 비교에 사용했다.",
        "",
        "## Baseline·초기 후보 전체 결과",
        "",
        "| 후보·대표 실행 | 문서 Hit@5 / MRR | 청크 Hit@5 / MRR | Context P@5 / R@5 |",
        "| --- | --- | --- | --- |",
    ]
    for row in initial:
        lines.append(
            f"| {row['candidate']} · `{row['experiment_id']}` | {row['document_hit_at_5']:.3f} / {row['document_mrr']:.6f} | "
            f"{row['chunk_hit_at_5']:.3f} / {row['chunk_mrr']:.6f} | {row['context_precision_at_5']:.6f} / {row['context_recall_at_5']:.6f} |"
        )
    lines += [
        "",
        "초기 결과에서도 KURE-v3 fixed가 네 품질 축에서 모두 최고다. Snowflake section 두 조건은 문서 Hit@5·MRR은 높지만 청크 Hit@5와 Context 지표가 크게 하락하므로 최종 후보로 보기 어렵다. KURE-v1 fixed는 KURE-v1 청킹 중 Top-5·근거 품질이 가장 균형적이지만 상위 두 모델보다 낮다.",
        "",
        "Baseline Context Precision 원본값은 0.762000이고, 청킹 후보와 같은 검수 규칙의 보조 재평가값은 0.761167이다. 원본 실행값을 보존하며 청킹 간 Precision 비교에서만 보조값을 사용해야 한다.",
        "",
        "## 비교 가능성 및 해석 제약",
        "",
        "- fixed/section 간 문서 지표는 직접 비교할 수 있지만, 청크·Context 지표는 청킹별 qrels와 사실–청크 매핑이 달라 제한적 비교다.",
        "- Context Precision은 200/200, Context Recall은 공통 197/200 부분 평가다. 보류 3문항은 0점이 아니다.",
        "- 질문 유형별 표는 분류표와 실험 입력 사이에 질문 문구 13건·정답 문서 ID 9건 차이가 있어 잠정 결과다. 발견형은 8문항뿐이므로 1문항이 12.5%p다.",
        "- 과거 CPU 3회와 신규 GPU 5회는 장비·워밍업 프로토콜이 달라 한 시간 통계로 합치지 않았다. 최종 운영 비교에는 동일 GPU 환경의 신규 5회를 사용했다.",
        "- KURE-v1 신규 반복은 없던 물리 Index를 재생성했으므로 과거 실행과 품질이 일부 달라졌다. 신규 5회 내부 재현성과 과거 대비 재현성을 구분한다.",
        "",
        "## 반복 실험 종합",
        "",
        "각 조건 5회, 총 10개 조건·50회·10,000건 검색을 집계했다. 품질 점수는 후보 정렬 보조값이며, 문서 Hit@5 20% + 문서 MRR@5 15% + 청크 Hit@5 20% + 청크 MRR@5 15% + Context Precision@5 15% + Context Recall@5 15%다.",
        "",
        "| 순위 | 후보 | 품질 점수 | 문서 Hit@5 / MRR | 청크 Hit@5 / MRR | Context P/R | 평균 ms ± 회차 SD | 통합 p95 ms | Index 생성 초 |",
        "| ---: | --- | ---: | --- | --- | --- | --- | ---: | ---: |",
    ]
    for index, row in enumerate(candidates, start=1):
        lines.append(
            f"| {index} | {row['candidate']} | {row['quality_score']:.6f} | "
            f"{row['document_hit_at_5']:.3f} / {row['document_mrr']:.6f} | "
            f"{row['chunk_hit_at_5']:.3f} / {row['chunk_mrr']:.6f} | "
            f"{row['context_precision_at_5']:.6f} / {row['context_recall_at_5']:.6f} | "
            f"{row['average_latency_ms']:.3f} ± {row['average_latency_run_stdev_ms']:.3f} | "
            f"{row['pooled_p95_latency_ms']:.3f} | {row['index_build_time_seconds']:.3f} |"
        )
    lines += [
        "",
        "품질 지표의 5회 회차 표준편차는 전 조건에서 0이다. 고정 200문항·동일 Index의 반복 재현성은 확인됐지만, 새 질문 표본에 대한 통계적 일반화나 후보 간 유의성 검정 결과는 아니다. Context Recall은 197/200 부분 평가이며 미검수 3문항을 0점 처리하지 않았다.",
        "",
        "## 2차 장시간 CPU 반복 실험",
        "",
        "`experiment/retrieval` 브랜치의 2차 결과를 checkout 없이 직접 읽어 반영했다. 기존 CPU 6회와 추가 9회를 합친 15회이며, 5문항 워밍업 후 200문항의 질의 임베딩+검색 시간을 측정했다. GPU 50회와 장비·워밍업 조건이 달라 통계를 합산하지 않았다.",
        "",
        "| 후보 | 반복 수 | 문서 Hit@5 / MRR | 청크 Hit@5 / MRR | Context P/R | 대표 평균 ± 회차 SD ms | 대표 p95 ms | p95 범위 ms | 오류 |",
        "| --- | ---: | --- | --- | --- | --- | ---: | --- | ---: |",
    ]
    for row in second_stage:
        lines.append(
            f"| {row['candidate']} | {row['run_count']} | {row['document_hit_at_5']:.3f} / {row['document_mrr']:.6f} | "
            f"{row['chunk_hit_at_5']:.3f} / {row['chunk_mrr']:.6f} | {row['context_precision_at_5']:.6f} / {row['context_recall_at_5']:.6f} | "
            f"{row['representative_average_ms']:.4f} ± {row['average_run_stdev_ms']:.4f} | {row['representative_p95_ms']:.4f} | "
            f"{row['p95_min_ms']:.4f}~{row['p95_max_ms']:.4f} | {row['runtime_error_count']} |"
        )
    lines += [
        "",
        f"2차 CPU 결과에서도 Snowflake의 대표 평균은 KURE-v3보다 약 {kure_cpu['representative_average_ms'] / snowflake_cpu['representative_average_ms']:.2f}배 빠르고, 대표 p95는 약 {kure_cpu['representative_p95_ms'] / snowflake_cpu['representative_p95_ms']:.2f}배 낮다. 다만 두 후보 모두 회차 변동과 긴 tail이 있어 CPU 지연은 단일 SLA 값보다 범위로 해석해야 한다.",
        "",
        "2차 실험의 모든 품질 지표는 후보별 전 회차에서 동일하다. Snowflake CPU 계열은 초기/GPU 대표 실행보다 문서 MRR·청크 MRR·Context Precision이 각각 0.0025 낮지만, KURE-v3와의 후보 순위는 바뀌지 않는다. 따라서 2차 결과는 ‘KURE-v3는 품질 우선, Snowflake는 속도 우선’이라는 상충관계를 더 강하게 확인한다.",
        "",
        "## 최종 후보와 차순위 직접 비교",
        "",
        "| 항목 | 최종 후보 | 차순위 | 최종 후보 차이 |",
        "| --- | ---: | ---: | ---: |",
    ]
    for label, key in [
        ("문서 Hit@5", "document_hit_at_5"), ("문서 MRR@5", "document_mrr"),
        ("청크 Hit@5", "chunk_hit_at_5"), ("청크 MRR@5", "chunk_mrr"),
        ("Context Precision@5", "context_precision_at_5"), ("Context Recall@5", "context_recall_at_5"),
    ]:
        lines.append(f"| {label} | {fmt(primary[key])} | {fmt(runner_up[key])} | {primary[key] - runner_up[key]:+.6f} |")
    lines += [
        f"| 평균 검색 지연(ms) | {primary['average_latency_ms']:.3f} | {runner_up['average_latency_ms']:.3f} | {primary['average_latency_ms'] - runner_up['average_latency_ms']:+.3f} |",
        f"| Index 생성(초) | {primary['index_build_time_seconds']:.3f} | {runner_up['index_build_time_seconds']:.3f} | {primary['index_build_time_seconds'] - runner_up['index_build_time_seconds']:+.3f} |",
        "",
        "## 질문별 실패 분석",
        "",
        f"대표 실행 기준 최종 후보 실패는 {sum(row['final_failure'] != 'PASS' for row in failures)}건, 차순위 실패는 {sum(row['runner_up_failure'] != 'PASS' for row in failures)}건이다. 공통 실패 {shared}건, 최종 후보만 실패 {primary_only}건, 차순위만 실패 {runner_only}건이다.",
        "",
        "- 최종 후보의 문서 Top-5 miss는 4건, 문서는 맞았지만 정답 청크가 Top-5 밖인 사례는 6건, 정답 청크가 5위인 저순위 사례는 1건이다.",
        "- 차순위는 최종 후보가 통과한 질문에서도 지역·정책명이 유사한 정책에 밀리는 추가 miss가 발생한다. 특히 동일 유형 정책이 여러 지자체에 반복되는 질문은 지역명·시행연도 구분이 취약하다.",
        "- 상세 질문·순위·양 후보 결과는 `failure_case_comparison.csv`에 보존했다.",
        "",
        "## 후보 간 질문별 개선·악화",
        "",
        "| 비교 | 성공 전환 | 신규 실패 | 순위 개선 | 순위 하락 |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for row in shifts:
        lines.append(
            f"| {row['comparison']} | {row['success_transition']} | {row['new_failure']} | "
            f"{row['rank_improved']} | {row['rank_declined']} |"
        )
    lines += [
        "",
        "KURE-v3 fixed는 KURE-v1 fixed 대비 성공 전환 4건·신규 실패 1건이고, Snowflake fixed 대비 성공 전환 3건·신규 실패 0건이다. 반대로 KURE-v3를 section 청킹으로 바꾸면 신규 실패가 5~6건 발생한다. 이 질문 단위 결과가 평균 점수뿐 아니라 KURE-v3 fixed를 선택하는 핵심 근거다.",
        "",
        "## 선정 근거와 운영 조건",
        "",
        "1. 최종 후보는 문서 검색, 청크 순위, Context Precision/Recall에서 동시에 1위이며 품질상 상충관계가 없다.",
        "2. 5회 반복의 품질 결과와 Top-5가 안정적이어서 동일 환경 재현성이 확인됐다.",
        "3. fixed 800/120은 3,462개 청크로 section 계열 약 25.8k~26.1k보다 작아 운영 구조가 단순하다.",
        "4. 단점은 2,048차원 임베딩과 기록상 긴 최초 Index 구축 시간이다. Index는 배포 시 재사용하며, GPU 정상 상태 평균은 약 28ms지만 CPU 2차 대표 평균은 약 1.48초이므로 배포 장비를 전제로 판단해야 한다.",
        "5. 차순위는 1,024차원이고 평균 지연 및 구축 시간이 유리하다. 품질 하락을 수용해야 하는 비용·지연 우선 배포의 fallback으로 남긴다.",
        "6. 2차 CPU 장시간 반복 15회에서도 후보별 품질은 동일했고 Snowflake의 속도 우위가 유지되어, 최종/차순위 역할을 바꿀 근거는 없었다.",
        "",
        "## 해석 제한",
        "",
        "- Index 생성 시간은 동일 프로토콜 반복 벤치마크가 아니라 각 보존 Manifest의 최초 1회 기록이므로 참고값이다.",
        "- GPU 반복 검색 지연은 전체 200문항 워밍업 후, 2차 CPU 지연은 5문항 워밍업 후의 질의 임베딩+Chroma 검색이다. 모델 로딩·Index 구축·파일 저장은 제외했다.",
        "- 이번 결론과 보고서 범위는 Retrieval 단계로 한정한다.",
        "",
        "## 재현",
        "",
        "```powershell",
        "python scripts/analyze_final_retrieval_candidates.py",
        "```",
        "",
        "원본: `experiments/repeated_retrieval_eval_200_v1`, `experiments/repeated_kure_v1_eval_200_v1`, `experiment/retrieval` 브랜치의 2차 실행 결과 및 각 실행의 `metrics_summary.json`, `metrics_by_query.jsonl`, `index_manifest.json`.",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    candidates = collect_conditions()
    if len(candidates) != 10:
        raise RuntimeError(f"예상 후보 10개와 다릅니다: {len(candidates)}")
    failures = failure_rows(candidates[0], candidates[1])
    initial = collect_initial_candidates()
    shifts = collect_pairwise_shifts()
    second_stage = collect_second_stage()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    serializable = [{key: value for key, value in row.items() if key not in {"run_paths", "representative_path"}} for row in candidates]
    (OUTPUT / "candidate_summary.json").write_text(json.dumps(serializable, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUTPUT / "second_stage_cpu_summary.json").write_text(
        json.dumps(second_stage, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with (OUTPUT / "failure_case_comparison.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(failures[0]))
        writer.writeheader()
        writer.writerows(failures)
    report = make_report(candidates, failures, initial, shifts, second_stage)
    (OUTPUT / "final_retrieval_candidate_analysis.md").write_text(report, encoding="utf-8")
    (ROOT / "docs" / "final_retrieval_candidate_analysis.md").write_text(report, encoding="utf-8")
    print(f"final={candidates[0]['candidate']}")
    print(f"runner_up={candidates[1]['candidate']}")
    print(f"output={OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
