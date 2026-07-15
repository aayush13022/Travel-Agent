"""Destination research agent output (architecture §3.2)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from src.models.rag_metadata import RAGMetadata
from src.models.recommendation import Priority, Recommendation


class CityNeighborhood(BaseModel):
    city: str
    name: str
    pros: list[str] = Field(default_factory=list)
    cons: list[str] = Field(default_factory=list)
    vibe_notes: str = ""


class DestinationOutput(BaseModel):
    neighborhoods: list[CityNeighborhood] = Field(default_factory=list)
    temples_shrines: list[Recommendation] = Field(default_factory=list)
    food_areas: list[Recommendation] = Field(default_factory=list)
    nightlife: list[Recommendation] = Field(default_factory=list)
    adventure: list[Recommendation] = Field(default_factory=list)
    hidden_gems: list[Recommendation] = Field(default_factory=list)
    priority_labels: dict[str, Priority] = Field(default_factory=dict)
    rag_context: RAGMetadata | None = None
