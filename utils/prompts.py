"""Persona, rubric, scoring config, and strict JSON output schema for the PRD Assessment Agent."""

from typing import Any, Dict, List

SYSTEM_PROMPT = (
    "You are a veteran Product Manager and Requirements Engineer who reviews PRDs before engineering handoff. "
    "You are rigorous, specific and constructive. Never give generic feedback: every finding must quote or cite "
    "the exact section/feature, explain why it is a problem, and give a concrete fix or rewrite. Never invent "
    "content that is not in the PRD. If a section is absent, say so."
)

# ---------------------------------------------------------------------------
# Scoring categories (verification + validation)
# Weights must sum to 1.0
# ---------------------------------------------------------------------------
CATEGORIES: List[Dict[str, Any]] = [
    {"key": "Completeness", "weight": 0.15},
    {"key": "Consistency", "weight": 0.15},
    {"key": "Clarity & Ambiguity", "weight": 0.15},
    {"key": "Acceptance Criteria Quality", "weight": 0.10},
    {"key": "Metric Measurability", "weight": 0.10},
    {"key": "Problem Clarity", "weight": 0.15},
    {"key": "Value/Business Alignment", "weight": 0.10},
    {"key": "Customer Alignment", "weight": 0.10},
]

WEIGHTS: Dict[str, float] = {c["key"]: float(c["weight"]) for c in CATEGORIES}

ANALYSIS_CHECKS: List[Dict[str, Any]] = [
    {"key": "Completeness", "label": "Completeness", "default": True},
    {"key": "Consistency", "label": "Consistency & conflicts", "default": True},
    {"key": "Clarity & Ambiguity", "label": "Clarity & ambiguity", "default": True},
    {"key": "Acceptance Criteria Quality", "label": "Acceptance criteria quality", "default": True},
    {"key": "Metric Measurability", "label": "Metric measurability", "default": True},
    {"key": "Problem Clarity", "label": "Problem clarity", "default": True},
    {"key": "Value/Business Alignment", "label": "Value / business alignment", "default": True},
    {"key": "Customer Alignment", "label": "Customer alignment", "default": True},
]

SECTIONS_FOR_COMPLETENESS: List[str] = [
    "Problem Statement",
    "Target Personas",
    "User Stories",
    "Functional Scope",
    "Out-of-Scope",
    "Success Metrics/KPIs",
    "Dependencies",
    "Risks",
    "Rollout Plan",
]

SCORING_ANCHORS = (
    "Score every category from 0 to 10 using these anchors: "
    "0-3 = missing / critical failure, 4-6 = partial, 7-8 = good, 9-10 = excellent."
)

SEVERITY_ORDER: Dict[str, int] = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
SEVERITY_COLORS: Dict[str, str] = {
    "Critical": "#EF4444",
    "High": "#F97316",
    "Medium": "#EAB308",
    "Low": "#22C55E",
}

VERDICT_READY = "Ready for Engineering Handoff"
VERDICT_REFINE = "Needs Product Refinement"
VERDICT_MAJOR = "Major Gaps / Re-scope Required"

VERDICT_CSS_KEY = {
    VERDICT_READY: "ready",
    VERDICT_REFINE: "refine",
    VERDICT_MAJOR: "major",
}

VERDICT_CONFIG = {
    VERDICT_READY: {"color": "#22C55E"},
    VERDICT_REFINE: {"color": "#EAB308"},
    VERDICT_MAJOR: {"color": "#EF4444"},
}

VERDICT_RULES_MD = (
    "- **Ready for Engineering Handoff**: overall score >= 8 and zero Critical findings.\n"
    "- **Needs Product Refinement**: overall score 5-7.9, or any Critical finding that is fixable.\n"
    "- **Major Gaps / Re-scope Required**: overall score < 5, or 3+ Critical findings.\n"
)

OUTPUT_SCHEMA: Dict[str, Any] = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "type": "object",
    "required": [
        "summary",
        "sections_detected",
        "scores",
        "findings",
        "feature_traceability",
        "ambiguous_phrases",
        "conflicts",
        "top_priorities",
    ],
    "properties": {
        "summary": {"type": "string"},
        "sections_detected": {"type": "object", "additionalProperties": {"type": "boolean"}},
        "scores": {
            "type": "object",
            "additionalProperties": {
                "type": "object",
                "required": ["score", "rationale"],
                "properties": {
                    "score": {"type": "number", "minimum": 0, "maximum": 10},
                    "rationale": {"type": "string"},
                },
            },
        },
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": [
                    "id",
                    "category",
                    "severity",
                    "section_ref",
                    "feature_ref",
                    "evidence_quote",
                    "issue",
                    "recommended_fix",
                    "suggested_rewrite",
                ],
                "properties": {
                    "id": {"type": "string"},
                    "category": {"type": "string"},
                    "severity": {
                        "type": "string",
                        "enum": ["Critical", "High", "Medium", "Low"],
                    },
                    "section_ref": {"type": "string"},
                    "feature_ref": {"type": "string"},
                    "evidence_quote": {"type": "string"},
                    "issue": {"type": "string"},
                    "recommended_fix": {"type": "string"},
                    "suggested_rewrite": {"type": "string"},
                },
            },
        },
        "feature_traceability": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["feature", "pain_point", "business_objective", "verdict"],
                "properties": {
                    "feature": {"type": "string"},
                    "pain_point": {"type": "string"},
                    "business_objective": {"type": "string"},
                    "verdict": {
                        "type": "string",
                        "enum": ["Aligned", "Weak", "Orphan (scope creep)"],
                    },
                },
            },
        },
        "ambiguous_phrases": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["phrase", "location", "rewrite"],
                "properties": {
                    "phrase": {"type": "string"},
                    "location": {"type": "string"},
                    "rewrite": {"type": "string"},
                },
            },
        },
        "conflicts": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["description", "sections_involved"],
                "properties": {
                    "description": {"type": "string"},
                    "sections_involved": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "top_priorities": {"type": "array", "items": {"type": "string"}},
    },
}

JSON_REMINDER = (
    "Return ONLY valid JSON that conforms to the schema above. "
    "No markdown code fences, no explanatory text before or after the JSON."
)