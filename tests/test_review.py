"""Phase 8 Review Agent tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.agents.review import CHECKLIST_NAMES, ReviewAgent
from src.models.budget import (
    BudgetBreakdown,
    BudgetStatus,
    BudgetSummary,
    CategoryEstimate,
    ContingencyEstimate,
)
from src.models.constraints import Constraints, Preferences
from src.models.itinerary import Activity, Itinerary, ItineraryDay
from src.models.logistics import CitySplit, DayOrder, LogisticsOutput, StayArea
from src.models.review import ReviewVerdict
from src.models.run import RunStatus
from src.storage.run_store import RunStore
from tests.mocks import MockGroqClient

JAPAN_CONSTRAINTS = Constraints(
    destination_country="Japan",
    cities=["Tokyo", "Kyoto"],
    total_days=5,
    budget_total=3000,
    currency="USD",
    preferences=Preferences(must_have=["food", "temples"]),
    avoidances=["crowds"],
)


def _pass_checklist() -> list[dict]:
    return [
        {"name": name, "passed": True, "reason": f"{name} ok"}
        for name in CHECKLIST_NAMES
    ]


def _valid_draft() -> Itinerary:
    days: list[ItineraryDay] = []
    for i in range(1, 4):
        days.append(
            ItineraryDay(
                day_number=i,
                city="Tokyo",
                morning=[
                    Activity(
                        name="Senso-ji temple",
                        description="temple morning visit",
                        best_time="7:00 AM",
                        source_chunk_id="tokyo-chunk-1",
                    )
                ],
                afternoon=[
                    Activity(
                        name="Ebisu food crawl",
                        description="food streets",
                        source_chunk_id="tokyo-chunk-2",
                    )
                ],
                evening=[Activity(name="Yanaka stroll", description="quiet evening")],
                notes={"crowd_tactic": "Arrive before 8 AM at Senso-ji"},
            )
        )
    for i in range(4, 6):
        days.append(
            ItineraryDay(
                day_number=i,
                city="Kyoto",
                morning=[
                    Activity(
                        name="Fushimi Inari",
                        description="temple shrine",
                        best_time="6:30 AM",
                        source_chunk_id="kyoto-chunk-1",
                    )
                ],
                afternoon=[
                    Activity(
                        name="Nishiki food market",
                        description="food tasting",
                        source_chunk_id="kyoto-chunk-2",
                    )
                ],
                evening=[Activity(name="Gion walk", description="temple district")],
                notes={"crowd_tactic": "Start Fushimi Inari at dawn"},
            )
        )
    return Itinerary(
        destination_country="Japan",
        cities=["Tokyo", "Kyoto"],
        total_days=5,
        days=days,
        stay_areas_summary=["Asakusa, Tokyo", "Gion, Kyoto"],
        intercity_notes=["Tokyo → Kyoto via Shinkansen on day 4"],
    )


def _budget_within() -> BudgetSummary:
    return BudgetSummary(
        breakdown=BudgetBreakdown(
            accommodation=CategoryEstimate(estimated=900),
            transport=CategoryEstimate(estimated=350),
            food=CategoryEstimate(estimated=450),
            activities=CategoryEstimate(estimated=150),
            contingency=ContingencyEstimate(estimated=150, percentage=10),
        ),
        total_estimated=2000,
        budget_total=3000,
        status=BudgetStatus.WITHIN_BUDGET,
        currency="USD",
    )


def _logistics_for_draft(draft: Itinerary) -> LogisticsOutput:
    return LogisticsOutput(
        city_split=[
            CitySplit(city="Tokyo", nights=3, rationale="food variety"),
            CitySplit(city="Kyoto", nights=2, rationale="temple focus"),
        ],
        stay_areas=[
            StayArea(city="Tokyo", neighborhood="Asakusa", rationale="temple access"),
            StayArea(city="Kyoto", neighborhood="Gion", rationale="walkable temples"),
        ],
        day_sequence=[
            DayOrder(day_number=d.day_number, city=d.city, focus_areas=[d.city])
            for d in draft.days
        ],
    )


def _seed_run(
    store: RunStore,
    *,
    draft: Itinerary,
    constraints: Constraints = JAPAN_CONSTRAINTS,
    budget: BudgetSummary | None = None,
) -> str:
    run = store.create(
        "Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget. "
        "Love food and temples, hate crowds."
    )
    store.save_constraints(run.run_id, constraints)
    store.save_agent_output(run.run_id, "logistics", _logistics_for_draft(draft))
    store.save_agent_output(run.run_id, "budget", budget or _budget_within())
    store.save_draft(run.run_id, draft)
    return run.run_id


@pytest.fixture
def store(tmp_path: Path) -> RunStore:
    return RunStore(db_path=tmp_path / "runs.db")


@pytest.mark.asyncio
async def test_review_pass_valid_draft(store: RunStore) -> None:
    draft = _valid_draft()
    run_id = _seed_run(store, draft=draft)
    llm = MockGroqClient(
        responses={
            "review": {
                "verdict": "PASS",
                "checklist": _pass_checklist(),
                "corrections": [],
                "approved_itinerary": draft.model_dump(mode="json"),
            }
        },
        store=store,
    )
    agent = ReviewAgent(llm=llm, store=store)

    result = await agent.run(run_id)

    assert result.verdict == ReviewVerdict.PASS
    assert len(result.checklist) == len(CHECKLIST_NAMES)
    assert all(item.passed for item in result.checklist)
    assert result.corrections == []
    assert result.approved_itinerary is not None
    assert result.approved_itinerary.total_days == 5

    persisted = store.get(run_id)
    assert persisted.status == RunStatus.APPROVED
    assert persisted.agent_outputs.review is not None
    assert persisted.agent_outputs.review.verdict == ReviewVerdict.PASS
    assert persisted.final_itinerary is not None
    assert len(persisted.llm_call_log) >= 1
    assert persisted.llm_call_log[-1].agent == "review"


@pytest.mark.asyncio
async def test_review_needs_revision_missing_city(store: RunStore) -> None:
    """Draft with only Tokyo days should fail city_coverage for Tokyo + Kyoto."""
    draft = Itinerary(
        destination_country="Japan",
        cities=["Tokyo", "Kyoto"],
        total_days=5,
        days=[
            ItineraryDay(
                day_number=i,
                city="Tokyo",
                morning=[Activity(name="Senso-ji", description="temple")],
                afternoon=[Activity(name="Ueno", description="food")],
                evening=[Activity(name="Shibuya", description="night")],
                notes={"crowd_tactic": "early start"},
            )
            for i in range(1, 6)
        ],
    )
    run_id = _seed_run(store, draft=draft)
    llm = MockGroqClient(
        responses={
            "review": {
                "verdict": "PASS",
                "checklist": _pass_checklist(),
                "corrections": [],
                "approved_itinerary": draft.model_dump(mode="json"),
            }
        },
        store=store,
    )
    agent = ReviewAgent(llm=llm, store=store)

    result = await agent.run(run_id)

    assert result.verdict == ReviewVerdict.NEEDS_REVISION
    city_item = next(c for c in result.checklist if c.name == "city_coverage")
    assert city_item.passed is False
    assert "Kyoto" in city_item.reason
    assert result.corrections
    assert any("Kyoto" in c.issue or c.area == "city_coverage" for c in result.corrections)
    assert result.approved_itinerary is None

    persisted = store.get(run_id)
    assert persisted.status == RunStatus.NEEDS_REVISION
    assert persisted.revision_count == 1
    assert persisted.agent_outputs.review is not None


@pytest.mark.asyncio
async def test_review_persisted_on_llm_needs_revision(store: RunStore) -> None:
    draft = _valid_draft()
    # Remove evening on day 3 so deterministic completeness also fails.
    draft.days[2] = draft.days[2].model_copy(update={"evening": []})
    run_id = _seed_run(store, draft=draft)
    llm = MockGroqClient(
        responses={
            "review": {
                "verdict": "NEEDS_REVISION",
                "checklist": [
                    {
                        "name": "completeness",
                        "passed": False,
                        "reason": "Day 3 missing evening block",
                    },
                    *[
                        {"name": n, "passed": True, "reason": "ok"}
                        for n in CHECKLIST_NAMES
                        if n != "completeness"
                    ],
                ],
                "corrections": [
                    {
                        "area": "completeness",
                        "issue": "Day 3 missing evening block",
                        "suggestion": "Add an evening food or neighborhood stroll",
                    }
                ],
                "approved_itinerary": None,
            }
        },
        store=store,
    )
    agent = ReviewAgent(llm=llm, store=store)

    result = await agent.run(run_id)

    assert result.verdict == ReviewVerdict.NEEDS_REVISION
    persisted = store.get(run_id)
    assert persisted.agent_outputs.review == result
    assert persisted.status == RunStatus.NEEDS_REVISION
