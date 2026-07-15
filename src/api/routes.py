"""FastAPI gateway — POST /plan, GET /runs/{id}, GET /health (Phase 11)."""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from src.api.factory import get_orchestrator, get_store
from src.api.schemas import (
    HealthResponse,
    PlanRequest,
    PlanResponse,
    RunDetailResponse,
    RunStatusResponse,
)
from src.formatter.itinerary_formatter import format_run_markdown
from src.models.run import PlanningRun
from src.orchestrator.orchestrator import Orchestrator
from src.storage.run_store import RunNotFoundError, RunStore

logger = logging.getLogger(__name__)

app = FastAPI(
    title="TravelAgent API",
    description="AI Travel Planner — multi-agent itinerary gateway",
    version="0.11.0",
)

# CORS for Phase 12 Web UI (configure via CORS_ORIGINS, default *)
_cors_origins = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "*").split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _orchestrator_dep() -> Orchestrator:
    return get_orchestrator()


def _store_dep() -> RunStore:
    return get_store()


OrchestratorDep = Annotated[Orchestrator, Depends(_orchestrator_dep)]
StoreDep = Annotated[RunStore, Depends(_store_dep)]


def _run_to_detail(run: PlanningRun, *, include_markdown: bool = True) -> RunDetailResponse:
    itinerary = run.final_itinerary or run.draft_itinerary
    markdown = None
    if include_markdown and itinerary is not None:
        try:
            markdown = format_run_markdown(run)
        except Exception:  # noqa: BLE001
            logger.exception("Failed to render markdown for run %s", run.run_id)

    return RunDetailResponse(
        run_id=run.run_id,
        status=run.status,
        raw_request=run.raw_request,
        created_at=run.created_at.isoformat(),
        updated_at=run.updated_at.isoformat(),
        revision_count=run.revision_count,
        error=run.error,
        degraded_persistence=run.degraded_persistence,
        partially_validated=bool(itinerary and itinerary.partially_validated),
        constraints=(
            run.constraints.model_dump(mode="json") if run.constraints else None
        ),
        itinerary=run.final_itinerary,
        draft_itinerary=run.draft_itinerary,
        agent_outputs=run.agent_outputs.model_dump(mode="json"),
        rag_metadata=(
            run.rag_metadata.model_dump(mode="json") if run.rag_metadata else None
        ),
        llm_call_log=[e.model_dump(mode="json") for e in run.llm_call_log],
        markdown=markdown,
    )


def _run_to_plan_response(run: PlanningRun) -> PlanResponse:
    itinerary = run.final_itinerary or run.draft_itinerary
    markdown = None
    if itinerary is not None:
        try:
            markdown = format_run_markdown(run)
        except Exception:  # noqa: BLE001
            logger.exception("Failed to render markdown for run %s", run.run_id)

    return PlanResponse(
        run_id=run.run_id,
        status=run.status,
        itinerary=itinerary,
        markdown=markdown,
        partially_validated=bool(itinerary and itinerary.partially_validated),
        error=run.error,
    )


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    """Liveness probe."""
    return HealthResponse()


@app.post("/plan", response_model=PlanResponse, tags=["planning"])
async def plan(body: PlanRequest, orch: OrchestratorDep) -> PlanResponse:
    """
    Run the full orchestrator pipeline and return the itinerary.

    Body: ``{"request": "<natural language trip request>"}``.
    """
    text = body.request.strip()
    if not text:
        raise HTTPException(
            status_code=422,
            detail="request must not be empty",
        )
    try:
        run = await orch.plan(text)
    except Exception as exc:
        logger.exception("Planning failed")
        raise HTTPException(
            status_code=500,
            detail=f"Planning failed: {exc}",
        ) from exc
    return _run_to_plan_response(run)


@app.post("/plan/async", response_model=RunStatusResponse, tags=["planning"])
async def plan_async(body: PlanRequest, orch: OrchestratorDep, store: StoreDep) -> RunStatusResponse:
    """
    Start planning in the background and return ``run_id`` immediately (Phase 12 UI).

    Poll ``GET /runs/{run_id}/status`` until ``approved`` / ``failed``, then
    ``GET /runs/{run_id}`` for the full itinerary.
    """
    text = body.request.strip()
    if not text:
        raise HTTPException(
            status_code=422,
            detail="request must not be empty",
        )
    run = store.create(text)

    async def _background() -> None:
        try:
            await orch.execute(run.run_id)
        except Exception:  # noqa: BLE001 — failures persist via mark_failed
            logger.exception("Background planning failed for run_id=%s", run.run_id)

    asyncio.create_task(_background())
    return RunStatusResponse(
        run_id=run.run_id,
        status=run.status,
        revision_count=run.revision_count,
        error=run.error,
        degraded_persistence=run.degraded_persistence,
    )


@app.get("/runs/{run_id}", response_model=RunDetailResponse, tags=["planning"])
def get_run(run_id: str, store: StoreDep) -> RunDetailResponse:
    """Fetch persisted run state / status."""
    try:
        run = store.get(run_id)
    except RunNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"Run not found: {run_id}",
        ) from exc
    return _run_to_detail(run)


@app.get(
    "/runs/{run_id}/status",
    response_model=RunStatusResponse,
    tags=["planning"],
)
def get_run_status(run_id: str, store: StoreDep) -> RunStatusResponse:
    """Lightweight status for UI polling (Phase 12)."""
    try:
        run = store.get(run_id)
    except RunNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"Run not found: {run_id}",
        ) from exc
    return RunStatusResponse(
        run_id=run.run_id,
        status=run.status,
        revision_count=run.revision_count,
        error=run.error,
        degraded_persistence=run.degraded_persistence,
    )
