"""Phase 9 Orchestrator tests."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from src.agents.review import CHECKLIST_NAMES
from src.config import ROOT_DIR
from src.models.budget import BudgetSummary
from src.models.constraints import Constraints as ConstraintsModel
from src.models.destination import DestinationOutput
from src.models.itinerary import Itinerary
from src.models.logistics import LogisticsOutput
from src.models.review import Correction, ReviewVerdict
from src.models.run import RunStatus
from src.orchestrator import Orchestrator, PRIORITY_NOTE
from src.orchestrator.synthesizer import ItinerarySynthesizer
from src.rag.embedder import HashEmbedder
from src.rag.ingest import ingest_all
from src.rag.retriever import Retriever
from src.storage.artifact_store import ArtifactStore
from src.storage.run_store import RunStore
from src.storage.trip_history import TripHistory
from tests.mocks import MockGroqClient


class ScriptedSynthesizer(ItinerarySynthesizer):
    """Returns a fixed queue of drafts (skips LLM merge/priority fixes)."""

    def __init__(self, store: RunStore, drafts: list[Itinerary]) -> None:
        self.store = store
        self._drafts = list(drafts)
        self._i = 0
        self.llm = None  # type: ignore[assignment]

    def synthesize(  # type: ignore[override]
        self,
        run_id: str,
        *,
        constraints: ConstraintsModel,
        destination: DestinationOutput,
        logistics: LogisticsOutput,
        budget: BudgetSummary,
        corrections: list[Correction] | None = None,
    ) -> Itinerary:
        if self._i >= len(self._drafts):
            draft = self._drafts[-1]
        else:
            draft = self._drafts[self._i]
            self._i += 1
        self.store.save_draft(run_id, draft)
        return draft

KNOWLEDGE = ROOT_DIR / "data" / "knowledge"

JAPAN_REQUEST = (
    "Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget. "
    "Love food and temples, hate crowds."
)

CONSTRAINTS_JSON = {
    "destination_country": "Japan",
    "cities": ["Tokyo", "Kyoto"],
    "total_days": 5,
    "budget_total": 3000,
    "currency": "USD",
    "preferences": {
        "must_have": ["food", "temples"],
        "nice_to_have": ["nightlife", "hidden gems"],
    },
    "avoidances": ["crowds"],
    "traveler_profile": {
        "group_type": "solo",
        "pace": "moderate",
        "dietary": [],
    },
    "season": None,
    "party_size": 1,
}

DESTINATION_JSON = {
    "neighborhoods": [
        {
            "city": "Tokyo",
            "name": "Asakusa",
            "pros": ["temples", "food"],
            "cons": ["crowds"],
            "vibe_notes": "classic",
        },
        {
            "city": "Kyoto",
            "name": "Gion",
            "pros": ["temples", "atmosphere"],
            "cons": ["tourist heavy"],
            "vibe_notes": "historic",
        },
    ],
    "temples_shrines": [
        {
            "id": "t1",
            "name": "Senso-ji",
            "city": "Tokyo",
            "category": "temple",
            "description": "Iconic Asakusa temple",
            "crowd_level": "high",
            "best_time": "early morning",
            "priority": "must-do",
            "alternatives": ["Yanaka temples"],
            "source_chunk_id": "tokyo-chunk-1",
        },
        {
            "id": "t2",
            "name": "Fushimi Inari",
            "city": "Kyoto",
            "category": "temple",
            "description": "Shrine with torii gates",
            "crowd_level": "high",
            "best_time": "dawn",
            "priority": "must-do",
            "alternatives": ["Daigo-ji"],
            "source_chunk_id": "kyoto-chunk-1",
        },
    ],
    "food_areas": [
        {
            "id": "f1",
            "name": "Ebisu izakaya belt",
            "city": "Tokyo",
            "category": "food",
            "description": "Food streets",
            "priority": "must-do",
            "crowd_level": "moderate",
            "best_time": "early evening",
            "source_chunk_id": "tokyo-chunk-2",
        },
        {
            "id": "f2",
            "name": "Nishiki market",
            "city": "Kyoto",
            "category": "food",
            "description": "Food tasting",
            "priority": "must-do",
            "crowd_level": "moderate",
            "source_chunk_id": "kyoto-chunk-2",
        },
    ],
    "nightlife": [],
    "adventure": [],
    "hidden_gems": [
        {
            "id": "h1",
            "name": "Yanaka Ginza",
            "city": "Tokyo",
            "category": "hidden_gem",
            "description": "Local stroll",
            "priority": "nice-to-have",
            "crowd_level": "low",
            "source_chunk_id": "tokyo-chunk-3",
        },
        {
            "id": "h2",
            "name": "Philosopher's Path side streets",
            "city": "Kyoto",
            "category": "hidden_gem",
            "description": "Quiet temple approach",
            "priority": "nice-to-have",
            "crowd_level": "low",
            "source_chunk_id": "kyoto-chunk-3",
        },
    ],
    "priority_labels": {},
}

LOGISTICS_JSON = {
    "city_split": [
        {"city": "Tokyo", "nights": 3, "rationale": "food variety"},
        {"city": "Kyoto", "nights": 2, "rationale": "temple focus"},
    ],
    "stay_areas": [
        {
            "city": "Tokyo",
            "neighborhood": "Asakusa",
            "rationale": "temple access",
            "commute_notes": "35–50 min west",
        },
        {
            "city": "Kyoto",
            "neighborhood": "Gion",
            "rationale": "walkable temples",
            "commute_notes": "central",
        },
    ],
    "intercity_transport": [
        {
            "from_city": "Tokyo",
            "to_city": "Kyoto",
            "mode": "Shinkansen",
            "duration_hours": 2.5,
            "estimated_cost": 95,
        }
    ],
    "day_sequence": [
        {"day_number": 1, "city": "Tokyo", "focus_areas": ["Asakusa"], "activity_ids": ["t1"]},
        {"day_number": 2, "city": "Tokyo", "focus_areas": ["Ebisu"], "activity_ids": ["f1"]},
        {"day_number": 3, "city": "Tokyo", "focus_areas": ["Yanaka"], "activity_ids": ["h1"]},
        {"day_number": 4, "city": "Kyoto", "focus_areas": ["Fushimi"], "activity_ids": ["t2"]},
        {"day_number": 5, "city": "Kyoto", "focus_areas": ["Gion"], "activity_ids": ["f2"]},
    ],
    "buffer_notes": ["Add transfer buffer on Tokyo→Kyoto day"],
}

BUDGET_JSON = {
    "breakdown": {
        "accommodation": {"estimated": 900, "range": [800, 1000]},
        "transport": {"estimated": 350, "range": [300, 400]},
        "food": {"estimated": 450, "range": [400, 500]},
        "activities": {"estimated": 150, "range": [100, 200]},
        "contingency": {"estimated": 150, "percentage": 10},
    },
    "total_estimated": 2000,
    "budget_total": 3000,
    "status": "within_budget",
    "overage": None,
    "assumptions": ["Budget treated as per-person unless otherwise stated."],
    "flags": [],
    "alternatives": [],
    "currency": "USD",
}


def _day(
    num: int,
    city: str,
    *,
    temple: str,
    food: str,
    evening: str,
    chunk_t: str,
    chunk_f: str,
) -> dict[str, Any]:
    return {
        "day_number": num,
        "city": city,
        "morning": [
            {
                "name": temple,
                "description": "temple visit",
                "best_time": "7:00 AM",
                "source_chunk_id": chunk_t,
            }
        ],
        "afternoon": [
            {
                "name": food,
                "description": "food area",
                "source_chunk_id": chunk_f,
            }
        ],
        "evening": [{"name": evening, "description": "evening stroll"}],
        "meals": [{"name": food, "area": city, "description": "dinner"}],
        "hidden_gem": None,
        "notes": {
            "crowd_tactic": f"Arrive early at {temple}",
            "transit_note": None,
            "alternatives": [],
        },
    }


def _good_itinerary() -> dict[str, Any]:
    return {
        "destination_country": "Japan",
        "cities": ["Tokyo", "Kyoto"],
        "total_days": 5,
        "days": [
            _day(1, "Tokyo", temple="Senso-ji", food="Ebisu food", evening="Yanaka", chunk_t="tokyo-chunk-1", chunk_f="tokyo-chunk-2"),
            _day(2, "Tokyo", temple="Asakusa morning temple", food="Toyosu food", evening="Ebisu night", chunk_t="tokyo-chunk-1", chunk_f="tokyo-chunk-2"),
            _day(3, "Tokyo", temple="Meiji shrine side", food="Shimokitazawa food", evening="Koenji stroll", chunk_t="tokyo-chunk-1", chunk_f="tokyo-chunk-2"),
            _day(4, "Kyoto", temple="Fushimi Inari", food="Nishiki market", evening="Gion walk", chunk_t="kyoto-chunk-1", chunk_f="kyoto-chunk-2"),
            _day(5, "Kyoto", temple="Kiyomizu-dera quieter approaches", food="Pontocho food", evening="Philosopher Path", chunk_t="kyoto-chunk-1", chunk_f="kyoto-chunk-2"),
        ],
        "stay_areas_summary": ["Asakusa, Tokyo", "Gion, Kyoto"],
        "intercity_notes": ["Tokyo → Kyoto via Shinkansen (~2.5h)"],
        "partially_validated": False,
        "remaining_issues": [],
    }


def _tokyo_only_itinerary() -> dict[str, Any]:
    """Intentionally missing Kyoto — forces review NEEDS_REVISION on city_coverage."""
    good = _good_itinerary()
    for day in good["days"]:
        day["city"] = "Tokyo"
        day["notes"]["crowd_tactic"] = "early morning"
    return good


def _pass_checklist() -> list[dict[str, Any]]:
    return [{"name": n, "passed": True, "reason": f"{n} ok"} for n in CHECKLIST_NAMES]


def _review_pass(itinerary: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "verdict": "PASS",
        "checklist": _pass_checklist(),
        "corrections": [],
        "approved_itinerary": itinerary or _good_itinerary(),
    }


@pytest.fixture
def seeded_rag(tmp_path: Path) -> Retriever:
    chroma_dir = tmp_path / "chroma"
    artifacts_dir = tmp_path / "artifacts"
    embedder = HashEmbedder(dimension=64)
    ingest_all(
        knowledge_dir=KNOWLEDGE,
        chroma_dir=chroma_dir,
        artifacts_dir=artifacts_dir,
        embedder=embedder,
        knowledge_version="phase9-test-v1",
    )
    return Retriever(
        chroma_dir=chroma_dir,
        embedder=embedder,
        artifacts=ArtifactStore(artifacts_dir=artifacts_dir),
        default_k=3,
    )


@pytest.fixture
def store(tmp_path: Path) -> RunStore:
    return RunStore(db_path=tmp_path / "runs.db")


def _build_llm(
    *,
    store: RunStore,
    synthesize_payloads: list[dict[str, Any]] | None = None,
    review_payloads: list[dict[str, Any]] | None = None,
    sleep_specialists: float = 0.0,
) -> MockGroqClient:
    synth_queue = list(synthesize_payloads or [_good_itinerary()])
    review_queue = list(review_payloads or [_review_pass()])
    call_times: dict[str, list[float]] = {
        "research": [],
        "logistics": [],
        "budget": [],
    }

    def handler(agent: str, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if agent == "orchestrator":
            if "Extract structured trip constraints" in system_prompt:
                return CONSTRAINTS_JSON
            # synthesize
            if sleep_specialists:
                pass
            if not synth_queue:
                return _good_itinerary()
            return synth_queue.pop(0)

        if agent == "research":
            if sleep_specialists:
                call_times["research"].append(time.monotonic())
                time.sleep(sleep_specialists)
            return DESTINATION_JSON
        if agent == "logistics":
            if sleep_specialists:
                call_times["logistics"].append(time.monotonic())
                time.sleep(sleep_specialists)
            return LOGISTICS_JSON
        if agent == "budget":
            if sleep_specialists:
                call_times["budget"].append(time.monotonic())
                time.sleep(sleep_specialists)
            return BUDGET_JSON
        if agent == "review":
            if not review_queue:
                return _review_pass()
            return review_queue.pop(0)
        return {"ok": True}

    client = MockGroqClient(store=store)
    client.set_handler(handler)
    client._call_times = call_times  # type: ignore[attr-defined]
    return client


@pytest.mark.asyncio
async def test_end_to_end_japan_reaches_approved(
    store: RunStore, seeded_rag: Retriever, tmp_path: Path
) -> None:
    llm = _build_llm(store=store)
    orch = Orchestrator(
        llm=llm,
        store=store,
        retriever=seeded_rag,
        trip_history=TripHistory(db_path=tmp_path / "trips.db"),
    )

    run = await orch.plan(JAPAN_REQUEST)

    assert run.status == RunStatus.APPROVED
    assert run.final_itinerary is not None
    assert run.final_itinerary.total_days == 5
    cities = {d.city for d in run.final_itinerary.days}
    assert "Tokyo" in cities and "Kyoto" in cities
    assert run.constraints is not None
    assert run.agent_outputs.destination is not None
    assert run.agent_outputs.logistics is not None
    assert run.agent_outputs.budget is not None
    assert run.agent_outputs.review is not None
    assert run.agent_outputs.review.verdict == ReviewVerdict.PASS
    assert PRIORITY_NOTE in (run.draft_itinerary.remaining_issues if run.draft_itinerary else [])


@pytest.mark.asyncio
async def test_parallel_agents_run_concurrently(
    store: RunStore, seeded_rag: Retriever
) -> None:
    sleep_s = 0.15
    llm = _build_llm(store=store, sleep_specialists=sleep_s)
    orch = Orchestrator(llm=llm, store=store, retriever=seeded_rag)

    t0 = time.monotonic()
    run = await orch.plan(JAPAN_REQUEST)
    elapsed = time.monotonic() - t0

    assert run.status == RunStatus.APPROVED
    # Three sequential 0.15s sleeps would be ≥0.45s of sleep alone;
    # concurrent gather should finish specialist phase closer to ~0.15s.
    # Allow generous headroom for LLM mock + synthesis/review.
    assert elapsed < (sleep_s * 3) + 1.0

    times = llm._call_times  # type: ignore[attr-defined]
    starts = [times[a][0] for a in ("research", "logistics", "budget") if times[a]]
    assert len(starts) == 3
    # All three started within the sleep window of each other (overlap)
    assert max(starts) - min(starts) < sleep_s

    # LLM log timestamps from persisted run should also overlap across agents
    specialist_logs = [
        e for e in run.llm_call_log if e.agent in {"research", "logistics", "budget"}
    ]
    assert len(specialist_logs) >= 3
    stamps = [e.timestamp.timestamp() for e in specialist_logs]
    assert max(stamps) - min(stamps) < 2.0


def _itinerary_from_dict(data: dict[str, Any]) -> Itinerary:
    return Itinerary.model_validate(data)


@pytest.mark.asyncio
async def test_forced_review_failure_then_revision_passes(
    store: RunStore, seeded_rag: Retriever
) -> None:
    """First draft lacks Kyoto → NEEDS_REVISION; second pass includes Kyoto."""
    bad = _itinerary_from_dict(_tokyo_only_itinerary())
    good = _itinerary_from_dict(_good_itinerary())
    llm = _build_llm(
        store=store,
        review_payloads=[
            {
                "verdict": "PASS",
                "checklist": _pass_checklist(),
                "corrections": [],
                "approved_itinerary": bad.model_dump(mode="json"),
            },
            _review_pass(good.model_dump(mode="json")),
        ],
    )
    orch = Orchestrator(
        llm=llm,
        store=store,
        retriever=seeded_rag,
        max_revisions=2,
        synthesizer=ScriptedSynthesizer(store, [bad, good]),
    )

    run = await orch.plan(JAPAN_REQUEST)

    assert run.status == RunStatus.APPROVED
    assert run.revision_count == 1
    assert run.final_itinerary is not None
    assert {d.city for d in run.final_itinerary.days} >= {"Tokyo", "Kyoto"}
    assert run.final_itinerary.partially_validated is False


@pytest.mark.asyncio
async def test_revision_cap_returns_partially_validated(
    store: RunStore, seeded_rag: Retriever
) -> None:
    """Two failed reviews → best-effort with partially_validated."""
    bad = _itinerary_from_dict(_tokyo_only_itinerary())
    llm = _build_llm(
        store=store,
        review_payloads=[
            {
                "verdict": "PASS",
                "checklist": _pass_checklist(),
                "corrections": [],
                "approved_itinerary": bad.model_dump(mode="json"),
            },
            {
                "verdict": "PASS",
                "checklist": _pass_checklist(),
                "corrections": [],
                "approved_itinerary": bad.model_dump(mode="json"),
            },
        ],
    )
    orch = Orchestrator(
        llm=llm,
        store=store,
        retriever=seeded_rag,
        max_revisions=2,
        synthesizer=ScriptedSynthesizer(store, [bad, bad]),
    )

    run = await orch.plan(JAPAN_REQUEST)

    assert run.status == RunStatus.APPROVED
    assert run.revision_count >= 2
    assert run.final_itinerary is not None
    assert run.final_itinerary.partially_validated is True
    assert run.final_itinerary.remaining_issues


@pytest.mark.asyncio
async def test_conflict_resolution_priority_observable(
    store: RunStore, seeded_rag: Retriever
) -> None:
    """Synthesizer stamps PRIORITY_NOTE and injects crowd tactics over convenience."""
    # Draft without crowd tactics — synthesizer should inject them (avoidances > quality)
    weak = _good_itinerary()
    for day in weak["days"]:
        day["notes"]["crowd_tactic"] = ""

    llm = _build_llm(
        store=store,
        synthesize_payloads=[weak],
        review_payloads=[_review_pass(weak)],
    )
    orch = Orchestrator(llm=llm, store=store, retriever=seeded_rag)
    run = await orch.plan(JAPAN_REQUEST)

    draft = run.draft_itinerary or run.final_itinerary
    assert draft is not None
    assert PRIORITY_NOTE in draft.remaining_issues
    assert any(d.notes.crowd_tactic.strip() for d in draft.days)
    # Hard constraint: day count enforced
    assert len(draft.days) == 5
    assert {d.city for d in draft.days} >= {"Tokyo", "Kyoto"}
