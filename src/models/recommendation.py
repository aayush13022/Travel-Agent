"""Recommendation unit and related enums (architecture §4.2)."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class RecommendationCategory(str, Enum):
    TEMPLE = "temple"
    FOOD = "food"
    NIGHTLIFE = "nightlife"
    ADVENTURE = "adventure"
    HIDDEN_GEM = "hidden_gem"
    NEIGHBORHOOD = "neighborhood"


class CrowdLevel(str, Enum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"


class Priority(str, Enum):
    MUST_DO = "must-do"
    NICE_TO_HAVE = "nice-to-have"


class Recommendation(BaseModel):
    id: str
    name: str
    city: str
    category: RecommendationCategory
    description: str
    vibe_notes: str = ""
    crowd_level: CrowdLevel = CrowdLevel.MODERATE
    best_time: str = ""
    estimated_cost: float | None = None
    priority: Priority = Priority.NICE_TO_HAVE
    alternatives: list[str] = Field(default_factory=list)
    source_chunk_id: str | None = None
