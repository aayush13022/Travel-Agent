"""Constraint parser — natural language → Constraints (architecture §3.1)."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import ValidationError

from src.agents.base import LLMClientProtocol
from src.llm.prompts import orchestrator as prompts
from src.models.constraints import Constraints, Pace, Preferences, TravelerProfile
from src.storage.run_store import RunStore

logger = logging.getLogger(__name__)


class ConstraintParser:
    """Extract and normalize trip constraints from a free-text request."""

    def __init__(self, llm: LLMClientProtocol, store: RunStore) -> None:
        self.llm = llm
        self.store = store
        try:
            self.llm.bind_store(store)
        except Exception:  # noqa: BLE001
            pass

    def parse(self, run_id: str, raw_request: str) -> Constraints:
        response = self.llm.complete(
            agent="orchestrator",
            system_prompt=prompts.PARSE_SYSTEM_PROMPT,
            user_prompt=prompts.build_parse_user_prompt(raw_request),
            context=None,
            response_format="json",
            run_id=run_id,
        )
        raw = response.parsed
        if not isinstance(raw, dict):
            raise ValueError(
                f"Parser expected JSON object, got {type(raw).__name__}"
            )
        constraints = self._validate(raw)
        constraints = self.normalize(constraints)
        self.store.save_constraints(run_id, constraints)
        logger.info(
            "Parsed constraints for run_id=%s cities=%s days=%s",
            run_id,
            constraints.cities,
            constraints.total_days,
        )
        return constraints

    def _validate(self, raw: dict[str, Any]) -> Constraints:
        try:
            return Constraints.model_validate(raw)
        except ValidationError:
            cleaned = dict(raw)
            # Soft-fill common LLM omissions before re-validate
            cleaned.setdefault("currency", "USD")
            cleaned.setdefault("party_size", 1)
            cleaned.setdefault("preferences", {"must_have": [], "nice_to_have": []})
            cleaned.setdefault("avoidances", [])
            if "traveler_profile" in cleaned and cleaned["traveler_profile"] is None:
                pass
            return Constraints.model_validate(cleaned)

    def normalize(self, constraints: Constraints) -> Constraints:
        """Apply §6 defaults: season-agnostic, per-person, moderate pace."""
        updates: dict[str, Any] = {}

        # No dates → leave season null (season-agnostic)
        # Currency / party size already defaulted by model; reinforce party_size.
        if constraints.party_size < 1:
            updates["party_size"] = 1

        profile = constraints.traveler_profile
        if profile is None:
            updates["traveler_profile"] = TravelerProfile(pace=Pace.MODERATE)

        prefs = constraints.preferences or Preferences()
        if not isinstance(prefs.must_have, list):
            updates["preferences"] = Preferences()

        # Deduplicate cities while preserving order
        seen: set[str] = set()
        cities: list[str] = []
        for city in constraints.cities:
            key = city.strip()
            if not key:
                continue
            lower = key.lower()
            if lower not in seen:
                seen.add(lower)
                cities.append(key)
        if cities != constraints.cities:
            updates["cities"] = cities

        if not constraints.currency:
            updates["currency"] = "USD"

        return constraints.model_copy(update=updates) if updates else constraints
