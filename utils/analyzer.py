"""LLM interaction layer: prompt building, OpenRouter calls, JSON validation, retries."""

from __future__ import annotations

import json
import re
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import jsonschema
from openai import APIConnectionError, APIError, APITimeoutError, OpenAI, RateLimitError

from utils import prompts
from utils.document_parser import split_into_sections

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

REPAIR_MAX_ATTEMPTS = 2      # extra attempts with a repair prompt after invalid JSON
TRANSIENT_MAX_ATTEMPTS = 3   # attempts for rate limits / timeouts / network errors
CHUNK_CHAR_LIMIT = 10_000    # analyze long PRDs section by section beyond this size


def build_client(api_key: str) -> OpenAI:
    """Create an OpenAI client pointed at OpenRouter."""
    return OpenAI(
        api_key=api_key,
        base_url=OPENROUTER_BASE_URL,
        default_headers={
            "HTTP-Referer": "https://localhost/prd-analyzer",
            "X-Title": "PRD Assessment Agent",
        },
    )


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n", "", text, count=1)
        if text.endswith("```"):
            text = text[:-3]
    return text.strip()


def _call_llm(client: OpenAI, model: str, system: str, user: str) -> str:
    """Call the chat completion API, retrying transient failures with backoff."""
    last_error: Optional[Exception] = None
    for attempt in range(TRANSIENT_MAX_ATTEMPTS):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=0.2,
                timeout=90,
            )
            content = response.choices[0].message.content or ""
            return content
        except (RateLimitError, APITimeoutError, APIConnectionError) as exc:
            last_error = exc
            if attempt < TRANSIENT_MAX_ATTEMPTS - 1:
                time.sleep(min(2 ** attempt, 8))
        except APIError as exc:
            # 401/403/422 etc. are not transient; fail fast.
            raise
    if last_error is not None:
        raise last_error
    raise RuntimeError("LLM call failed without raising an exception")


def _validate_and_parse(raw: str) -> dict:
    cleaned = _strip_fences(raw)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON: {exc}") from exc
    jsonschema.validate(instance=data, schema=prompts.OUTPUT_SCHEMA)
    return data


def build_user_prompt(
    text: str,
    checks_enabled: List[str],
    focus_note: Optional[str] = None,
) -> str:
    enabled = ", ".join(checks_enabled) if checks_enabled else "all categories"
    category_lines = "\n".join(
        f"- {c['key']} (weight {c['weight']:.0%})" for c in prompts.CATEGORIES
    )
    section_lines = "\n".join(f"- {s}" for s in prompts.SECTIONS_FOR_COMPLETENESS)

    focus = f"\nFocus on this part of the document: {focus_note}\n" if focus_note else ""

    return f"""You are a veteran Product Manager and Requirements Engineer reviewing a PRD before engineering handoff.

{prompts.SYSTEM_PROMPT}

{focus}Task: Assess the PRD text below and return a strict JSON object (no markdown fences, no prose outside the JSON).

Checks to emphasize: {enabled}

Scoring categories — score each 0-10 with a rationale. Anchors: {prompts.SCORING_ANCHORS}
{category_lines}

Required PRD sections (completeness check):
{section_lines}

For every finding include: id (e.g. F1), category (one of the scoring categories above), severity (Critical/High/Medium/Low),
section_ref (exact section name), feature_ref (exact feature name), evidence_quote (quote text verbatim from the PRD),
issue (why it is a problem), recommended_fix (a concrete fix), suggested_rewrite (a ready-to-use rewrite).
If a required section is absent, record that as a finding and quote the closest neighboring text.

Also return:
- sections_detected: which of the required sections above are present (true/false).
- feature_traceability: for each feature, the pain point it solves, the business objective it serves, and a verdict of Aligned / Weak / Orphan (scope creep).
- ambiguous_phrases: vague or unquantified phrases with location and a concrete rewrite.
- conflicts: contradictions between sections, with the sections involved.
- top_priorities: the top 5 most important issues to fix first.

Never invent content that is not in the PRD. If something is absent, say so.

{prompts.JSON_REMINDER}

Schema (draft-07): {json.dumps(prompts.OUTPUT_SCHEMA)}

PRD TEXT:
---
{text}
---
"""


def build_repair_prompt(original_user: str, raw: str, error_msg: str) -> str:
    truncated = (raw or "")[:1500]
    return (
        "Your previous response was not valid JSON or did not conform to the required schema.\n"
        f"Validation error: {error_msg}\n"
        f"Raw response received (truncated):\n{truncated}\n\n"
        "Fix the response and return ONLY valid JSON matching the schema. "
        "No markdown code fences, no prose before or after. Include all required keys:\n"
        "summary, sections_detected, scores, findings, feature_traceability, ambiguous_phrases, conflicts, top_priorities.\n\n"
        + original_user
    )


def analyze_with_llm(client: OpenAI, model: str, system: str, user: str) -> dict:
    """Call the LLM and validate/repair the JSON output (up to 2 repair attempts)."""
    last_error: Optional[Exception] = None
    raw = ""
    for attempt in range(1 + REPAIR_MAX_ATTEMPTS):
        try:
            raw = _call_llm(client, model, system, user)
            return _validate_and_parse(raw)
        except (ValueError, jsonschema.ValidationError) as exc:
            last_error = exc
            if attempt < REPAIR_MAX_ATTEMPTS:
                user = build_repair_prompt(user, raw, str(exc))
                continue
            raise
    assert last_error is not None
    raise last_error


def _merge_chunk_results(
    chunk_results: List[dict], chunk_lens: List[int], weights: Dict[str, float]
) -> dict:
    total_len = float(sum(chunk_lens)) or 1.0
    merged: Dict[str, Any] = {
        "summary": " | ".join(
            r.get("summary", "") for r in chunk_results if r.get("summary")
        ),
        "sections_detected": {},
        "scores": {},
        "findings": [],
        "feature_traceability": [],
        "ambiguous_phrases": [],
        "conflicts": [],
        "top_priorities": [],
    }

    for key in weights:
        weighted = 0.0
        weight_sum = 0.0
        rationales: List[str] = []
        for r, length in zip(chunk_results, chunk_lens):
            entry = (r.get("scores") or {}).get(key)
            if entry and entry.get("score") is not None:
                weighted += float(entry["score"]) * length
                weight_sum += length
                rationales.append(str(entry.get("rationale", "")))
        if weight_sum > 0:
            merged["scores"][key] = {
                "score": round(weighted / weight_sum, 1),
                "rationale": " ; ".join(rationales)[:1200],
            }
        else:
            merged["scores"][key] = {"score": None, "rationale": "No data"}

    detected: Dict[str, bool] = {}
    for r in chunk_results:
        for k, v in (r.get("sections_detected") or {}).items():
            detected[k] = detected.get(k, False) or bool(v)
    merged["sections_detected"] = detected

    findings = []
    for r in chunk_results:
        findings.extend(r.get("findings") or [])
    for i, f in enumerate(findings, 1):
        f["id"] = f"F{i}"
    merged["findings"] = findings

    merged["feature_traceability"] = _dedupe_traceability(
        [t for r in chunk_results for t in (r.get("feature_traceability") or [])]
    )
    merged["ambiguous_phrases"] = [
        p for r in chunk_results for p in (r.get("ambiguous_phrases") or [])
    ]
    merged["conflicts"] = [
        c for r in chunk_results for c in (r.get("conflicts") or [])
    ]
    priorities = []
    for r in chunk_results:
        priorities.extend(r.get("top_priorities") or [])
    seen = set()
    merged["top_priorities"] = [
        p for p in priorities if not (p in seen or seen.add(p))
    ][:10]
    return merged


def _dedupe_traceability(items: List[dict]) -> List[dict]:
    seen = set()
    out = []
    for item in items:
        key = item.get("feature", "")
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _analyze_chunked(
    client: OpenAI,
    model: str,
    system: str,
    checks_enabled: List[str],
    text: str,
    progress_callback: Optional[Callable[[str, int], None]],
) -> dict:
    chunks = split_into_sections(text)
    grouped: List[Tuple[str, str]] = []
    cur_title, cur_parts, cur_len = "Preamble", [], 0
    for title, body in chunks:
        if cur_len + len(body) > CHUNK_CHAR_LIMIT and cur_parts:
            grouped.append((cur_title, "\n".join(cur_parts)))
            cur_title, cur_parts, cur_len = title, [body], len(body)
        else:
            cur_parts.append(body)
            cur_len += len(body)
    if cur_parts:
        grouped.append((cur_title, "\n".join(cur_parts)))

    results = []
    lengths = []
    for idx, (title, body) in enumerate(grouped, 1):
        if progress_callback:
            progress_callback(f"Analyzing section {idx}/{len(grouped)}: {title}", idx)
        user = build_user_prompt(
            body,
            checks_enabled,
            focus_note=(
                f"Section '{title}' of a longer PRD — only assess content present here."
            ),
        )
        results.append(analyze_with_llm(client, model, system, user))
        lengths.append(len(body))
    return _merge_chunk_results(results, lengths, prompts.WEIGHTS)


def analyze(
    text: str,
    api_key: str,
    model: str,
    checks_enabled: List[str],
    progress_callback: Optional[Callable[[str, int], None]] = None,
) -> dict:
    """Run the full PRD assessment on *text* and return the parsed JSON result."""
    if not text or not text.strip():
        raise ValueError("PRD text is empty.")
    if not api_key:
        raise ValueError("Missing OpenRouter API key.")
    if not model:
        raise ValueError("Missing model name.")

    client = build_client(api_key)
    system = prompts.SYSTEM_PROMPT
    user = build_user_prompt(text, checks_enabled)

    if progress_callback:
        progress_callback("Validating input…", 0)

    if len(text) > CHUNK_CHAR_LIMIT:
        if progress_callback:
            progress_callback("Long PRD detected — splitting into sections…", 0)
        return _analyze_chunked(client, model, system, checks_enabled, text, progress_callback)

    if progress_callback:
        progress_callback("Calling LLM…", 0)
    return analyze_with_llm(client, model, system, user)