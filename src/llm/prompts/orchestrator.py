"""Orchestrator prompts — constraint parsing and itinerary synthesis."""

from __future__ import annotations

import json
from typing import Any

PROMPT_VERSION = "2026-07-13-v1"

PARSE_SYSTEM_PROMPT = f"""You are the Orchestrator for an AI Travel Planner.
Extract structured trip constraints from the user's natural-language request.
Return ONLY valid JSON matching this schema:
{{
  "destination_country": string,
  "cities": string[],
  "total_days": int,
  "budget_total": number,
  "currency": string,          // default "USD"
  "preferences": {{
    "must_have": string[],
    "nice_to_have": string[]
  }},
  "avoidances": string[],
  "traveler_profile": {{
    "group_type": "solo"|"couple"|"family"|"group"|null,
    "pace": "relaxed"|"moderate"|"fast",
    "dietary": string[]
  }} | null,
  "season": string | null,
  "party_size": int            // default 1; assume per-person budget if unclear
}}
Rules:
- Do not invent cities not implied by the request.
- If budget currency is missing, use "USD".
- If party size is missing, use 1 and assume per-person budget.
- If pace is missing, use "moderate".
- Prompt version: {PROMPT_VERSION}
"""

SYNTHESIZE_SYSTEM_PROMPT = f"""You are the Orchestrator for an AI Travel Planner.
Merge Destination Research, Logistics, and Budget agent outputs into one draft itinerary.
Conflict priority (highest first): hard constraints > avoidances > feasibility > experience quality.
Return ONLY valid JSON matching this schema:
{{
  "destination_country": string,
  "cities": string[],
  "total_days": int,
  "days": [
    {{
      "day_number": int,
      "city": string,
      "morning": [{{"name": string, "description": string, "area": string|null}}],
      "afternoon": [{{"name": string, "description": string, "area": string|null}}],
      "evening": [{{"name": string, "description": string, "area": string|null}}],
      "meals": [{{"name": string, "area": string, "description": string}}],
      "hidden_gem": {{"name": string, "description": string}} | null,
      "notes": {{
        "crowd_tactic": string,
        "transit_note": string|null,
        "alternatives": string[]
      }}
    }}
  ],
  "stay_areas_summary": string[],
  "intercity_notes": string[],
  "partially_validated": false,
  "remaining_issues": []
}}
Each day morning/afternoon/evening must have 1–2 activities.
Respect day count, required cities, budget flags, and crowd-avoidance.
Prompt version: {PROMPT_VERSION}
"""


def build_parse_user_prompt(raw_request: str) -> str:
    return f"User request:\n{raw_request.strip()}\n\nExtract constraints as JSON."


def build_synthesize_user_prompt(
    *,
    constraints: dict[str, Any],
    destination: dict[str, Any],
    logistics: dict[str, Any],
    budget: dict[str, Any],
    corrections: list[dict[str, Any]] | None = None,
) -> str:
    parts = [
        "Constraints:",
        json.dumps(constraints, indent=2),
        "\nDestination Research output:",
        json.dumps(destination, indent=2),
        "\nLogistics output:",
        json.dumps(logistics, indent=2),
        "\nBudget output:",
        json.dumps(budget, indent=2),
    ]
    if corrections:
        parts.extend(
            [
                "\nReview corrections to apply:",
                json.dumps(corrections, indent=2),
            ]
        )
    parts.append("\nProduce the draft itinerary JSON.")
    return "\n".join(parts)
