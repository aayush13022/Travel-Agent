"""Budget breakdown and trade-off models (architecture §3.4, §4.4)."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from src.models.rag_metadata import RAGMetadata


class BudgetStatus(str, Enum):
    WITHIN_BUDGET = "within_budget"
    OVER_BUDGET = "over_budget"


class CategoryEstimate(BaseModel):
    estimated: float = Field(ge=0)
    range: tuple[float, float] | None = None


class ContingencyEstimate(BaseModel):
    estimated: float = Field(ge=0)
    percentage: float = Field(ge=0)


class BudgetBreakdown(BaseModel):
    accommodation: CategoryEstimate
    transport: CategoryEstimate
    food: CategoryEstimate
    activities: CategoryEstimate
    contingency: ContingencyEstimate


class BudgetCategory(BaseModel):
    """Flat category row used in agent trade-off listings."""

    name: str
    estimated: float = Field(ge=0)
    range_low: float | None = None
    range_high: float | None = None
    notes: str | None = None


class CostFlag(BaseModel):
    category: str
    issue: str
    mitigation: str
    severity: str = "medium"


class Alternative(BaseModel):
    category: str
    original: str
    alternative: str
    estimated_savings: float | None = None
    experience_impact: str = "low"


class BudgetSummary(BaseModel):
    breakdown: BudgetBreakdown
    total_estimated: float = Field(ge=0)
    budget_total: float = Field(ge=0)
    status: BudgetStatus
    overage: float | None = None
    assumptions: list[str] = Field(default_factory=list)
    flags: list[CostFlag] = Field(default_factory=list)
    alternatives: list[Alternative] = Field(default_factory=list)
    categories: list[BudgetCategory] = Field(default_factory=list)
    currency: str = "USD"
    rag_context: RAGMetadata | None = None
