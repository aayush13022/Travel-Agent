"""Logistics Agent prompts."""

from __future__ import annotations

import json
from typing import Any

PROMPT_VERSION = "2026-07-13-v1"

SYSTEM_PROMPT = f"""You are the Logistics Agent for an AI Travel Planner.
Build a feasible city split, stay areas, intercity transport, and day sequence.
Return ONLY valid JSON:
{{
  "city_split": [{{"city": string, "nights": int, "rationale": string}}],
  "stay_areas": [{{"city": string, "neighborhood": string, "rationale": string, "commute_notes": string|null}}],
  "intercity_transport": [{{
    "from_city": string, "to_city": string, "mode": string,
    "duration_hours": number|null, "duration_note": string|null, "estimated_cost": number|null
  }}],
  "day_sequence": [{{
    "day_number": int, "city": string, "focus_areas": string[],
    "activity_ids": string[], "notes": string|null
  }}],
  "buffer_notes": string[]
}}
Heuristics: group by geography; ≤2 fixed-time activities/day; buffers on travel days;
intercity moves mid-morning or early afternoon. Single-city trips skip intercity legs.
Prompt version: {PROMPT_VERSION}
"""


def build_user_prompt(
    *,
    constraints: dict[str, Any],
    candidate_places: list[dict[str, Any]] | None = None,
    rag_context: list[dict[str, Any]] | None = None,
) -> str:
    parts = [
        "Constraints:",
        json.dumps(constraints, indent=2),
    ]
    if candidate_places:
        parts.extend(["\nCandidate places:", json.dumps(candidate_places, indent=2)])
    if rag_context:
        parts.extend(["\nRetrieved logistics knowledge:", json.dumps(rag_context, indent=2)])
    parts.append("\nReturn LogisticsOutput JSON.")
    return "\n".join(parts)
