import html
import re
from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

import api_client as api

st.set_page_config(page_title="PolicyPilot", page_icon="🧭", layout="wide")

BLUE, ORANGE = "#257de0", "#f47230"
SUGGESTIONS = [
    "How many days of annual leave do I get?",
    "What's the maximum hotel rate in London?",
    "Can I work from abroad for a few weeks?",
    "Who needs to approve a £1,200 expense claim?",
    "My laptop was stolen, how quickly must I report it?",
    "كم يوم إجازة سنوية يحصل عليها الموظف بدوام كامل؟",
]
STOPWORDS = set("a an and are as at be by can do does for from has have how i if in is it me my of on or should the to was what when where which who why will with you your".split())

st.markdown(
    """
<style>
.block-container {padding-top: 2rem; max-width: 1200px;}
.pp-hero h1 {font-size: 2.1rem; margin-bottom: 0;}
.pp-hero p {color: #5b6472; margin-top: .25rem; font-size: 1.02rem;}
.cite {display:inline-block; min-width:1.35em; padding:0 .35em; margin:0 .1em; border-radius:6px;
       background:#e8f1fc; color:#1b64be; font-size:.78em; font-weight:600; text-align:center; vertical-align: super; line-height:1.5;}
.cite small {font-size:.82em; font-weight:500; margin-left:.3em; opacity:.85;}
.cite.high {background:#e3f5e7; color:#0a6b1b;}
.cite.medium {background:#fff3d6; color:#8a5a00;}
.cite.low {background:#f1f3f6; color:#596170;}
.conf {font-size:.74rem; font-weight:600; padding:.05rem .45rem; border-radius:999px; margin-left:.4rem;}
.conf.high {background:#e3f5e7; color:#0a6b1b;}
.conf.medium {background:#fff3d6; color:#8a5a00;}
.conf.low {background:#f1f3f6; color:#596170;}
.answer {font-size: 1.04rem; line-height: 1.65;}
.answer[dir="rtl"] {font-size: 1.12rem; line-height: 1.9; text-align: right;}
.caret {color:#257de0; animation: blink 1s step-end infinite;}
@keyframes blink {50% {opacity: 0;}}
.badges {display:flex; gap:.4rem; flex-wrap:wrap; margin:.6rem 0 .2rem;}
.badge {font-size:.76rem; padding:.15rem .55rem; border-radius:999px; background:#f1f3f6; color:#3c4350; border:1px solid #e3e6eb;}
.badge.good {background:#e9f7ec; color:#0a6b1b; border-color:#cbeed2;}
.badge.warn {background:#fff6e0; color:#8a5a00; border-color:#f8e3ad;}
.refusal {border-left:4px solid #f2a600; background:#fffaf0; padding:.75rem 1rem; border-radius:6px;}
.src {border:1px solid #e3e6eb; border-radius:10px; padding:.75rem .9rem; margin-bottom:.6rem; background:#fff;}
.src.cited {border-color:#9dc8f7; box-shadow: 0 0 0 1px #cce3fd inset;}
.src-head {display:flex; justify-content:space-between; gap:.5rem; font-size:.86rem; color:#3c4350; margin-bottom:.35rem;}
.src-head b {color:#191919;}
.src-body {font-size:.88rem; color:#333; line-height:1.55;}
.src-body mark {background:transparent; color:inherit; font-weight:600; padding:0;}
.src-body .ev {background:#fff1b8; border-radius:3px; padding:.05em .15em; box-decoration-break: clone;}
.bar {height:4px; background:#eef1f5; border-radius:4px; margin-top:.5rem;}
.bar > span {display:block; height:4px; background:#257de0; border-radius:4px;}
.doc-row {font-size:.86rem;}
.muted {color:#6b7280; font-size:.82rem;}
</style>
""",
    unsafe_allow_html=True,
)


CONFIDENCE_TEXT = {"high": "High confidence", "medium": "Medium confidence", "low": "Low confidence"}


def cite_chip(index: int, src: dict | None = None) -> str:
    if not src or src.get("support") is None:
        return f'<span class="cite">{index}</span>'
    level = src.get("confidence") or "low"
    tip = f"{CONFIDENCE_TEXT[level]}: the closest sentence in this passage has similarity {src['support']:.2f} to the question"
    return f'<span class="cite {level}" title="{tip}">{index}<small>{src["support"]:.2f}</small></span>'


def render_answer_text(text: str, sources: list[dict] | None = None) -> str:
    by_index = {s["index"]: s for s in sources or []}
    escaped = html.escape(text)
    return re.sub(r"\[(\d+)\]", lambda m: cite_chip(int(m.group(1)), by_index.get(int(m.group(1)))), escaped)


def highlight(text: str, query: str) -> str:
    escaped = html.escape(text)
    terms = {t for t in re.findall(r"[\w£%]+", query.lower()) if len(t) > 2 and t not in STOPWORDS}
    for term in sorted(terms, key=len, reverse=True):
        escaped = re.sub(rf"(?i)\b({re.escape(term)}\w*)", r"<mark>\1</mark>", escaped)
    return escaped


def evidence_excerpt(text: str, answer: str, query: str, limit: int = 900) -> str:
    """Show the part of a passage that the answer quotes, with quoted sentences emphasised."""
    quoted = [q.strip() for q in re.split(r"\s*\[\d+\]\s*", answer) if len(q.strip()) > 15]
    spans = [(text.find(q.rstrip(".")), q.rstrip(".")) for q in quoted]
    spans = sorted((i, q) for i, q in spans if i >= 0)
    if spans:
        start = max(0, spans[0][0] - 250)
        start = text.find(" ", start) + 1 if start else 0
        window = text[start : start + limit]
        out = highlight(window, query)
        for _, q in spans:
            esc = highlight(q, query)
            out = out.replace(esc, f'<span class="ev">{esc}</span>')
        prefix = "… " if start else ""
        suffix = " …" if start + limit < len(text) else ""
        return prefix + out + suffix
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + " …"
    return highlight(text, query)


def source_card(src: dict, query: str, answer: str = "") -> str:
    location = f" · {html.escape(src['location'])}" if src["location"] else ""
    width = max(0, min(100, int(src["score"] * 100)))
    cls = "src cited" if src.get("cited") else "src"
    level = src.get("confidence")
    conf = f'<span class="conf {level}">{CONFIDENCE_TEXT[level]}</span>' if level and src.get("cited") else ""
    return (
        f'<div class="{cls}"><div class="src-head"><span>{cite_chip(src["index"], src)} '
        f"<b>{html.escape(src['title'])}</b>{location}{conf}</span><span class='muted'>{html.escape(src['source'])} · similarity {src['score']:.2f}</span></div>"
        f'<div class="src-body">{evidence_excerpt(src["text"], answer, query)}</div><div class="bar"><span style="width:{width}%"></span></div></div>'
    )


def render_response(res: dict):
    arabic = res.get("language") == "ar"
    if arabic:
        st.caption(f"Asked in Arabic · searched the English policies as: *{res['search_query']}*")
    elif res.get("search_query") and res["search_query"] != res.get("question"):
        st.caption(f"Follow-up understood as: *{res['search_query']}*")
    if res["answerable"]:
        direction = ' dir="rtl" lang="ar"' if arabic else ""
        st.markdown(f'<div class="answer"{direction}>{render_answer_text(res["answer"], res["sources"])}</div>', unsafe_allow_html=True)
        if res.get("answer_original"):
            with st.expander("English original"):
                st.markdown(f'<div class="answer">{render_answer_text(res["answer_original"], res["sources"])}</div>', unsafe_allow_html=True)
    elif arabic:
        st.markdown(
            f'<div class="refusal" dir="rtl" lang="ar"><b>{html.escape(res["answer"])}</b><br>'
            "لم يعثر PolicyPilot على دليل لهذا السؤال في السياسات المفهرسة، لذلك لن يخمّن الإجابة. "
            "جرّب إعادة صياغة السؤال أو تواصل مع فريق الموارد البشرية.</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="refusal"><b>Not covered by your documents.</b><br>'
            "PolicyPilot couldn't find evidence for this in the indexed policies, so it won't guess. "
            "Try rephrasing, or check with the People Team.</div>",
            unsafe_allow_html=True,
        )
    badges = []
    if res["answerable"]:
        n = len(res["citations"])
        badges.append(f'<span class="badge good">✓ Grounded in {n} source{"s" if n != 1 else ""}</span>')
    else:
        badges.append('<span class="badge warn">Refused: insufficient evidence</span>')
    badges.append(f'<span class="badge">Evidence {res["confidence"]:.2f}</span>')
    badges.append(f'<span class="badge">{res["latency_ms"]["total"]:.0f} ms</span>')
    badges.append(f'<span class="badge">{html.escape(res["provider"])} · {html.escape(res["model"])}</span>')
    st.markdown(f'<div class="badges">{"".join(badges)}</div>', unsafe_allow_html=True)
    for warning in res.get("warnings", []):
        st.caption(f"⚠️ {warning}")

    sources = res["citations"] if res["answerable"] and res["citations"] else res["sources"]
    label = "Sources" if res["answerable"] else "Closest passages found"
    if sources:
        with st.expander(f"{label} ({len(sources)})", expanded=res["answerable"]):
            answer = (res.get("answer_original") or res["answer"]) if res["answerable"] else ""
            st.markdown("".join(source_card(s, res["search_query"], answer) for s in sources), unsafe_allow_html=True)
    if res.get("interaction_id"):
        feedback_controls(res["interaction_id"])


def feedback_controls(interaction_id: str):
    sent = st.session_state.setdefault("feedback_sent", {})
    cols = st.columns([1, 6])
    with cols[0]:
        rating = st.feedback("thumbs", key=f"fb-{interaction_id}")
    if rating is None:
        cols[1].caption("Was this answer helpful?")
        return
    helpful = rating == 1
    if sent.get(interaction_id, {}).get("helpful") != helpful:
        try:
            api.feedback(interaction_id, helpful)
            sent[interaction_id] = {"helpful": helpful, "comment": ""}
        except api.APIError as exc:
            cols[1].caption(f"Feedback not saved: {exc}")
            return
    if helpful:
        cols[1].caption("Thanks for the feedback.")
    elif sent[interaction_id]["comment"]:
        cols[1].caption("Thanks. The People Team will see this in Insights.")
    else:
        with cols[1].form(f"fb-form-{interaction_id}", border=False):
            comment = st.text_input("What was wrong?", placeholder="Optional: what was wrong or missing?", label_visibility="collapsed")
            if st.form_submit_button("Send") and comment.strip():
                api.feedback(interaction_id, False, comment)
                sent[interaction_id]["comment"] = comment
                st.rerun()


def conversation_markdown(messages: list[dict]) -> str:
    lines = [f"# PolicyPilot conversation\n\nExported {datetime.now():%Y-%m-%d %H:%M}\n"]
    for m in messages:
        if m["role"] == "user":
            lines.append(f"## Q: {m['content']}\n")
        else:
            res = m["response"]
            lines.append(res["answer"] + "\n")
            for c in res["citations"]:
                loc = f", {c['location']}" if c["location"] else ""
                lines.append(f"- [{c['index']}] {c['title']} ({c['source']}{loc})")
            lines.append("")
    return "\n".join(lines)


# ---------- sidebar ----------
try:
    status = api.health()
except api.APIError as exc:
    st.error(f"{exc}. Start it with `docker compose up` or `make api`.")
    st.stop()

with st.sidebar:
    st.markdown("### 🧭 PolicyPilot")
    st.caption(f"{status['documents']} documents · {status['chunks']} chunks indexed")
    llm_label = "Extractive (no API key)" if status["provider"] == "extractive" else f"{status['provider'].title()} · {status['model']}"
    st.caption(f"Answers: **{llm_label}**  \nEmbeddings: `{status['embedding_model'].split('/')[-1]}`")

    st.divider()
    st.markdown("**Add documents**")
    uploads = st.file_uploader(
        "PDF, Word, Markdown, text or HTML", type=["pdf", "docx", "md", "markdown", "txt", "html", "htm"], accept_multiple_files=True, label_visibility="collapsed"
    )
    if uploads and st.button("Index files", type="primary", use_container_width=True):
        with st.spinner("Reading, chunking and embedding…"):
            try:
                result = api.upload([(f.name, f.getvalue()) for f in uploads])
                for d in result["documents"]:
                    st.toast(f"{d['source']}: {d['status']} ({d['chunks']} chunks)", icon="✅")
                for e in result["errors"]:
                    st.toast(f"{e['source']}: {e['error']}", icon="⚠️")
            except api.APIError as exc:
                st.error(str(exc))
        st.rerun()

    st.divider()
    st.markdown("**Library**")
    for doc in api.documents():
        cols = st.columns([5, 1])
        pages = f"{doc['pages']} pages · " if doc.get("pages") else ""
        cols[0].markdown(f"<div class='doc-row'><b>{html.escape(doc['title'])}</b><br><span class='muted'>{pages}{doc['chunks']} chunks · {html.escape(doc['source'])}</span></div>", unsafe_allow_html=True)
        if cols[1].button("", icon=":material/delete:", key=f"del-{doc['doc_id']}", help=f"Remove {doc['source']}"):
            api.delete(doc["doc_id"])
            st.rerun()

    st.divider()
    with st.expander("Retrieval settings"):
        top_k = st.slider("Passages to retrieve", 1, 10, 5)
        mode = st.radio("Search mode", ["hybrid", "dense"], horizontal=True, help="Hybrid fuses semantic search with BM25 keyword search.")
    if st.session_state.get("messages"):
        st.download_button(
            "Export conversation", conversation_markdown(st.session_state.messages), "policypilot-conversation.md", use_container_width=True
        )
        if st.button("Clear conversation", use_container_width=True):
            st.session_state.messages = []
            st.rerun()

# ---------- main ----------
st.markdown(
    '<div class="pp-hero"><h1>PolicyPilot</h1><p>Ask anything about your company policies. Every answer is quoted from your documents, '
    "with page-level citations, and PolicyPilot says so when the documents don't cover it.</p></div>",
    unsafe_allow_html=True,
)

tab_ask, tab_search, tab_insights, tab_eval = st.tabs(["💬 Ask", "🔎 Explore retrieval", "📈 HR insights", "📊 Evaluation"])

with tab_ask:
    st.session_state.setdefault("messages", [])
    chat_box = st.container()
    question = st.chat_input("Ask about leave, expenses, remote work, security… (English or العربية)")
    question = question or st.session_state.pop("pending", None)
    if not st.session_state.messages and not question:
        chat_box.markdown("**Try one of these:**")
        cols = chat_box.columns(3)
        for i, q in enumerate(SUGGESTIONS):
            if cols[i % 3].button(q, key=f"sugg-{i}", use_container_width=True):
                st.session_state.pending = q
                st.rerun()

    for m in st.session_state.messages:
        with chat_box.chat_message(m["role"], avatar="🧑" if m["role"] == "user" else "🧭"):
            if m["role"] == "user":
                st.markdown(f"<div dir=\"auto\">{html.escape(m['content'])}</div>", unsafe_allow_html=True)
            else:
                render_response(m["response"])

    if question:
        history = [m["content"] for m in st.session_state.messages if m["role"] == "user"][-5:]
        st.session_state.messages.append({"role": "user", "content": question})
        with chat_box.chat_message("user", avatar="🧑"):
            st.markdown(f"<div dir=\"auto\">{html.escape(question)}</div>", unsafe_allow_html=True)
        with chat_box.chat_message("assistant", avatar="🧭"):
            status_line, live = st.empty(), st.empty()
            status_line.caption("Searching your policies…")
            response, partial, sources, rtl = None, "", [], ""
            try:
                for event in api.ask_stream(question, top_k=top_k, mode=mode, history=history or None):
                    if event["type"] == "sources":
                        sources = event["sources"]
                        rtl = ' dir="rtl" lang="ar"' if event.get("language") == "ar" else ""
                        if event["passes_gate"]:
                            action = "Translating the answer" if rtl else "Writing the answer"
                            status_line.caption(f"Found evidence in {len(sources)} passages. {action}…")
                    elif event["type"] == "delta":
                        partial += event["text"]
                        live.markdown(
                            f'<div class="answer"{rtl}>{render_answer_text(partial, sources)}<span class="caret">▍</span></div>',
                            unsafe_allow_html=True,
                        )
                    else:
                        response = event
            except api.APIError as exc:
                st.error(str(exc))
                st.stop()
            status_line.empty()
            live.empty()
            render_response(response)
        st.session_state.messages.append({"role": "assistant", "response": response})

with tab_search:
    st.caption("See exactly what the retriever returns for a query, before any answer is generated.")
    query = st.text_input("Query", placeholder="e.g. mileage rate for using my own car")
    if query:
        results = api.search(query, top_k=10, mode=mode, threshold=-1.0)["results"]
        if not results:
            st.info("No passages indexed yet.")
        else:
            df = pd.DataFrame(
                [{"#": r["index"], "Document": r["title"], "Location": r["location"], "Similarity": r["score"]} for r in results]
            )
            st.dataframe(
                df, hide_index=True, use_container_width=True,
                column_config={"Similarity": st.column_config.ProgressColumn("Similarity", min_value=0.0, max_value=1.0, format="%.3f")},
            )
            st.markdown("".join(source_card(r, query) for r in results[:5]), unsafe_allow_html=True)

with tab_insights:
    head = st.columns([3, 1])
    head[0].caption("What employees are asking, how well it is answered, and which questions the policies don't cover yet.")
    days = head[1].selectbox("Period", [7, 30, 90], index=1, format_func=lambda d: f"Last {d} days", label_visibility="collapsed")
    data = api.insights(days)
    if data is None:
        st.info("Question logging is turned off for this deployment (LOG_QUESTIONS=false).")
    elif not data["totals"]["questions"]:
        st.info("No questions yet. Ask something in the Ask tab and it will show up here.")
    else:
        t = data["totals"]
        m = st.columns(5)
        m[0].metric("Questions asked", t["questions"])
        m[1].metric("Answered", f"{t['answer_rate']:.0%}", help="Share of questions answered from the policies.")
        m[2].metric("Not covered", t["unanswered"], help="Questions the documents had no evidence for.")
        m[3].metric("Rated helpful", "–" if t["helpful_rate"] is None else f"{t['helpful_rate']:.0%}", help=f"{t['rated']} answers rated.")
        m[4].metric("Asked in Arabic", t["arabic_questions"])

        daily = pd.DataFrame(data["daily"])
        daily["Answered"] = daily["questions"] - daily["unanswered"]
        daily["date"] = pd.to_datetime(daily["date"]).dt.strftime("%a %d %b")
        daily = daily.rename(columns={"unanswered": "Not covered"}).melt(
            id_vars="date", value_vars=["Answered", "Not covered"], var_name="outcome", value_name="count"
        )
        st.altair_chart(
            alt.Chart(daily)
            .mark_bar()
            .encode(
                x=alt.X("date:O", title=None, sort=None, axis=alt.Axis(labelAngle=-45, labelOverlap=True)),
                y=alt.Y("count:Q", title="Questions"),
                color=alt.Color("outcome:N", scale=alt.Scale(domain=["Answered", "Not covered"], range=[BLUE, ORANGE]),
                                legend=alt.Legend(orient="top", title=None)),
                tooltip=["date:O", "outcome:N", "count:Q"],
            )
            .properties(height=200),
            use_container_width=True,
        )

        st.markdown("##### Policy gaps")
        st.caption("Questions people asked that the documents could not answer, most frequent first. Each is a candidate for a policy update or FAQ.")
        if data["unanswered"]:
            gaps = pd.DataFrame(data["unanswered"])
            gaps["languages"] = gaps["languages"].map(lambda ls: ", ".join({"en": "English", "ar": "Arabic"}.get(x, x) for x in ls))
            gaps["last_asked"] = pd.to_datetime(gaps["last_asked"]).dt.strftime("%d %b %H:%M")
            st.dataframe(
                gaps[["question", "count", "languages", "last_asked"]],
                hide_index=True,
                use_container_width=True,
                column_config={
                    "question": st.column_config.TextColumn("Question (latest wording)", width="large"),
                    "count": st.column_config.NumberColumn("Times asked"),
                    "languages": "Asked in",
                    "last_asked": "Last asked",
                },
            )
            st.download_button("Download gaps as CSV", gaps.to_csv(index=False).encode("utf-8-sig"), "policy-gaps.csv")
        else:
            st.success("Every question in this period was answered from the policies.")

        left, right = st.columns(2)
        with left:
            st.markdown("##### Most-asked policies")
            if data["topics"]:
                topics = pd.DataFrame(data["topics"])
                st.altair_chart(
                    alt.Chart(topics)
                    .mark_bar(color=BLUE)
                    .encode(
                        x=alt.X("questions:Q", title="Questions answered"),
                        y=alt.Y("topic:N", sort="-x", title=None),
                        tooltip=["topic", "questions", "helpful", "not_helpful"],
                    )
                    .properties(height=max(120, 34 * len(topics))),
                    use_container_width=True,
                )
        with right:
            st.markdown("##### Most-asked sections")
            if data["top_sections"]:
                st.dataframe(
                    pd.DataFrame(data["top_sections"]),
                    hide_index=True,
                    use_container_width=True,
                    column_config={"topic": "Policy", "section": "Section", "questions": st.column_config.NumberColumn("Questions")},
                )

        if data["not_helpful"]:
            st.markdown("##### Answers rated not helpful")
            for item in data["not_helpful"]:
                with st.container(border=True):
                    st.markdown(f"<div dir='auto'><b>{html.escape(item['question'])}</b></div>", unsafe_allow_html=True)
                    if item["comment"]:
                        st.markdown(f"<div dir='auto'>💬 {html.escape(item['comment'])}</div>", unsafe_allow_html=True)
                    st.caption(f"{item['topic'] or 'No source'} · {item['asked_at'][:16].replace('T', ' ')} UTC")

with tab_eval:
    ev = api.evaluation()
    if not ev:
        st.info("No evaluation results yet. Run `make eval` to generate them.")
    else:
        e2e = ev["end_to_end"][0]["summary"]
        best = ev["best_config"]
        best_row = next(
            r for r in ev["retrieval_grid"] if all(r.get(k, "none") == v for k, v in best.items())
        )
        ds = ev["dataset"]
        st.caption(
            f"{ds['questions']} hand-labelled questions ({ds['answerable']} answerable, {ds['unanswerable']} deliberately unanswerable) "
            f"over {ds['documents']} documents · generated {ev['generated_at'][:10]}"
        )
        k = st.columns(5)
        k[0].metric("Recall@5", f"{best_row['recall@5']:.0%}")
        k[1].metric("MRR@10", f"{best_row['mrr@10']:.3f}")
        k[2].metric("Correct refusals", f"{e2e['correct_refusal_rate']:.0%}")
        k[3].metric("Citation accuracy", f"{e2e['citation_accuracy']:.0%}")
        k[4].metric("Fact recall", f"{e2e['fact_recall']:.0%}")
        st.caption(
            f"Selected configuration: `{best['embedding_model'].split('/')[-1]}`, {best['strategy']} chunks of {best['chunk_size']} words "
            f"with {best['overlap']} overlap, {best['mode']} retrieval"
            + ("." if best.get("reranker", "none") == "none" else f", re-ranked by `{best['reranker'].split('/')[-1]}`.")
        )

        grid = pd.DataFrame(ev["retrieval_grid"])
        grid["model"] = grid["embedding_model"].str.split("/").str[-1]
        if "reranker" not in grid:
            grid["reranker"] = "none"
        grid["rerank"] = grid["reranker"].str.split("/").str[-1]
        grid["config"] = grid.apply(
            lambda r: f"{r['model']} · {r['strategy']} · {r['chunk_size']}/{r['overlap']} · {r['mode']}"
            + ("" if r["rerank"] == "none" else f" · rerank: {r['rerank']}"),
            axis=1,
        )
        st.markdown("##### Top retrieval configurations")
        c1, c2 = st.columns(2)
        model_filter = c1.multiselect("Embedding model", sorted(grid["model"].unique()), default=sorted(grid["model"].unique()))
        mode_filter = c2.multiselect("Mode", ["dense", "hybrid"], default=["dense", "hybrid"])
        view = grid[grid["model"].isin(model_filter) & grid["mode"].isin(mode_filter)].sort_values("mrr@10", ascending=False).head(10)
        st.dataframe(
            view[["config", "chunks", "recall@1", "recall@5", "mrr@10"]],
            hide_index=True,
            use_container_width=True,
            column_config={
                "config": st.column_config.TextColumn("Model · chunking · size/overlap · mode", width="large"),
                "chunks": st.column_config.NumberColumn("Chunks"),
                "recall@1": st.column_config.NumberColumn("Recall@1", format="percent"),
                "recall@5": st.column_config.NumberColumn("Recall@5", format="percent"),
                "mrr@10": st.column_config.ProgressColumn("MRR@10", min_value=0.0, max_value=1.0, format="%.3f"),
            },
        )
        with st.expander("Full results table"):
            st.dataframe(
                grid[["model", "strategy", "chunk_size", "overlap", "mode", "rerank", "chunks", "recall@1", "recall@3", "recall@5", "mrr@10"]]
                .sort_values("mrr@10", ascending=False),
                hide_index=True, use_container_width=True,
            )

        st.markdown("##### Choosing the refusal threshold")
        cal = ev["threshold_calibration"]["sentence"]
        sweep = pd.DataFrame(cal["sweep"]).melt(
            id_vars="threshold", value_vars=["answer_rate", "refusal_rate"], var_name="metric", value_name="rate"
        )
        sweep["metric"] = sweep["metric"].map({"answer_rate": "Answerable questions answered", "refusal_rate": "Unanswerable questions refused"})
        colors = alt.Scale(domain=["Answerable questions answered", "Unanswerable questions refused"], range=[BLUE, ORANGE])
        line = (
            alt.Chart(sweep)
            .mark_line(strokeWidth=2)
            .encode(
                x=alt.X("threshold:Q", title="Evidence threshold (best sentence similarity)"),
                y=alt.Y("rate:Q", title=None, axis=alt.Axis(format="%")),
                color=alt.Color("metric:N", scale=colors, legend=alt.Legend(orient="top", title=None)),
                tooltip=[alt.Tooltip("threshold:Q", format=".2f"), "metric:N", alt.Tooltip("rate:Q", format=".0%")],
            )
        )
        rule = alt.Chart(pd.DataFrame({"t": [cal["best"]["threshold"]]})).mark_rule(strokeDash=[4, 4], color="#666666").encode(x="t:Q")
        st.altair_chart((line + rule).properties(height=260), use_container_width=True)
        st.caption(
            f"Dashed line: selected threshold {cal['best']['threshold']:.2f}, balanced accuracy {cal['best']['balanced_accuracy']:.0%}. "
            f"Sentence-level evidence separates answerable from unanswerable questions better than whole-chunk similarity "
            f"(ROC AUC {cal['auc']:.2f} vs {ev['threshold_calibration']['chunk']['auc']:.2f})."
        )

        if ev.get("followups"):
            st.markdown("##### Follow-up questions")
            fu = ev["followups"]
            cols = st.columns(3)
            for col, (label, key) in zip(cols, [("Answer rate", "answer_rate"), ("Recall@5", "recall@5"), ("Fact recall", "fact_recall")]):
                before, after = fu["without_history"][key], fu["with_history"][key]
                col.metric(label, f"{after:.0%}", f"{(after - before) * 100:+.0f} pts with history")
            st.caption(
                f"{len(fu['with_history']['rows'])} two-turn conversations, each second question asked on its own and then with the "
                "first question as context."
            )

        if ev.get("arabic"):
            st.markdown("##### Questions in Arabic")
            ar = ev["arabic"]
            rows = [
                ("English originals", ar["english"]),
                ("Arabic, searched as written", ar["arabic_untranslated"]),
                ("Arabic, translated to English", ar["arabic_single_translation"]),
                (f"Arabic, best of {ar['candidates']} translations", ar["arabic_translation_candidates"]),
            ]
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "setting": label,
                            "recall@5": r["recall@5"],
                            "answer_rate": r["answer_rate"],
                            "refusals": r["correct_refusal_rate"],
                            "fact_recall": r["fact_recall"],
                            "latency": r["latency_ms_p50"],
                        }
                        for label, r in rows
                    ]
                ),
                hide_index=True,
                use_container_width=True,
                column_config={
                    "setting": st.column_config.TextColumn("Setting", width="medium"),
                    "recall@5": st.column_config.NumberColumn("Recall@5", format="percent"),
                    "answer_rate": st.column_config.NumberColumn("Answer rate", format="percent"),
                    "refusals": st.column_config.NumberColumn("Correct refusals", format="percent"),
                    "fact_recall": st.column_config.NumberColumn("Fact recall", format="percent"),
                    "latency": st.column_config.NumberColumn("p50 latency (ms)", format="%.0f"),
                },
            )
            st.caption(
                f"{len(ar['english']['rows'])} Arabic questions about the English policies, each paired with the English question it "
                "translates. Searching in Arabic directly finds almost nothing; translating the question first brings it close to English."
            )
