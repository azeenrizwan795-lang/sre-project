"""Score aggregation, verdict logic, charts and exports (Markdown / JSON / PDF)."""

from __future__ import annotations

import json
from typing import Any, Dict, List

import plotly.graph_objects as go
from fpdf import FPDF  # type: ignore

from utils import prompts


# ---------------------------------------------------------------------------
# Scoring & verdict (computed in code, never by the LLM)
# ---------------------------------------------------------------------------

def compute_overall(scores: Dict[str, Dict[str, Any]], weights: Dict[str, float]) -> float:
    """Weighted average of enabled category scores."""
    total = 0.0
    total_weight = 0.0
    for key, weight in weights.items():
        entry = scores.get(key) or {}
        score = entry.get("score")
        if score is None:
            continue
        total += float(score) * weight
        total_weight += weight
    if total_weight <= 0:
        return 0.0
    return round(total / total_weight, 1)


def compute_verdict(overall: float, critical_count: int) -> str:
    """Verdict computed in code:
    - Major Gaps: overall < 5 or 3+ Critical findings
    - Ready: overall >= 8 and zero Critical findings
    - Needs Refinement: everything else
    """
    if overall < 5.0 or critical_count >= 3:
        return prompts.VERDICT_MAJOR
    if overall >= 8.0 and critical_count == 0:
        return prompts.VERDICT_READY
    return prompts.VERDICT_REFINE


def sort_findings(findings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    order = prompts.SEVERITY_ORDER
    return sorted(findings, key=lambda f: order.get(f.get("severity", "Low"), 99))


def count_by_severity(findings: List[Dict[str, Any]]) -> Dict[str, int]:
    counts = {sev: 0 for sev in prompts.SEVERITY_ORDER}
    for f in findings:
        sev = f.get("severity", "Low")
        counts[sev] = counts.get(sev, 0) + 1
    return counts


# ---------------------------------------------------------------------------
# Plotly charts (dark theme)
# ---------------------------------------------------------------------------

def build_gauge_figure(score: float, verdict: str) -> go.Figure:
    color = prompts.VERDICT_CONFIG.get(verdict, {}).get("color", "#6366F1")
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=score,
            number={"font": {"size": 46, "color": "#E5E7EB"}},
            domain={"x": [0, 1], "y": [0, 1]},
            title={"text": "Overall PRD Score", "font": {"size": 20, "color": "#9CA3AF"}},
            gauge={
                "axis": {"range": [None, 10], "tickcolor": "#9CA3AF"},
                "bar": {"color": color},
                "bgcolor": "#111827",
                "bordercolor": "#1F2937",
                "borderwidth": 1,
                "steps": [
                    {"range": [0, 3], "color": "#7F1D1D"},
                    {"range": [3, 5], "color": "#451A03"},
                    {"range": [5, 7], "color": "#1E293B"},
                    {"range": [7, 10], "color": "#064E3B"},
                ],
                "threshold": {
                    "line": {"color": "#22D3EE", "width": 3},
                    "value": score,
                },
            },
        )
    )
    fig.update_layout(
        paper_bgcolor="#0B0F19",
        plot_bgcolor="#0B0F19",
        font={"color": "#E5E7EB", "family": "Inter, sans-serif"},
        margin={"t": 60, "b": 20, "l": 20, "r": 20},
        height=300,
    )
    return fig


def build_radar_figure(scores: Dict[str, Dict[str, Any]]) -> go.Figure:
    keys = [c["key"] for c in prompts.CATEGORIES]
    values = []
    for k in keys:
        entry = scores.get(k) or {}
        values.append(entry.get("score") if entry.get("score") is not None else 0)
    fig = go.Figure()
    fig.add_trace(
        go.Scatterpolar(
            r=values + [values[0]],
            theta=keys + [keys[0]],
            fill="toself",
            line=dict(color="#6366F1", width=3),
            fillcolor="rgba(99, 102, 241, 0.18)",
            marker=dict(color="#22D3EE", size=6),
        )
    )
    fig.update_layout(
        polar=dict(
            radialaxis=dict(
                range=[0, 10],
                tickcolor="#9CA3AF",
                gridcolor="#1F2937",
                color="#9CA3AF",
                tickfont=dict(size=10),
            ),
            angularaxis=dict(
                tickcolor="#9CA3AF",
                gridcolor="#1F2937",
                color="#E5E7EB",
                tickfont=dict(size=11),
            ),
        ),
        showlegend=False,
        paper_bgcolor="#0B0F19",
        plot_bgcolor="#0B0F19",
        font={"color": "#E5E7EB", "family": "Inter, sans-serif"},
        margin={"t": 40, "b": 40, "l": 40, "r": 40},
        height=420,
    )
    return fig


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------

def _pdf_text(s: Any) -> str:
    return str(s).encode("latin-1", errors="replace").decode("latin-1")


class _PDF(FPDF):
    def header(self):
        self.set_font("Helvetica", "B", 15)
        self.set_text_color(99, 102, 241)
        self.cell(0, 10, _pdf_text("PRD Assessment Report"), new_x="LMARGIN", new_y="NEXT", align="C")
        self.set_draw_color(31, 41, 55)
        self.line(10, 24, 200, 24)
        self.ln(6)

    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(156, 163, 175)
        self.cell(0, 8, _pdf_text(f"Page {self.page_no()}"), align="C")


def to_json(
    result: Dict[str, Any], overall: float, verdict: str, source_name: str = "PRD"
) -> str:
    export = {
        "source": source_name,
        "overall_score": overall,
        "verdict": verdict,
        "critical_count": sum(
            1 for f in (result.get("findings") or []) if f.get("severity") == "Critical"
        ),
        "assessment": result,
    }
    return json.dumps(export, indent=2, ensure_ascii=False)


def to_markdown(
    result: Dict[str, Any], overall: float, verdict: str, source_name: str = "PRD"
) -> str:
    lines: List[str] = []
    lines.append("# PRD Assessment Report")
    lines.append(
        f"\nSource: {source_name}  |  Overall score: {overall}/10  |  Verdict: {verdict}\n"
    )
    lines.append("## Verdict rationale")
    if verdict == prompts.VERDICT_READY:
        lines.append(
            "Overall score >= 8 and no Critical findings. The PRD is ready for engineering handoff."
        )
    elif verdict == prompts.VERDICT_REFINE:
        lines.append(
            "Overall score between 5 and 7.9, or there are fixable Critical findings. "
            "Product refinement is needed before handoff."
        )
    else:
        lines.append(
            "Overall score < 5, or 3+ Critical findings. Major gaps; re-scoping is required."
        )
    lines.append("\n## Category scores")
    for c in prompts.CATEGORIES:
        key = c["key"]
        entry = result.get("scores", {}).get(key, {})
        score = entry.get("score")
        lines.append(
            f"- **{key}**: {score if score is not None else 'skipped'}/10 — {entry.get('rationale','')}"
        )
    lines.append(f"\n## Summary\n{result.get('summary','')}")
    lines.append("\n## Findings")
    for f in sort_findings(result.get("findings", [])):
        lines.append(
            f"\n### {f.get('id','?')} — {f.get('severity','?')} — {f.get('category','?')}\n"
            f"- **Section**: {f.get('section_ref','—')}\n"
            f"- **Feature**: {f.get('feature_ref','—')}\n"
            f"- **Evidence**: {f.get('evidence_quote','—')}\n"
            f"- **Issue**: {f.get('issue','')}\n"
            f"- **Fix**: {f.get('recommended_fix','')}\n"
            f"- **Rewrite**: {f.get('suggested_rewrite','')}"
        )
    lines.append("\n## Feature traceability")
    for t in result.get("feature_traceability", []):
        lines.append(
            f"- **{t.get('feature','')}**: {t.get('pain_point','')} → "
            f"{t.get('business_objective','')} [{t.get('verdict','')}]"
        )
    lines.append("\n## Ambiguous phrases")
    for p in result.get("ambiguous_phrases", []):
        lines.append(
            f"- **{p.get('phrase','')}** ({p.get('location','')}) → {p.get('rewrite','')}"
        )
    lines.append("\n## Conflicts")
    for c in result.get("conflicts", []):
        lines.append(
            f"- {c.get('description','')} (sections: {', '.join(c.get('sections_involved', []))})"
        )
    lines.append("\n## Top priorities")
    for i, p in enumerate(result.get("top_priorities", [])[:5], 1):
        lines.append(f"{i}. {p}")
    return "\n".join(lines)


def to_pdf(
    result: Dict[str, Any], overall: float, verdict: str, source_name: str = "PRD"
) -> bytes:
    pdf = _PDF()
    pdf.add_page()
    epw = pdf.w - pdf.l_margin - pdf.r_margin
    pdf.set_font("Helvetica", size=10)
    pdf.cell(0, 7, _pdf_text(f"Source: {source_name}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 7, _pdf_text(f"Overall score: {overall}/10"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 7, _pdf_text(f"Verdict: {verdict}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, _pdf_text("Category scores:"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=10)
    for c in prompts.CATEGORIES:
        key = c["key"]
        entry = result.get("scores", {}).get(key, {})
        score = entry.get("score")
        pdf.cell(
            0,
            6,
            _pdf_text(f"- {key}: {score if score is not None else 'skipped'}/10"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, _pdf_text("Summary:"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=10)
    pdf.multi_cell(epw, 5, _pdf_text(result.get("summary", "")))
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, _pdf_text("Findings:"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=9)
    for f in sort_findings(result.get("findings", [])):
        pdf.multi_cell(
            epw,
            5,
            _pdf_text(
                f"{f.get('id','?')} [{f.get('severity','?')}] {f.get('category','?')}: "
                f"{f.get('issue','')} | Fix: {f.get('recommended_fix','')} | "
                f"Rewrite: {f.get('suggested_rewrite','')} | Quote: {f.get('evidence_quote','')}"
            ),
        )
    out = pdf.output(dest="S")
    if isinstance(out, str):
        return out.encode("latin-1")
    return bytes(out)