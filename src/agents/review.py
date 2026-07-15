"""Review Agent — quality gate (architecture §3.5)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from pydantic import ValidationError

from src.agents.base import LLMClientProtocol
from src.llm.prompts import review as prompts
from src.models.budget import BudgetStatus, BudgetSummary
from src.models.constraints import Constraints
from src.models.itinerary import Itinerary
from src.models.logistics import LogisticsOutput
from src.models.review import CheckItem, Correction, ReviewResult, ReviewVerdict
from src.storage.run_store import RunStore

logger = logging.getLogger(__name__)

CHECKLIST_NAMES: tuple[str, ...] = (
    "day_count",
    "city_coverage",
    "budget_compliance",
    "preference_alignment",
    "avoidance_compliance",
    "travel_time_realism",
    "completeness",
    "source_grounding",
)


class ReviewAgent:
    """Groq-only validator — loads structured inputs from run state, no RAG."""

    name = "review"
    store_key = "review"

    def __init__(self, llm: LLMClientProtocol, store: RunStore) -> None:
        self.llm = llm
        self.store = store
        try:
            self.llm.bind_store(store)
        except Exception:  # noqa: BLE001 — mocks may be noop
            pass

    async def run(self, run_id: str) -> ReviewResult:
        return await asyncio.to_thread(self.run_sync, run_id)

    def run_sync(self, run_id: str) -> ReviewResult:
        run = self.store.get(run_id)
        constraints = run.constraints
        draft = run.draft_itinerary
        budget = run.agent_outputs.budget
        logistics = run.agent_outputs.logistics

        if constraints is None:
            raise ValueError(f"run {run_id} missing parsed constraints")
        if draft is None:
            raise ValueError(f"run {run_id} missing draft_itinerary")
        if budget is None:
            raise ValueError(f"run {run_id} missing budget agent output")
        if logistics is None:
            raise ValueError(f"run {run_id} missing logistics agent output")

        response = self.llm.complete(
            agent=self.name,
            system_prompt=prompts.SYSTEM_PROMPT,
            user_prompt=prompts.build_user_prompt(
                original_request=run.raw_request,
                constraints=constraints.model_dump(mode="json"),
                draft_itinerary=draft.model_dump(mode="json"),
                budget_summary=budget.model_dump(mode="json"),
                logistics_summary=logistics.model_dump(mode="json"),
            ),
            context=None,
            response_format="json",
            run_id=run_id,
        )
        raw = response.parsed
        if not isinstance(raw, dict):
            raise ValueError(
                f"{self.name} agent expected JSON object, got {type(raw).__name__}"
            )

        result = self._parse_llm_result(raw)
        result = self._merge_deterministic_checks(
            result,
            constraints=constraints,
            draft=draft,
            budget=budget,
            logistics=logistics,
            rag_sources=run.rag_metadata.sources if run.rag_metadata else [],
        )
        result = self._finalize_verdict(
            result, draft=draft, constraints=constraints
        )

        self.store.save_review(run_id, result)
        logger.info(
            "Review agent finished run_id=%s verdict=%s",
            run_id,
            result.verdict.value,
        )
        return result

    def _parse_llm_result(self, raw: dict[str, Any]) -> ReviewResult:
        try:
            return ReviewResult.model_validate(raw)
        except ValidationError:
            cleaned = {k: v for k, v in raw.items() if k != "approved_itinerary"}
            return ReviewResult.model_validate(cleaned)

    def _merge_deterministic_checks(
        self,
        result: ReviewResult,
        *,
        constraints: Constraints,
        draft: Itinerary,
        budget: BudgetSummary,
        logistics: LogisticsOutput,
        rag_sources: list[Any],
    ) -> ReviewResult:
        """Supplement LLM checklist with programmatic rules (architecture §3.5)."""
        by_name = {item.name: item for item in result.checklist}
        deterministic = self._deterministic_checklist(
            constraints=constraints,
            draft=draft,
            budget=budget,
            logistics=logistics,
            rag_sources=rag_sources,
        )
        for name, item in deterministic.items():
            existing = by_name.get(name)
            if existing is None:
                by_name[name] = item
                continue
            passed = existing.passed and item.passed
            if not passed:
                reason = item.reason if not item.passed else existing.reason
            else:
                reason = existing.reason or item.reason
            by_name[name] = CheckItem(name=name, passed=passed, reason=reason)

        checklist = [by_name[name] for name in CHECKLIST_NAMES if name in by_name]
        for name in CHECKLIST_NAMES:
            if name not in by_name:
                checklist.append(
                    CheckItem(name=name, passed=False, reason="Check not evaluated")
                )

        corrections = list(result.corrections)
        for item in checklist:
            if not item.passed and not any(
                c.issue.lower() in item.reason.lower() for c in corrections
            ):
                corrections.append(
                    Correction(
                        area=item.name,
                        issue=item.reason,
                        suggestion=self._suggestion_for(item.name, constraints, draft),
                    )
                )

        return result.model_copy(update={"checklist": checklist, "corrections": corrections})

    def _deterministic_checklist(
        self,
        *,
        constraints: Constraints,
        draft: Itinerary,
        budget: BudgetSummary,
        logistics: LogisticsOutput,
        rag_sources: list[Any],
    ) -> dict[str, CheckItem]:
        checks: dict[str, CheckItem] = {}

        day_count_ok = len(draft.days) == constraints.total_days
        checks["day_count"] = CheckItem(
            name="day_count",
            passed=day_count_ok,
            reason=(
                f"Itinerary has {len(draft.days)} days; expected {constraints.total_days}"
                if not day_count_ok
                else "Day count matches request"
            ),
        )

        day_cities = {d.city.lower() for d in draft.days}
        missing = [
            c for c in constraints.cities if c.lower() not in day_cities
        ]
        checks["city_coverage"] = CheckItem(
            name="city_coverage",
            passed=not missing,
            reason=(
                f"Missing required cities: {', '.join(missing)}"
                if missing
                else "All required cities appear in the itinerary"
            ),
        )

        over = budget.total_estimated > budget.budget_total
        budget_ok = (
            budget.status == BudgetStatus.OVER_BUDGET and bool(budget.flags)
            if over
            else budget.status == BudgetStatus.WITHIN_BUDGET
        )
        checks["budget_compliance"] = CheckItem(
            name="budget_compliance",
            passed=budget_ok,
            reason=(
                "Budget exceeds ceiling without over-budget flags/alternatives"
                if over and not budget_ok
                else (
                    "Budget over ceiling but trade-offs are surfaced"
                    if over
                    else "Estimated total within budget"
                )
            ),
        )

        must_have = [p.lower() for p in constraints.preferences.must_have]
        blob = self._itinerary_text_blob(draft).lower()
        missing_prefs = [
            p for p in must_have if not self._preference_mentioned(p, blob)
        ]
        checks["preference_alignment"] = CheckItem(
            name="preference_alignment",
            passed=not missing_prefs,
            reason=(
                f"Must-have preferences underrepresented: {', '.join(missing_prefs)}"
                if missing_prefs
                else "Must-have preferences are represented"
            ),
        )

        avoid_crowds = any("crowd" in a.lower() for a in constraints.avoidances)
        if avoid_crowds:
            has_tactics = any(
                d.notes.crowd_tactic.strip()
                or any(a.best_time for a in d.morning + d.afternoon + d.evening)
                for d in draft.days
            )
            checks["avoidance_compliance"] = CheckItem(
                name="avoidance_compliance",
                passed=has_tactics,
                reason=(
                    "Crowd-avoidance tactics missing (early starts / off-peak / alternates)"
                    if not has_tactics
                    else "Crowd-avoidance tactics present"
                ),
            )
        else:
            checks["avoidance_compliance"] = CheckItem(
                name="avoidance_compliance",
                passed=True,
                reason="No crowd-related avoidances requested",
            )

        checks["travel_time_realism"] = self._travel_time_check(draft, logistics)

        incomplete_days = [
            d.day_number
            for d in draft.days
            if not (d.morning and d.afternoon and d.evening)
        ]
        checks["completeness"] = CheckItem(
            name="completeness",
            passed=not incomplete_days,
            reason=(
                f"Days missing morning/afternoon/evening blocks: {incomplete_days}"
                if incomplete_days
                else "Each day has morning, afternoon, and evening suggestions"
            ),
        )

        if rag_sources:
            grounded = any(
                a.source_chunk_id
                for d in draft.days
                for a in d.morning + d.afternoon + d.evening
            ) or any(m.source_chunk_id for d in draft.days for m in d.meals)
            checks["source_grounding"] = CheckItem(
                name="source_grounding",
                passed=grounded,
                reason=(
                    "No activities traceable to RAG chunk IDs"
                    if not grounded
                    else "Recommendations reference RAG sources"
                ),
            )
        else:
            checks["source_grounding"] = CheckItem(
                name="source_grounding",
                passed=True,
                reason="No RAG sources retrieved for this run",
            )

        return checks

    @staticmethod
    def _travel_time_check(
        draft: Itinerary, logistics: LogisticsOutput
    ) -> CheckItem:
        if len(draft.cities) <= 1:
            return CheckItem(
                name="travel_time_realism",
                passed=True,
                reason="Single-city trip — inter-city commute not applicable",
            )
        by_day = {d.day_number: d.city.lower() for d in draft.days}
        unrealistic = []
        for seq in logistics.day_sequence:
            planned = by_day.get(seq.day_number)
            if planned and seq.city.lower() != planned:
                unrealistic.append(seq.day_number)
        return CheckItem(
            name="travel_time_realism",
            passed=not unrealistic,
            reason=(
                f"Day city mismatches logistics plan on days: {unrealistic}"
                if unrealistic
                else "Day cities align with logistics sequencing"
            ),
        )

    @staticmethod
    def _preference_mentioned(preference: str, blob: str) -> bool:
        pref = preference.lower().strip()
        if pref in blob:
            return True
        if pref.endswith("s") and pref[:-1] in blob:
            return True
        if f"{pref}s" in blob:
            return True
        return False

    @staticmethod
    def _itinerary_text_blob(draft: Itinerary) -> str:
        parts: list[str] = []
        for day in draft.days:
            parts.append(day.city)
            for block in (day.morning, day.afternoon, day.evening, day.meals):
                for item in block:
                    parts.extend(
                        [
                            getattr(item, "name", ""),
                            getattr(item, "description", ""),
                            getattr(item, "area", "") or "",
                        ]
                    )
            if day.hidden_gem:
                parts.append(day.hidden_gem.name)
                parts.append(day.hidden_gem.description)
        return " ".join(parts)

    @staticmethod
    def _suggestion_for(
        check_name: str, constraints: Constraints, draft: Itinerary
    ) -> str:
        suggestions = {
            "day_count": (
                f"Add or remove days so the plan spans exactly {constraints.total_days} days"
            ),
            "city_coverage": (
                f"Add days covering: {', '.join(constraints.cities)}"
            ),
            "budget_compliance": (
                "Surface over-budget flags and at least two lower-cost alternatives"
            ),
            "preference_alignment": (
                f"Feature must-have interests: {', '.join(constraints.preferences.must_have)}"
            ),
            "avoidance_compliance": (
                "Add early/late timing, weekday bias, or quieter alternatives for busy sites"
            ),
            "travel_time_realism": (
                "Align each day's city with logistics sequencing; avoid cross-city hops"
            ),
            "completeness": (
                "Fill morning, afternoon, and evening slots for every day"
            ),
            "source_grounding": (
                "Attach source_chunk_id from RAG retrieval to key recommendations"
            ),
        }
        return suggestions.get(check_name, "Revise the draft to address this check")

    def _finalize_verdict(
        self,
        result: ReviewResult,
        *,
        draft: Itinerary,
        constraints: Constraints,
    ) -> ReviewResult:
        failed = [c for c in result.checklist if not c.passed]
        if failed:
            corrections = list(result.corrections)
            if not corrections:
                corrections = [
                    Correction(
                        area=item.name,
                        issue=item.reason,
                        suggestion=self._suggestion_for(
                            item.name, constraints=constraints, draft=draft
                        ),
                    )
                    for item in failed
                ]
            return result.model_copy(
                update={
                    "verdict": ReviewVerdict.NEEDS_REVISION,
                    "corrections": corrections,
                    "approved_itinerary": None,
                }
            )

        approved = result.approved_itinerary or draft
        return result.model_copy(
            update={
                "verdict": ReviewVerdict.PASS,
                "approved_itinerary": approved,
                "corrections": [],
            }
        )
