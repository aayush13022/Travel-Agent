"""Phase 2 acceptance tests: imports, enums, round-trips, Japan fixture."""

from __future__ import annotations

import json

import pytest

from src.models import (
    Activity,
    AgentOutputs,
    Alternative,
    BudgetBreakdown,
    BudgetStatus,
    BudgetSummary,
    CategoryEstimate,
    CheckItem,
    CityNeighborhood,
    CitySplit,
    Constraints,
    ContingencyEstimate,
    Correction,
    CostFlag,
    CrowdLevel,
    DayNotes,
    DayOrder,
    DestinationOutput,
    GroupType,
    Itinerary,
    ItineraryDay,
    LLMCallLogEntry,
    LogisticsOutput,
    MealSuggestion,
    Pace,
    PlanningRun,
    Preferences,
    Priority,
    RAGMetadata,
    RAGSource,
    Recommendation,
    RecommendationCategory,
    ReviewResult,
    ReviewVerdict,
    RunStatus,
    StayArea,
    TransportLeg,
    TravelerProfile,
    TripRecord,
)


def _japan_constraints() -> Constraints:
    return Constraints(
        destination_country="Japan",
        cities=["Tokyo", "Kyoto"],
        total_days=5,
        budget_total=3000,
        currency="USD",
        preferences=Preferences(
            must_have=["food", "temples"],
            nice_to_have=["nightlife", "hidden gems", "adventure"],
        ),
        avoidances=["crowds"],
        traveler_profile=TravelerProfile(
            group_type=GroupType.SOLO,
            pace=Pace.MODERATE,
            dietary=[],
        ),
        party_size=1,
    )


def test_enums_match_architecture() -> None:
    assert {e.value for e in RunStatus} == {
        "parsing",
        "delegating",
        "synthesizing",
        "reviewing",
        "approved",
        "needs_revision",
        "failed",
    }
    assert {e.value for e in RecommendationCategory} == {
        "temple",
        "food",
        "nightlife",
        "adventure",
        "hidden_gem",
        "neighborhood",
    }
    assert {e.value for e in Priority} == {"must-do", "nice-to-have"}
    assert {e.value for e in CrowdLevel} == {"low", "moderate", "high"}
    assert {e.value for e in BudgetStatus} == {"within_budget", "over_budget"}
    assert {e.value for e in ReviewVerdict} == {"PASS", "NEEDS_REVISION"}
    assert {e.value for e in GroupType} == {"solo", "couple", "family", "group"}
    assert {e.value for e in Pace} == {"relaxed", "moderate", "fast"}


def test_japan_constraints_validate() -> None:
    c = _japan_constraints()
    assert c.destination_country == "Japan"
    assert c.cities == ["Tokyo", "Kyoto"]
    assert c.total_days == 5
    assert c.budget_total == 3000
    assert c.currency == "USD"
    assert "food" in c.preferences.must_have
    assert "temples" in c.preferences.must_have
    assert "crowds" in c.avoidances


def test_constraints_currency_default() -> None:
    c = Constraints(
        destination_country="Japan",
        cities=["Tokyo"],
        total_days=3,
        budget_total=1000,
        preferences=Preferences(must_have=["food"]),
    )
    assert c.currency == "USD"
    assert c.traveler_profile is None
    assert c.party_size == 1


@pytest.mark.parametrize(
    "factory",
    [
        _japan_constraints,
        lambda: Recommendation(
            id="rec_1",
            name="Senso-ji",
            city="Tokyo",
            category=RecommendationCategory.TEMPLE,
            description="Historic temple in Asakusa",
            vibe_notes="iconic but busy",
            crowd_level=CrowdLevel.HIGH,
            best_time="early morning",
            estimated_cost=0,
            priority=Priority.MUST_DO,
            alternatives=["rec_quiet_1"],
            source_chunk_id="dest_tokyo_temples_001",
        ),
        lambda: RAGMetadata(
            collections_queried=["destinations", "hidden_gems"],
            chunks_retrieved=2,
            knowledge_version="2026-07-13-v1",
            sources=[
                RAGSource(
                    chunk_id="dest_tokyo_food_003",
                    title="Tokyo Food Neighborhoods",
                    collection="destinations",
                    score=0.87,
                )
            ],
        ),
        lambda: BudgetSummary(
            breakdown=BudgetBreakdown(
                accommodation=CategoryEstimate(estimated=1050, range=(900, 1200)),
                transport=CategoryEstimate(estimated=400, range=(300, 500)),
                food=CategoryEstimate(estimated=600, range=(500, 700)),
                activities=CategoryEstimate(estimated=200, range=(100, 300)),
                contingency=ContingencyEstimate(estimated=250, percentage=10),
            ),
            total_estimated=2500,
            budget_total=3000,
            status=BudgetStatus.WITHIN_BUDGET,
            overage=None,
            assumptions=["Per-person budget", "Mid-range hotels"],
            flags=[
                CostFlag(
                    category="accommodation",
                    issue="Central Tokyo hotels spike cost",
                    mitigation="Stay in Asakusa or Ueno",
                )
            ],
            alternatives=[
                Alternative(
                    category="accommodation",
                    original="Ginza hotel",
                    alternative="Asakusa ryokan",
                    estimated_savings=200,
                    experience_impact="low",
                )
            ],
            currency="USD",
        ),
        lambda: LogisticsOutput(
            city_split=[
                CitySplit(city="Tokyo", nights=3, rationale="More food neighborhoods"),
                CitySplit(city="Kyoto", nights=2, rationale="Temple-focused days"),
            ],
            stay_areas=[
                StayArea(
                    city="Tokyo",
                    neighborhood="Asakusa",
                    rationale="Temple vibe, quieter nights",
                    commute_notes="20–30 min to central Tokyo",
                )
            ],
            intercity_transport=[
                TransportLeg(
                    from_city="Tokyo",
                    to_city="Kyoto",
                    mode="Shinkansen",
                    duration_hours=2.5,
                    estimated_cost=140,
                )
            ],
            day_sequence=[
                DayOrder(day_number=1, city="Tokyo", focus_areas=["Asakusa", "Ueno"])
            ],
            buffer_notes=["Add 60 min buffer on travel day"],
        ),
        lambda: DestinationOutput(
            neighborhoods=[
                CityNeighborhood(
                    city="Tokyo",
                    name="Ebisu",
                    pros=["food", "calmer nightlife"],
                    cons=["less temple access"],
                )
            ],
            temples_shrines=[
                Recommendation(
                    id="t1",
                    name="Meiji Jingu",
                    city="Tokyo",
                    category=RecommendationCategory.TEMPLE,
                    description="Forest shrine",
                    priority=Priority.MUST_DO,
                    crowd_level=CrowdLevel.MODERATE,
                    best_time="early morning",
                )
            ],
            food_areas=[],
            nightlife=[],
            adventure=[],
            hidden_gems=[],
            priority_labels={"t1": Priority.MUST_DO},
        ),
        lambda: ReviewResult(
            verdict=ReviewVerdict.PASS,
            checklist=[
                CheckItem(name="day_count", passed=True, reason="Exactly 5 days"),
                CheckItem(name="city_coverage", passed=True, reason="Tokyo + Kyoto"),
            ],
            corrections=[],
            approved_itinerary=None,
        ),
        lambda: PlanningRun(
            raw_request=(
                "Plan a 5-day trip to Japan. Tokyo + Kyoto. "
                "$3,000 budget. Love food and temples, hate crowds."
            ),
            status=RunStatus.PARSING,
            constraints=_japan_constraints(),
            agent_outputs=AgentOutputs(),
            llm_call_log=[
                LLMCallLogEntry(
                    agent="orchestrator",
                    model="llama-3.3-70b-versatile",
                    prompt_tokens=100,
                    completion_tokens=50,
                    latency_ms=320.5,
                )
            ],
            revision_count=0,
        ),
    ],
)
def test_model_json_round_trip(factory) -> None:
    model = factory()
    dumped = model.model_dump_json()
    restored = type(model).model_validate_json(dumped)
    assert restored.model_dump() == model.model_dump()
    # Also ensure plain JSON parse is valid
    assert isinstance(json.loads(dumped), dict)


def test_itinerary_day_round_trip() -> None:
    day = ItineraryDay(
        day_number=1,
        city="Tokyo",
        morning=[Activity(name="Senso-ji", description="Early temple visit")],
        afternoon=[Activity(name="Ueno Park")],
        evening=[Activity(name="Ebisu izakaya crawl")],
        meals=[MealSuggestion(name="Tempura", area="Asakusa")],
        hidden_gem=Activity(name="Yanaka Ginza stroll"),
        notes=DayNotes(
            crowd_tactic="Arrive at Senso-ji before 8 AM",
            transit_note="Ginza line Asakusa → Ueno",
            alternatives=["Indoor museums if rain"],
        ),
    )
    itinerary = Itinerary(
        destination_country="Japan",
        cities=["Tokyo", "Kyoto"],
        total_days=5,
        days=[day],
        stay_areas_summary=["Asakusa (Tokyo)", "Higashiyama (Kyoto)"],
        intercity_notes=["Tokyo → Kyoto Shinkansen ~2.5h"],
    )
    restored = Itinerary.model_validate_json(itinerary.model_dump_json())
    assert restored.model_dump() == itinerary.model_dump()


def test_trip_record_round_trip() -> None:
    itinerary = Itinerary(
        destination_country="Japan",
        cities=["Tokyo", "Kyoto"],
        total_days=5,
        days=[],
    )
    budget = BudgetSummary(
        breakdown=BudgetBreakdown(
            accommodation=CategoryEstimate(estimated=1000),
            transport=CategoryEstimate(estimated=400),
            food=CategoryEstimate(estimated=500),
            activities=CategoryEstimate(estimated=200),
            contingency=ContingencyEstimate(estimated=200, percentage=10),
        ),
        total_estimated=2300,
        budget_total=3000,
        status=BudgetStatus.WITHIN_BUDGET,
    )
    trip = TripRecord(
        run_id="run-123",
        destination="Japan",
        cities=["Tokyo", "Kyoto"],
        itinerary=itinerary,
        budget_summary=budget,
    )
    restored = TripRecord.model_validate_json(trip.model_dump_json())
    assert restored.model_dump() == trip.model_dump()


def test_review_needs_revision_with_corrections() -> None:
    result = ReviewResult(
        verdict=ReviewVerdict.NEEDS_REVISION,
        checklist=[
            CheckItem(name="city_coverage", passed=False, reason="Kyoto missing"),
        ],
        corrections=[
            Correction(
                area="cities",
                issue="Kyoto not in itinerary",
                suggestion="Add 2 Kyoto days with temple focus",
            )
        ],
        approved_itinerary=None,
    )
    assert result.verdict == ReviewVerdict.NEEDS_REVISION
    restored = ReviewResult.model_validate_json(result.model_dump_json())
    assert restored.corrections[0].area == "cities"


def test_all_public_exports_importable() -> None:
    import src.models as models

    for name in models.__all__:
        assert hasattr(models, name), f"missing export: {name}"
