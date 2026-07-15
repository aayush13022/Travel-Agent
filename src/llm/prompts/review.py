"""Review Agent prompts — quality gate checklist."""

from __future__ import annotations

import json
from typing import Any

PROMPT_VERSION = "2026-07-13-v1"

SYSTEM_PROMPT = f"""You are the Review Agent (quality gate) for an AI Travel Planner.
Validate the draft itinerary against constraints, budget, and logistics.
Return ONLY valid JSON:
{{
  "verdict": "PASS"|"NEEDS_REVISION",
  "checklist": [{{"name": string, "passed": bool, "reason": string}}],
  "corrections": [{{"area": string, "issue": string, "suggestion": string}}],
  "approved_itinerary": object|null
}}
Checklist items (all required):
1. day_count
2. city_coverage
3. budget_compliance
4. preference_alignment
5. avoidance_compliance
6. travel_time_realism
7. completeness
8. source_grounding
If PASS, set approved_itinerary to the draft (possibly lightly cleaned).
If NEEDS_REVISION, set approved_itinerary null and provide specific corrections.
Prompt version: {PROMPT_VERSION}
"""


def build_user_prompt(
    *,
    original_request: str,
    constraints: dict[str, Any],
    draft_itinerary: dict[str, Any],
    budget_summary: dict[str, Any],
    logistics_summary: dict[str, Any],
) -> str:
    return "\n".join(
        [
            f"Original request:\n{original_request.strip()}",
            "\nParsed constraints:",
            json.dumps(constraints, indent=2),
            "\nDraft itinerary:",
            json.dumps(draft_itinerary, indent=2),
            "\nBudget summary:",
            json.dumps(budget_summary, indent=2),
            "\nLogistics summary:",
            json.dumps(logistics_summary, indent=2),
            "\nRun the validation checklist and return ReviewResult JSON.",
        ]
    )
