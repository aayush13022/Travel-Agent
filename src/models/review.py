"""Review agent quality-gate models (architecture §3.5)."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from src.models.itinerary import Itinerary


class ReviewVerdict(str, Enum):
    PASS = "PASS"
    NEEDS_REVISION = "NEEDS_REVISION"


class CheckItem(BaseModel):
    name: str
    passed: bool
    reason: str = ""


class Correction(BaseModel):
    area: str
    issue: str
    suggestion: str


class ReviewResult(BaseModel):
    verdict: ReviewVerdict
    checklist: list[CheckItem] = Field(default_factory=list)
    corrections: list[Correction] = Field(default_factory=list)
    approved_itinerary: Itinerary | None = None
