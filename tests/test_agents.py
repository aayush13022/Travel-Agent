"""Phase 7 specialist agent tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.agents.budget import BudgetAgent
from src.agents.destination import DestinationResearchAgent
from src.agents.logistics import LogisticsAgent
from src.config import ROOT_DIR
from src.models.budget import BudgetStatus, BudgetSummary
from src.models.constraints import Constraints
from src.models.destination import DestinationOutput
from src.models.logistics import LogisticsOutput
from src.models.recommendation import CrowdLevel, Priority
from src.rag.embedder import HashEmbedder
from src.rag.ingest import ingest_all
from src.rag.retriever import Retriever
from src.storage.artifact_store import ArtifactStore
from src.storage.run_store import RunStore
from tests.mocks import MockGroqClient

KNOWLEDGE = ROOT_DIR / "data" / "knowledge"

JAPAN_CONSTRAINTS = {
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
    "party_size": 1,
}

DESTINATION_FIXTURE = {
    "neighborhoods": [
        {
            "city": "Tokyo",
            "name": "Ebisu",
            "pros": ["food", "calmer nightlife"],
            "cons": ["fewer temples"],
            "vibe_notes": "stylish",
        }
    ],
    "temples_shrines": [
        {
            "id": "t1",
            "name": "Senso-ji",
            "city": "Tokyo",
            "category": "temple",
            "description": "Iconic Asakusa temple",
            "vibe_notes": "busy",
            "crowd_level": "high",
            "best_time": "",
            "estimated_cost": 0,
            "priority": "must-do",
            "alternatives": [],
            "source_chunk_id": None,
        }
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
        }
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
            "best_time": "late morning",
        }
    ],
    "priority_labels": {},
}

LOGISTICS_FIXTURE = {
    "city_split": [
        {"city": "Tokyo", "nights": 3, "rationale": "food variety"},
        {"city": "Kyoto", "nights": 2, "rationale": "temple days"},
    ],
    "stay_areas": [
        {
            "city": "Tokyo",
            "neighborhood": "Asakusa",
            "rationale": "temple access",
            "commute_notes": "35–50 min to west Tokyo",
        }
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
        {
            "day_number": 1,
            "city": "Tokyo",
            "focus_areas": ["Asakusa"],
            "activity_ids": ["t1", "f1", "h1", "extra"],
            "notes": None,
        }
    ],
    "buffer_notes": [],
}

BUDGET_WITHIN_FIXTURE = {
    "breakdown": {
        "accommodation": {"estimated": 700, "range": [600, 800]},
        "transport": {"estimated": 250, "range": [200, 300]},
        "food": {"estimated": 350, "range": [300, 400]},
        "activities": {"estimated": 100, "range": [50, 150]},
        "contingency": {"estimated": 200, "percentage": 10},
    },
    "total_estimated": 1600,
    "budget_total": 3000,
    "status": "within_budget",
    "overage": None,
    "assumptions": [],
    "flags": [],
    "alternatives": [],
    "currency": "USD",
}

BUDGET_OVER_FIXTURE = {
    "breakdown": {
        "accommodation": {"estimated": 2200, "range": [2000, 2500]},
        "transport": {"estimated": 400, "range": None},
        "food": {"estimated": 500, "range": None},
        "activities": {"estimated": 200, "range": None},
        "contingency": {"estimated": 200, "percentage": 5},
    },
    "total_estimated": 3500,
    "budget_total": 3000,
    "status": "within_budget",  # deliberately wrong — agent must correct
    "overage": None,
    "assumptions": [],
    "flags": [
        {
            "category": "accommodation",
            "issue": "Central luxury hotels too expensive",
            "mitigation": "Move to Asakusa mid-range",
            "severity": "high",
        }
    ],
    "alternatives": [],  # agent must add ≥2
    "currency": "USD",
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
        knowledge_version="phase7-test-v1",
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


@pytest.mark.asyncio
async def test_destination_agent_end_to_end(seeded_rag: Retriever, store: RunStore) -> None:
    llm = MockGroqClient(responses={"research": DESTINATION_FIXTURE}, store=store)
    agent = DestinationResearchAgent(llm=llm, retriever=seeded_rag, store=store)
    run = store.create("Plan Japan trip")
    store.save_constraints(
        run.run_id,
        Constraints.model_validate(JAPAN_CONSTRAINTS),
    )

    result = await agent.run(run.run_id, {"constraints": JAPAN_CONSTRAINTS})
    assert isinstance(result, DestinationOutput)
    assert result.temples_shrines
    # Crowd-avoidance: high-crowd temple without best_time gets a tactic
    senso = result.temples_shrines[0]
    assert senso.crowd_level == CrowdLevel.HIGH
    assert "early" in senso.best_time.lower() or "weekday" in senso.best_time.lower()
    assert result.priority_labels.get("t1") == Priority.MUST_DO

    assert result.rag_context is not None
    assert result.rag_context.chunks_retrieved > 0
    assert result.rag_context.sources
    assert all(s.chunk_id for s in result.rag_context.sources)

    persisted = store.get(run.run_id)
    assert persisted.agent_outputs.destination is not None
    assert persisted.agent_outputs.destination.rag_context is not None
    assert len(persisted.llm_call_log) >= 1
    assert persisted.llm_call_log[0].agent == "research"


@pytest.mark.asyncio
async def test_logistics_agent_end_to_end(seeded_rag: Retriever, store: RunStore) -> None:
    llm = MockGroqClient(responses={"logistics": LOGISTICS_FIXTURE}, store=store)
    agent = LogisticsAgent(llm=llm, retriever=seeded_rag, store=store)
    run = store.create("logistics")

    result = await agent.run(run.run_id, {"constraints": JAPAN_CONSTRAINTS})
    assert isinstance(result, LogisticsOutput)
    assert len(result.city_split) == 2
    assert result.intercity_transport
    # activity_ids capped at ≤2
    assert all(len(d.activity_ids) <= 2 for d in result.day_sequence)
    assert any("buffer" in b.lower() or "transfer" in b.lower() for b in result.buffer_notes)

    assert result.rag_context is not None
    assert result.rag_context.chunks_retrieved > 0
    assert all(s.chunk_id for s in result.rag_context.sources)

    persisted = store.get(run.run_id)
    assert persisted.agent_outputs.logistics is not None
    assert persisted.llm_call_log


@pytest.mark.asyncio
async def test_budget_agent_within_budget(seeded_rag: Retriever, store: RunStore) -> None:
    llm = MockGroqClient(responses={"budget": BUDGET_WITHIN_FIXTURE}, store=store)
    agent = BudgetAgent(llm=llm, retriever=seeded_rag, store=store)
    run = store.create("budget-ok")

    result = await agent.run(run.run_id, {"constraints": JAPAN_CONSTRAINTS})
    assert isinstance(result, BudgetSummary)
    assert result.status == BudgetStatus.WITHIN_BUDGET
    assert result.overage is None
    assert result.rag_context is not None
    assert result.rag_context.chunks_retrieved > 0

    persisted = store.get(run.run_id)
    assert persisted.agent_outputs.budget is not None


@pytest.mark.asyncio
async def test_budget_overbudget_protocol(seeded_rag: Retriever, store: RunStore) -> None:
    llm = MockGroqClient(responses={"budget": BUDGET_OVER_FIXTURE}, store=store)
    agent = BudgetAgent(llm=llm, retriever=seeded_rag, store=store)
    run = store.create("budget-over")

    result = await agent.run(run.run_id, {"constraints": JAPAN_CONSTRAINTS})
    assert result.status == BudgetStatus.OVER_BUDGET
    assert result.overage == 500
    # ≥2 alternatives for flagged accommodation category
    accom_alts = [a for a in result.alternatives if a.category.lower() == "accommodation"]
    assert len(accom_alts) >= 2
    # Ranked least experience impact first
    impacts = [
        {"low": 0, "medium": 1, "high": 2}.get(a.experience_impact.lower(), 9)
        for a in result.alternatives
    ]
    assert impacts == sorted(impacts)
    assert any("per-person" in a.lower() or "per person" in a.lower() for a in result.assumptions)


@pytest.mark.asyncio
async def test_logistics_single_city_skips_intercity(
    seeded_rag: Retriever, store: RunStore
) -> None:
    fixture = {**LOGISTICS_FIXTURE}
    llm = MockGroqClient(responses={"logistics": fixture}, store=store)
    agent = LogisticsAgent(llm=llm, retriever=seeded_rag, store=store)
    run = store.create("single-city")
    brief = {
        "constraints": {
            **JAPAN_CONSTRAINTS,
            "cities": ["Tokyo"],
            "total_days": 3,
        }
    }
    result = await agent.run(run.run_id, brief)
    assert result.intercity_transport == []


@pytest.mark.asyncio
async def test_rag_empty_still_attaches_zero_context(
    tmp_path: Path, store: RunStore
) -> None:
    """Empty chroma → chunks_retrieved=0 but agent still returns validated output."""
    arts = ArtifactStore(artifacts_dir=tmp_path / "arts")
    arts.set_knowledge_version("empty-v1")
    retriever = Retriever(
        chroma_dir=tmp_path / "empty_chroma",
        embedder=HashEmbedder(dimension=64),
        artifacts=arts,
    )
    llm = MockGroqClient(responses={"research": DESTINATION_FIXTURE}, store=store)
    agent = DestinationResearchAgent(llm=llm, retriever=retriever, store=store)
    run = store.create("empty-rag")
    result = await agent.run(run.run_id, {"constraints": JAPAN_CONSTRAINTS})
    assert result.rag_context is not None
    assert result.rag_context.chunks_retrieved == 0
    assert result.rag_context.sources == []
