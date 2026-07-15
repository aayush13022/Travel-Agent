"""Phase 3 storage layer tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from src.models.budget import (
    BudgetBreakdown,
    BudgetStatus,
    BudgetSummary,
    CategoryEstimate,
    ContingencyEstimate,
)
from src.models.constraints import Constraints, Preferences
from src.models.destination import DestinationOutput
from src.models.itinerary import Activity, Itinerary, ItineraryDay
from src.models.logistics import CitySplit, LogisticsOutput
from src.models.rag_metadata import RAGMetadata, RAGSource
from src.models.review import CheckItem, ReviewResult, ReviewVerdict
from src.models.run import LLMCallLogEntry, RunStatus
from src.storage.artifact_store import ArtifactStore
from src.storage.db import connection, init_runs_db, init_trips_db
from src.storage.run_store import RunNotFoundError, RunStore, merge_rag_metadata
from src.storage.trip_history import TripHistory, TripNotFoundError


@pytest.fixture
def runs_db(tmp_path: Path) -> Path:
    return tmp_path / "runs.db"


@pytest.fixture
def trips_db(tmp_path: Path) -> Path:
    return tmp_path / "trips.db"


@pytest.fixture
def store(runs_db: Path) -> RunStore:
    return RunStore(db_path=runs_db)


def _japan_constraints() -> Constraints:
    return Constraints(
        destination_country="Japan",
        cities=["Tokyo", "Kyoto"],
        total_days=5,
        budget_total=3000,
        preferences=Preferences(must_have=["food", "temples"]),
        avoidances=["crowds"],
    )


def _sample_itinerary() -> Itinerary:
    return Itinerary(
        destination_country="Japan",
        cities=["Tokyo", "Kyoto"],
        total_days=5,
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


def _sample_budget() -> BudgetSummary:
    return BudgetSummary(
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


# ── schema bootstrap ────────────────────────────────────────────────────


def test_runs_db_schema_auto_creates(runs_db: Path) -> None:
    assert not runs_db.exists()
    init_runs_db(runs_db)
    assert runs_db.exists()
    with connection(runs_db) as conn:
        cols = {
            r["name"]
            for r in conn.execute("PRAGMA table_info(planning_runs)").fetchall()
        }
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    assert cols == {"run_id", "status", "created_at", "updated_at", "payload"}
    assert mode.lower() == "wal"


def test_trips_db_schema_auto_creates(trips_db: Path) -> None:
    init_trips_db(trips_db)
    assert trips_db.exists()
    with connection(trips_db) as conn:
        cols = {
            r["name"]
            for r in conn.execute("PRAGMA table_info(trip_records)").fetchall()
        }
    assert cols == {
        "trip_id",
        "user_id",
        "run_id",
        "created_at",
        "destination",
        "payload",
    }


# ── RunStore lifecycle ──────────────────────────────────────────────────


def test_create_get_lifecycle(store: RunStore) -> None:
    run = store.create("Plan a 5-day trip to Japan.")
    assert run.status == RunStatus.PARSING
    assert run.run_id

    fetched = store.get(run.run_id)
    assert fetched.run_id == run.run_id
    assert fetched.raw_request == run.raw_request
    assert fetched.status == RunStatus.PARSING


def test_full_status_transitions(store: RunStore) -> None:
    run = store.create("Plan a 5-day trip to Japan. Tokyo + Kyoto. $3000.")
    rid = run.run_id

    store.save_constraints(rid, _japan_constraints())
    assert store.get(rid).status == RunStatus.DELEGATING
    assert store.get(rid).constraints is not None
    assert store.get(rid).constraints.cities == ["Tokyo", "Kyoto"]

    store.save_agent_output(
        rid,
        "destination",
        DestinationOutput(
            rag_context=RAGMetadata(
                collections_queried=["destinations"],
                chunks_retrieved=1,
                knowledge_version="v1",
                sources=[
                    RAGSource(
                        chunk_id="c1",
                        title="Tokyo",
                        collection="destinations",
                        score=0.9,
                    )
                ],
            )
        ),
    )
    store.save_agent_output(
        rid,
        "logistics",
        LogisticsOutput(
            city_split=[CitySplit(city="Tokyo", nights=3, rationale="food")]
        ),
    )
    store.save_agent_output(rid, "budget", _sample_budget())

    got = store.get(rid)
    assert got.agent_outputs.destination is not None
    assert got.agent_outputs.logistics is not None
    assert got.agent_outputs.budget is not None
    assert got.rag_metadata is not None
    assert got.rag_metadata.knowledge_version == "v1"

    store.append_llm_log(
        rid,
        LLMCallLogEntry(
            agent="research",
            model="llama-3.3-70b-versatile",
            prompt_tokens=10,
            completion_tokens=20,
            latency_ms=100.0,
        ),
    )
    assert len(store.get(rid).llm_call_log) == 1

    draft = _sample_itinerary()
    store.save_draft(rid, draft)
    assert store.get(rid).status == RunStatus.REVIEWING
    assert store.get(rid).draft_itinerary is not None

    store.update_status(rid, RunStatus.SYNTHESIZING)
    assert store.get(rid).status == RunStatus.SYNTHESIZING

    review = ReviewResult(
        verdict=ReviewVerdict.PASS,
        checklist=[CheckItem(name="day_count", passed=True, reason="ok")],
        approved_itinerary=draft,
    )
    store.save_review(rid, review)
    after_review = store.get(rid)
    assert after_review.status == RunStatus.APPROVED
    assert after_review.agent_outputs.review is not None
    assert after_review.final_itinerary is not None

    # Finalize is idempotent for approved runs
    store.finalize(rid, draft)
    assert store.get(rid).status == RunStatus.APPROVED


def test_save_review_needs_revision_increments_count(store: RunStore) -> None:
    rid = store.create("request").run_id
    store.save_draft(rid, _sample_itinerary())
    store.save_review(
        rid,
        ReviewResult(
            verdict=ReviewVerdict.NEEDS_REVISION,
            checklist=[CheckItem(name="cities", passed=False, reason="missing Kyoto")],
        ),
    )
    run = store.get(rid)
    assert run.status == RunStatus.NEEDS_REVISION
    assert run.revision_count == 1


def test_mark_failed(store: RunStore) -> None:
    rid = store.create("request").run_id
    store.mark_failed(rid, "Groq rate limit exceeded")
    run = store.get(rid)
    assert run.status == RunStatus.FAILED
    assert "rate limit" in (run.error or "")


def test_get_missing_raises(store: RunStore) -> None:
    with pytest.raises(RunNotFoundError):
        store.get("does-not-exist")


def test_unknown_agent_raises(store: RunStore) -> None:
    rid = store.create("request").run_id
    with pytest.raises(ValueError, match="Unknown agent"):
        store.save_agent_output(rid, "weather", {})


def test_updated_at_changes_on_write(store: RunStore) -> None:
    rid = store.create("request").run_id
    first = store.get(rid).updated_at
    store.update_status(rid, RunStatus.DELEGATING)
    second = store.get(rid).updated_at
    assert second >= first


def test_list_by_status(store: RunStore) -> None:
    a = store.create("a")
    b = store.create("b")
    store.update_status(a.run_id, RunStatus.APPROVED)
    parsing = store.list_by_status(RunStatus.PARSING)
    approved = store.list_by_status(RunStatus.APPROVED)
    assert any(r.run_id == b.run_id for r in parsing)
    assert any(r.run_id == a.run_id for r in approved)


# ── concurrency ─────────────────────────────────────────────────────────


def test_concurrent_agent_writes_do_not_corrupt(store: RunStore) -> None:
    rid = store.create("parallel agents").run_id
    store.save_constraints(rid, _japan_constraints())

    errors: list[BaseException] = []

    def write_destination() -> None:
        try:
            store.save_agent_output(rid, "destination", DestinationOutput())
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    def write_logistics() -> None:
        try:
            store.save_agent_output(
                rid,
                "logistics",
                LogisticsOutput(
                    city_split=[CitySplit(city="Tokyo", nights=3, rationale="x")]
                ),
            )
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    def write_budget() -> None:
        try:
            store.save_agent_output(rid, "budget", _sample_budget())
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    def write_logs(i: int) -> None:
        try:
            store.append_llm_log(
                rid,
                LLMCallLogEntry(agent=f"agent_{i}", model="fast", latency_ms=1.0),
            )
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [
            pool.submit(write_destination),
            pool.submit(write_logistics),
            pool.submit(write_budget),
            *[pool.submit(write_logs, i) for i in range(3)],
        ]
        for f in futures:
            f.result()

    assert not errors
    run = store.get(rid)
    assert run.agent_outputs.destination is not None
    assert run.agent_outputs.logistics is not None
    assert run.agent_outputs.budget is not None
    assert len(run.llm_call_log) == 3

    # Fresh store instance still sees consistent DB state
    other = RunStore(db_path=store.db_path)
    again = other.get(rid)
    assert again.agent_outputs.destination is not None
    assert again.agent_outputs.logistics is not None
    assert again.agent_outputs.budget is not None
    assert len(again.llm_call_log) == 3


# ── degraded persistence ────────────────────────────────────────────────


def test_degraded_persistence_on_write_failure(tmp_path: Path) -> None:
    db_path = tmp_path / "locked.db"
    store = RunStore(db_path=db_path)
    run = store.create("will degrade")

    # Force write/read failures by pointing at a directory path (invalid SQLite target)
    bad = tmp_path / "not_a_db_dir"
    bad.mkdir()
    store.db_path = bad

    store.update_status(run.run_id, RunStatus.DELEGATING)
    got = store.get(run.run_id)
    assert got.status == RunStatus.DELEGATING
    assert got.degraded_persistence is True


def test_degraded_memory_not_clobbered_when_db_returns(tmp_path: Path) -> None:
    """After a failed write, a readable stale DB must not wipe newer memory."""
    db_path = tmp_path / "runs.db"
    store = RunStore(db_path=db_path)
    rid = store.create("stale-db-risk").run_id  # DB has status=parsing

    # Fail the next persist only; leave DB readable with the old parsing row
    original_persist = store._persist
    failures = {"n": 1}

    def flaky_persist(run) -> None:
        if failures["n"] > 0:
            failures["n"] -= 1
            run.degraded_persistence = True
            store._memory[run.run_id] = run
            return
        original_persist(run)

    store._persist = flaky_persist  # type: ignore[method-assign]

    store.update_status(rid, RunStatus.DELEGATING)
    assert store.get(rid).status == RunStatus.DELEGATING
    assert store.get(rid).degraded_persistence is True

    # DB still has parsing, but get() must keep memory while degraded
    from src.storage.db import connection

    with connection(db_path) as conn:
        row = conn.execute(
            "SELECT status FROM planning_runs WHERE run_id = ?", (rid,)
        ).fetchone()
    assert row["status"] == "parsing"
    assert store.get(rid).status == RunStatus.DELEGATING

    # Successful write clears degraded and syncs DB
    store.update_status(rid, RunStatus.SYNTHESIZING)
    synced = store.get(rid)
    assert synced.status == RunStatus.SYNTHESIZING
    assert synced.degraded_persistence is False

    other = RunStore(db_path=db_path)
    assert other.get(rid).status == RunStatus.SYNTHESIZING


def test_rag_metadata_merges_across_agents(store: RunStore) -> None:
    rid = store.create("merge rag").run_id
    store.save_agent_output(
        rid,
        "destination",
        DestinationOutput(
            rag_context=RAGMetadata(
                collections_queried=["destinations", "hidden_gems"],
                chunks_retrieved=1,
                knowledge_version="v1",
                sources=[
                    RAGSource(
                        chunk_id="d1",
                        title="Tokyo",
                        collection="destinations",
                        score=0.8,
                    )
                ],
            )
        ),
    )
    store.save_agent_output(
        rid,
        "budget",
        BudgetSummary(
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
            rag_context=RAGMetadata(
                collections_queried=["budget"],
                chunks_retrieved=1,
                knowledge_version="v1",
                sources=[
                    RAGSource(
                        chunk_id="b1",
                        title="Costs",
                        collection="budget",
                        score=0.9,
                    ),
                    # Higher score for same chunk should win
                    RAGSource(
                        chunk_id="d1",
                        title="Tokyo (budget mention)",
                        collection="budget",
                        score=0.95,
                    ),
                ],
            ),
        ),
    )
    meta = store.get(rid).rag_metadata
    assert meta is not None
    assert set(meta.collections_queried) == {"destinations", "hidden_gems", "budget"}
    assert {s.chunk_id for s in meta.sources} == {"d1", "b1"}
    d1 = next(s for s in meta.sources if s.chunk_id == "d1")
    assert d1.score == 0.95
    assert meta.chunks_retrieved == 2


def test_merge_rag_metadata_helper() -> None:
    a = RAGMetadata(
        collections_queried=["destinations"],
        chunks_retrieved=1,
        knowledge_version="v1",
        sources=[RAGSource(chunk_id="a", title="A", collection="destinations", score=0.5)],
    )
    b = RAGMetadata(
        collections_queried=["logistics"],
        chunks_retrieved=1,
        knowledge_version="v2",
        sources=[RAGSource(chunk_id="b", title="B", collection="logistics", score=0.7)],
    )
    merged = merge_rag_metadata(a, b)
    assert merged.collections_queried == ["destinations", "logistics"]
    assert merged.knowledge_version == "v2"
    assert len(merged.sources) == 2


def test_save_review_pass_without_itinerary_waits_for_finalize(store: RunStore) -> None:
    rid = store.create("review then finalize").run_id
    draft = _sample_itinerary()
    store.save_draft(rid, draft)
    store.save_review(
        rid,
        ReviewResult(
            verdict=ReviewVerdict.PASS,
            checklist=[CheckItem(name="day_count", passed=True, reason="ok")],
            approved_itinerary=None,
        ),
    )
    mid = store.get(rid)
    assert mid.status == RunStatus.REVIEWING
    assert mid.agent_outputs.review is not None
    assert mid.final_itinerary is None

    store.finalize(rid, draft)
    assert store.get(rid).status == RunStatus.APPROVED
    assert store.get(rid).final_itinerary is not None


# ── ArtifactStore ───────────────────────────────────────────────────────


def test_artifact_store_knowledge_version(tmp_path: Path) -> None:
    arts = ArtifactStore(artifacts_dir=tmp_path / "artifacts")
    arts.set_knowledge_version(
        "2026-07-13-v1",
        collections=["destinations", "budget"],
        chunk_counts={"destinations": 10, "budget": 4},
    )
    assert arts.get_knowledge_version() == "2026-07-13-v1"
    manifest = arts.load_manifest()
    assert manifest is not None
    assert manifest["chunk_counts"]["destinations"] == 10

    arts.write_json("sample_chunks", [{"id": "c1"}])
    assert arts.read_json("sample_chunks") == [{"id": "c1"}]
    assert "knowledge_manifest.json" in arts.list_artifacts()


# ── TripHistory ─────────────────────────────────────────────────────────


def test_trip_history_save_and_get(trips_db: Path) -> None:
    history = TripHistory(db_path=trips_db)
    record = history.save_from_run(
        run_id="run-1",
        destination="Japan",
        cities=["Tokyo", "Kyoto"],
        itinerary=_sample_itinerary(),
        budget_summary=_sample_budget(),
        user_id="demo-user",
    )
    fetched = history.get(record.trip_id)
    assert fetched.run_id == "run-1"
    assert fetched.cities == ["Tokyo", "Kyoto"]
    assert fetched.budget_summary is not None

    by_user = history.list_for_user("demo-user")
    assert len(by_user) == 1
    assert history.list_for_run("run-1")[0].trip_id == record.trip_id


def test_trip_not_found(trips_db: Path) -> None:
    history = TripHistory(db_path=trips_db)
    with pytest.raises(TripNotFoundError):
        history.get("missing")
