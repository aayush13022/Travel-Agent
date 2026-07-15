"""Run state store — persists PlanningRun lifecycle (architecture §2.3)."""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import settings
from src.models.budget import BudgetSummary
from src.models.constraints import Constraints
from src.models.destination import DestinationOutput
from src.models.itinerary import Itinerary
from src.models.logistics import LogisticsOutput
from src.models.rag_metadata import RAGMetadata, RAGSource
from src.models.review import ReviewResult, ReviewVerdict
from src.models.run import LLMCallLogEntry, PlanningRun, RunStatus
from src.storage.db import connection, init_runs_db

logger = logging.getLogger(__name__)

_AGENT_FIELD_MODELS: dict[str, type] = {
    "destination": DestinationOutput,
    "logistics": LogisticsOutput,
    "budget": BudgetSummary,
    "review": ReviewResult,
}


class RunNotFoundError(KeyError):
    """Raised when a run_id is not in the store or memory cache."""


def merge_rag_metadata(
    existing: RAGMetadata | None,
    incoming: RAGMetadata,
) -> RAGMetadata:
    """Merge run-level RAG metadata across agents (collections + sources)."""
    if existing is None:
        return incoming.model_copy(deep=True)

    collections = list(
        dict.fromkeys([*existing.collections_queried, *incoming.collections_queried])
    )
    by_chunk: dict[str, RAGSource] = {s.chunk_id: s for s in existing.sources}
    for source in incoming.sources:
        prior = by_chunk.get(source.chunk_id)
        if prior is None or source.score >= prior.score:
            by_chunk[source.chunk_id] = source

    version = incoming.knowledge_version or existing.knowledge_version
    sources = list(by_chunk.values())
    return RAGMetadata(
        collections_queried=collections,
        chunks_retrieved=len(sources),
        knowledge_version=version,
        sources=sources,
    )


class RunStore:
    """SQLite-backed PlanningRun store with in-memory fallback on write failure."""

    def __init__(self, db_path: Path | None = None) -> None:
        settings.ensure_data_dirs()
        self.db_path = Path(db_path) if db_path else settings.runs_db
        self._memory: dict[str, PlanningRun] = {}
        self._lock = threading.RLock()
        try:
            init_runs_db(self.db_path)
        except OSError as exc:
            logger.error("Failed to init runs DB at %s: %s", self.db_path, exc)

    # ── public API ──────────────────────────────────────────────────────

    def create(self, raw_request: str) -> PlanningRun:
        run = PlanningRun(raw_request=raw_request, status=RunStatus.PARSING)
        with self._lock:
            self._memory[run.run_id] = run
            self._persist(run)
        return run.model_copy(deep=True)

    def get(self, run_id: str) -> PlanningRun:
        with self._lock:
            return self._resolve(run_id).model_copy(deep=True)

    def update_status(self, run_id: str, status: RunStatus) -> None:
        def mutate(run: PlanningRun) -> None:
            run.status = status

        self._mutate(run_id, mutate)

    def save_constraints(self, run_id: str, constraints: Constraints) -> None:
        def mutate(run: PlanningRun) -> None:
            run.constraints = constraints
            run.status = RunStatus.DELEGATING

        self._mutate(run_id, mutate)

    def save_agent_output(self, run_id: str, agent: str, output: dict | Any) -> None:
        if agent not in _AGENT_FIELD_MODELS:
            raise ValueError(
                f"Unknown agent '{agent}'. Expected one of: "
                f"{sorted(_AGENT_FIELD_MODELS)}"
            )
        model_cls = _AGENT_FIELD_MODELS[agent]
        if isinstance(output, model_cls):
            parsed = output
        elif isinstance(output, dict):
            parsed = model_cls.model_validate(output)
        else:
            parsed = model_cls.model_validate(
                output.model_dump() if hasattr(output, "model_dump") else output
            )

        def mutate(run: PlanningRun) -> None:
            setattr(run.agent_outputs, agent, parsed)
            rag = getattr(parsed, "rag_context", None)
            if isinstance(rag, RAGMetadata):
                run.rag_metadata = merge_rag_metadata(run.rag_metadata, rag)

        self._mutate(run_id, mutate)

    def append_llm_log(self, run_id: str, entry: LLMCallLogEntry) -> None:
        def mutate(run: PlanningRun) -> None:
            run.llm_call_log.append(entry)

        self._mutate(run_id, mutate)

    def save_draft(self, run_id: str, draft: Itinerary) -> None:
        def mutate(run: PlanningRun) -> None:
            run.draft_itinerary = draft
            run.status = RunStatus.REVIEWING

        self._mutate(run_id, mutate)

    def save_review(self, run_id: str, review: ReviewResult) -> None:
        """Persist review result.

        PASS with an approved itinerary → status APPROVED and final set.
        PASS without itinerary → status stays REVIEWING until ``finalize``.
        NEEDS_REVISION → status needs_revision and revision_count += 1.
        """

        def mutate(run: PlanningRun) -> None:
            run.agent_outputs.review = review
            if review.verdict == ReviewVerdict.PASS:
                if review.approved_itinerary is not None:
                    run.final_itinerary = review.approved_itinerary
                    run.status = RunStatus.APPROVED
                # else: Orchestrator must call finalize() with the assembled itinerary
            else:
                run.status = RunStatus.NEEDS_REVISION
                run.revision_count += 1

        self._mutate(run_id, mutate)

    def finalize(self, run_id: str, final: Itinerary) -> None:
        def mutate(run: PlanningRun) -> None:
            run.final_itinerary = final
            run.status = RunStatus.APPROVED

        self._mutate(run_id, mutate)

    def mark_failed(self, run_id: str, error: str) -> None:
        def mutate(run: PlanningRun) -> None:
            run.error = error
            run.status = RunStatus.FAILED

        self._mutate(run_id, mutate)

    def list_by_status(self, status: RunStatus) -> list[PlanningRun]:
        """Return runs matching status (DB first, then any memory-only degraded)."""
        results: dict[str, PlanningRun] = {}
        try:
            with connection(self.db_path) as conn:
                rows = conn.execute(
                    "SELECT payload FROM planning_runs WHERE status = ?",
                    (status.value,),
                ).fetchall()
            for row in rows:
                run = PlanningRun.model_validate_json(row["payload"])
                results[run.run_id] = run
        except Exception as exc:  # noqa: BLE001
            logger.error("list_by_status DB read failed: %s", exc)

        with self._lock:
            for run_id, run in self._memory.items():
                if run.status == status and run_id not in results:
                    results[run_id] = run

        return [r.model_copy(deep=True) for r in results.values()]

    # ── internals ───────────────────────────────────────────────────────

    def _mutate(self, run_id: str, mutator) -> None:
        with self._lock:
            run = self._resolve(run_id)
            mutator(run)
            run.updated_at = datetime.now(timezone.utc)
            self._memory[run_id] = run
            self._persist(run)

    def _resolve(self, run_id: str) -> PlanningRun:
        """Pick the freshest run copy, preferring in-memory when degraded or newer."""
        mem = self._memory.get(run_id)

        # While persistence is degraded, memory is authoritative — do not clobber
        # newer in-memory updates with a stale DB row.
        if mem is not None and mem.degraded_persistence:
            return mem

        from_db = self._load_from_db(run_id)
        if from_db is not None and mem is not None:
            if mem.updated_at > from_db.updated_at:
                return mem
            self._memory[run_id] = from_db
            return from_db
        if from_db is not None:
            self._memory[run_id] = from_db
            return from_db
        if mem is not None:
            return mem
        raise RunNotFoundError(run_id)

    def _load_from_db(self, run_id: str) -> PlanningRun | None:
        try:
            with connection(self.db_path) as conn:
                row = conn.execute(
                    "SELECT payload FROM planning_runs WHERE run_id = ?",
                    (run_id,),
                ).fetchone()
            if row is None:
                return None
            return PlanningRun.model_validate_json(row["payload"])
        except Exception as exc:  # noqa: BLE001 — fall back to memory on any DB issue
            logger.error("DB read failed for %s: %s", run_id, exc)
            return None

    def _persist(self, run: PlanningRun) -> None:
        """Write run to SQLite. On failure, keep memory copy and flag degraded."""
        try:
            # Clear degraded before serialize so the DB payload matches recovered state
            run.degraded_persistence = False
            payload = run.model_dump_json()
            with connection(self.db_path) as conn:
                try:
                    conn.execute("BEGIN IMMEDIATE;")
                    conn.execute(
                        """
                        INSERT INTO planning_runs
                            (run_id, status, created_at, updated_at, payload)
                        VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(run_id) DO UPDATE SET
                            status = excluded.status,
                            updated_at = excluded.updated_at,
                            payload = excluded.payload
                        """,
                        (
                            run.run_id,
                            run.status.value,
                            run.created_at.isoformat(),
                            run.updated_at.isoformat(),
                            payload,
                        ),
                    )
                    conn.execute("COMMIT;")
                except Exception:
                    conn.execute("ROLLBACK;")
                    raise
            self._memory[run.run_id] = run
        except Exception as exc:  # noqa: BLE001 — degrade gracefully per architecture §6
            logger.error(
                "Storage write failed for run %s; continuing in-memory: %s",
                run.run_id,
                exc,
            )
            run.degraded_persistence = True
            self._memory[run.run_id] = run
