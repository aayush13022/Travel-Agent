"""Request/response DTOs for the API gateway (Phase 11)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from src.models.itinerary import Itinerary
from src.models.run import RunStatus


class PlanRequest(BaseModel):
    """Body for ``POST /plan``."""

    request: str = Field(
        ...,
        min_length=1,
        description="Natural-language trip planning request",
        examples=[
            "Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget. "
            "Love food and temples, hate crowds."
        ],
    )


class PlanResponse(BaseModel):
    """Result of a completed planning run."""

    run_id: str
    status: RunStatus
    itinerary: Itinerary | None = None
    markdown: str | None = None
    partially_validated: bool = False
    error: str | None = None


class RunStatusResponse(BaseModel):
    """Lightweight status payload (useful for UI polling)."""

    run_id: str
    status: RunStatus
    revision_count: int = 0
    error: str | None = None
    degraded_persistence: bool = False


class RunDetailResponse(BaseModel):
    """Full persisted run state for ``GET /runs/{run_id}``."""

    run_id: str
    status: RunStatus
    raw_request: str
    created_at: str
    updated_at: str
    revision_count: int = 0
    error: str | None = None
    degraded_persistence: bool = False
    partially_validated: bool = False
    constraints: dict[str, Any] | None = None
    itinerary: Itinerary | None = None
    draft_itinerary: Itinerary | None = None
    agent_outputs: dict[str, Any] | None = None
    rag_metadata: dict[str, Any] | None = None
    llm_call_log: list[dict[str, Any]] = Field(default_factory=list)
    markdown: str | None = None


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "travelagent"
