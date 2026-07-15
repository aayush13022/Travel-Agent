"""Planning run state and trip history (architecture §2.3)."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, Field

from src.models.budget import BudgetSummary
from src.models.constraints import Constraints
from src.models.destination import DestinationOutput
from src.models.itinerary import Itinerary
from src.models.logistics import LogisticsOutput
from src.models.rag_metadata import RAGMetadata
from src.models.review import ReviewResult


class RunStatus(str, Enum):
    PARSING = "parsing"
    DELEGATING = "delegating"
    SYNTHESIZING = "synthesizing"
    REVIEWING = "reviewing"
    APPROVED = "approved"
    NEEDS_REVISION = "needs_revision"
    FAILED = "failed"


class LLMCallLogEntry(BaseModel):
    agent: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    latency_ms: float | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    error: str | None = None


class AgentOutputs(BaseModel):
    destination: DestinationOutput | None = None
    logistics: LogisticsOutput | None = None
    budget: BudgetSummary | None = None
    review: ReviewResult | None = None


class PlanningRun(BaseModel):
    run_id: str = Field(default_factory=lambda: str(uuid4()))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    status: RunStatus = RunStatus.PARSING
    raw_request: str
    constraints: Constraints | None = None
    agent_outputs: AgentOutputs = Field(default_factory=AgentOutputs)
    rag_metadata: RAGMetadata | None = None
    llm_call_log: list[LLMCallLogEntry] = Field(default_factory=list)
    draft_itinerary: Itinerary | None = None
    final_itinerary: Itinerary | None = None
    revision_count: int = Field(default=0, ge=0)
    error: str | None = None
    degraded_persistence: bool = False


class TripRecord(BaseModel):
    trip_id: str = Field(default_factory=lambda: str(uuid4()))
    user_id: str | None = None
    run_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    destination: str
    cities: list[str] = Field(default_factory=list)
    itinerary: Itinerary
    budget_summary: BudgetSummary | None = None
