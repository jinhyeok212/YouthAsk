"""Generation dashboard: provisional file contract, no model calls or evaluation."""

from collections import Counter
from html import escape
from pathlib import Path

from dashboard.generation_data import (
    METRICS,
    REQUIRED_METRICS,
    GenerationError,
    comparison_problems,
    discover_generation_runs,
    metric_summary,
    paired_metric,
)
from dashboard.query_details import evidence_text

PAGES = ["전체 요약", "실험 비교", "답변 상세", "실패 분석"]
COLORS = ["#8276db", "#49bfa9"]
FAILURES = {
    "required_fact_omission": "필수 사실 누락",
    "incorrect_fact": "잘못된 사실",
    "unsupported_claim": "근거 없는 주장",
    "abstention": "답변 보류",
    "generation_api_error": "생성 API 오류",
    "evaluation_error": "평가 오류",
}
STATUSES = {"evaluated": "평가 완료", "failed": "평가 실패", "not_evaluated": "미평가"}


def percent(value):
    return f"{value:.1%}" if value is not None else "미평가"


def duration(value):
    return (
        (f"{value / 1000:.1f}초" if value >= 1000 else f"{value:.1f} ms")
        if value is not None
        else "미기록"
    )


def score(row, key):
    value = row["metrics"].get(key, {})
    return (
        percent(value["value"])
        if value.get("status") == "evaluated"
        else STATUSES.get(value.get("status"), "미평가")
    )


def average(run, key):
    values = [
        r[key] for r in run.rows if r["generation_status"] == "success" and r.get(key) is not None
    ]
    return sum(values) / len(values) if values else None, len(values)


def chart(labels, series, y_label, *, percent_axis=False):
    import streamlit as st
    import plotly.graph_objects as go

    figure = go.Figure()
    for index, (name, values, counts) in enumerate(series):
        figure.add_bar(
            name=name,
            x=labels,
            y=values,
            customdata=counts,
            marker_color=COLORS[index % 2],
            text=[
                percent(v) if percent_axis else f"{v:,.1f}" if v is not None else "미평가"
                for v in values
            ],
            textposition="outside",
            hovertemplate="%{x}<br>"
            + ("%{y:.1%}" if percent_axis else "%{y:,.1f}")
            + "<br>집계 질문 %{customdata}개<extra>%{fullData.name}</extra>",
        )
    figure.update_layout(
        barmode="group",
        height=330,
        margin=dict(l=15, r=15, t=40, b=20),
        font=dict(family="Malgun Gothic, sans-serif", size=13, color="#53566e"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", y=1.17),
        yaxis_title=y_label,
    )
    figure.update_yaxes(
        tickformat=".0%" if percent_axis else None, rangemode="tozero", gridcolor="#edf0f7"
    )
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})


def overview(run):
    import streamlit as st
    import pandas as pd

    n = len(run.rows)
    st.caption(
        "개별 실험 평균 · 해당 지표의 평가 완료 질문 전체를 사용합니다. 실험 비교는 양쪽 모두 평가된 질문만 사용하므로 평균이 달라질 수 있습니다."
    )
    columns = st.columns(4)
    for col, key in zip(columns[:3], REQUIRED_METRICS):
        value, count = metric_summary(run, key)
        with col.container(border=True, key=f"kpi_generation_{key}"):
            st.metric(METRICS[key], percent(value))
            st.caption(f"평가 완료 {count}/{n}개 기준")
    value, count = average(run, "generation_latency_ms")
    with columns[3].container(border=True, key="kpi_generation_latency"):
        st.metric("평균 생성 시간", duration(value))
        st.caption(f"생성 성공·시간 기록 {count}/{n}개 기준")
    generated = sum(row["generation_status"] == "success" for row in run.rows)
    evaluated = Counter(row["evaluation_status"] for row in run.rows)
    with st.container(border=True, key="panel_generation_status"):
        st.subheader("생성과 평가가 어디까지 됐나요?")
        st.write(
            f"전체 {n}개 · 생성 성공 {generated}개 · 생성 실패 {n-generated}개 · 답변 보류 {sum(r['answer_status']=='abstained' for r in run.rows)}개"
        )
        st.caption(
            f"필수 3지표 평가 완료 {evaluated['completed']}개 · 일부 평가 {evaluated['partial']}개 · 평가 실패 {evaluated['failed']}개 · 미평가 {evaluated['not_evaluated']}개"
        )
        st.caption(
            "평가 실패·미평가는 평균에서 제외하고 분모를 함께 표시합니다. 평가 완료된 0점은 평균에 포함합니다. 답변 보류는 정상 생성과 별도로 확인합니다."
        )
    with st.container(border=True, key="panel_generation_metrics"):
        st.subheader("지표별 품질과 평가 범위")
        summaries = [metric_summary(run, key) for key in METRICS]
        chart(
            list(METRICS.values()),
            [
                (
                    run.manifest["condition_id"],
                    [v for v, _ in summaries],
                    [count for _, count in summaries],
                )
            ],
            "평가 점수",
            percent_axis=True,
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {"지표": label, "평균": percent(value), "평가 완료": f"{count}/{n}"}
                    for (key, label), (value, count) in zip(METRICS.items(), summaries)
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    with st.container(border=True, key="panel_generation_usage"):
        st.subheader("토큰 사용량")
        a, b = st.columns(2)
        for col, key, label in [
            (a, "input_tokens", "평균 입력 토큰"),
            (b, "output_tokens", "평균 출력 토큰"),
        ]:
            value, count = average(run, key)
            col.metric(label, f"{value:,.1f}" if value is not None else "미기록")
            col.caption(f"생성 성공·토큰 기록 {count}/{n}개 기준")


def comparison(left, right):
    import streamlit as st
    import pandas as pd

    problems = comparison_problems(left, right)
    if problems:
        st.warning("비교 조건이 달라 점수 차이 집계를 보류합니다.")
        for problem in problems:
            st.caption(problem)
        return
    common = left.by_query.keys() & right.by_query.keys()
    st.caption(
        f"공통 질문 {len(common)}개 · K01 {len(left.rows)}개 / K02 {len(right.rows)}개 · 지표별로 양쪽 평가가 완료된 동일 질문만 비교"
    )
    st.caption(
        "공통 평가 질문 평균 · 개요와 집계 대상이 다릅니다. 지표별 실제 집계 수는 아래 표의 ‘공통 평가 질문’을 확인하세요."
    )
    pairs = [paired_metric(left, right, key) for key in METRICS]
    with st.container(border=True, key="panel_generation_comparison"):
        st.subheader("같은 질문에서 답변 품질이 달라졌나요?")
        chart(
            list(METRICS.values()),
            [
                (name, [p[index] for p in pairs], [p[2] for p in pairs])
                for index, name in enumerate(["K01 · 전달 3개", "K02 · 전달 5개"])
            ],
            "공통 평가 질문의 평균",
            percent_axis=True,
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "지표": label,
                        "K01": percent(a),
                        "K02": percent(b),
                        "K02 − K01": f"{(b-a)*100:+.1f} pp" if n else "비교 불가",
                        "공통 평가 질문": n,
                    }
                    for label, (a, b, n) in zip(METRICS.values(), pairs)
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    with st.container(border=True, key="panel_generation_efficiency"):
        st.subheader("생성 시간과 토큰 사용량")
        rows = []
        for key, label, formatter in [
            ("generation_latency_ms", "평균 생성 시간", duration),
            (
                "input_tokens",
                "평균 입력 토큰",
                lambda x: f"{x:,.1f}" if x is not None else "미기록",
            ),
            (
                "output_tokens",
                "평균 출력 토큰",
                lambda x: f"{x:,.1f}" if x is not None else "미기록",
            ),
        ]:
            ids = [
                qid
                for qid in sorted(common)
                if all(
                    r.by_query[qid]["generation_status"] == "success"
                    and r.by_query[qid].get(key) is not None
                    for r in (left, right)
                )
            ]
            means = [
                sum(run.by_query[qid][key] for qid in ids) / len(ids) if ids else None
                for run in (left, right)
            ]
            rows.append(
                {
                    "항목": label,
                    "K01": formatter(means[0]),
                    "K02": formatter(means[1]),
                    "공통 측정 질문": len(ids),
                }
            )
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        ids = [
            qid
            for qid in sorted(common)
            if all(
                r.by_query[qid]["generation_status"] == "success"
                and r.by_query[qid].get("generation_latency_ms") is not None
                for r in (left, right)
            )
        ]
        if ids:
            chart(
                ["평균 생성 시간"],
                [
                    (
                        name,
                        [
                            sum(run.by_query[q]["generation_latency_ms"] for q in ids)
                            / len(ids)
                            / 1000
                        ],
                        [len(ids)],
                    )
                    for name, run in [("K01", left), ("K02", right)]
                ],
                "초",
            )
        token_series = []
        for name, run in [("K01", left), ("K02", right)]:
            means, counts = [], []
            for key in ("input_tokens", "output_tokens"):
                paired = [
                    qid
                    for qid in sorted(common)
                    if all(
                        r.by_query[qid]["generation_status"] == "success"
                        and r.by_query[qid].get(key) is not None
                        for r in (left, right)
                    )
                ]
                means.append(
                    sum(run.by_query[qid][key] for qid in paired) / len(paired) if paired else None
                )
                counts.append(len(paired))
            token_series.append((name, means, counts))
        chart(["평균 입력 토큰", "평균 출력 토큰"], token_series, "토큰")
        st.caption(
            "시간은 생성 구간만 비교하며 검색·평가 시간과 구분합니다. 토큰 미기록을 0으로 채우지 않습니다."
        )


def answer_findings(row):
    """Explain recorded issues without inventing a pass threshold or missing facts."""
    if row["generation_status"] == "failed":
        return []  # The existing API error banner already shows the recorded cause.
    findings, handled = [], set()
    for code, key in [
        ("incorrect_fact", "answer_correctness"),
        ("unsupported_claim", "faithfulness"),
    ]:
        if code not in row["failure_types"]:
            continue
        metric = row["metrics"][key]
        reason = metric["reason"]
        if metric["status"] != "evaluated":
            reason = f"기록된 확인 유형 · 해당 지표는 {STATUSES[metric['status']]}: {reason}"
        findings.append((FAILURES[code], reason))
        handled.add(key)
    recall = row["metrics"]["required_facts_recall"]
    if recall["status"] == "evaluated" and row["missing_fact_ids"]:
        missing = [
            fact["text"]
            for fact in row["required_facts"]
            if fact["fact_id"] in row["missing_fact_ids"]
        ]
        findings.append(
            (
                f"필수 사실 누락 {len(missing)}개",
                recall["reason"] + "\n누락: " + " / ".join(missing),
            )
        )
        handled.add("required_facts_recall")
    failed = {}
    for key, metric in row["metrics"].items():
        if metric["status"] == "failed":
            failed.setdefault(metric["reason"], []).append(METRICS.get(key, key))
        elif (
            key in REQUIRED_METRICS
            and key not in handled
            and metric["status"] == "evaluated"
            and metric["value"] == 0
        ):
            findings.append((f"0점 평가 · {METRICS[key]}", metric["reason"]))
    for reason, labels in failed.items():
        findings.append(("평가 실패 · " + " / ".join(labels), reason))
    return findings


def answer_panel(run, row):
    import streamlit as st
    import pandas as pd

    with st.container(border=True, key=f"panel_generation_answer_{run.manifest['condition_id']}"):
        st.subheader(
            f"{run.manifest['condition_id']} · 근거 {run.manifest['context_count']}개 전달"
        )
        st.caption(run.experiment_id)
        if row is None:
            st.info("이 질문의 결과가 없습니다.")
            return
        if row["generation_status"] == "failed":
            st.error(f"생성 API 실패: {row['generation_error']}")
        else:
            if row["answer_status"] == "abstained":
                st.info("답변 보류 · API 호출은 성공했으며 평가 상태는 별도로 확인합니다.")
            findings = answer_findings(row)
            if findings:
                items = "".join(
                    f'<div class="generation-finding"><strong>{escape(label)}</strong><div>{escape(reason)}</div></div>'
                    for label, reason in findings
                )
                st.markdown(
                    '<div class="generation-findings" role="note" aria-label="답변 검토 내용"><div class="generation-findings-title">먼저 확인할 내용</div>'
                    + items
                    + "</div>",
                    unsafe_allow_html=True,
                )
            evidence_text(row["generated_answer"])
        st.caption(
            f"생성 시간 {duration(row['generation_latency_ms'])} · 입력 {row['input_tokens'] if row['input_tokens'] is not None else '미기록'} / 출력 {row['output_tokens'] if row['output_tokens'] is not None else '미기록'} 토큰"
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "지표": label,
                        "점수·상태": score(row, key),
                        "평가 사유": row["metrics"].get(key, {}).get("reason", "미기록"),
                    }
                    for key, label in METRICS.items()
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        st.write("평가 사유: " + row.get("evaluation_reason", "미기록"))
        st.caption(
            "확인 유형: "
            + (
                " · ".join(FAILURES.get(code, code) for code in row["failure_types"])
                or "기록된 확인 유형 없음"
            )
        )
        evaluated = row["metrics"]["required_facts_recall"]["status"] == "evaluated"
        missing_ids = set(row["missing_fact_ids"]) if evaluated else set()
        with st.expander("필수 사실 포함·누락 보기", expanded=bool(missing_ids)):
            if evaluated:
                st.caption(f"누락 {len(missing_ids)}개 · 포함 {len(row['covered_fact_ids'])}개")
            else:
                st.caption("필수 사실 평가가 완료되지 않아 누락 수를 집계하지 않습니다.")
            for fact in sorted(
                row["required_facts"], key=lambda fact: fact["fact_id"] not in missing_ids
            ):
                state = (
                    ("포함" if fact["fact_id"] in row["covered_fact_ids"] else "누락")
                    if evaluated
                    else "미평가·확인 필요"
                )
                st.write(f"{state} · {fact['text']}")
            st.caption(
                "생성 답변에 포함된 필수 사실 기준입니다. 검색 결과의 Context Recall과 구분합니다."
            )
        with st.expander(f"LLM에 실제 전달한 근거 {len(row['context'])}개"):
            for chunk in row["context"]:
                st.caption(f"검색 {chunk['rank']}위 · {chunk['chunk_id']}")
                evidence_text(chunk["text"])


def detail(left, right):
    import streamlit as st

    ids = sorted(left.by_query.keys() | right.by_query.keys())
    qid = st.selectbox(
        "확인할 질문",
        ids,
        key="generation_query_id",
        format_func=lambda q: f"{q} · {(left.by_query.get(q) or right.by_query[q])['question']}",
    )
    row = left.by_query.get(qid) or right.by_query[qid]
    with st.container(border=True, key="panel_generation_reference"):
        st.subheader(row["question"])
        st.caption(f"질문 ID: {qid}")
        st.markdown("**참고 정답**")
        evidence_text(row["reference_answer"])
    problems = comparison_problems(left, right)
    if problems:
        st.warning(
            "조건이 다른 결과입니다. 답변은 개별 확인용으로 표시하며 점수 증감으로 해석하지 않습니다."
        )
    a, b = st.columns(2, gap="medium")
    with a:
        answer_panel(left, left.by_query.get(qid))
    with b:
        answer_panel(right, right.by_query.get(qid))


def open_detail(qid):
    import streamlit as st

    st.session_state["generation_page"] = "답변 상세"
    st.session_state["generation_query_id"] = qid


def failures(left, right):
    import streamlit as st
    import pandas as pd

    kind = st.selectbox(
        "확인 유형", ["전체", *FAILURES.values(), "조회 기준 미달"], key="generation_failure_type"
    )
    threshold = st.slider(
        "품질 조회 기준 · 공식 합격선 아님", 0.0, 1.0, 0.8, 0.05, key="generation_score_threshold"
    )
    change = st.selectbox(
        "K01 → K02 변화",
        ["전체", "공통 평가에서 K01 기준 미달 → K02 기준 충족", "K01 생성 실패 → K02 정상 생성"],
        key="generation_change_filter",
    )
    comparable = not comparison_problems(left, right)
    selected = []
    for run in (left, right):
        for row in run.rows:
            values = [
                row["metrics"][key]["value"]
                for key in REQUIRED_METRICS
                if row["metrics"][key]["status"] == "evaluated"
            ]
            if (
                kind != "전체"
                and kind not in [FAILURES.get(code, code) for code in row["failure_types"]]
                and not (kind == "조회 기준 미달" and any(v < threshold for v in values))
            ):
                continue
            if change != "전체":
                qid = row["query_id"]
                if not comparable or qid not in left.by_query or qid not in right.by_query:
                    continue
                a, b = left.by_query[qid], right.by_query[qid]
                if change.startswith("공통 평가"):
                    if not all(
                        r["metrics"][key]["status"] == "evaluated"
                        for r in (a, b)
                        for key in REQUIRED_METRICS
                    ):
                        continue
                    if not (
                        any(a["metrics"][key]["value"] < threshold for key in REQUIRED_METRICS)
                        and all(b["metrics"][key]["value"] >= threshold for key in REQUIRED_METRICS)
                    ):
                        continue
                elif not (
                    a["generation_status"] == "failed" and b["generation_status"] == "success"
                ):
                    continue
            selected.append(
                {
                    "질문 ID": row["query_id"],
                    "조건": run.manifest["condition_id"],
                    "질문": row["question"],
                    "생성 상태": row["generation_status"],
                    "평가 상태": row["evaluation_status"],
                    "확인 유형": " · ".join(
                        FAILURES.get(code, code) for code in row["failure_types"]
                    )
                    or "없음",
                    **{label: score(row, key) for key, label in METRICS.items()},
                }
            )
    st.caption(
        f"{len(selected)}개 결과 표시 · 근거 없는 주장·잘못된 사실은 결과 파일에 기록된 유형을 사용합니다."
    )
    if not selected:
        st.info("선택한 조건에 해당하는 결과가 없습니다.")
        return
    st.dataframe(pd.DataFrame(selected), hide_index=True, width="stretch")
    qid = st.selectbox(
        "상세 비교할 질문", sorted({r["질문 ID"] for r in selected}), key="generation_failure_query"
    )
    st.button(
        "이 질문 답변·근거 비교", on_click=open_detail, args=(qid,), key="generation_open_detail"
    )


def render_generation(root):
    import streamlit as st

    try:
        runs, errors = discover_generation_runs(root)
    except GenerationError as exc:
        st.error(str(exc))
        return
    for error in errors:
        st.warning(error)
    if not runs:
        st.info(
            "Generation 결과가 없습니다. generation_manifest.json과 generation_results.jsonl을 연결하세요."
        )
        return
    by_id = {r.experiment_id: r for r in runs}
    with st.sidebar:
        st.divider()
        page = st.radio(
            "Generation 분석", PAGES, key="generation_page", label_visibility="collapsed"
        )
        st.divider()
        selected = (
            st.selectbox("조회 실험", list(by_id), key="generation_run")
            if page == "전체 요약"
            else next(iter(by_id))
        )
        st.button("실험 목록 새로고침", key="generation_reload")
        st.caption("Generation 결과 규격 · 개발용 잠정안")
    run = by_id[selected]
    st.title(f"Generation · {page}")
    if any(r.manifest["data_kind"] == "mock" for r in runs):
        st.warning(
            "MOCK 데이터 포함 · 가상 정책·답변·평가 점수·시간·토큰입니다. 실제 LLM 성능이나 K01/K02 우열을 나타내지 않습니다."
        )
    if page == "전체 요약":
        st.caption(
            f"조회 {run.experiment_id} · {run.manifest['condition_id']} · 데이터 {run.manifest['data_kind']} · 검색 5개 / 전달 {run.manifest['context_count']}개"
        )
    else:
        st.caption("K01 · 검색 5개 / 전달 3개  ↔  K02 · 검색 5개 / 전달 5개")
    if page == "전체 요약":
        overview(run)
        return
    a, b = st.columns(2)
    k01 = [r.experiment_id for r in runs if r.manifest["condition_id"] == "K01"]
    k02 = [r.experiment_id for r in runs if r.manifest["condition_id"] == "K02"]
    if not k01 or not k02:
        st.info("비교하려면 K01과 K02 결과가 각각 필요합니다.")
        return
    left = by_id[a.selectbox("K01 실행 ID", k01, key="generation_k01")]
    right = by_id[b.selectbox("K02 실행 ID", k02, key="generation_k02")]
    with st.expander("비교 설정 확인"):
        st.json({"K01": left.manifest, "K02": right.manifest})
    {"실험 비교": comparison, "답변 상세": detail, "실패 분석": failures}[page](left, right)
