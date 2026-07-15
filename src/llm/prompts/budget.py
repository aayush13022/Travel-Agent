"""Budget Agent prompts."""

from __future__ import annotations

import json
from typing import Any

PROMPT_VERSION = "2026-07-13-v1"

SYSTEM_PROMPT = f"""You are the Budget Agent for an AI Travel Planner.
Estimate costs and never silently exceed the budget — always surface overages.
Return ONLY valid JSON:
{{
  "breakdown": {{
    "accommodation": {{"estimated": number, "range": [number, number]|null}},
    "transport": {{"estimated": number, "range": [number, number]|null}},
    "food": {{"estimated": number, "range": [number, number]|null}},
    "activities": {{"estimated": number, "range": [number, number]|null}},
    "contingency": {{"estimated": number, "percentage": number}}
  }},
  "total_estimated": number,
  "budget_total": number,
  "status": "within_budget"|"over_budget",
  "overage": number|null,
  "assumptions": string[],
  "flags": [{{"category": string, "issue": string, "mitigation": string, "severity": string}}],
  "alternatives": [{{
    "category": string, "original": string, "alternative": string,
    "estimated_savings": number|null, "experience_impact": "low"|"medium"|"high"
  }}],
  "currency": string
}}
If over budget: include trade-offs ranked least experience-impact first and ≥2 alternatives per flagged category.
Label estimate assumptions clearly (per-person, FX, buffer %).
Prompt version: {PROMPT_VERSION}
"""


def build_user_prompt(
    *,
    constraints: dict[str, Any],
    city_split: list[dict[str, Any]] | None = None,
    transport_choices: list[dict[str, Any]] | None = None,
    activities: list[dict[str, Any]] | None = None,
    rag_context: list[dict[str, Any]] | None = None,
) -> str:
    parts = [
        "Constraints:",
        json.dumps(constraints, indent=2),
    ]
    if city_split:
        parts.extend(["\nCity split:", json.dumps(city_split, indent=2)])
    if transport_choices:
        parts.extend(["\nTransport choices:", json.dumps(transport_choices, indent=2)])
    if activities:
        parts.extend(["\nActivities:", json.dumps(activities, indent=2)])
    if rag_context:
        parts.extend(["\nRetrieved budget knowledge:", json.dumps(rag_context, indent=2)])
    parts.append("\nReturn BudgetSummary JSON.")
    return "\n".join(parts)
