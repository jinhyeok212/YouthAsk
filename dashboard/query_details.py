"""Question-level gold evidence and observable failure explanations."""

from html import escape
from urllib.parse import urlsplit

from dashboard.evidence import diagnose, fact_states, highlighted, official_failure_label


def evidence_text(text, quotes=()):
    import streamlit as st

    if isinstance(text, str) and text.strip():
        st.markdown(
            '<div class="evidence-text">' + highlighted(text, list(quotes)) + "</div>",
            unsafe_allow_html=True,
        )
    else:
        st.caption("본문이 연결되지 않았습니다.")


def policy_title(evidence, document_id):
    document = evidence.documents.get(document_id, {})
    title = document.get("title")
    if not title:
        title = next(
            (
                r.get("metadata", {}).get("title")
                for r in evidence.chunks.values()
                if r.get("document_id") == document_id and r.get("metadata", {}).get("title")
            ),
            None,
        )
    return title or document_id or "정책 정보 없음"


def policy_link(evidence, document_id):
    import streamlit as st

    document = evidence.documents.get(document_id, {})
    url = document.get("url")
    if isinstance(url, str) and urlsplit(url).scheme in {"http", "https"}:
        st.link_button("정책 출처 열기", url)


def source_quotes(evidence, qid):
    quotes = [
        r["evidence_text"]
        for r in evidence.chunk_qrels.get(qid, [])
        if isinstance(r.get("evidence_text"), str)
    ]
    for fact in evidence.facts.get(qid, {}).values():
        for item in fact.get("source_evidence", []):
            if isinstance(item.get("quote"), str):
                quotes.append(item["quote"])
    return quotes


def render_diagnosis(data, row, k):
    import streamlit as st

    diagnosis = diagnose(row, k)
    with st.container(border=True, key="panel_diagnosis"):
        st.markdown(
            f'<div class="diagnosis-label {diagnosis.code}">{escape(diagnosis.label)}</div>',
            unsafe_allow_html=True,
        )
        st.write(diagnosis.explanation)
        st.caption("다음 확인: " + diagnosis.next_step)
        official_k = max(data.ks)
        official = row.get("failure_type")
        with st.expander("판정 기준·공식 실패 기록"):
            st.write(f"현재 해석: 저장된 문서·청크 Hit@{k}와 첫 정답 순위에 근거합니다.")
            if "failure_type" in row:
                st.write(
                    f"공식 실패 기록(상위 {official_k}개 기준): {official_failure_label(official)}"
                )
                if official:
                    st.code(str(official), language=None)
            else:
                st.caption("공식 failure_type이 기록되지 않은 결과입니다.")
            st.caption(
                "낮은 순위는 검색 성공과 함께 나타날 수 있습니다. 이 분류만으로 모델·청킹 등 기술적 원인을 확정하지 않습니다."
            )


def render_gold(evidence, qid, results, k):
    import streamlit as st

    question = evidence.questions.get(qid, {})
    quotes = source_quotes(evidence, qid)
    with st.container(border=True, key="panel_gold"):
        st.subheader("정답과 판단 근거")
        st.caption("평가셋에 저장된 참고 정답과 정답 문서·청크입니다.")
        st.markdown("**참고 정답**")
        answer = question.get("reference_answer")
        if answer:
            evidence_text(answer)
        else:
            st.info("참고 정답 파일이 연결되지 않았습니다. 저장된 점수는 그대로 표시합니다.")
        gold_docs = evidence.document_gold.get(qid)
        st.markdown("**정답 정책**")
        if gold_docs:
            for did in sorted(gold_docs):
                st.write(policy_title(evidence, did))
                st.caption(did)
                policy_link(evidence, did)
        else:
            st.caption("검증된 정답 정책 목록이 연결되지 않았습니다.")
        st.markdown("**정답 근거 청크**")
        gold_chunks = evidence.chunk_gold.get(qid)
        if not gold_chunks:
            st.caption("해당 실험의 정답 청크 목록이 연결되지 않았습니다.")
        else:
            for i, cid in enumerate(sorted(gold_chunks)):
                rank = next(
                    (j for j, item in enumerate(results, 1) if item.get("chunk_id") == cid), None
                )
                position = (
                    f"상위 {k}개 중 {rank}위"
                    if rank and rank <= k
                    else f"저장된 {rank}위 · 선택 범위 밖" if rank else "저장된 검색 결과에 없음"
                )
                with st.expander(f"정답 근거 {i + 1} · {position}", expanded=i == 0):
                    chunk = evidence.chunks.get(cid, {})
                    st.caption(cid)
                    evidence_text(chunk.get("text"), quotes)
                    citations = [
                        r.get("evidence_text")
                        for r in evidence.chunk_qrels.get(qid, [])
                        if r.get("chunk_id") == cid and r.get("evidence_text")
                    ]
                    if citations:
                        st.caption("정답 매핑에 기록된 인용")
                        for citation in citations:
                            evidence_text(citation)
        if question.get("human_review_note") or question.get("source_verification_note"):
            with st.expander("정답 검수 기록"):
                evidence_text(question.get("human_review_note"))
                if question.get("source_verification_note"):
                    evidence_text(question["source_verification_note"])
        st.caption("참고 정답은 평가 기준이며 서비스가 생성한 답변과 구분됩니다.")


def retrieval_match(evidence, qid, item):
    gold_docs, gold_chunks = evidence.document_gold.get(qid), evidence.chunk_gold.get(qid)
    if gold_docs is None or gold_chunks is None:
        return "정답 연결 확인 필요"
    if item.get("chunk_id") in gold_chunks:
        return "정답 근거"
    if item.get("document_id") in gold_docs:
        return "정답 정책의 다른 청크"
    return "다른 정책"


def render_retrieved(evidence, qid, results, k):
    import streamlit as st

    quotes = source_quotes(evidence, qid)
    with st.container(border=True, key="panel_retrieved"):
        st.subheader("실제로 검색된 내용")
        st.caption(f"상위 {k}개 표시 · 노란색은 저장된 정답 인용과 정확히 일치하는 부분입니다.")
        if not results:
            st.info("저장된 검색 결과가 없습니다.")
        for i, item in enumerate(results[:k], 1):
            did, cid = item.get("document_id"), item.get("chunk_id")
            with st.expander(f"{i}위 · {retrieval_match(evidence, qid, item)}", expanded=i == 1):
                st.write(policy_title(evidence, did))
                chunk = evidence.chunks.get(cid, {})
                if chunk and chunk.get("document_id") != did:
                    st.warning("검색 기록과 청크 본문의 문서 ID가 달라 본문 표시를 보류합니다.")
                else:
                    evidence_text(chunk.get("text"), quotes)
                st.caption(f"문서 {did or '정보 없음'} · 청크 {cid or '정보 없음'}")
                policy_link(evidence, did)


def render_facts(data, evidence, row):
    import streamlit as st

    facts = evidence.facts.get(row["query_id"], {})
    if not facts:
        return
    k = data.summary.get("context_k")
    if not isinstance(k, int):
        st.info("Context 평가 범위가 기록되지 않아 사실별 포함·누락 표시를 보류합니다.")
        return
    with st.container(border=True, key="panel_fact_coverage"):
        st.subheader("필수 근거 중 무엇이 빠졌나요?")
        st.caption(f"저장된 Context Recall@{k} 기준 · 상단 Hit 선택과 별개로 유지됩니다.")
        if row.get("context_recall_status") != "evaluated":
            st.info(
                "이 질문의 Context Recall은 미평가입니다. 필수 사실을 누락이나 0점으로 처리하지 않습니다."
            )
            if row.get("context_recall_reason"):
                st.caption(f"기록된 사유: {row['context_recall_reason']}")
        states = fact_states(row, facts)
        states.sort(key=lambda item: {"누락": 0, "미평가·확인 필요": 1, "포함": 2}[item["state"]])
        for item in states:
            fact, state = item["fact"], item["state"]
            title = str(fact.get("fact_text", "내용 확인 필요"))
            with st.expander(f"{state} · {title[:70]}", expanded=state == "누락"):
                st.markdown(
                    f'<div class="fact-state {"missing" if state == "누락" else "supported" if state == "포함" else "unknown"}">{escape(state)}</div>',
                    unsafe_allow_html=True,
                )
                evidence_text(fact.get("fact_text"))
                for source in fact.get("source_evidence", []):
                    quote = source.get("quote")
                    if quote:
                        st.caption(
                            f"저장된 원문 인용 · {source.get('source_field', 'retrieval_text')} · {source.get('document_id', '')}"
                        )
                        evidence_text(quote)
                for key, label in [
                    ("source_location", "원문 위치"),
                    ("review_status", "검수 상태"),
                    ("reviewed_by", "검수 기록"),
                    ("review_reason", "검수 사유"),
                ]:
                    if fact.get(key):
                        st.caption(f"{label}: {fact[key]}")
