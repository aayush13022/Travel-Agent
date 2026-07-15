"""Phase 10 Output Formatter tests."""

from __future__ import annotations

import json

import pytest

from src.formatter import (
    REQUIRED_MARKDOWN_SECTIONS,
    format_run_json,
    format_run_markdown,
    to_ics,
    to_json,
    to_markdown,
    to_pdf,
)
from src.models.budget import (
    Alternative,
    BudgetBreakdown,
    BudgetStatus,
    BudgetSummary,
    CategoryEstimate,
    ContingencyEstimate,
    CostFlag,
)
from src.models.constraints import Constraints, Preferences
from src.models.destination import DestinationOutput
from src.models.itinerary import Activity, DayNotes, Itinerary, ItineraryDay, MealSuggestion
from src.models.logistics import LogisticsOutput, StayArea, TransportLeg
from src.models.recommendation import (
    CrowdLevel,
    Priority,
    Recommendation,
    RecommendationCategory,
)
from src.models.review import CheckItem, ReviewResult, ReviewVerdict
from src.models.run import AgentOutputs, PlanningRun, RunStatus


def _sample_itinerary() -> Itinerary:
    return Itinerary(
        destination_country="Japan",
        cities=["Tokyo", "Kyoto"],
        total_days=5,
        days=[
            ItineraryDay(
                day_number=1,
                city="Tokyo",
                morning=[
                    Activity(
                        name="Senso-ji",
                        description="temple visit",
                        best_time="7:00 AM",
                        source_chunk_id="tokyo-1",
                    )
                ],
                afternoon=[
                    Activity(name="Ebisu food crawl", description="izakaya lunch")
                ],
                evening=[Activity(name="Yanaka stroll", description="quiet streets")],
                meals=[
                    MealSuggestion(
                        name="Ebisu izakaya",
                        area="Ebisu",
                        description="must-try yakitori",
                    )
                ],
                hidden_gem=Activity(
                    name="Yanaka Ginza",
                    description="local shopping street away from tour buses",
                ),
                notes=DayNotes(
                    crowd_tactic="Arrive at Senso-ji before 8 AM on a weekday",
                    alternatives=["Nezu Shrine"],
                ),
            ),
            ItineraryDay(
                day_number=4,
                city="Kyoto",
                morning=[
                    Activity(
                        name="Fushimi Inari",
                        description="temple shrine",
                        best_time="6:30 AM",
                    )
                ],
                afternoon=[
                    Activity(name="Nishiki market", description="food tasting")
                ],
                evening=[Activity(name="Gion walk", description="temple district")],
                notes=DayNotes(crowd_tactic="Start Fushimi Inari at dawn"),
            ),
        ],
        stay_areas_summary=["Asakusa, Tokyo", "Gion, Kyoto"],
        intercity_notes=["Tokyo → Kyoto via Shinkansen (~2.5h)"],
    )


def _sample_budget() -> BudgetSummary:
    return BudgetSummary(
        breakdown=BudgetBreakdown(
            accommodation=CategoryEstimate(estimated=900, range=(800, 1000)),
            transport=CategoryEstimate(estimated=350, range=(300, 400)),
            food=CategoryEstimate(estimated=450),
            activities=CategoryEstimate(estimated=150),
            contingency=ContingencyEstimate(estimated=150, percentage=10),
        ),
        total_estimated=2000,
        budget_total=3000,
        status=BudgetStatus.WITHIN_BUDGET,
        assumptions=["Budget treated as per-person unless otherwise stated."],
        flags=[
            CostFlag(
                category="accommodation",
                issue="Peak-season mid-range hotels can spike",
                mitigation="Book Asakusa mid-range early",
                severity="medium",
            )
        ],
        alternatives=[
            Alternative(
                category="accommodation",
                original="Central luxury",
                alternative="Asakusa business hotel",
                estimated_savings=200,
                experience_impact="low",
            )
        ],
        currency="USD",
    )


def _sample_logistics() -> LogisticsOutput:
    return LogisticsOutput(
        stay_areas=[
            StayArea(
                city="Tokyo",
                neighborhood="Asakusa",
                rationale="Temple + food access",
                commute_notes="35–50 min to west Tokyo",
            ),
            StayArea(
                city="Kyoto",
                neighborhood="Gion",
                rationale="Walkable to major temples",
            ),
        ],
        intercity_transport=[
            TransportLeg(
                from_city="Tokyo",
                to_city="Kyoto",
                mode="Shinkansen",
                duration_hours=2.5,
                estimated_cost=95,
            )
        ],
        buffer_notes=["Add rest buffer on transfer day"],
    )


def _sample_destination() -> DestinationOutput:
    return DestinationOutput(
        food_areas=[
            Recommendation(
                id="f1",
                name="Ebisu izakaya belt",
                city="Tokyo",
                category=RecommendationCategory.FOOD,
                description="Dense alley of izakayas",
                priority=Priority.MUST_DO,
                crowd_level=CrowdLevel.MODERATE,
            )
        ],
        nightlife=[
            Recommendation(
                id="n1",
                name="Golden Gai",
                city="Tokyo",
                category=RecommendationCategory.NIGHTLIFE,
                description="Tiny stacked bars",
                vibe_notes="intimate, late-night",
            )
        ],
        adventure=[
            Recommendation(
                id="a1",
                name="Mt Takao day hike",
                city="Tokyo",
                category=RecommendationCategory.ADVENTURE,
                description="Half-day nature escape",
                best_time="weekday morning",
            )
        ],
        hidden_gems=[
            Recommendation(
                id="h1",
                name="Yanaka Ginza",
                city="Tokyo",
                category=RecommendationCategory.HIDDEN_GEM,
                description="Showa-era shopping street without tour groups",
            )
        ],
    )


def _sample_constraints() -> Constraints:
    return Constraints(
        destination_country="Japan",
        cities=["Tokyo", "Kyoto"],
        total_days=5,
        budget_total=3000,
        preferences=Preferences(must_have=["food", "temples"]),
        avoidances=["crowds"],
    )


def test_markdown_includes_all_desired_output_sections() -> None:
    md = to_markdown(
        _sample_itinerary(),
        budget=_sample_budget(),
        logistics=_sample_logistics(),
        destination=_sample_destination(),
        constraints=_sample_constraints(),
        review=ReviewResult(
            verdict=ReviewVerdict.PASS,
            checklist=[CheckItem(name="day_count", passed=True, reason="ok")],
        ),
    )
    for section in REQUIRED_MARKDOWN_SECTIONS:
        assert section in md, f"missing section: {section}"

    # Spot-check content richness
    assert "Morning" in md and "Afternoon" in md and "Evening" in md
    assert "Asakusa" in md
    assert "Shinkansen" in md
    assert "Ebisu" in md
    assert "Golden Gai" in md
    assert "Mt Takao" in md
    assert "Yanaka Ginza" in md
    assert "Category breakdown" in md
    assert "Watch-outs" in md
    assert "Cheaper alternatives" in md
    assert "Crowd tactic" in md or "Crowd Avoidance" in md
    assert "food" in md.lower() and "temples" in md.lower()


def test_json_itinerary_validates_against_model() -> None:
    itinerary = _sample_itinerary()
    raw = to_json(
        itinerary,
        budget=_sample_budget(),
        logistics=_sample_logistics(),
    )
    payload = json.loads(raw)
    assert "itinerary" in payload
    assert "budget" in payload
    assert "logistics" in payload

    restored = Itinerary.model_validate(payload["itinerary"])
    assert restored.model_dump() == itinerary.model_dump()
    assert restored.total_days == 5
    assert restored.cities == ["Tokyo", "Kyoto"]


def test_json_itinerary_only_still_valid() -> None:
    itinerary = _sample_itinerary()
    payload = json.loads(to_json(itinerary))
    restored = Itinerary.model_validate(payload["itinerary"])
    assert restored.destination_country == "Japan"


def test_format_run_helpers() -> None:
    itinerary = _sample_itinerary()
    run = PlanningRun(
        raw_request="Plan a 5-day trip to Japan.",
        status=RunStatus.APPROVED,
        constraints=_sample_constraints(),
        agent_outputs=AgentOutputs(
            budget=_sample_budget(),
            logistics=_sample_logistics(),
            destination=_sample_destination(),
            review=ReviewResult(verdict=ReviewVerdict.PASS, checklist=[]),
        ),
        final_itinerary=itinerary,
    )
    md = format_run_markdown(run)
    assert "## Daily Plan" in md
    payload = json.loads(format_run_json(run))
    assert Itinerary.model_validate(payload["itinerary"]).total_days == 5


def test_partially_validated_callout() -> None:
    itinerary = _sample_itinerary().model_copy(
        update={
            "partially_validated": True,
            "remaining_issues": ["city_coverage: Kyoto thin"],
        }
    )
    md = to_markdown(itinerary)
    assert "Partially validated" in md
    assert "Kyoto thin" in md


def test_single_city_skips_intercity_detail() -> None:
    itinerary = Itinerary(
        destination_country="Japan",
        cities=["Tokyo"],
        total_days=3,
        days=[
            ItineraryDay(
                day_number=1,
                city="Tokyo",
                morning=[Activity(name="Senso-ji")],
                afternoon=[Activity(name="Ueno")],
                evening=[Activity(name="Ebisu")],
            )
        ],
    )
    md = to_markdown(itinerary)
    assert "Single-city trip" in md


def test_pdf_and_ics_stubs_raise() -> None:
    itinerary = _sample_itinerary()
    with pytest.raises(NotImplementedError):
        to_pdf(itinerary)
    with pytest.raises(NotImplementedError):
        to_ics(itinerary)
