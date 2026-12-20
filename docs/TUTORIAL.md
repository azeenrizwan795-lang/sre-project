# PRD Assessment Agent — Tutorial

**Audience:** BSSE students (no prior LLM-app experience required).
**Goal:** Understand what this agent does, how it is built, and how to test and improve it.

---

## 1. Agent persona / role

The agent is prompted with a strict system prompt (`utils/prompts.py`, `SYSTEM_PROMPT`):

> "You are a veteran Product Manager and Requirements Engineer who reviews PRDs before engineering handoff. You are rigorous, specific and constructive. Never give generic feedback: every finding must quote or cite the exact section/feature, explain why it is a problem, and give a concrete fix or rewrite. Never invent content that is not in the PRD. If a section is absent, say so."

**Design principles baked into the persona:**
- **Evidence-based:** every finding quotes the PRD (`evidence_quote`) and names the section/feature.
- **Actionable:** every finding carries a `recommended_fix` and a `suggested_rewrite`.
- **Honest about gaps:** absent sections are flagged rather than hallucinated.
- **No invention:** nothing in the output may be made up.

## 2. Validation vs. verification rules

The agent evaluates both directions:

| | Question the agent asks | Example check in this app |
|---|---|---|
| **Verification** — "Is the PRD built right?" (internal quality) | Is the document complete, consistent, unambiguous, and testable? | Completeness (9 required sections), Consistency & conflicts, Clarity & ambiguity, Acceptance Criteria quality |
| **Validation** — "Is it the right product?" (external quality) | Does the PRD describe a product worth building for real customers? | Problem clarity, Value/business alignment, Customer alignment, Feature traceability (orphan / scope-creep detection) |

A PRD can be perfectly *verified* (complete, consistent) yet fail *validation* (nobody wants it). The agent scores both and combines them into one verdict.

## 3. Scoring rubric

Eight categories, each scored 0–10 with explicit anchors:

- **0–3:** Missing / critical failure
- **4–6:** Partial
- **7–8:** Good
- **9–10:** Excellent

| Category | Weight | What it measures |
|---|---|---|
| Completeness | 15% | All 9 required sections present (Problem Statement … Rollout Plan) |
| Consistency | 15% | No contradictions across sections |
| Clarity & Ambiguity | 15% | No vague terms; every ambiguity has a rewrite |
| Acceptance Criteria Quality | 10% | User stories have testable acceptance criteria |
| Metric Measurability | 10% | KPIs have baseline, target, timeframe; no vanity metrics |
| Problem Clarity | 15% | Problem stated before solution; no solution-first bias |
| Value / Business Alignment | 10% | Every feature maps to a business objective |
| Customer Alignment | 10% | Every persona has matching user stories; clear segments |

**Overall score** = weighted average (weights in `utils/prompts.py` `WEIGHTS`, sum to 1.0). Disabled checks in the UI are excluded from the average.

**Verdict (computed in Python, never by the LLM — `utils/report.py`):**
- `Ready for Engineering Handoff` — overall >= 8 AND zero Critical findings
- `Needs Product Refinement` — overall 5–7.9, or any fixable Critical finding
- `Major Gaps / Re-scope Required` — overall < 5 OR 3+ Critical findings

## 4. Output template (strict JSON)

The LLM returns one JSON object matching the schema in `utils/prompts.py` (`OUTPUT_SCHEMA`):

```json
{
  "summary": "one-paragraph assessment",
  "sections_detected": { "Problem Statement": true, "Out-of-Scope": false, ... },
  "scores": { "Completeness": { "score": 6, "rationale": "..." }, ... },
  "findings": [
    { "id": "F1", "category": "Completeness", "severity": "Critical",
      "section_ref": "Out-of-Scope", "feature_ref": "—",
      "evidence_quote": "...", "issue": "...",
      "recommended_fix": "...", "suggested_rewrite": "..." }
  ],
  "feature_traceability": [
    { "feature": "...", "pain_point": "...", "business_objective": "...",
      "verdict": "Aligned | Weak | Orphan (scope creep)" }
  ],
  "ambiguous_phrases": [
    { "phrase": "seamless", "location": "§1 Problem Statement",
      "rewrite": "concrete rewrite..." }
  ],
  "conflicts": [
    { "description": "...", "sections_involved": ["Rollout Plan", "Functional Scope"] }
  ],
  "top_priorities": ["...", "..."]
}
```

Invalid JSON is repaired automatically: up to **2** repair-prompt retries showing the validation error and the truncated raw response.

## 5. Edge-case handling

| Edge case | Handling |
|---|---|
| Empty / too-short input | Error: "at least 20 characters" |
| Scanned / image-only PDF | Near-zero extracted text → clear error message |
| Very long PRD | Split by section headers into chunks; analyzed per chunk, then merged |
| Non-PRD document | Keyword heuristic → warning, analysis still allowed |
| Missing API key | Sidebar error; analysis blocked until key present |
| API timeout / rate limit | Exponential backoff + retry (3 attempts) |
| Malformed JSON | Up to 2 repair-prompt retries; then error surfaced |
| Non-English text | LLM analyzes as-is; schema stays in English |

## 6. How the LLM is wired

`utils/analyzer.py`:
1. `build_client()` creates an OpenAI SDK client with `base_url = https://openrouter.ai/api/v1` and the API key from `.env` / sidebar.
2. `build_user_prompt()` assembles persona, rubric anchors, required sections, schema reminder, and PRD text.
3. `analyze_with_llm()` calls the model, strips markdown fences, parses JSON, validates with `jsonschema`, and retries with a repair prompt on failure (max 2).
4. `_call_llm()` retries transient errors (`RateLimitError`, `APITimeoutError`, `APIConnectionError`) with backoff.
5. `analyze()` handles long PRDs via `split_into_sections()` + `_analyze_chunked()` + `_merge_chunk_results()`.

Change the model via `OPENROUTER_MODEL` in `.env` or the sidebar text field (any OpenRouter model id, e.g. `anthropic/claude-3.5-sonnet`, `google/gemini-2.5-flash`).

## 7. UI

Streamlit (`app.py`) with a custom dark theme:
- Palette: bg `#0B0F19`, cards `#111827`/`#161E2E`, borders `#1F2937`, text `#E5E7EB`, accent gradient indigo `#6366F1` → cyan `#22D3EE`.
- Severity colors: Critical `#EF4444`, High `#F97316`, Medium `#EAB308`, Low `#22C55E`.
- Theme via `.streamlit/config.toml` (`base="dark"`) plus CSS injected with `st.markdown(unsafe_allow_html=True)`.
- Sidebar: API key, model, analysis checks, Load sample PRD, Clear. Main: Upload / Paste tabs, gradient Analyze button, progress spinner, results page (verdict banner + gauge, radar chart + score cards, 5 tabs, expandable finding cards with severity filters, top-5 priorities, Markdown/JSON/PDF downloads).

## 8. Testing & Iteration Log

Test the agent on `samples/flawed_prd.md`. The sample contains **7 planted flaws**. For each iteration, record whether the agent caught the flaw (the finding must quote the PRD and propose a concrete rewrite to count) and what you changed in the prompt.

| Iteration | Planted flaw | Did the agent catch it? | What I changed in the prompt |
|---|---|---|---|
| 1 | Scope creep: crypto wallet, social feed, in-app games, AI recipes, 12 languages — unrelated to grocery delivery | ☐ Yes / ☐ No | |
| 2 | Vanity metrics: total downloads, page views per session, registered users (no baseline / target / timeframe) | ☐ Yes / ☐ No | |
| 3 | Vague user stories with no acceptance criteria ("seamless checkout", "intuitive browse") | ☐ Yes / ☐ No | |
| 4 | Missing Out-of-Scope section | ☐ Yes / ☐ No | |
| 5 | MVP timeline conflict: 4-week MVP vs. 8+ complex features (AI, 12 languages, games) | ☐ Yes / ☐ No | |
| 6 | Orphan persona: Margaret (72, non tech-savvy) has no matching user stories | ☐ Yes / ☐ No | |
| 7 | Vague wording: "seamless", "intuitive", "fast", "user-friendly" | ☐ Yes / ☐ No | |

**Suggested workflow per iteration:**
1. Run the agent on the flawed PRD.
2. Check the All Findings, Completeness, and Ambiguity tabs.
3. Tick "Yes" only if a finding quotes the PRD and proposes a concrete rewrite.
4. If a flaw was missed, tighten `SYSTEM_PROMPT` or `build_user_prompt()` in `utils/analyzer.py` (add an explicit instruction for that flaw), re-run, and log the change.
5. Repeat until all 7 are caught, then run a clean PRD to confirm the agent does not over-flag.

## Optional: 3–5 minute demo video outline

| Timestamp | Segment | What to show |
|---|---|---|
| 0:00–0:45 | Setup | Create `.env`, add OpenRouter key, `pip install -r requirements.txt`, `streamlit run app.py` |
| 0:45–1:30 | Test run | Click "Load sample PRD", pick a model, click Analyze PRD, watch the progress steps |
| 1:30–2:30 | Key findings | Verdict banner, overall score, radar chart; then All Findings / Completeness / Ambiguity tabs showing planted flaws caught with quotes and rewrites |
| 2:30–3:15 | Repeatability | Switch model or toggle a check, re-run, confirm the verdict is stable; download Markdown/JSON/PDF reports |
| 3:15–end | Wrap-up | Point to `utils/prompts.py` and the iteration log above for how to improve the agent |
