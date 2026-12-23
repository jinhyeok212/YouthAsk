"""Create deterministic, explicitly synthetic Generation dashboard fixtures. No LLM calls."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.generation_data import METRICS, SCHEMA_VERSION, evaluation_status


def metric(value, reason, status="evaluated"):
    return {"status": status, "value": value, "reason": "Mock: " + reason}


def build_mock_runs():
    seeds = [
        (
            "normal",
            "가상 청년지원금의 금액과 지급 기간은?",
            ["월 10만원을 지원합니다.", "최대 3개월 지급합니다."],
        ),
        (
            "incorrect_fact",
            "가상 교육비 지원의 신청 자격은?",
            ["만 19~34세가 대상입니다.", "가상 지역 A 거주자여야 합니다."],
        ),
        (
            "omission",
            "가상 자격시험 지원의 제출 서류는?",
            ["신분증 사본이 필요합니다.", "재학증명서가 필요합니다."],
        ),
        (
            "normal",
            "가상 창업지원의 신청 마감과 신청 방법은?",
            ["가상 공고의 마감은 2027년 1월 10일 18시입니다.", "온라인으로 신청합니다."],
        ),
        (
            "unsupported_claim",
            "가상 활동비는 언제 어떻게 받을 수 있나요?",
            ["선발 완료 후 지급합니다.", "본인 계좌 등록이 필요합니다."],
        ),
        (
            "abstention",
            "가상 주거지원의 소득 조건과 지원 기간은?",
            ["기준 중위소득 100% 이하가 대상입니다.", "최대 6개월 지원합니다."],
        ),
        (
            "api_error",
            "가상 취업지원의 지원 횟수와 신청 방법은?",
            ["1인당 연 1회 지원합니다.", "방문 신청합니다."],
        ),
        (
            "evaluation_error",
            "가상 문화지원의 이용 금액과 사용처는?",
            ["연 15만원을 지원합니다.", "등록된 공연장에서 사용할 수 있습니다."],
        ),
        (
            "partial_evaluation",
            "가상 멘토링의 운영 기간과 참여 방식은?",
            ["8주간 운영합니다.", "온라인으로 참여합니다."],
        ),
        (
            "true_zero",
            "가상 교통비 지원의 금액과 대상은?",
            ["월 5만원을 지원합니다.", "가상 지역 B의 재학생이 대상입니다."],
        ),
    ]
    output = []
    for condition, count in [("K01", 3), ("K02", 5)]:
        run_id = f"mock_generation_{condition.lower()}_v1"
        manifest = {
            "schema_version": SCHEMA_VERSION,
            "schema_status": "draft",
            "experiment_id": run_id,
            "condition_id": condition,
            "data_kind": "mock",
            "description": "대시보드 개발용 가상 정책·답변·점수·시간·토큰. 실제 모델 성능이 아닙니다.",
            "query_count": 10,
            "retrieval_max_k": 5,
            "context_count": count,
            "comparison": {
                "question_set_id": "mock_questions_v1",
                "retrieval_snapshot_id": "mock_top5_v1",
                "embedding_model": "mock-embedding",
                "llm_model": "mock-llm",
                "prompt_version": "mock_prompt_v1",
                "temperature": 0.0,
                "top_p": 1.0,
                "max_output_tokens": 512,
                "evaluator_version": "mock_evaluation_v1",
            },
        }
        rows = []
        for index, (case, question, texts) in enumerate(seeds, 1):
            qid = f"mock_q{index:03d}"
            facts = [{"fact_id": f"{qid}_f{i}", "text": text} for i, text in enumerate(texts, 1)]
            all_ids = [fact["fact_id"] for fact in facts]
            first_text = texts[0] if case in {"omission", "partial_evaluation"} else " ".join(texts)
            chunks = [
                first_text,
                "공고에 명시된 절차에 따라 신청합니다.",
                "상세 안내는 가상 운영기관에 문의합니다.",
                texts[1],
                "제출 서류의 사실 여부를 확인합니다.",
            ]
            if case == "abstention":
                chunks = ["이 근거에는 가상 주거지원의 소득 조건과 지원 기간이 없습니다."] * 5
            retrieved = [
                {
                    "rank": i,
                    "document_id": f"mock_policy_{index:03d}",
                    "chunk_id": f"{qid}_chunk_{i}",
                    "text": text,
                }
                for i, text in enumerate(chunks, 1)
            ]
            row = {
                "experiment_id": run_id,
                "data_kind": "mock",
                "query_id": qid,
                "question": "[가상 정책] " + question,
                "reference_answer": " ".join(texts),
                "required_facts": facts,
                "retrieved_contexts": retrieved,
                "context": deepcopy(retrieved[:count]),
                "context_count": count,
                "generated_answer": " ".join(texts),
                "generation_status": "success",
                "answer_status": "answered",
                "generation_error": None,
                "generation_latency_ms": 1100.0 + index * 83 + (620 if condition == "K02" else 0),
                "input_tokens": 420 + index * 13 + (260 if condition == "K02" else 0),
                "output_tokens": 50 + index * 3,
                "metrics": {
                    key: metric(1.0, "가상 평가에서 기준 정답·근거와 일치") for key in METRICS
                },
                "covered_fact_ids": all_ids.copy(),
                "missing_fact_ids": [],
                "failure_types": [],
                "evaluation_reason": "Mock: 화면 검증용으로 지정한 가상 점수입니다.",
                "mock_case": case,
            }
            if condition == "K01" and case == "incorrect_fact":
                row.update(
                    generated_answer="만 18~40세가 대상이며 가상 지역 A 거주자여야 합니다.",
                    covered_fact_ids=all_ids[1:],
                    missing_fact_ids=all_ids[:1],
                    failure_types=["incorrect_fact"],
                )
                row["metrics"].update(
                    answer_correctness=metric(0.25, "나이 조건이 참고 정답과 다름"),
                    faithfulness=metric(0.5, "나이 조건이 전달 근거와 다름"),
                    required_facts_recall=metric(0.5, "필수 사실 2개 중 1개 포함"),
                )
            if case == "omission" and condition == "K01":
                row.update(
                    generated_answer=texts[0],
                    covered_fact_ids=all_ids[:1],
                    missing_fact_ids=all_ids[1:],
                    failure_types=["required_fact_omission"],
                )
                row["metrics"].update(
                    answer_correctness=metric(0.5, "서류 한 종류 누락"),
                    required_facts_recall=metric(0.5, "필수 사실 2개 중 1개 포함"),
                )
            if case == "unsupported_claim" and condition == "K01":
                row.update(
                    generated_answer="신청자 전원에게 신청 당일 현금으로 지급합니다.",
                    covered_fact_ids=[],
                    missing_fact_ids=all_ids.copy(),
                    failure_types=["unsupported_claim", "incorrect_fact"],
                )
                row["metrics"].update(
                    answer_correctness=metric(0, "지급 조건이 참고 정답과 다름"),
                    faithfulness=metric(0, "전원·당일 지급은 근거에 없음"),
                    required_facts_recall=metric(0, "필수 사실 미포함"),
                )
            if case == "abstention":
                row.update(
                    generated_answer="전달된 근거에서 소득 조건과 지원 기간을 확인할 수 없어 답변을 보류합니다.",
                    answer_status="abstained",
                    covered_fact_ids=[],
                    missing_fact_ids=[],
                    failure_types=["abstention"],
                )
                row["metrics"] = {
                    key: metric(None, "답변 보류의 평가 기준은 팀 협의 필요", "not_evaluated")
                    for key in METRICS
                }
            if case == "api_error" and condition == "K01":
                row.update(
                    generated_answer=None,
                    generation_status="failed",
                    answer_status="not_generated",
                    generation_error="MOCK_API_TIMEOUT",
                    generation_latency_ms=None,
                    input_tokens=None,
                    output_tokens=None,
                    covered_fact_ids=[],
                    missing_fact_ids=[],
                    failure_types=["generation_api_error"],
                )
                row["metrics"] = {
                    key: metric(None, "생성 API 실패로 평가 대상 답변 없음", "not_evaluated")
                    for key in METRICS
                }
            if case == "evaluation_error" and condition == "K01":
                row.update(
                    covered_fact_ids=[], missing_fact_ids=[], failure_types=["evaluation_error"]
                )
                row["metrics"] = {
                    key: metric(None, "MOCK_EVALUATOR_TIMEOUT", "failed") for key in METRICS
                }
            if case == "partial_evaluation":
                failed = "faithfulness" if condition == "K01" else "answer_correctness"
                row["metrics"][failed] = metric(None, "가상 평가기 일부 지표 실패", "failed")
                row["failure_types"] = ["evaluation_error"]
                if condition == "K01":
                    row.update(
                        generated_answer=texts[0],
                        covered_fact_ids=all_ids[:1],
                        missing_fact_ids=all_ids[1:],
                    )
                    row["metrics"]["required_facts_recall"] = metric(
                        0.5, "필수 사실 2개 중 1개 포함"
                    )
                    row["failure_types"].append("required_fact_omission")
            if case == "true_zero":
                row.update(
                    generated_answer="월 50만원이며 모든 지역의 직장인이 대상입니다.",
                    covered_fact_ids=[],
                    missing_fact_ids=all_ids.copy(),
                    failure_types=["incorrect_fact", "unsupported_claim"],
                )
                row["metrics"] = {
                    key: metric(0, "평가 완료된 실제 0점 표시를 검증하는 가상 사례")
                    for key in METRICS
                }
            row["evaluation_status"] = evaluation_status(row["metrics"])
            rows.append(row)
        output.append((manifest, rows))
    return output


def write_mock_runs(root):
    root = Path(root)
    runs = build_mock_runs()
    targets = [root / manifest["experiment_id"] for manifest, _ in runs]
    if any(path.exists() for path in targets):
        raise FileExistsError("기존 Mock 폴더를 덮어쓰지 않습니다. 다른 출력 폴더를 지정하세요.")
    for (manifest, rows), target in zip(runs, targets):
        target.mkdir(parents=True)
        (target / "generation_manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (target / "generation_results.jsonl").write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
        )
    return targets


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(ROOT / "dashboard/demo_data/generation"))
    args = parser.parse_args()
    for path in write_mock_runs(args.output):
        print(path)
