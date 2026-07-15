"""Phase 11 API + CLI gateway tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

import main as cli_main
from src.api import factory as api_factory
from src.api.routes import _orchestrator_dep, _store_dep, app
from src.models.budget import (
    BudgetBreakdown,
    BudgetStatus,
    BudgetSummary,
    CategoryEstimate,
    ContingencyEstimate,
)
from src.models.constraints import Constraints, Preferences
from src.models.itinerary import Activity, DayNotes, Itinerary, ItineraryDay
from src.models.logistics import LogisticsOutput, StayArea, TransportLeg
from src.models.review import CheckItem, ReviewResult, ReviewVerdict
from src.models.run import PlanningRun, RunStatus
from src.storage.run_store import RunStore

JAPAN_REQUEST = (
    "Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget. "
    "Love food and temples, hate crowds."
)


def _japan_itinerary() -> Itinerary:
    days = []
    for i in range(1, 4):
        days.append(
            ItineraryDay(
                day_number=i,
                city="Tokyo",
                morning=[Activity(name="Senso-ji temple", description="temple")],
                afternoon=[Activity(name="Ebisu food", description="food")],
                evening=[Activity(name="Yanaka stroll")],
                notes=DayNotes(crowd_tactic="Arrive early at Senso-ji"),
            )
        )
    for i in range(4, 6):
        days.append(
            ItineraryDay(
                day_number=i,
                city="Kyoto",
                morning=[Activity(name="Fushimi Inari", description="temple")],
                afternoon=[Activity(name="Nishiki market", description="food")],
                evening=[Activity(name="Gion walk")],
                notes=DayNotes(crowd_tactic="Dawn visit to Fushimi Inari"),
            )
        )
    return Itinerary(
        destination_country="Japan",
        cities=["Tokyo", "Kyoto"],
        total_days=5,
        days=days,
        stay_areas_summary=["Asakusa, Tokyo", "Gion, Kyoto"],
        intercity_notes=["Tokyo → Kyoto via Shinkansen (~2.5h)"],
    )


def _complete_run(store: RunStore, run_id: str) -> PlanningRun:
    """Fill an existing run with the Japan fixture and mark approved."""
    itinerary = _japan_itinerary()
    store.save_constraints(
        run_id,
        Constraints(
            destination_country="Japan",
            cities=["Tokyo", "Kyoto"],
            total_days=5,
            budget_total=3000,
            preferences=Preferences(must_have=["food", "temples"]),
            avoidances=["crowds"],
        ),
    )
    store.save_agent_output(
        run_id,
        "logistics",
        LogisticsOutput(
            stay_areas=[
                StayArea(city="Tokyo", neighborhood="Asakusa", rationale="temples")
            ],
            intercity_transport=[
                TransportLeg(
                    from_city="Tokyo",
                    to_city="Kyoto",
                    mode="Shinkansen",
                    duration_hours=2.5,
                )
            ],
        ),
    )
    store.save_agent_output(
        run_id,
        "budget",
        BudgetSummary(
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
        ),
    )
    store.save_draft(run_id, itinerary)
    store.save_review(
        run_id,
        ReviewResult(
            verdict=ReviewVerdict.PASS,
            checklist=[CheckItem(name="day_count", passed=True, reason="ok")],
            approved_itinerary=itinerary,
        ),
    )
    return store.get(run_id)


def _seed_approved_run(store: RunStore, request: str = JAPAN_REQUEST) -> PlanningRun:
    run = store.create(request)
    return _complete_run(store, run.run_id)


class FakeOrchestrator:
    """Deterministic orchestrator for API tests (no Groq / RAG)."""

    def __init__(self, store: RunStore) -> None:
        self.store = store

    async def plan(self, raw_request: str) -> PlanningRun:
        return _seed_approved_run(self.store, raw_request)

    async def execute(self, run_id: str) -> PlanningRun:
        """Approve an already-created run (async UI path)."""
        return _complete_run(self.store, run_id)


@pytest.fixture
def store(tmp_path: Path) -> RunStore:
    return RunStore(db_path=tmp_path / "runs.db")


@pytest.fixture
def client(store: RunStore) -> TestClient:
    fake = FakeOrchestrator(store)
    api_factory.reset_runtime()
    api_factory.set_orchestrator(fake)  # type: ignore[arg-type]
    app.dependency_overrides[_orchestrator_dep] = lambda: fake
    app.dependency_overrides[_store_dep] = lambda: store
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    api_factory.reset_runtime()


def test_health(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_plan_returns_japan_itinerary(client: TestClient) -> None:
    resp = client.post("/plan", json={"request": JAPAN_REQUEST})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "approved"
    assert body["run_id"]
    assert body["itinerary"] is not None
    assert body["itinerary"]["total_days"] == 5
    cities = {d["city"] for d in body["itinerary"]["days"]}
    assert "Tokyo" in cities and "Kyoto" in cities
    assert body["markdown"]
    assert "## Daily Plan" in body["markdown"]
    assert "Morning" in body["markdown"]


def test_plan_async_returns_run_id_and_completes(client: TestClient) -> None:
    resp = client.post("/plan/async", json={"request": JAPAN_REQUEST})
    assert resp.status_code == 200
    body = resp.json()
    assert body["run_id"]
    assert body["status"] in {"parsing", "approved"}

    # Background task finishes under TestClient
    detail = client.get(f"/runs/{body['run_id']}")
    assert detail.status_code == 200
    # May still be parsing if task not flushed — poll briefly
    import time

    deadline = time.time() + 2
    while time.time() < deadline:
        status = client.get(f"/runs/{body['run_id']}/status").json()
        if status["status"] == "approved":
            break
        time.sleep(0.05)
    status = client.get(f"/runs/{body['run_id']}/status").json()
    assert status["status"] == "approved"
    full = client.get(f"/runs/{body['run_id']}").json()
    assert full["itinerary"]["total_days"] == 5


def test_get_run_returns_persisted_state(client: TestClient, store: RunStore) -> None:
    seeded = _seed_approved_run(store)
    resp = client.get(f"/runs/{seeded.run_id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["run_id"] == seeded.run_id
    assert body["status"] == "approved"
    assert body["raw_request"] == JAPAN_REQUEST
    assert body["itinerary"]["total_days"] == 5
    assert body["constraints"]["cities"] == ["Tokyo", "Kyoto"]
    assert body["agent_outputs"]["budget"] is not None
    assert body["markdown"]


def test_get_run_not_found(client: TestClient) -> None:
    resp = client.get("/runs/does-not-exist")
    assert resp.status_code == 404


def test_get_run_status(client: TestClient, store: RunStore) -> None:
    seeded = _seed_approved_run(store)
    resp = client.get(f"/runs/{seeded.run_id}/status")
    assert resp.status_code == 200
    assert resp.json() == {
        "run_id": seeded.run_id,
        "status": "approved",
        "revision_count": 0,
        "error": None,
        "degraded_persistence": False,
    }


def test_plan_empty_request_rejected(client: TestClient) -> None:
    resp = client.post("/plan", json={"request": "   "})
    assert resp.status_code == 422


def test_cli_info() -> None:
    runner = CliRunner()
    result = runner.invoke(cli_main.app, ["info"])
    assert result.exit_code == 0, result.stdout + str(result.exception)
    assert "TravelAgent" in result.stdout
    assert "runs_db" in result.stdout


def test_cli_plan_prints_markdown(store: RunStore, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeOrchestrator(store)
    api_factory.reset_runtime()
    monkeypatch.setattr(cli_main, "get_orchestrator", lambda: fake)
    monkeypatch.setattr(cli_main, "get_store", lambda: store)

    runner = CliRunner()
    result = runner.invoke(cli_main.app, ["plan", JAPAN_REQUEST])
    assert result.exit_code == 0, result.stdout + result.stderr
    assert "## Daily Plan" in result.stdout
    assert "Day 1" in result.stdout
    assert "Tokyo" in result.stdout
    assert "Kyoto" in result.stdout


def test_cli_plan_json_and_run_id(
    store: RunStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeOrchestrator(store)
    api_factory.reset_runtime()
    monkeypatch.setattr(cli_main, "get_orchestrator", lambda: fake)
    monkeypatch.setattr(cli_main, "get_store", lambda: store)

    runner = CliRunner()
    planned = runner.invoke(cli_main.app, ["plan", JAPAN_REQUEST, "--json"])
    assert planned.exit_code == 0, planned.stdout + planned.stderr
    assert '"itinerary"' in planned.stdout
    assert '"total_days": 5' in planned.stdout

    run_id = None
    for line in (planned.stderr or "").splitlines():
        if line.startswith("run_id="):
            run_id = line.split()[0].removeprefix("run_id=")
            break
    assert run_id

    fetched = runner.invoke(cli_main.app, ["show", "--run-id", run_id])
    assert fetched.exit_code == 0, fetched.stdout + fetched.stderr
    assert "## Daily Plan" in fetched.stdout


def test_cli_argv_rewrite_bare_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["main.py", JAPAN_REQUEST, "--json"])
    cli_main._rewrite_argv_for_default_plan()
    assert sys.argv[1] == "plan"
    assert sys.argv[2] == JAPAN_REQUEST
    assert "--json" in sys.argv


def test_cli_argv_rewrite_run_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["main.py", "--run-id", "abc"])
    cli_main._rewrite_argv_for_default_plan()
    assert sys.argv[1] == "show"
    assert sys.argv[2:] == ["--run-id", "abc"]
