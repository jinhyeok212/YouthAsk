"""Read one saved Runner result. This app never executes or changes experiments."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from html import escape
import json
import math
import os
from pathlib import Path

from dashboard.evidence import diagnose, load_evidence
from dashboard.query_details import render_diagnosis, render_facts, render_gold, render_retrieved

PROJECT_ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))


class ResultError(ValueError):
    """Saved artifacts cannot safely be displayed together."""


@dataclass
class ResultData:
    manifest: dict
    config: dict
    summary: dict
    ks: list[int]
    counts: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    mrr_k: int | None = None
    incomplete_results: int | None = None
    query_rows: list[dict] = field(default_factory=list)
    retrieval_rows: list[dict] = field(default_factory=list)
    folder: Path | None = None

    @property
    def mrr_label(self) -> str:
        return f"MRR@{self.mrr_k}" if self.mrr_k else "MRR (범위 확인 필요)"


def read_object(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ResultError(
            f"{path.name} 파일을 읽을 수 없습니다. 파일 위치와 JSON 형식을 확인해주세요."
        ) from exc
    if not isinstance(data, dict):
        raise ResultError(f"{path.name}은 JSON 객체여야 합니다.")
    return data


def read_rows(path: Path) -> list[dict]:
    try:
        rows = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()
        ]
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ResultError(f"{path.name} 파일을 읽을 수 없습니다.") from exc
    if any(not isinstance(row, dict) for row in rows):
        raise ResultError(f"{path.name}의 각 행은 JSON 객체여야 합니다.")
    return rows


def positive_int(value) -> bool:
    return type(value) is int and value > 0


def number(value, minimum=0, maximum=None) -> bool:
    return (
        type(value) in (int, float)
        and math.isfinite(value)
        and value >= minimum
        and (maximum is None or value <= maximum)
    )


def check_ids(rows: list[dict], n: int, filename: str) -> set[str]:
    ids = [row.get("query_id") for row in rows]
    if (
        len(rows) != n
        or any(not isinstance(qid, str) or not qid.strip() for qid in ids)
        or len(set(ids)) != n
    ):
        raise ResultError(
            f"{filename}의 질문 수·ID가 올바르지 않습니다. 누락과 중복을 확인해주세요."
        )
    return set(ids)


def load_results(folder: str | Path) -> ResultData:
    folder = Path(folder)
    if not folder.is_dir():
        raise ResultError("표시할 실험 결과 폴더가 없습니다.")
    manifest = read_object(folder / "experiment_manifest.json")
    summary = read_object(folder / "metrics_summary.json")
    experiment_id = manifest.get("experiment_id")
    if not isinstance(experiment_id, str) or not experiment_id.strip():
        raise ResultError("실험 Manifest에 experiment_id가 없습니다.")
    config_path = folder / "resolved_config.json"
    config = read_object(config_path) if config_path.exists() else {}
    if config and config.get("experiment_id") != experiment_id:
        raise ResultError(
            "Manifest와 적용 설정의 실험 ID가 다릅니다. 같은 실험의 결과를 연결해주세요."
        )
    for name in ("dataset", "chunking", "embedding", "index", "retrieval", "evaluation"):
        for obj in (manifest, config):
            if name in obj and not isinstance(obj[name], dict):
                raise ResultError(f"{name} 설정은 JSON 객체여야 합니다.")

    n, failures = summary.get("evaluation_query_count"), summary.get("retrieval_failure_count")
    if not positive_int(n) or type(failures) is not int or not 0 <= failures <= n:
        raise ResultError("평가 질문 수와 검색 실행 오류 수를 확인해주세요.")
    ks = summary.get("evaluation_ks")
    if (
        not isinstance(ks, list)
        or not ks
        or not all(positive_int(k) for k in ks)
        or len(set(ks)) != len(ks)
    ):
        raise ResultError("evaluation_ks에 실제 평가 지점을 기록해야 합니다.")
    for obj in (config, manifest):
        saved_ks = obj.get("evaluation", {}).get("ks")
        if saved_ks is not None and saved_ks != ks:
            raise ResultError("저장된 설정과 평가 요약의 Hit 평가 지점이 다릅니다.")
    metric_fields = [f"{scope}_hit_at_{k}" for scope in ("document", "chunk") for k in ks]
    metric_fields += ["document_mrr", "chunk_mrr"]
    for key in metric_fields:
        if key in summary and not number(summary[key], maximum=1):
            raise ResultError(f"{key} 값은 0~1의 유한한 숫자여야 합니다.")
    for key in ("average_retrieval_latency_ms", "p95_retrieval_latency_ms"):
        if key in summary and not number(summary[key]):
            raise ResultError(f"{key} 값은 0 이상의 유한한 숫자여야 합니다.")
    expected_status = "PARTIAL_SUCCESS" if failures else "SUCCESS"
    if manifest.get("status") != expected_status:
        raise ResultError("실험 상태와 검색 실행 오류 수가 일치하지 않습니다.")
    data = ResultData(manifest, config, summary, sorted(ks), folder=folder.resolve())
    if not config:
        data.warnings.append("적용 설정 파일이 없어 일부 설정을 확인할 수 없습니다.")
    if any(key not in summary for key in metric_fields):
        data.warnings.append("일부 평가 지표가 없습니다. 해당 값은 미계산으로 표시합니다.")

    query_ids = None
    query_rows = None
    query_path = folder / "metrics_by_query.jsonl"
    if query_path.exists():
        try:
            query_rows = read_rows(query_path)
        except ResultError as exc:
            data.warnings.append(str(exc) + " 성공 질문 수는 확인 불가입니다.")
        if query_rows is not None:
            query_ids = check_ids(query_rows, n, query_path.name)
            data.query_rows = query_rows
            if all("runtime_error" in row for row in query_rows):
                if sum(bool(row["runtime_error"]) for row in query_rows) != failures:
                    raise ResultError("질문별 실행 오류 수가 공식 요약과 다릅니다.")
            for key in metric_fields:
                values = [row.get(key) for row in query_rows]
                is_hit = "_hit_at_" in key
                valid = all(number(v, maximum=1) and (not is_hit or v in (0, 1)) for v in values)
                if not valid or key not in summary:
                    continue
                if not math.isclose(sum(values) / n, summary[key], abs_tol=1e-8):
                    raise ResultError(f"{key}의 질문별 집계와 공식 요약이 다릅니다.")
                if is_hit:
                    data.counts[key] = int(sum(values))
    else:
        data.warnings.append("질문별 평가 결과가 없어 성공 질문 수는 확인 불가입니다.")

    # MRR is computed over the supplied results, not over a selected Hit value.
    depths = [obj.get("retrieval", {}).get("evaluation_max_k") for obj in (config, manifest)]
    declared = [depth for depth in depths if depth is not None]
    if declared and (not all(positive_int(k) for k in declared) or len(set(declared)) != 1):
        raise ResultError("평가 검색 개수 설정이 올바르지 않거나 서로 다릅니다.")
    depth = declared[0] if declared else None
    if depth and max(ks) > depth:
        raise ResultError("Hit 평가 지점이 평가 검색 개수보다 큽니다.")
    trace_path = folder / "retrieval_results.jsonl"
    if depth and trace_path.exists():
        try:
            traces = read_rows(trace_path)
        except ResultError as exc:
            data.warnings.append(str(exc))
        else:
            trace_ids = check_ids(traces, n, trace_path.name)
            if query_ids is not None and query_ids != trace_ids:
                raise ResultError("검색 결과와 질문별 평가의 질문 ID가 다릅니다.")
            index_count = manifest.get("index", {}).get("index_count")
            expected = min(depth, index_count) if positive_int(index_count) else depth
            short = 0
            for row in traces:
                results = row.get("results")
                if (
                    not isinstance(results, list)
                    or len(results) > depth
                    or any(not isinstance(item, dict) for item in results)
                ):
                    raise ResultError("실제 검색 결과의 길이가 평가 범위와 맞지 않습니다.")
                if row.get("evaluation_max_k", depth) != depth:
                    raise ResultError("검색 기록의 평가 범위가 적용 설정과 다릅니다.")
                if not row.get("error") and len(results) < expected:
                    short += 1
            if sum(bool(row.get("error")) for row in traces) != failures:
                raise ResultError("검색 기록의 실행 오류 수가 공식 요약과 다릅니다.")
            if query_rows and any(
                row.get(f"{scope}_first_relevant_rank") is not None
                and (
                    not positive_int(row[f"{scope}_first_relevant_rank"])
                    or row[f"{scope}_first_relevant_rank"] > depth
                )
                for row in query_rows
                for scope in ("document", "chunk")
            ):
                raise ResultError("첫 정답 순위가 실제 평가 범위를 벗어납니다.")
            data.mrr_k = depth
            data.incomplete_results = short
            data.retrieval_rows = traces
    if data.mrr_k is None:
        data.warnings.append(
            "적용 설정과 실제 검색 기록을 함께 확인할 수 없어 MRR의 @k 표기를 보류합니다."
        )
    return data


def display_value(value) -> str:
    if value is None or value == "":
        return "정보 없음"
    if isinstance(value, bool):
        return "사용" if value else "미사용"
    if isinstance(value, list):
        return ", ".join(map(str, value))
    return str(value)


def saved_time(value) -> str:
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return "시간대 확인 필요"
        return dt.astimezone(KST).strftime("%Y-%m-%d %H:%M:%S KST")
    except (AttributeError, TypeError, ValueError):
        return "정보 없음"


def format_duration(value, measured: bool) -> str:
    if not number(value) or not measured:
        return "측정 불가"
    return f"{value / 1000:.1f}초" if value >= 1000 else f"{value:.1f} ms"


def format_percent(value) -> str:
    return f"{value:.1%}" if value is not None else "미계산"


def format_score(value) -> str:
    return f"{value:.2f}" if number(value, minimum=-math.inf) else "미계산"


PAGES = ["실험 개요", "전체 지표", "질문별 분석", "실험 설정", "지표 안내"]
DOCUMENT_COLOR = "#49bfa9"
CHUNK_COLOR = "#8276db"
TEXT_COLOR = "#53566e"


def apply_style() -> None:
    import streamlit as st

    css = Path(__file__).with_name("styles.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def go_to(page: str, query_filter: str | None = None) -> None:
    import streamlit as st

    st.session_state["workspace_page"] = page
    if query_filter is not None:
        st.session_state["query_filter"] = query_filter
        st.session_state["failure_filter"] = "전체"


def primary_k(data: ResultData) -> int:
    import streamlit as st

    selected = st.session_state.get("hit_k", st.session_state.get("last_hit_k"))
    return selected if selected in data.ks else (5 if 5 in data.ks else max(data.ks))


def keep_hit_selected(ks: list[int]) -> None:
    import streamlit as st

    if st.session_state.get("hit_k") not in ks:
        st.session_state["hit_k"] = st.session_state.get("last_hit_k", 5 if 5 in ks else max(ks))
    st.session_state["last_hit_k"] = st.session_state["hit_k"]


def result_state(row: dict, k: int) -> str:
    if row.get("runtime_error"):
        return "실행 오류"
    value = row.get(f"chunk_hit_at_{k}")
    if type(value) in (int, float) and value == 1:
        return "근거 성공"
    if type(value) in (int, float) and value == 0:
        return "근거 미성공"
    return "평가 정보 없음"


def latency_rows(data: ResultData) -> list[dict]:
    # Preserve the recorded order and values; do not drop a slow first query.
    return [
        r
        for r in data.query_rows
        if not r.get("runtime_error") and number(r.get("retrieval_latency_ms"))
    ]


def first_rank_label(row: dict, scope: str = "chunk") -> str:
    key = f"{scope}_first_relevant_rank"
    if key not in row:
        return "확인 불가"
    rank = row[key]
    return f"{rank}위" if positive_int(rank) else "범위 내 없음" if rank is None else "확인 불가"


def panel_heading(title: str, description: str) -> None:
    import streamlit as st

    st.subheader(title)
    st.caption(description)


def render_hit_control(data: ResultData) -> None:
    import streamlit as st

    with st.container(
        key="hit_control", horizontal=True, vertical_alignment="center", gap="medium"
    ):
        st.markdown("검색 결과 수", width="content")
        st.pills(
            "검색 결과 수",
            data.ks,
            default=primary_k(data),
            format_func=lambda k: f"상위 {k}개",
            key="hit_k",
            selection_mode="single",
            on_change=keep_hit_selected,
            args=(data.ks,),
            label_visibility="collapsed",
            help="개요의 요약·성공률과 질문 목록에 적용됩니다.",
        )


def overview_takeaway(data: ResultData, k: int) -> tuple[str, str, str]:
    """Describe verified saved counts, without grading quality or guessing causes."""
    n = data.summary["evaluation_query_count"]
    errors = data.summary["retrieval_failure_count"]
    if errors:
        return (
            f"평가 질문 {n}개 중 검색 실행 오류가 {errors}개 있습니다. 오류 질문을 먼저 확인하세요.",
            "오류 질문 확인",
            "실행 오류",
        )
    chunk = data.counts.get(f"chunk_hit_at_{k}")
    doc = data.counts.get(f"document_hit_at_{k}")
    if chunk is None:
        return (
            "공식 점수를 표시하고 있습니다. 성공 질문 수를 확인하려면 질문별 평가 기록이 필요합니다.",
            "질문 기록 확인",
            "전체",
        )
    prefix = (
        f"평가 질문 {n}개 중 정답 정책은 {doc}개, 정답 근거는 {chunk}개에서 찾았습니다. "
        if doc is not None
        else f"{n}개 질문 중 {chunk}개에서 정답 근거를 찾았습니다. "
    )
    if chunk < n:
        return (
            prefix + f"근거를 놓친 {n-chunk}개 질문을 먼저 확인하세요.",
            "근거 미성공 질문 확인",
            "근거 미성공",
        )
    return (prefix + "질문별 첫 정답 순위를 확인하세요.", "질문 기록 확인", "전체")


def style_chart(fig, height=310, percent=False, score=False):
    fig.update_layout(
        template="plotly_white",
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Malgun Gothic, Segoe UI, sans-serif", size=13, color=TEXT_COLOR),
        margin=dict(t=38, l=5, r=12, b=8),
        bargap=0.44,
        barcornerradius=5,
        legend=dict(orientation="h", y=1.2, x=0, font=dict(size=13)),
        hoverlabel=dict(bgcolor="#ffffff", bordercolor="#e6e3f4", font_color=TEXT_COLOR),
        xaxis=dict(showgrid=False, zeroline=False, fixedrange=True),
        yaxis=dict(gridcolor="#f0f0f7", zeroline=False, fixedrange=True),
    )
    if percent or score:
        fig.update_yaxes(
            range=[0, 1.14],
            tickvals=[0, 0.25, 0.5, 0.75, 1],
            tickformat=".1%" if percent else ".2f",
        )
    return fig


def hit_chart(data: ResultData, selected_k: int | None = None):
    import plotly.graph_objects as go

    n = data.summary["evaluation_query_count"]
    fig = go.Figure()
    for scope, label, color in [
        ("document", "정책 문서", DOCUMENT_COLOR),
        ("chunk", "근거 청크", CHUNK_COLOR),
    ]:
        keys = [f"{scope}_hit_at_{k}" for k in data.ks]
        values = [data.summary.get(key) for key in keys]
        fig.add_bar(
            name=label,
            x=[f"Hit@{k}" for k in data.ks],
            y=values,
            marker_color=color,
            marker_opacity=[1 if selected_k is None or k == selected_k else 0.55 for k in data.ks],
            text=[format_percent(v) for v in values],
            textposition="outside",
            cliponaxis=False,
            customdata=[
                f"{data.counts[key]}/{n}개" if key in data.counts else "확인 불가" for key in keys
            ],
            hovertemplate="%{x}<br>성공률 %{y:.1%}<br>성공 질문 %{customdata}<extra>%{fullData.name}</extra>",
        )
    fig.update_layout(barmode="group")
    return style_chart(fig, percent=True)


def rank_chart(data: ResultData):
    import plotly.graph_objects as go

    values = [data.summary.get("document_mrr"), data.summary.get("chunk_mrr")]
    fig = go.Figure(
        go.Bar(
            x=["정책 문서", "근거 청크"],
            y=values,
            marker_color=[DOCUMENT_COLOR, CHUNK_COLOR],
            text=[format_score(v) for v in values],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{x}<br>점수 %{y:.2f}<extra>" + data.mrr_label + "</extra>",
        )
    )
    return style_chart(fig, score=True)


def time_chart(data: ResultData):
    import plotly.graph_objects as go

    rows = latency_rows(data)
    seconds = any(r["retrieval_latency_ms"] >= 1000 for r in rows)
    divisor = 1000 if seconds else 1
    unit = "초" if seconds else "ms"
    fig = go.Figure(
        go.Bar(
            x=[f"Q{i+1:02}" for i in range(len(rows))],
            y=[r["retrieval_latency_ms"] / divisor for r in rows],
            marker_color=["#d2cbed" if i else CHUNK_COLOR for i in range(len(rows))],
            text=[f"{r['retrieval_latency_ms']/divisor:.1f}" for r in rows],
            textposition="outside",
            cliponaxis=False,
            customdata=[r["query_id"] for r in rows],
            hovertemplate="%{customdata}<br>검색 시간 %{y:.1f} " + unit + "<extra></extra>",
        )
    )
    for key, label, color in [
        ("average_retrieval_latency_ms", "평균", "#329c88"),
        ("p95_retrieval_latency_ms", "p95", "#7865bd"),
    ]:
        value = data.summary.get(key)
        if number(value):
            fig.add_hline(
                y=value / divisor,
                line_dash="dot",
                line_color=color,
                annotation_text=f"{label} {value/divisor:.1f}{unit}",
                annotation_position="top right",
                annotation_font=dict(size=11, color=color),
            )
    style_chart(fig, height=245)
    fig.update_yaxes(title_text=f"검색 시간 ({unit})", tickformat=".1f", rangemode="tozero")
    fig.update_layout(margin=dict(t=35, l=5, r=8, b=5), showlegend=False)
    return fig


def display_table(values):
    import streamlit as st
    import pandas as pd

    st.dataframe(
        pd.DataFrame(
            [(label, display_value(value)) for label, value in values], columns=["항목", "값"]
        ),
        hide_index=True,
        width="stretch",
    )


def render_overview(data: ResultData, smoke: bool) -> None:
    import streamlit as st

    render_hit_control(data)
    s = data.summary
    n = s["evaluation_query_count"]
    errors = s["retrieval_failure_count"]
    k = primary_k(data)
    key = f"chunk_hit_at_{k}"
    count = data.counts.get(key)
    message, action, target = overview_takeaway(data, k)
    with st.container(border=True, key="panel_takeaway"):
        description, button = st.columns([3.2, 1.3], vertical_alignment="center")
        with description:
            st.caption(f"이번 결과 · 상위 {k}개 기준")
            st.markdown(f"**{message}**")
        with button:
            st.button(
                action,
                on_click=go_to,
                args=("질문별 분석", target),
                width="stretch",
                disabled=not data.query_rows,
                type="primary",
            )

    cards = [
        (
            "chunk",
            f"상위 {k}개 근거 성공률",
            format_percent(s.get(key)),
            f"성공 {count}/{n}개 질문" if count is not None else "성공 질문 수 확인 불가",
        ),
        (
            "document",
            f"상위 {k}개 정책 성공률",
            format_percent(s.get(f"document_hit_at_{k}")),
            (
                f"성공 {data.counts[f'document_hit_at_{k}']}/{n}개 질문"
                if f"document_hit_at_{k}" in data.counts
                else "관련 정책 문서를 찾은 비율"
            ),
        ),
        (
            "rank",
            f"청크 {data.mrr_label}",
            format_score(s.get("chunk_mrr")),
            f"{data.mrr_label} 기준 · Hit 선택과 별도",
        ),
    ]
    for col, (name, label, value, note) in zip(st.columns(3), cards):
        with col.container(border=True, key=f"kpi_{name}"):
            st.metric(
                label,
                value,
                help="첫 정답이 앞순위에 있을수록 높은 점수입니다." if name == "rank" else None,
            )
            st.caption(note)

    if data.query_rows:
        with st.container(border=True, key="panel_failure_summary"):
            st.subheader("어디에서 놓쳤나요?")
            counts = Counter(diagnose(row, k).label for row in data.query_rows)
            chips = "".join(
                f'<span class="failure-chip">{escape(label)} <strong>{count}개</strong></span>'
                for label, count in counts.items()
            )
            st.markdown(f'<div class="failure-chips">{chips}</div>', unsafe_allow_html=True)
            st.caption(
                f"상위 {k}개 기준 · 낮은 순위도 검색 성공에 포함됩니다. 질문별 분석에서 정답·실제 검색 내용과 판정 근거를 확인하세요."
            )

    left, right = st.columns([1.32, 1], gap="medium")
    with left.container(border=True, key="panel_quality"):
        panel_heading("검색 결과 수별 성공률", f"상위 {k}개 막대 강조 · 모든 평가 지점을 함께 비교")
        st.plotly_chart(
            hit_chart(data, selected_k=k), width="stretch", config={"displayModeBar": False}
        )
    with right.container(border=True, key="panel_latency"):
        panel_heading("질문별 검색 시간", "질문 임베딩 + 벡터 검색 · 정상 처리 질문 기준")
        for col, label, keyname in zip(
            st.columns(2),
            ["평균 검색 시간", "p95 검색 시간"],
            ["average_retrieval_latency_ms", "p95_retrieval_latency_ms"],
        ):
            col.metric(label, format_duration(s.get(keyname), n > errors))
        if latency_rows(data):
            st.plotly_chart(time_chart(data), width="stretch", config={"displayModeBar": False})
        else:
            st.info("질문별 시간 기록이 없어 공식 요약 시간만 표시합니다.")
        note = "첫 질문 포함 · 워밍업 분리 기록 없음"
        if 0 < n - errors < 20:
            note += f" · {n-errors}개 표본의 p95는 최댓값"
        st.caption(note)


def render_metrics(data: ResultData, smoke: bool) -> None:
    import streamlit as st
    import pandas as pd

    s = data.summary
    n = s["evaluation_query_count"]
    for scope, label, description in [
        ("document", "문서 검색 성능", "관련 정책 문서를 얼마나 잘 찾았나요?"),
        ("chunk", "청크 검색 성능", "정답으로 지정한 근거 청크를 얼마나 잘 찾았나요?"),
    ]:
        with st.container(border=True, key=f"panel_metrics_{scope}"):
            panel_heading(label, description)
            columns = st.columns(len(data.ks) + 1)
            for col, k in zip(columns, data.ks):
                key = f"{scope}_hit_at_{k}"
                col.metric(f"Hit@{k}", format_percent(s.get(key)))
                col.caption(
                    f"성공 {data.counts[key]}/{n}개"
                    if key in data.counts
                    else "성공 질문 수 확인 불가"
                )
            columns[-1].metric(data.mrr_label, format_score(s.get(f"{scope}_mrr")))
            columns[-1].caption("첫 정답의 순위를 반영한 점수")
    left, right = st.columns([1.3, 1])
    with left.container(border=True, key="panel_all_hit"):
        panel_heading("상위 결과 수에 따른 성공률", "문서·청크 Hit 지표를 같은 축에서 비교합니다.")
        st.plotly_chart(hit_chart(data), width="stretch", config={"displayModeBar": False})
    with right.container(border=True, key="panel_rank"):
        panel_heading("첫 정답의 순위 품질", f"{data.mrr_label} · 0~1점 · 높을수록 앞순위")
        st.plotly_chart(rank_chart(data), width="stretch", config={"displayModeBar": False})
    st.caption(
        f"Hit 평가 지점을 바꿔도 MRR은 저장된 {data.mrr_label} 그대로입니다. 서로 다른 k의 MRR을 새로 계산하지 않습니다."
    )
    with st.expander("전체 지표를 표로 보기"):
        rows = []
        for scope, label in [("document", "정책 문서"), ("chunk", "근거 청크")]:
            for k in data.ks:
                key = f"{scope}_hit_at_{k}"
                rows.append(
                    {
                        "평가 대상": label,
                        "지표": f"Hit@{k}",
                        "값": format_percent(s.get(key)),
                        "성공 질문": (
                            f"{data.counts[key]}/{n}개" if key in data.counts else "확인 불가"
                        ),
                    }
                )
            rows.append(
                {
                    "평가 대상": label,
                    "지표": data.mrr_label,
                    "값": format_score(s.get(f"{scope}_mrr")),
                    "성공 질문": "순위 기반 점수",
                }
            )
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(
        "성공 질문 수는 질문별 공식 결과를 집계합니다. 점수의 분모는 실행 오류를 포함한 전체 평가 질문입니다."
    )


def render_queries(data: ResultData, smoke: bool) -> None:
    import streamlit as st
    import pandas as pd

    if not data.query_rows:
        st.info("같은 실험의 metrics_by_query.jsonl을 연결하면 질문별 결과를 확인할 수 있습니다.")
        return
    render_hit_control(data)
    k = primary_k(data)
    evidence = load_evidence(data, data.folder or PROJECT_ROOT, PROJECT_ROOT)
    traces = {r["query_id"]: r for r in data.retrieval_rows}
    with st.container(border=True, key="panel_query_filters"):
        left, right = st.columns([1, 2])
        mode = left.selectbox(
            "처리·검색 결과",
            ["전체", "근거 성공", "근거 미성공", "실행 오류", "평가 정보 없음"],
            key="query_filter",
        )
        search = right.text_input("질문 검색", placeholder="질문 내용 또는 ID로 검색")
        labels = list(dict.fromkeys(diagnose(row, k).label for row in data.query_rows))
        context_label = f"필수 사실 누락 · Context@{data.summary.get('context_k', '?')}"
        failure_filter = st.selectbox(
            "실패·확인 유형",
            [
                "전체",
                *labels,
                *([context_label] if type(data.summary.get("context_k")) is int else []),
            ],
            key="failure_filter",
        )
        rows = [
            r
            for r in data.query_rows
            if (mode == "전체" or result_state(r, k) == mode)
            and (
                failure_filter == "전체"
                or diagnose(r, k).label == failure_filter
                or (
                    failure_filter == context_label
                    and r.get("context_recall_status") == "evaluated"
                    and isinstance(r.get("missing_fact_ids"), list)
                    and bool(r["missing_fact_ids"])
                )
            )
            and (
                not search
                or search.casefold()
                in (
                    r["query_id"]
                    + " "
                    + str(traces.get(r["query_id"], {}).get("query", ""))
                    + " "
                    + str(evidence.questions.get(r["query_id"], {}).get("query", ""))
                ).casefold()
            )
        ]
        st.caption(
            f"전체 {len(data.query_rows)}개 중 {len(rows)}개 표시 · 청크 Hit@{k} 기준 · MRR은 {data.mrr_label}"
        )
        if evidence.warnings:
            st.warning(
                f"정답·원문 연결에서 {len(evidence.warnings)}건을 확인해야 합니다. 아래 연결 상태에서 원인을 확인할 수 있습니다."
            )
        with st.expander("정답·원문 연결 상태"):
            if evidence.sources:
                st.dataframe(pd.DataFrame(evidence.sources), hide_index=True, width="stretch")
            else:
                st.info("실험 설정에 정답·본문 파일 경로가 없어 연결하지 못했습니다.")
            for warning in evidence.warnings:
                st.warning(warning)
            st.caption(
                "실행에 기록된 원본 경로를 사용하며, 다른 PC의 경로는 저장소 내 같은 위치로 연결합니다. 기록된 SHA256이 다르면 정답·본문 표시를 보류합니다."
            )
    if not rows:
        st.info("선택한 조건에 해당하는 질문이 없습니다.")
        return

    def hit_label(value):
        return (
            "성공"
            if type(value) in (int, float) and value == 1
            else "미성공" if type(value) in (int, float) and value == 0 else "확인 불가"
        )

    with st.container(border=True, key="panel_query_table"):
        show_details = st.checkbox("상세 지표·ID 표시", key="show_query_details")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "질문": traces.get(r["query_id"], {}).get("query")
                        or evidence.questions.get(r["query_id"], {}).get("query", "질문 원문 없음"),
                        "검색 결과": result_state(r, k),
                        "실패·확인 유형": diagnose(r, k).label,
                        "검색 시간": format_duration(
                            r.get("retrieval_latency_ms"), not r.get("runtime_error")
                        ),
                        f"문서 Hit@{k}": hit_label(r.get(f"document_hit_at_{k}")),
                        f"청크 Hit@{k}": hit_label(r.get(f"chunk_hit_at_{k}")),
                        "청크 첫 정답 순위": first_rank_label(r),
                        "청크 RR": format_score(r.get("chunk_mrr")),
                        "처리 상태": "실행 오류" if r.get("runtime_error") else "정상 처리",
                        "질문 ID": r["query_id"],
                    }
                    for r in rows
                ]
            ),
            hide_index=True,
            width="stretch",
            column_order=(
                None if show_details else ["질문", "검색 결과", "실패·확인 유형", "검색 시간"]
            ),
            row_height=64,
            column_config={"질문": st.column_config.TextColumn(width="large")},
        )
        if show_details:
            st.caption(
                "RR은 질문 하나의 첫 정답 역순위 점수입니다. 전체 질문의 RR 평균이 MRR입니다."
            )
    with st.container(border=True, key="panel_query_detail"):
        panel_heading(
            "질문 하나를 자세히 보기", "정답 기준과 실제 검색 결과를 대조해 판정 이유를 확인합니다."
        )
        selected = st.selectbox(
            "확인할 질문",
            [r["query_id"] for r in rows],
            format_func=lambda qid: traces.get(qid, {}).get("query")
            or evidence.questions.get(qid, {}).get("query")
            or qid,
        )
        row = next(r for r in rows if r["query_id"] == selected)
        trace = traces.get(selected, {})
        st.write(
            trace.get("query")
            or evidence.questions.get(selected, {}).get(
                "query", "질문 원문이 결과 파일에 없습니다."
            )
        )
        st.caption(f"질문 ID: {selected}")
        if row.get("runtime_error"):
            st.error(str(row["runtime_error"]))
    render_diagnosis(data, row, k)
    results = trace.get("results", [])
    left, right = st.columns(2, gap="medium")
    with left:
        render_gold(evidence, selected, results, k)
    with right:
        render_retrieved(evidence, selected, results, k)
    render_facts(data, evidence, row)
    with st.expander("검색 점수·전체 순위·ID 보기"):
        a, b, c = st.columns(3)
        a.metric(f"청크 Hit@{k}", hit_label(row.get(f"chunk_hit_at_{k}")))
        b.metric("청크 RR", format_score(row.get("chunk_mrr")))
        c.metric(
            "검색 시간",
            format_duration(row.get("retrieval_latency_ms"), not row.get("runtime_error")),
        )
        if results:
            result_rows = []
            for item in results:
                record = {
                    "검색 순위": item.get("rank"),
                    "문서 ID": display_value(item.get("document_id")),
                    "청크 ID": display_value(item.get("chunk_id")),
                }
                for key, label in [("similarity", "유사도"), ("distance", "거리")]:
                    if key in item:
                        record[label] = (
                            format_score(item[key])
                            if number(item[key], minimum=-math.inf)
                            else "확인 불가"
                        )
                result_rows.append(record)
            st.dataframe(pd.DataFrame(result_rows), hide_index=True, width="stretch")
            st.caption(
                "저장된 전체 검색 순위와 점수입니다. 정답 포함 여부는 선택한 상위 k개 기준으로 해석합니다."
            )
        elif selected not in traces:
            st.info(
                "해당 질문의 검증된 retrieval_results.jsonl 기록이 없어 검색 결과를 표시할 수 없습니다."
            )
        else:
            st.info("저장된 검색 결과가 비어 있습니다.")


def render(data: ResultData, smoke: bool) -> None:
    import streamlit as st

    s = data.summary
    m = data.manifest
    c = data.config
    n = s["evaluation_query_count"]
    errors = s["retrieval_failure_count"]
    with st.sidebar:
        st.divider()
        st.radio("실험 분석", PAGES, key="workspace_page", label_visibility="collapsed")
        st.divider()
        st.caption("현재 연결된 실험")
        st.markdown(
            '<div class="side-run"><div class="run-id">'
            + escape(m["experiment_id"])
            + "</div></div>",
            unsafe_allow_html=True,
        )
        st.caption(display_value(c.get("embedding", {}).get("model")))
        st.divider()
        st.caption("데이터 연결됨 · 저장 결과 조회")
        st.caption("소규모 연동 점검" if smoke else "단일 실험 결과")
    page = st.session_state.get("workspace_page", PAGES[0])
    status = "실행 완료" if not errors else "부분 실패"
    badge = ' <span class="badge sample">소규모 연동 점검</span>' if smoke else ""
    with st.container(key="workspace_header"):
        docs = display_value(m.get("dataset", {}).get("document_count"))
        chunks = display_value(m.get("index", {}).get("index_count"))
        details = [
            ("실험 ID", m["experiment_id"]),
            ("검색 대상", f"후보 문서 {docs} · 후보 청크 {chunks}"),
            ("검색 실행 오류", f"{errors}개"),
            ("정상 처리 질문", f"{n-errors}/{n}개"),
            ("결과 저장 시각", saved_time(m.get("created_at_utc"))),
        ]
        detail_rows = "".join(
            f"<div><dt>{escape(label)}</dt><dd>{escape(value)}</dd></div>"
            for label, value in details
        )
        test_note = (
            '<p class="run-details-note">검색 대상도 줄인 실제 테스트 결과입니다. '
            "전체 서비스 성능이나 실험 간 우열을 확정하는 결과는 아닙니다.</p>"
            if smoke
            else ""
        )
        with st.container(
            key="workspace_heading", horizontal=True, vertical_alignment="center", gap="medium"
        ):
            st.title(page, width="content")
            with st.popover(
                "실험 정보 보기", icon=":material/info:", key="run_information", type="tertiary"
            ):
                st.markdown(
                    f'<div class="run-details-body"><dl>{detail_rows}</dl>{test_note}</div>',
                    unsafe_allow_html=True,
                )
        st.markdown(
            f'<div class="status-line"><span class="badge {"ok" if not errors else "sample"}">{status}</span>{badge}<span class="header-context">정상 처리 {n-errors}/{n}개 · 실행 오류 {errors}개</span></div>',
            unsafe_allow_html=True,
        )
    for warning in data.warnings:
        st.warning(warning)
    if data.incomplete_results:
        st.warning(
            f"공식 오류 수와 별도로 검색 결과가 부족한 질문 {data.incomplete_results}개를 확인해야 합니다."
        )
    {
        "실험 개요": render_overview,
        "전체 지표": render_metrics,
        "질문별 분석": render_queries,
        "실험 설정": render_settings,
        "지표 안내": render_guide,
    }[page](data, smoke)
    st.markdown(
        f'<div class="footer-note">저장된 Runner 결과 · 조회 {datetime.now(KST):%Y-%m-%d %H:%M:%S} KST · 지표 정의와 측정 범위는 지표 안내에서 확인할 수 있습니다.</div>',
        unsafe_allow_html=True,
    )


def render_settings(data: ResultData, smoke: bool) -> None:
    import streamlit as st

    summary, config, manifest = data.summary, data.config, data.manifest
    n = summary["evaluation_query_count"]
    failures = summary["retrieval_failure_count"]
    measured = n > failures
    index = manifest.get("index", {})
    avg = summary.get("average_retrieval_latency_ms")
    p95 = summary.get("p95_retrieval_latency_ms")
    table = display_table
    st.subheader("어떤 조건으로 실행했나요?")
    for col, label, value in zip(
        st.columns(3), ["평가 질문 수", "정상 처리", "검색 실행 오류"], [n, n - failures, failures]
    ):
        with col.container(border=True):
            st.metric(label, f"{value}개")
    st.caption(
        "정상 처리는 검색이 실행됐다는 뜻이며 정답을 찾았다는 뜻은 아닙니다. 정답 검색 미성공과 실행 오류를 구분합니다."
    )
    table(
        [
            ("실험 ID", manifest.get("experiment_id")),
            ("실험명", manifest.get("experiment_name")),
            ("데이터 구분", "실제 Runner 결과 · 소규모 연동 점검" if smoke else "실제 Runner 결과"),
            ("실행 상태", "완료" if failures == 0 else "부분 실패"),
            ("공식 상태", manifest.get("status")),
            ("결과 저장 시각", saved_time(manifest.get("created_at_utc"))),
            ("데이터 조회 시각", f"{datetime.now(KST):%Y-%m-%d %H:%M:%S} KST"),
            ("데이터셋 버전", config.get("dataset", {}).get("version")),
            ("검색 대상 문서 수", manifest.get("dataset", {}).get("document_count")),
            ("평가셋 버전", config.get("evaluation", {}).get("version")),
            ("평가 질문 수", n),
            ("정상 처리", n - failures),
            ("검색 실행 오류", failures),
        ]
    )
    groups = [
        (
            "청킹 설정",
            [
                (label, config.get("chunking", {}).get(key))
                for label, key in [
                    ("버전", "version"),
                    ("분할 방식", "strategy"),
                    ("청크 크기", "size"),
                    ("겹침 크기", "overlap"),
                    ("분할 단위", "unit"),
                ]
            ],
        ),
        (
            "임베딩 설정",
            [
                (label, config.get("embedding", {}).get(key))
                for label, key in [
                    ("모델명", "model"),
                    ("리비전", "revision"),
                    ("벡터 차원", "dimension"),
                    ("정규화", "normalize"),
                    ("장치 설정", "device"),
                ]
            ],
        ),
        (
            "인덱스 설정",
            [
                ("벡터 DB", index.get("backend")),
                ("인덱스 버전", index.get("index_version")),
                ("컬렉션명", index.get("collection_name")),
                ("저장된 청크 수", index.get("index_count")),
                ("재사용", index.get("reused")),
                ("거리 계산", config.get("index", {}).get("distance_metric")),
            ],
        ),
        (
            "검색·평가 설정",
            [
                ("검색 방식", config.get("retrieval", {}).get("method")),
                ("평가 검색 개수", config.get("retrieval", {}).get("evaluation_max_k")),
                ("Hit 평가 지점", data.ks),
                ("MRR 범위", data.mrr_label),
                ("문서 순위 기준", "청크 순서의 document_id 기준 · 중복 문서 순위 압축 없음"),
                ("점수 분모", "실행 오류를 포함한 전체 평가 질문"),
                ("오류 처리 설정", config.get("execution", {}).get("retrieval_error_policy")),
            ],
        ),
    ]
    for title, values in groups:
        with st.expander(title):
            table(values)
    with st.expander("ms 단위 시간값·측정 범위·출처"):
        table(
            [
                (
                    "평균 검색 시간",
                    f"{avg:.1f} ms" if avg is not None and measured else "측정 불가",
                ),
                ("p95 검색 시간", f"{p95:.1f} ms" if p95 is not None and measured else "측정 불가"),
                ("측정 범위", "질문 임베딩 + Vector DB 조회"),
                ("제외 범위", "모델 로딩·인덱스 생성·평가·파일 저장·답변 생성"),
                ("워밍업 분리", "현재 Runner에 별도 기록 없음"),
                ("코드 버전", manifest.get("git_commit")),
            ]
        )
        st.caption(
            "출처: metrics_summary.json · metrics_by_query.jsonl · retrieval_results.jsonl · experiment_manifest.json · resolved_config.json"
        )


def render_guide(data: ResultData, smoke: bool) -> None:
    import streamlit as st

    summary, config, manifest = data.summary, data.config, data.manifest
    n = summary["evaluation_query_count"]
    failures = summary["retrieval_failure_count"]
    index = manifest.get("index", {})
    docs = display_value(manifest.get("dataset", {}).get("document_count"))
    chunks = display_value(index.get("index_count"))
    st.subheader("이번 화면은 무엇을 확인하나요?")
    if smoke:
        st.info(
            f"소규모 연동 점검: 질문 {n}개, 후보 문서 {docs}, 청크 {chunks}에서 실제 검색한 결과입니다."
        )
        st.write(
            "확인하는 것은 데이터 읽기 → 검색 → 평가 결과 저장 → 대시보드 표시가 이어지는지입니다. 검색 대상도 줄어 있어 전체 데이터보다 쉬운 조건이 될 수 있습니다."
        )
        st.write(
            "이 결과로 모델이나 청킹의 우열을 결정하지 않습니다. 3회 반복 실행의 대표값도 아닙니다."
        )
    else:
        st.write(
            "현재 화면은 저장된 한 번의 실행을 조회합니다. 서로 다른 실험의 우열은 입력과 평가 조건을 맞춘 뒤 비교해야 합니다."
        )
    st.markdown(
        "**문서와 청크의 차이**  \n정책 문서는 관련 정책 자체를, 근거 청크는 답변에 필요한 것으로 지정한 본문 조각을 뜻합니다."
    )
    with st.expander("지표를 쉽게 읽는 방법", expanded=True):
        st.markdown(
            "- **Hit@k**: 검색 결과 k개 안에 정답이 있었던 질문의 비율입니다.\n"
            "- **MRR@k**: 첫 정답이 앞순위에 있을수록 높은 0~1점 점수입니다. 평균 순위 자체는 아닙니다.\n"
            "- **p95**: 정상 질문 약 95%의 검색 시간 경계입니다. 현재 Runner는 nearest-rank 방식으로 계산합니다.\n"
            "- **실행 오류**: 검색 과정의 오류입니다. 검색은 끝났지만 정답을 못 찾은 경우와 구분합니다."
        )
    with st.expander("측정·해석 시 주의할 점"):
        st.write(
            "점수에는 실행 오류 질문도 분모에 포함합니다. 시간은 실행 오류가 없는 질문만 집계합니다."
        )
        st.write(
            "첫 질문의 워밍업은 별도로 분리하지 않았습니다. 모델 로딩과 인덱스 생성 시간은 검색 시간에서 제외합니다."
        )
        if 0 < n - failures < 20:
            st.write(
                "평가 질문이 20개보다 적으면 nearest-rank p95는 정상 질문의 최댓값과 같아집니다. 작은 표본의 시간 해석에 주의하세요."
            )
    with st.expander("실험 비교·후보 선정 기준"):
        st.write(
            "같은 문서·평가 질문·정답 기준·검색 Top-k·평가 코드인지 먼저 확인합니다. 직접 비교할 수 있는 조건이고 실행 오류가 0건인 결과를 후보로 검토합니다."
        )
        st.markdown(
            "**검토 순서**  \n청크 Hit@5 → 청크 MRR@5 → 청크 Hit@1 → 문서 Hit@5 → 문서 MRR@5 → 실패 사례 변화"
        )
        st.write(
            "팀 기준상 Hit@5 차이가 질문 1개 이하이면 유사한 결과로 보고 MRR과 신규 실패도 함께 검토합니다. 품질이 유사하면 p95·평균 검색 시간·인덱스 용량·생성 시간을 확인합니다."
        )
        st.write(
            "속도로 후보를 선정할 때는 같은 장비·측정 범위에서 최소 3회 반복한 시간의 중앙값을 검토합니다. 현재 화면은 단일 실행이며 자동 후보 순위를 매기지 않습니다."
        )
    st.caption(
        f"조회 시각: {datetime.now(KST):%Y-%m-%d %H:%M:%S} KST · 실제 실행 ID는 실험 설정 화면에서 확인할 수 있습니다."
    )


def main() -> None:
    import streamlit as st

    st.set_page_config(page_title="YouthAsk 실험 결과", page_icon="📊", layout="wide")
    apply_style()
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default=os.environ.get("YOUTHASK_RESULTS_DIR"))
    parser.add_argument(
        "--generation-results",
        default=os.environ.get(
            "YOUTHASK_GENERATION_RESULTS_DIR", str(PROJECT_ROOT / "dashboard/demo_data/generation")
        ),
    )
    parser.add_argument("--view", choices=["retrieval", "generation"], default="retrieval")
    parser.add_argument(
        "--smoke-test", action="store_true", default=os.environ.get("YOUTHASK_SMOKE_TEST") == "1"
    )
    args, _ = parser.parse_known_args()
    with st.sidebar:
        st.markdown(
            '<div class="brand"><span class="brand-dot"></span>YouthAsk</div>',
            unsafe_allow_html=True,
        )
        st.caption("EXPERIMENT WORKSPACE")
        domain = st.segmented_control(
            "분석 대상",
            ["Retrieval", "Generation"],
            default="Generation" if args.view == "generation" else "Retrieval",
            key="analysis_domain",
            selection_mode="single",
        )
    if domain == "Generation":
        from dashboard.generation_views import render_generation

        folder = Path(args.generation_results).expanduser()
        if not folder.is_absolute():
            folder = PROJECT_ROOT / folder
        render_generation(folder)
        return
    if not args.results:
        st.info(
            "표시할 실험 결과를 지정해주세요. 실행할 때 --results 옵션으로 Runner 결과 폴더를 연결합니다."
        )
        st.code('python -m streamlit run dashboard/app.py -- --results "결과 폴더"')
        return
    folder = Path(args.results).expanduser()
    if not folder.is_absolute():
        folder = PROJECT_ROOT / folder
    try:
        with st.spinner("저장된 실험 결과를 확인하고 있습니다."):
            data = load_results(folder)
    except ResultError as exc:
        st.error(str(exc))
        st.info("공식 결과를 수정하거나 0점으로 대체하지 않았습니다. 연결한 파일을 확인해주세요.")
        return
    render(data, args.smoke_test)


if __name__ == "__main__":
    main()
