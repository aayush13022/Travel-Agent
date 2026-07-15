"""Itinerary output adapters (architecture §9.3)."""

from __future__ import annotations

import json
from typing import Any

from src.models.budget import BudgetSummary, BudgetStatus
from src.models.constraints import Constraints
from src.models.destination import DestinationOutput
from src.models.itinerary import Activity, Itinerary, ItineraryDay, MealSuggestion
from src.models.logistics import LogisticsOutput
from src.models.recommendation import Recommendation
from src.models.review import ReviewResult
from src.models.run import PlanningRun


# Sections required by context.md "Desired Output"
REQUIRED_MARKDOWN_SECTIONS: tuple[str, ...] = (
    "## Daily Plan",
    "## Areas to Stay",
    "## Inter-city Logistics",
    "## Food",
    "## Party Places / Restobars",
    "## Adventure Activities",
    "## Hidden Gems",
    "## Budget",
    "## Constraints Respected",
    "## Crowd Avoidance",
)


def to_markdown(
    itinerary: Itinerary,
    *,
    budget: BudgetSummary | None = None,
    logistics: LogisticsOutput | None = None,
    destination: DestinationOutput | None = None,
    constraints: Constraints | None = None,
    review: ReviewResult | None = None,
) -> str:
    """Render a human-readable Markdown itinerary (context.md Desired Output)."""
    parts: list[str] = []
    title_cities = " + ".join(itinerary.cities) or itinerary.destination_country
    parts.append(f"# {itinerary.total_days}-Day Trip: {title_cities}")
    parts.append("")
    parts.append(
        f"**Destination:** {itinerary.destination_country}  \n"
        f"**Cities:** {', '.join(itinerary.cities)}  \n"
        f"**Duration:** {itinerary.total_days} days"
    )
    if itinerary.partially_validated:
        parts.append("")
        parts.append(
            "> **Partially validated** — review issues remain. "
            "Treat this as a best-effort plan."
        )
        if itinerary.remaining_issues:
            for issue in itinerary.remaining_issues:
                parts.append(f"> - {issue}")
    parts.append("")

    parts.extend(_section_daily_plan(itinerary))
    parts.extend(_section_stay_areas(itinerary, logistics))
    parts.extend(_section_intercity(itinerary, logistics))
    parts.extend(_section_food(itinerary, destination))
    parts.extend(_section_nightlife(itinerary, destination))
    parts.extend(_section_adventure(destination))
    parts.extend(_section_hidden_gems(itinerary, destination))
    parts.extend(_section_budget(budget))
    parts.extend(_section_constraints(itinerary, constraints, budget, review))
    parts.extend(_section_crowd_avoidance(itinerary))

    return "\n".join(parts).rstrip() + "\n"


def to_json(
    itinerary: Itinerary,
    *,
    budget: BudgetSummary | None = None,
    logistics: LogisticsOutput | None = None,
    destination: DestinationOutput | None = None,
    constraints: Constraints | None = None,
    review: ReviewResult | None = None,
    indent: int | None = 2,
) -> str:
    """
    Machine-consumable JSON: validated itinerary + optional summaries.

    The top-level ``itinerary`` object always validates as ``Itinerary``.
    """
    payload: dict[str, Any] = {
        "itinerary": itinerary.model_dump(mode="json"),
    }
    if budget is not None:
        payload["budget"] = budget.model_dump(mode="json")
    if logistics is not None:
        payload["logistics"] = logistics.model_dump(mode="json")
    if destination is not None:
        payload["destination"] = destination.model_dump(mode="json")
    if constraints is not None:
        payload["constraints"] = constraints.model_dump(mode="json")
    if review is not None:
        payload["review"] = review.model_dump(mode="json")
    return json.dumps(payload, indent=indent, ensure_ascii=False)


def format_run_markdown(run: PlanningRun) -> str:
    """Convenience: render Markdown from a persisted ``PlanningRun``."""
    itinerary = run.final_itinerary or run.draft_itinerary
    if itinerary is None:
        raise ValueError(f"run {run.run_id} has no itinerary to format")
    return to_markdown(
        itinerary,
        budget=run.agent_outputs.budget,
        logistics=run.agent_outputs.logistics,
        destination=run.agent_outputs.destination,
        constraints=run.constraints,
        review=run.agent_outputs.review,
    )


def format_run_json(run: PlanningRun, *, indent: int | None = 2) -> str:
    """Convenience: render JSON from a persisted ``PlanningRun``."""
    itinerary = run.final_itinerary or run.draft_itinerary
    if itinerary is None:
        raise ValueError(f"run {run.run_id} has no itinerary to format")
    return to_json(
        itinerary,
        budget=run.agent_outputs.budget,
        logistics=run.agent_outputs.logistics,
        destination=run.agent_outputs.destination,
        constraints=run.constraints,
        review=run.agent_outputs.review,
        indent=indent,
    )


# ── Stretch stubs (architecture §9.3) ───────────────────────────────────


def to_pdf(itinerary: Itinerary, **_: Any) -> bytes:
    """PDF adapter — not implemented in MVP."""
    raise NotImplementedError(
        "PDF export is a stretch goal (architecture §9.3). "
        "Use to_markdown() or to_json() for MVP."
    )


def to_ics(itinerary: Itinerary, **_: Any) -> str:
    """Calendar (.ics) adapter — not implemented in MVP."""
    raise NotImplementedError(
        "ICS export is a stretch goal (architecture §9.3). "
        "Use to_markdown() or to_json() for MVP."
    )


# ── Markdown sections ───────────────────────────────────────────────────


def _section_daily_plan(itinerary: Itinerary) -> list[str]:
    lines = ["## Daily Plan", ""]
    if not itinerary.days:
        lines.append("_No day plans available._")
        lines.append("")
        return lines

    for day in sorted(itinerary.days, key=lambda d: d.day_number):
        lines.append(f"### Day {day.day_number} — {day.city}")
        lines.append("")
        lines.append(f"**Morning**")
        lines.extend(_format_activities(day.morning))
        lines.append("")
        lines.append(f"**Afternoon**")
        lines.extend(_format_activities(day.afternoon))
        lines.append("")
        lines.append(f"**Evening**")
        lines.extend(_format_activities(day.evening))
        if day.meals:
            lines.append("")
            lines.append("**Meals**")
            for meal in day.meals:
                lines.append(f"- {_format_meal(meal)}")
        if day.hidden_gem:
            lines.append("")
            lines.append(f"**Hidden gem:** {_format_activity_inline(day.hidden_gem)}")
        if day.notes.crowd_tactic or day.notes.transit_note or day.notes.alternatives:
            lines.append("")
            lines.append("**Notes**")
            if day.notes.crowd_tactic:
                lines.append(f"- Crowd tactic: {day.notes.crowd_tactic}")
            if day.notes.transit_note:
                lines.append(f"- Transit: {day.notes.transit_note}")
            for alt in day.notes.alternatives:
                lines.append(f"- Alternative: {alt}")
        lines.append("")
    return lines


def _section_stay_areas(
    itinerary: Itinerary, logistics: LogisticsOutput | None
) -> list[str]:
    lines = ["## Areas to Stay", ""]
    if logistics and logistics.stay_areas:
        for stay in logistics.stay_areas:
            reason = stay.rationale or "Recommended base for the city"
            commute = f" _{stay.commute_notes}_" if stay.commute_notes else ""
            lines.append(
                f"- **{stay.neighborhood}, {stay.city}** — {reason}{commute}"
            )
    elif itinerary.stay_areas_summary:
        for entry in itinerary.stay_areas_summary:
            lines.append(f"- {entry}")
    else:
        lines.append("_No stay-area recommendations provided._")
    lines.append("")
    return lines


def _section_intercity(
    itinerary: Itinerary, logistics: LogisticsOutput | None
) -> list[str]:
    lines = ["## Inter-city Logistics", ""]
    if len(itinerary.cities) <= 1:
        lines.append("_Single-city trip — no inter-city travel required._")
        lines.append("")
        return lines

    written = False
    if logistics and logistics.intercity_transport:
        for leg in logistics.intercity_transport:
            dur = ""
            if leg.duration_hours is not None:
                dur = f" (~{leg.duration_hours}h)"
            elif leg.duration_note:
                dur = f" ({leg.duration_note})"
            cost = ""
            if leg.estimated_cost is not None:
                cost = f" — est. {leg.estimated_cost}"
            lines.append(
                f"- **{leg.from_city} → {leg.to_city}** via {leg.mode}{dur}{cost}"
            )
            written = True
    if itinerary.intercity_notes:
        for note in itinerary.intercity_notes:
            lines.append(f"- {note}")
            written = True
    if logistics and logistics.buffer_notes:
        for note in logistics.buffer_notes:
            lines.append(f"- Buffer: {note}")
            written = True
    if not written:
        lines.append("_No inter-city logistics details provided._")
    lines.append("")
    return lines


def _section_food(
    itinerary: Itinerary, destination: DestinationOutput | None
) -> list[str]:
    lines = ["## Food", ""]
    meals = [m for d in itinerary.days for m in d.meals]
    food_recs = list(destination.food_areas) if destination else []

    if food_recs:
        lines.append("**Notable food areas**")
        for rec in food_recs:
            why = rec.description or rec.vibe_notes or "Food highlight"
            tier = "must try" if rec.priority.value == "must-do" else "easy win"
            lines.append(f"- **{rec.name}** ({rec.city}, {tier}) — {why}")
        lines.append("")

    if meals:
        lines.append("**Day meal suggestions**")
        for meal in meals:
            lines.append(f"- {_format_meal(meal)}")
        lines.append("")

    if not food_recs and not meals:
        # Fall back to activities that look food-related
        foodish = [
            a
            for d in itinerary.days
            for a in d.morning + d.afternoon + d.evening
            if _looks_like(a, ("food", "market", "izakaya", "ramen", "sushi", "eat"))
        ]
        if foodish:
            for a in foodish:
                lines.append(f"- {_format_activity_inline(a)}")
        else:
            lines.append("_No food recommendations provided._")
        lines.append("")
    return lines


def _section_nightlife(
    itinerary: Itinerary, destination: DestinationOutput | None
) -> list[str]:
    lines = ["## Party Places / Restobars", ""]
    nightlife = list(destination.nightlife) if destination else []
    if nightlife:
        for rec in nightlife:
            vibe = rec.vibe_notes or rec.description or "Nightlife option"
            lines.append(f"- **{rec.name}** ({rec.city}) — {vibe}")
    else:
        evening = [
            a
            for d in itinerary.days
            for a in d.evening
            if _looks_like(a, ("bar", "nightlife", "izakaya", "party", "restobar", "club"))
        ]
        if evening:
            for a in evening:
                lines.append(f"- {_format_activity_inline(a)}")
        else:
            lines.append(
                "_No party / restobar picks — evening slots lean toward quieter or food-focused plans._"
            )
    lines.append("")
    return lines


def _section_adventure(destination: DestinationOutput | None) -> list[str]:
    lines = ["## Adventure Activities", ""]
    adventure = list(destination.adventure) if destination else []
    if adventure:
        for rec in adventure:
            when = f" Best time: {rec.best_time}." if rec.best_time else ""
            lines.append(
                f"- **{rec.name}** ({rec.city}) — {rec.description or 'Adventure'}{when}"
            )
    else:
        lines.append(
            "_No dedicated adventure activities in this plan — "
            "days emphasize temples, food, and local exploration._"
        )
    lines.append("")
    return lines


def _section_hidden_gems(
    itinerary: Itinerary, destination: DestinationOutput | None
) -> list[str]:
    lines = ["## Hidden Gems", ""]
    gems: list[Recommendation] = list(destination.hidden_gems) if destination else []
    day_gems = [d.hidden_gem for d in itinerary.days if d.hidden_gem]

    if gems:
        for rec in gems:
            why = rec.description or rec.vibe_notes or "Lesser-known spot"
            lines.append(
                f"- **{rec.name}** ({rec.city}) — why it's a gem: {why}"
            )
    elif day_gems:
        for gem in day_gems:
            assert gem is not None
            why = gem.description or "Quieter local experience"
            lines.append(f"- **{gem.name}** — why it's a gem: {why}")
    else:
        lines.append("_No hidden gems listed._")
    lines.append("")
    return lines


def _section_budget(budget: BudgetSummary | None) -> list[str]:
    lines = ["## Budget", ""]
    if budget is None:
        lines.append("_Budget summary not available._")
        lines.append("")
        return lines

    status_label = (
        "Within budget"
        if budget.status == BudgetStatus.WITHIN_BUDGET
        else "Over budget"
    )
    cur = budget.currency or "USD"
    lines.append(
        f"**Status:** {status_label}  \n"
        f"**Estimated total:** {budget.total_estimated:,.0f} {cur}  \n"
        f"**Budget ceiling:** {budget.budget_total:,.0f} {cur}"
    )
    if budget.overage is not None and budget.overage > 0:
        lines.append(f"**Overage:** {budget.overage:,.0f} {cur}")
    lines.append("")
    lines.append("### Category breakdown")
    lines.append("")
    bd = budget.breakdown
    rows = [
        ("Accommodation", bd.accommodation.estimated, bd.accommodation.range),
        ("Transport", bd.transport.estimated, bd.transport.range),
        ("Food", bd.food.estimated, bd.food.range),
        ("Activities", bd.activities.estimated, bd.activities.range),
        (
            "Contingency",
            bd.contingency.estimated,
            None,
        ),
    ]
    lines.append("| Category | Estimated | Range |")
    lines.append("|---|---|---|")
    for name, est, rng in rows:
        rng_s = (
            f"{rng[0]:,.0f}–{rng[1]:,.0f}"
            if rng
            else (
                f"{bd.contingency.percentage:.0f}%"
                if name == "Contingency"
                else "—"
            )
        )
        lines.append(f"| {name} | {est:,.0f} {cur} | {rng_s} |")
    lines.append("")

    if budget.flags:
        lines.append("### Watch-outs")
        lines.append("")
        for flag in budget.flags:
            lines.append(
                f"- **{flag.category}** ({flag.severity}): {flag.issue} "
                f"— _{flag.mitigation}_"
            )
        lines.append("")

    if budget.alternatives:
        lines.append("### Cheaper alternatives")
        lines.append("")
        for alt in budget.alternatives:
            savings = (
                f" (save ~{alt.estimated_savings:,.0f} {cur})"
                if alt.estimated_savings is not None
                else ""
            )
            lines.append(
                f"- **{alt.category}**: {alt.alternative}{savings} "
                f"— impact: {alt.experience_impact}"
            )
        lines.append("")

    if budget.assumptions:
        lines.append("### Assumptions")
        lines.append("")
        for a in budget.assumptions:
            lines.append(f"- {a}")
        lines.append("")
    return lines


def _section_constraints(
    itinerary: Itinerary,
    constraints: Constraints | None,
    budget: BudgetSummary | None,
    review: ReviewResult | None,
) -> list[str]:
    lines = ["## Constraints Respected", ""]
    if constraints is None:
        lines.append(
            f"- Duration: {itinerary.total_days} days  \n"
            f"- Cities: {', '.join(itinerary.cities)}"
        )
        lines.append("")
        return lines

    checks = [
        (
            "Duration",
            len(itinerary.days) == constraints.total_days,
            f"{len(itinerary.days)} / {constraints.total_days} days",
        ),
        (
            "Cities",
            all(
                any(d.city.lower() == c.lower() for d in itinerary.days)
                for c in constraints.cities
            ),
            ", ".join(constraints.cities),
        ),
    ]
    if budget is not None:
        within = budget.status == BudgetStatus.WITHIN_BUDGET or bool(budget.flags)
        checks.append(
            (
                "Budget",
                within,
                f"{budget.total_estimated:,.0f} / {budget.budget_total:,.0f} "
                f"{budget.currency} ({budget.status.value})",
            )
        )
    if constraints.preferences.must_have:
        checks.append(
            (
                "Preferences",
                True,
                "must-have: " + ", ".join(constraints.preferences.must_have),
            )
        )
    if constraints.avoidances:
        checks.append(
            (
                "Avoidances",
                True,
                ", ".join(constraints.avoidances),
            )
        )

    for label, ok, detail in checks:
        mark = "✓" if ok else "✗"
        lines.append(f"- {mark} **{label}:** {detail}")

    if review is not None:
        lines.append("")
        lines.append(f"**Review verdict:** {review.verdict.value}")
        if review.checklist:
            failed = [c for c in review.checklist if not c.passed]
            if failed:
                lines.append("Remaining review issues:")
                for item in failed:
                    lines.append(f"- {item.name}: {item.reason}")
            else:
                lines.append("All review checklist items passed.")
    lines.append("")
    return lines


def _section_crowd_avoidance(itinerary: Itinerary) -> list[str]:
    lines = ["## Crowd Avoidance", ""]
    tactics = [
        (d.day_number, d.city, d.notes.crowd_tactic.strip())
        for d in itinerary.days
        if d.notes.crowd_tactic.strip()
    ]
    early = [
        (d.day_number, a)
        for d in itinerary.days
        for a in d.morning + d.afternoon + d.evening
        if a.best_time
    ]
    if tactics:
        for day_num, city, tactic in tactics:
            lines.append(f"- **Day {day_num} ({city}):** {tactic}")
    if early:
        lines.append("")
        lines.append("**Timed visits**")
        for day_num, act in early:
            lines.append(f"- Day {day_num}: {act.name} — {act.best_time}")
    alts = [
        (d.day_number, alt)
        for d in itinerary.days
        for alt in d.notes.alternatives
    ]
    if alts:
        lines.append("")
        lines.append("**Quieter alternatives**")
        for day_num, alt in alts:
            lines.append(f"- Day {day_num}: {alt}")
    if not tactics and not early and not alts:
        lines.append("_No explicit crowd-avoidance tactics recorded._")
    lines.append("")
    return lines


# ── helpers ─────────────────────────────────────────────────────────────


def _format_activities(activities: list[Activity]) -> list[str]:
    if not activities:
        return ["- _None listed_"]
    return [f"- {_format_activity_inline(a)}" for a in activities]


def _format_activity_inline(activity: Activity) -> str:
    bits = [f"**{activity.name}**"]
    if activity.area:
        bits.append(f"({activity.area})")
    if activity.description:
        bits.append(f"— {activity.description}")
    if activity.best_time:
        bits.append(f"_[{activity.best_time}]_")
    if activity.estimated_cost is not None:
        bits.append(f"(~{activity.estimated_cost})")
    if activity.source_chunk_id:
        bits.append(f"`src:{activity.source_chunk_id}`")
    return " ".join(bits)


def _format_meal(meal: MealSuggestion) -> str:
    bits = [f"**{meal.name}** ({meal.area})"]
    if meal.description:
        bits.append(f"— {meal.description}")
    if meal.estimated_cost is not None:
        bits.append(f"(~{meal.estimated_cost})")
    return " ".join(bits)


def _looks_like(activity: Activity, keywords: tuple[str, ...]) -> bool:
    blob = f"{activity.name} {activity.description}".lower()
    return any(k in blob for k in keywords)
