"""PRD Assessment Agent — Streamlit frontend."""
from __future__ import annotations

import os
import traceback

import streamlit as st
from dotenv import load_dotenv

from utils import prompts
from utils.analyzer import analyze
from utils.document_parser import looks_like_prd, parse_uploaded_file
from utils.report import (
    build_gauge_figure,
    build_radar_figure,
    compute_overall,
    compute_verdict,
    sort_findings,
    to_json,
    to_markdown,
    to_pdf,
)

load_dotenv()

st.set_page_config(
    page_title="PRD Assessment Agent",
    page_icon="📋",
    layout="wide",
    initial_sidebar_state="expanded",
)

_CSS = """
<style>
.stApp { background-color: #0B0F19 !important; color: #E5E7EB !important; }
section[data-testid="stSidebar"] { background-color: #0B0F19 !important; }
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5,
.stApp p, .stApp span, .stApp div, .stApp label, .stApp li { color: #E5E7EB !important; }
#MainMenu, footer, .stDeployButton { visibility: hidden !important; }
.stTabs [data-baseweb="tab-list"] { background: transparent !important; gap: 6px !important; }
.stTabs [data-baseweb="tab"] {
    background: #111827 !important; color: #9CA3AF !important;
    border: 1px solid #1F2937 !important; border-radius: 10px 10px 0 0 !important;
    border-bottom: none !important;
}
.stTabs [aria-selected="true"] {
    background: #161E2E !important; color: #E5E7EB !important;
    border-bottom: 2px solid #6366F1 !important;
}
.stTextInput > div > div > input {
    background: #111827 !important; color: #E5E7EB !important;
    border: 1px solid #1F2937 !important; border-radius: 8px !important;
}
.stTextArea textarea {
    background: #111827 !important; color: #E5E7EB !important;
    border: 1px solid #1F2937 !important; border-radius: 8px !important;
}
.stSelectbox > div > div {
    background: #111827 !important; color: #E5E7EB !important;
    border: 1px solid #1F2937 !important;
}
.stFileUploader {
    background: #111827 !important; border: 1px dashed #1F2937 !important;
    border-radius: 10px !important; padding: 1rem !important;
}
.stFileUploader > section { background: transparent !important; }
.stCheckbox > label { color: #E5E7EB !important; }
.stExpander { background: #111827 !important; border: 1px solid #1F2937 !important;
    border-radius: 10px !important; margin-bottom: .75rem !important; }
.stExpander > details > summary {
    background: #161E2E !important; color: #E5E7EB !important; border-radius: 8px !important;
}
.stDataFrame { background: #111827 !important; }
.stDataFrame [data-testid="stTable"], .stTable { background: #111827 !important; }
table { color: #E5E7EB; width: 100%; border-collapse: collapse; }
th { background: #161E2E !important; color: #E5E7EB !important; border: 1px solid #1F2937 !important;
    padding: .5rem .75rem; text-align: left; }
td { background: #111827 !important; color: #E5E7EB !important; border: 1px solid #1F2937 !important;
    padding: .5rem .75rem; }
.stButton > button {
    background: #161E2E !important; color: #E5E7EB !important;
    border: 1px solid #1F2937 !important; border-radius: 8px !important;
    font-weight: 600 !important;
}
.stButton > button:hover { border-color: #6366F1 !important; }
.cta .stButton > button {
    background: linear-gradient(135deg, #6366F1, #22D3EE) !important;
    color: #0B0F19 !important; border: none !important; font-weight: 800 !important;
}
.cta .stButton > button:hover { filter: brightness(1.05) !important; }
.badge {
    display: inline-block; padding: .15rem .6rem; border-radius: 999px;
    font-size: .75rem; font-weight: 700; color: #0B0F19;
}
.badge-Critical { background: #EF4444; }
.badge-High { background: #F97316; }
.badge-Medium { background: #EAB308; }
.badge-Low { background: #22C55E; }
.v-Aligned { background: #22C55E; color: #0B0F19; }
.v-Weak { background: #EAB308; color: #0B0F19; }
.v-Orphan { background: #EF4444; color: #fff; }
.verdict-banner {
    border-radius: 14px; padding: 1.5rem 1.25rem; margin: 1rem 0;
    display: flex; flex-direction: column; gap: .75rem; border: 1px solid #1F2937;
}
.verdict-ready { background: linear-gradient(135deg, rgba(34,197,94,.12), rgba(16,185,129,.12)); border-left: 6px solid #22C55E; }
.verdict-refine { background: linear-gradient(135deg, rgba(234,179,8,.12), rgba(245,158,11,.12)); border-left: 6px solid #EAB308; }
.verdict-major { background: linear-gradient(135deg, rgba(239,68,68,.14), rgba(239,68,68,.22)); border-left: 6px solid #EF4444; }
.verdict-chip { font-weight: 800; padding: .35rem .9rem; border-radius: 999px; font-size: 1.1rem; display: inline-block; }
.chip-ready { background: #22C55E; color: #0B0F19; }
.chip-refine { background: #EAB308; color: #0B0F19; }
.chip-major { background: #EF4444; color: #fff; }
.score-big { font-size: 2.75rem; font-weight: 900; color: #E5E7EB; }
.section-note { color: #9CA3AF; font-size: .9rem; }
.finding-card { background: #111827; border: 1px solid #1F2937; border-radius: 12px;
    padding: 1rem 1.25rem; margin: .75rem 0; }
.finding-head { display: flex; gap: .5rem; align-items: center; margin-bottom: .5rem; flex-wrap: wrap; }
.finding-id { font-weight: 800; color: #22D3EE; }
.finding-meta { color: #9CA3AF; font-size: .9rem; margin-bottom: .5rem; }
.finding-quote {
    background: #161E2E; border-left: 3px solid #1F2937; padding: .6rem .9rem;
    margin: .5rem 0; font-style: italic; color: #CBD5E1; border-radius: 0 8px 8px 0;
}
.finding-body strong { color: #E5E7EB; }
.score-card { background: #111827; border: 1px solid #1F2937; border-radius: 10px;
    padding: .9rem 1rem; margin-bottom: .6rem; }
.score-card-name { font-weight: 700; color: #9CA3AF; font-size: .85rem;
    text-transform: uppercase; letter-spacing: .04em; }
.score-card-value { font-size: 1.6rem; font-weight: 800; color: #E5E7EB; }
.score-card-meta { color: #9CA3AF; font-size: .85rem; margin-top: .25rem; }
.check-row { display: flex; align-items: center; gap: .6rem; padding: .45rem 0;
    border-bottom: 1px solid #1F2937; color: #E5E7EB; }
.check-icon { font-size: 1.1rem; }
.missing { color: #9CA3AF; margin-left: auto; font-size: .9rem; }
.priority-panel { background: #111827; border: 1px solid #1F2937; border-radius: 12px;
    padding: 1rem 1.25rem; margin-top: 1rem; }
.priority-item { padding: .5rem 0; border-bottom: 1px solid #1F2937;
    display: flex; justify-content: space-between; }
.app-header { padding: 1.5rem 0 1rem 0; }
.app-title { font-size: 2rem; font-weight: 800; letter-spacing: -.02em;
    background: linear-gradient(to right, #6366F1, #22D3EE);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent; display: inline-block; }
.app-tagline { color: #9CA3AF; margin-top: .25rem; font-size: 1rem; }
hr { border: none; border-top: 1px solid #1F2937; margin: 1.25rem 0; }
</style>
"""

st.markdown(f"<style>{_CSS}</style>", unsafe_allow_html=True)


def _init_state() -> None:
    defaults = {
        "pa_input_text": "",
        "pa_input_name": "",
        "pa_result": None,
        "pa_error": None,
        "pa_api_key": os.getenv("OPENROUTER_API_KEY", ""),
        "pa_model": os.getenv("OPENROUTER_MODEL", "nvidia/nemotron-3.5-lightning:free"),
        "pa_paste_text": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


_init_state()

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("## ⚙️ Configuration")
    st.session_state.pa_api_key = st.text_input(
        "OpenRouter API Key",
        value=st.session_state.pa_api_key,
        type="password",
        help="Get a free key at https://openrouter.ai/keys",
    )
    st.session_state.pa_model = st.text_input(
        "Model",
        value=st.session_state.pa_model,
        help="e.g. openai/gpt-4o-mini, anthropic/claude-3.5-sonnet",
    )
    st.markdown("## 🔍 Analysis checks")
    checks = {}
    for chk in prompts.ANALYSIS_CHECKS:
        checks[chk["key"]] = st.checkbox(
            chk["label"], value=chk["default"], key=f"cfg_{chk['key']}"
        )
    st.markdown("---")
    col_s1, col_s2 = st.columns(2)
    with col_s1:
        if st.button("📄 Load sample PRD", use_container_width=True, key="btn_load_sample"):
            base = os.path.dirname(os.path.abspath(__file__))
            with open(os.path.join(base, "samples", "flawed_prd.md"), "r", encoding="utf-8") as f:
                st.session_state.pa_paste_text = f.read()
            st.session_state.pa_result = None
            st.session_state.pa_error = None
            st.rerun()
    with col_s2:
        if st.button("🗑️ Clear", use_container_width=True, key="btn_clear"):
            st.session_state.pa_paste_text = ""
            st.session_state.pa_result = None
            st.session_state.pa_error = None
            st.rerun()

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="app-header">'
    '<span class="app-title">PRD Assessment Agent</span>'
    '<p class="app-tagline">LLM-powered verification &amp; validation of Product Requirements Documents before engineering handoff.</p>'
    "</div>",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Input tabs
# ---------------------------------------------------------------------------
tab_upload, tab_paste = st.tabs(["📤 Upload file", "📝 Paste text"])
uploaded_text = ""
uploaded_name = ""
with tab_upload:
    uploaded = st.file_uploader(
        "Upload a PRD", type=["pdf", "docx", "txt", "md"],
        accept_multiple_files=False, key="pa_uploader",
    )
    if uploaded is not None:
        parsed = parse_uploaded_file(uploaded)
        if parsed.error:
            st.error(parsed.error)
        elif parsed.scanned:
            st.error(
                "Scanned PDF detected: no extractable text. "
                "Please upload a text-based PDF or paste the content instead."
            )
        else:
            uploaded_text = parsed.text
            uploaded_name = uploaded.name
            st.success(f"Parsed {uploaded.name} ({len(parsed.text)} characters).")
            is_prd, hits = looks_like_prd(parsed.text)
            if not is_prd:
                st.warning(
                    "This does not look like a PRD (few requirement keywords found). "
                    "Analysis will still run but results may be less relevant."
                )
with tab_paste:
    st.text_area(
        "Paste your PRD text here",
        height=320,
        key="pa_paste_text",
        placeholder="Paste PRD content...",
    )

# Uploaded file takes precedence over pasted text; fall back to paste text only
# when no file is currently uploaded.
active_text = uploaded_text or st.session_state.pa_paste_text
active_name = uploaded_name or ("Pasted text" if st.session_state.pa_paste_text else "")

# ---------------------------------------------------------------------------
# Analyze action
# ---------------------------------------------------------------------------
st.markdown('<div class="cta">', unsafe_allow_html=True)
analyze_clicked = st.button("🔍 Analyze PRD", use_container_width=True, type="primary", key="btn_analyze")
st.markdown('</div>', unsafe_allow_html=True)

if analyze_clicked:
    if not active_text or len(active_text.strip()) < 20:
        st.error("Please provide a PRD with at least 20 characters.")
    elif not st.session_state.pa_api_key:
        st.error("OpenRouter API key is required (set it in the sidebar or in .env).")
    elif not st.session_state.pa_model:
        st.error("Model name is required.")
    else:
        enabled = [k for k, v in checks.items() if v]
        st.session_state.pa_input_text = active_text
        st.session_state.pa_input_name = active_name
        st.session_state.pa_error = None
        status = st.status("Analyzing PRD…", expanded=True)
        try:

            def on_progress(msg: str, step: int = 0) -> None:
                status.update(label=msg)

            result = analyze(
                active_text,
                st.session_state.pa_api_key,
                st.session_state.pa_model,
                enabled,
                progress_callback=on_progress,
            )
            st.session_state.pa_result = result
            status.update(label="Analysis complete", state="complete")
        except Exception as exc:
            st.session_state.pa_error = "".join(
                traceback.format_exception_only(type(exc), exc)
            ).strip()
            status.update(label="Analysis failed", state="error")
        st.rerun()


# ---------------------------------------------------------------------------
# Results rendering
# ---------------------------------------------------------------------------

def _verdict_css(verdict: str) -> str:
    return prompts.VERDICT_CSS_KEY.get(verdict, "refine")


if st.session_state.pa_error:
    st.error(st.session_state.pa_error)


def render_results(result: dict) -> None:
    scores = result.get("scores", {})
    findings = sort_findings(result.get("findings", []))
    overall = compute_overall(scores, prompts.WEIGHTS)
    critical_count = sum(1 for f in findings if f.get("severity") == "Critical")
    verdict = compute_verdict(overall, critical_count)
    vcss = _verdict_css(verdict)

    st.markdown('<div class="results">', unsafe_allow_html=True)

    c1, c2 = st.columns([1.5, 1])
    with c1:
        st.markdown(
            f'''
            <div class="verdict-banner verdict-{vcss}">
              <div style="display:flex; align-items:center; gap:1rem; flex-wrap:wrap;">
                <span class="verdict-chip chip-{vcss}">{verdict}</span>
                <div style="margin-left:auto;">
                  <div style="font-size:.85rem; color:#9CA3AF;">Overall score</div>
                  <div class="score-big">{overall} / 10</div>
                </div>
              </div>
              <div class="section-note">
                {critical_count} Critical finding{"s" if critical_count != 1 else ""} ·
                {len(findings)} total finding{"s" if len(findings) != 1 else ""}
              </div>
            </div>
            ''',
            unsafe_allow_html=True,
        )
        st.markdown('<div class="priority-panel">', unsafe_allow_html=True)
        st.markdown("### 🚦 Top priorities")
        for i, p in enumerate(result.get("top_priorities", [])[:5], 1):
            st.markdown(
                f'<div class="priority-item"><span style="color:#6366F1;font-weight:800">{i}.</span>'
                f'<span style="color:#E5E7EB">{p}</span></div>',
                unsafe_allow_html=True,
            )
        st.markdown("</div>", unsafe_allow_html=True)
    with c2:
        st.plotly_chart(build_gauge_figure(overall, verdict), use_container_width=True)

    rcol1, rcol2 = st.columns([1, 1.4])
    with rcol1:
        st.plotly_chart(build_radar_figure(scores), use_container_width=True)
    with rcol2:
        st.markdown("### Category scores")
        for cat in prompts.CATEGORIES:
            key = cat["key"]
            entry = scores.get(key) or {}
            score = entry.get("score")
            weight = cat["weight"]
            rationale = entry.get("rationale", "")
            if score is None:
                st.markdown(
                    f'<div class="score-card">'
                    f'<div class="score-card-name">{key}</div>'
                    f'<div class="score-card-value">—</div>'
                    f'<div class="score-card-meta">Skipped · weight {weight:.0%}</div>'
                    f"</div>",
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f'<div class="score-card">'
                    f'<div class="score-card-name">{key}</div>'
                    f'<div class="score-card-value">{score}/10</div>'
                    f'<div class="score-card-meta">{rationale}</div>'
                    f"</div>",
                    unsafe_allow_html=True,
                )

    t_complete, t_consistency, t_ambiguity, t_value, t_findings = st.tabs([
        "✅ Completeness", "⚖️ Consistency", "⚠️ Ambiguity", "🎯 Value Alignment", "📋 All Findings",
    ])

    with t_complete:
        st.markdown("### Section completeness")
        detected = result.get("sections_detected", {})
        for section in prompts.SECTIONS_FOR_COMPLETENESS:
            ok = bool(detected.get(section))
            icon = "✅" if ok else "❌"
            note = "" if ok else '<span class="missing">— not detected</span>'
            st.markdown(
                f'<div class="check-row"><span class="check-icon">{icon}</span>'
                f'<span>{section}</span>{note}</div>',
                unsafe_allow_html=True,
            )
        if result.get("summary"):
            st.markdown("### Summary")
            st.write(result["summary"])

    with t_consistency:
        st.markdown("### Consistency & conflicts")
        conflicts = result.get("conflicts", [])
        if conflicts:
            for c in conflicts:
                st.markdown(
                    '<div class="finding-card"><div class="finding-body">'
                    f'<strong>Conflict:</strong> {c.get("description","")}<br>'
                    f'<span class="section-note">Sections: {", ".join(c.get("sections_involved", []))}</span>'
                    '</div></div>',
                    unsafe_allow_html=True,
                )
        else:
            st.info("No cross-section conflicts detected.")

    with t_ambiguity:
        st.markdown("### Ambiguity & scope audit")
        phrases = result.get("ambiguous_phrases", [])
        if phrases:
            for item in phrases:
                st.markdown(
                    '<div class="finding-card"><div class="finding-body">'
                    f'<div class="finding-quote">Original: {item.get("phrase","")}</div>'
                    f'<div class="section-note">Location: {item.get("location","")}</div>'
                    f'<div><strong>Suggested rewrite:</strong> {item.get("rewrite","")}</div>'
                    '</div></div>',
                    unsafe_allow_html=True,
                )
        else:
            st.info("No ambiguous phrases detected.")

    with t_value:
        st.markdown("### Feature → pain point → business objective traceability")
        trace = result.get("feature_traceability", [])
        if trace:
            st.markdown(
                '<table class="trace-table"><thead><tr>'
                '<th>Feature</th><th>Pain point</th><th>Business objective</th><th>Verdict</th>'
                '</tr></thead><tbody>',
                unsafe_allow_html=True,
            )
            for item in trace:
                verdict_v = item.get("verdict", "Weak")
                vclass = (
                    "v-Aligned" if verdict_v == "Aligned"
                    else "v-Weak" if verdict_v == "Weak" else "v-Orphan"
                )
                st.markdown(
                    f'<tr><td>{item.get("feature","")}</td>'
                    f'<td>{item.get("pain_point","")}</td>'
                    f'<td>{item.get("business_objective","")}</td>'
                    f'<td><span class="badge {vclass}">{verdict_v}</span></td></tr>',
                    unsafe_allow_html=True,
                )
            st.markdown("</tbody></table>", unsafe_allow_html=True)
        else:
            st.info("No traceability data returned.")

    with t_findings:
        st.markdown("### All findings")
        sevs = st.multiselect(
            "Filter by severity", ["Critical", "High", "Medium", "Low"],
            default=["Critical", "High", "Medium", "Low"], key="flt_sev",
        )
        cats = st.multiselect(
            "Filter by category", [c["key"] for c in prompts.CATEGORIES],
            default=[c["key"] for c in prompts.CATEGORIES], key="flt_cat",
        )
        filtered = [
            f for f in findings
            if f.get("severity") in sevs and f.get("category") in cats
        ]
        st.caption(f"{len(filtered)} finding(s) shown")
        if not filtered:
            st.info("No findings match the filters.")
        for f in filtered:
            sev = f.get("severity", "Low")
            with st.expander(
                f"{f.get('id','?')} · {sev} · {f.get('category','')}", expanded=False
            ):
                st.markdown('<div class="finding-card-inner">', unsafe_allow_html=True)
                st.markdown(
                    f'<div class="finding-head">'
                    f'<span class="badge badge-{sev}">{sev}</span>'
                    f'<span class="finding-id">{f.get("id","")}</span></div>',
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f'<div class="finding-meta"><strong>Section:</strong> '
                    f'{f.get("section_ref","—")} &nbsp;|&nbsp; <strong>Feature:</strong> '
                    f'{f.get("feature_ref","—")}</div>',
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f'<div class="finding-quote">{f.get("evidence_quote","—")}</div>',
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f'<div class="finding-body"><strong>Issue:</strong> {f.get("issue","")}</div>',
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f'<div class="finding-body"><strong>Recommended fix:</strong> {f.get("recommended_fix","")}</div>',
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f'<div class="finding-body"><strong>Suggested rewrite:</strong> {f.get("suggested_rewrite","")}</div>',
                    unsafe_allow_html=True,
                )
                st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<hr/>', unsafe_allow_html=True)
    dcol1, dcol2, dcol3 = st.columns(3)
    report_md = to_markdown(result, overall, verdict, st.session_state.pa_input_name)
    report_json = to_json(result, overall, verdict, st.session_state.pa_input_name)
    report_pdf = to_pdf(result, overall, verdict, st.session_state.pa_input_name)
    with dcol1:
        st.download_button(
            "⬇️ Markdown report", data=report_md,
            file_name="prd_assessment_report.md", mime="text/markdown",
            use_container_width=True,
        )
    with dcol2:
        st.download_button(
            "⬇️ JSON", data=report_json,
            file_name="prd_assessment_report.json", mime="application/json",
            use_container_width=True,
        )
    with dcol3:
        st.download_button(
            "⬇️ PDF", data=report_pdf,
            file_name="prd_assessment_report.pdf", mime="application/pdf",
            use_container_width=True,
        )
    st.markdown('</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Render results if available
# ---------------------------------------------------------------------------
if st.session_state.pa_result:
    render_results(st.session_state.pa_result)