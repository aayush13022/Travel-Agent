"""Itinerary synthesizer — merge agent outputs into a draft (architecture §3.1)."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import ValidationError

from src.agents.base import LLMClientProtocol
from src.llm.prompts import orchestrator as prompts
from src.models.budget import BudgetSummary
from src.models.constraints import Constraints
from src.models.destination import DestinationOutput
from src.models.itinerary import Activity, DayNotes, Itinerary, ItineraryDay, MealSuggestion
from src.models.logistics import LogisticsOutput
from src.models.recommendation import Recommendation
from src.models.review import Correction
from src.storage.run_store import RunStore

logger = logging.getLogger(__name__)

# Observable marker for conflict-resolution priority (architecture §3.1)
PRIORITY_NOTE = (
    "Conflict priority applied: hard constraints > avoidances > "
    "feasibility > experience quality"
)


class ItinerarySynthesizer:
    """Merge specialist outputs into a draft Itinerary via Groq + guardrails."""

    def __init__(self, llm: LLMClientProtocol, store: RunStore) -> None:
        self.llm = llm
        self.store = store
        try:
            self.llm.bind_store(store)
        except Exception:  # noqa: BLE001
            pass

    def synthesize(
        self,
        run_id: str,
        *,
        constraints: Constraints,
        destination: DestinationOutput,
        logistics: LogisticsOutput,
        budget: BudgetSummary,
        corrections: list[Correction] | None = None,
    ) -> Itinerary:
        correction_dicts = (
            [c.model_dump(mode="json") for c in corrections] if corrections else None
        )
        response = self.llm.complete(
            agent="orchestrator",
            system_prompt=prompts.SYNTHESIZE_SYSTEM_PROMPT,
            user_prompt=prompts.build_synthesize_user_prompt(
                constraints=constraints.model_dump(mode="json"),
                destination=destination.model_dump(mode="json"),
                logistics=logistics.model_dump(mode="json"),
                budget=budget.model_dump(mode="json"),
                corrections=correction_dicts,
            ),
            context=None,
            response_format="json",
            run_id=run_id,
        )
        raw = response.parsed
        if not isinstance(raw, dict):
            raise ValueError(
                f"Synthesizer expected JSON object, got {type(raw).__name__}"
            )

        draft = self._parse_or_fallback(
            raw,
            constraints=constraints,
            destination=destination,
            logistics=logistics,
        )
        draft = self.apply_conflict_priority(
            draft,
            constraints=constraints,
            destination=destination,
            logistics=logistics,
            budget=budget,
        )
        self.store.save_draft(run_id, draft)
        logger.info(
            "Synthesized draft for run_id=%s days=%s cities=%s",
            run_id,
            len(draft.days),
            draft.cities,
        )
        return draft

    def _parse_or_fallback(
        self,
        raw: dict[str, Any],
        *,
        constraints: Constraints,
        destination: DestinationOutput,
        logistics: LogisticsOutput,
    ) -> Itinerary:
        try:
            return Itinerary.model_validate(raw)
        except ValidationError:
            logger.warning("LLM itinerary failed validation; using structured fallback")
            return self.build_fallback_itinerary(
                constraints=constraints,
                destination=destination,
                logistics=logistics,
            )

    def apply_conflict_priority(
        self,
        draft: Itinerary,
        *,
        constraints: Constraints,
        destination: DestinationOutput,
        logistics: LogisticsOutput,
        budget: BudgetSummary,
    ) -> Itinerary:
        """Enforce priority: hard constraints > avoidances > feasibility > quality."""
        issues: list[str] = list(draft.remaining_issues)
        days = list(draft.days)

        # 1. Hard constraints — day count & required cities
        days = self._enforce_day_count(days, constraints, logistics, destination)
        days = self._enforce_city_coverage(days, constraints, logistics)

        # 2. Avoidances — crowd tactics required when user hates crowds
        hates_crowds = any("crowd" in a.lower() for a in constraints.avoidances)
        if hates_crowds:
            days = self._inject_crowd_tactics(days, destination)

        # 3. Feasibility — align cities with logistics day_sequence
        days = self._align_with_logistics(days, logistics)

        # 4. Experience quality — fill thin day slots from research must-dos
        days = self._fill_gaps_from_research(days, destination, constraints)

        # Stay / intercity summaries
        stay = list(draft.stay_areas_summary) or [
            f"{s.neighborhood}, {s.city}" for s in logistics.stay_areas
        ]
        intercity = list(draft.intercity_notes)
        if len(constraints.cities) <= 1:
            intercity = []  # single city — skip inter-city notes
        elif not intercity:
            for leg in logistics.intercity_transport:
                note = f"{leg.from_city} → {leg.to_city} via {leg.mode}"
                if leg.duration_hours is not None:
                    note += f" (~{leg.duration_hours}h)"
                intercity.append(note)

        if PRIORITY_NOTE not in issues:
            issues.append(PRIORITY_NOTE)

        # Budget ambiguity label (per-person assumption)
        if budget.assumptions:
            for a in budget.assumptions:
                if "per-person" in a.lower() or "per person" in a.lower():
                    if a not in issues:
                        issues.append(a)
                    break
        else:
            label = "Budget treated as per-person unless otherwise stated."
            if label not in issues:
                issues.append(label)

        cities = list(dict.fromkeys([*[d.city for d in days], *constraints.cities]))
        return draft.model_copy(
            update={
                "destination_country": constraints.destination_country,
                "cities": cities or list(constraints.cities),
                "total_days": constraints.total_days,
                "days": days,
                "stay_areas_summary": stay,
                "intercity_notes": intercity,
                "remaining_issues": issues,
            }
        )

    def build_fallback_itinerary(
        self,
        *,
        constraints: Constraints,
        destination: DestinationOutput,
        logistics: LogisticsOutput,
    ) -> Itinerary:
        """Deterministic skeleton when LLM JSON is unusable."""
        days: list[ItineraryDay] = []
        sequence = logistics.day_sequence
        if not sequence or len(sequence) != constraints.total_days:
            # Spread cities across days
            cities = constraints.cities or ["Unknown"]
            for i in range(constraints.total_days):
                city = cities[min(i, len(cities) - 1)] if len(cities) == 1 else (
                    cities[0] if i < (constraints.total_days + 1) // 2 else cities[min(1, len(cities) - 1)]
                )
                sequence_city = city
                days.append(
                    self._day_from_city(
                        day_number=i + 1,
                        city=sequence_city,
                        destination=destination,
                        constraints=constraints,
                    )
                )
        else:
            for order in sequence:
                days.append(
                    self._day_from_city(
                        day_number=order.day_number,
                        city=order.city,
                        destination=destination,
                        constraints=constraints,
                    )
                )

        stay = [f"{s.neighborhood}, {s.city}" for s in logistics.stay_areas]
        intercity = [
            f"{leg.from_city} → {leg.to_city} via {leg.mode}"
            for leg in logistics.intercity_transport
        ]
        if len(constraints.cities) <= 1:
            intercity = []

        return Itinerary(
            destination_country=constraints.destination_country,
            cities=list(constraints.cities),
            total_days=constraints.total_days,
            days=days,
            stay_areas_summary=stay,
            intercity_notes=intercity,
            remaining_issues=[PRIORITY_NOTE],
        )

    def _day_from_city(
        self,
        *,
        day_number: int,
        city: str,
        destination: DestinationOutput,
        constraints: Constraints,
    ) -> ItineraryDay:
        city_recs = self._recs_for_city(destination, city)
        temples = [r for r in city_recs if r.category.value == "temple" or "temple" in r.category.value]
        foods = [r for r in city_recs if r.category.value == "food"]
        gems = [r for r in destination.hidden_gems if r.city.lower() == city.lower()]

        morning_src = temples or city_recs
        afternoon_src = foods or city_recs
        evening_src = gems or city_recs

        def _act(rec: Recommendation | None, fallback: str) -> Activity:
            if rec is None:
                return Activity(name=fallback, description=f"{fallback} in {city}")
            return Activity(
                name=rec.name,
                description=rec.description,
                area=rec.city,
                best_time=rec.best_time or None,
                estimated_cost=rec.estimated_cost,
                source_chunk_id=rec.source_chunk_id,
                recommendation_id=rec.id,
            )

        morning = [_act(morning_src[0] if morning_src else None, f"{city} morning visit")]
        afternoon = [_act(afternoon_src[0] if afternoon_src else None, f"{city} afternoon")]
        evening = [_act(evening_src[0] if evening_src else None, f"{city} evening stroll")]

        meals: list[MealSuggestion] = []
        if foods:
            meals.append(
                MealSuggestion(
                    name=foods[0].name,
                    area=city,
                    description=foods[0].description,
                    source_chunk_id=foods[0].source_chunk_id,
                )
            )

        hates_crowds = any("crowd" in a.lower() for a in constraints.avoidances)
        notes = DayNotes(
            crowd_tactic=(
                "Start major sites early on a weekday"
                if hates_crowds
                else ""
            ),
            transit_note=None,
            alternatives=[r.name for r in gems[:2]],
        )
        hidden = None
        if gems:
            g = gems[0]
            hidden = Activity(
                name=g.name,
                description=g.description,
                area=city,
                source_chunk_id=g.source_chunk_id,
                recommendation_id=g.id,
            )

        return ItineraryDay(
            day_number=day_number,
            city=city,
            morning=morning,
            afternoon=afternoon,
            evening=evening,
            meals=meals,
            hidden_gem=hidden,
            notes=notes,
        )

    @staticmethod
    def _recs_for_city(destination: DestinationOutput, city: str) -> list[Recommendation]:
        city_l = city.lower()
        out: list[Recommendation] = []
        for group in (
            destination.temples_shrines,
            destination.food_areas,
            destination.nightlife,
            destination.adventure,
            destination.hidden_gems,
        ):
            out.extend([r for r in group if r.city.lower() == city_l])
        return out

    def _enforce_day_count(
        self,
        days: list[ItineraryDay],
        constraints: Constraints,
        logistics: LogisticsOutput,
        destination: DestinationOutput,
    ) -> list[ItineraryDay]:
        target = constraints.total_days
        if len(days) == target:
            return sorted(days, key=lambda d: d.day_number)

        if len(days) > target:
            return sorted(days, key=lambda d: d.day_number)[:target]

        # Pad missing days
        by_num = {d.day_number: d for d in days}
        cities = constraints.cities or ["Unknown"]
        for i in range(1, target + 1):
            if i in by_num:
                continue
            # Prefer logistics sequence city
            city = cities[0]
            for order in logistics.day_sequence:
                if order.day_number == i:
                    city = order.city
                    break
            else:
                # Split roughly in half across cities
                if len(cities) > 1 and i > (target + 1) // 2:
                    city = cities[1]
            by_num[i] = self._day_from_city(
                day_number=i,
                city=city,
                destination=destination,
                constraints=constraints,
            )
        return [by_num[i] for i in range(1, target + 1)]

    def _enforce_city_coverage(
        self,
        days: list[ItineraryDay],
        constraints: Constraints,
        logistics: LogisticsOutput,
    ) -> list[ItineraryDay]:
        present = {d.city.lower() for d in days}
        missing = [c for c in constraints.cities if c.lower() not in present]
        if not missing:
            return days

        result = list(days)
        # Reassign trailing days using logistics split / remaining cities
        planned = {o.day_number: o.city for o in logistics.day_sequence}
        for miss in missing:
            remapped = False
            # Prefer remapping a day whose logistics plan already targets this city
            for idx, day in enumerate(result):
                if planned.get(day.day_number, "").lower() == miss.lower():
                    result[idx] = day.model_copy(update={"city": miss})
                    remapped = True
                    break
            if remapped:
                continue
            # Fallback: remap the last day that isn't already a unique required city
            for idx in range(len(result) - 1, -1, -1):
                city_l = result[idx].city.lower()
                others = {d.city.lower() for i, d in enumerate(result) if i != idx}
                # Don't steal the only day of a required city already covered
                required_lower = {c.lower() for c in constraints.cities}
                if city_l in required_lower and city_l not in others:
                    continue
                result[idx] = result[idx].model_copy(update={"city": miss})
                break
        return result

    def _inject_crowd_tactics(
        self,
        days: list[ItineraryDay],
        destination: DestinationOutput,
    ) -> list[ItineraryDay]:
        high_crowd_names = {
            r.name.lower()
            for group in (
                destination.temples_shrines,
                destination.food_areas,
                destination.nightlife,
                destination.adventure,
            )
            for r in group
            if r.crowd_level.value == "high"
        }
        updated: list[ItineraryDay] = []
        for day in days:
            notes = day.notes
            tactic = notes.crowd_tactic.strip() if notes else ""
            if not tactic:
                act_names = [
                    a.name.lower()
                    for a in day.morning + day.afternoon + day.evening
                ]
                if any(n in high_crowd_names for n in act_names):
                    tactic = (
                        "Arrive before 8 AM on a weekday; prefer quieter alternatives "
                        "if crowds build"
                    )
                else:
                    tactic = "Favor early starts and off-peak windows"
            alts = list(notes.alternatives) if notes else []
            if not alts:
                alts = [
                    r.name
                    for r in destination.hidden_gems
                    if r.city.lower() == day.city.lower()
                ][:2]
            updated.append(
                day.model_copy(
                    update={
                        "notes": DayNotes(
                            crowd_tactic=tactic,
                            transit_note=notes.transit_note if notes else None,
                            alternatives=alts,
                        )
                    }
                )
            )
        return updated

    def _align_with_logistics(
        self,
        days: list[ItineraryDay],
        logistics: LogisticsOutput,
    ) -> list[ItineraryDay]:
        if not logistics.day_sequence:
            return days
        planned = {o.day_number: o.city for o in logistics.day_sequence}
        return [
            d.model_copy(update={"city": planned[d.day_number]})
            if d.day_number in planned and planned[d.day_number]
            else d
            for d in days
        ]

    def _fill_gaps_from_research(
        self,
        days: list[ItineraryDay],
        destination: DestinationOutput,
        constraints: Constraints,
    ) -> list[ItineraryDay]:
        filled: list[ItineraryDay] = []
        for day in days:
            morning = list(day.morning) or [
                Activity(name=f"{day.city} morning", description="")
            ]
            afternoon = list(day.afternoon) or [
                Activity(name=f"{day.city} afternoon", description="")
            ]
            evening = list(day.evening) or [
                Activity(name=f"{day.city} evening", description="")
            ]
            # Preference alignment: ensure must-have words appear in day text when possible
            blob = " ".join(
                a.name + " " + a.description
                for a in morning + afternoon + evening
            ).lower()
            for must in constraints.preferences.must_have:
                m = must.lower()
                if m in blob or (m.endswith("s") and m[:-1] in blob):
                    continue
                # Try to inject a matching recommendation into afternoon if empty-ish
                recs = self._recs_for_city(destination, day.city)
                match = next(
                    (
                        r
                        for r in recs
                        if m in r.category.value
                        or m in r.name.lower()
                        or m in r.description.lower()
                    ),
                    None,
                )
                if match and len(afternoon) < 2:
                    afternoon.append(
                        Activity(
                            name=match.name,
                            description=match.description or must,
                            area=day.city,
                            source_chunk_id=match.source_chunk_id,
                            recommendation_id=match.id,
                        )
                    )
            filled.append(
                day.model_copy(
                    update={
                        "morning": morning[:2],
                        "afternoon": afternoon[:2],
                        "evening": evening[:2],
                    }
                )
            )
        return filled
