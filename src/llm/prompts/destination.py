"""Destination Research Agent prompts."""

from __future__ import annotations

import json
from typing import Any

PROMPT_VERSION = "2026-07-13-v1"

SYSTEM_PROMPT = f"""You are the Destination Research Agent for an AI Travel Planner.
Recommend neighborhoods, temples, food, nightlife, adventure, and hidden gems
grounded in the provided RAG context when available.
Return ONLY valid JSON:
{{
  "neighborhoods": [{{"city": string, "name": string, "pros": string[], "cons": string[], "vibe_notes": string}}],
  "temples_shrines": [Recommendation],
  "food_areas": [Recommendation],
  "nightlife": [Recommendation],
  "adventure": [Recommendation],
  "hidden_gems": [Recommendation],
  "priority_labels": {{"<id>": "must-do"|"nice-to-have"}}
}}
Recommendation:
{{
  "id": string, "name": string, "city": string,
  "category": "temple"|"food"|"nightlife"|"adventure"|"hidden_gem"|"neighborhood",
  "description": string, "vibe_notes": string,
  "crowd_level": "low"|"moderate"|"high",
  "best_time": string, "estimated_cost": number|null,
  "priority": "must-do"|"nice-to-have",
  "alternatives": string[], "source_chunk_id": string|null
}}
Crowd-avoidance: prefer early mornings, weekdays, lesser-known alternatives, off-peak notes.
If RAG context is empty, still answer but leave source_chunk_id null.
Prompt version: {PROMPT_VERSION}
"""


def build_user_prompt(
    *,
    constraints: dict[str, Any],
    rag_context: list[dict[str, Any]] | None = None,
) -> str:
    parts = [
        "Traveler constraints:",
        json.dumps(constraints, indent=2),
    ]
    if rag_context:
        parts.extend(["\nRetrieved knowledge:", json.dumps(rag_context, indent=2)])
    else:
        parts.append("\nNo RAG context retrieved — use careful general knowledge.")
    parts.append("\nReturn DestinationOutput JSON.")
    return "\n".join(parts)
