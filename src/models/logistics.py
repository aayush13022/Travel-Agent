"""Logistics / feasibility plan models (architecture §3.3)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from src.models.rag_metadata import RAGMetadata


class CitySplit(BaseModel):
    city: str
    nights: int = Field(ge=0)
    rationale: str = ""


class StayArea(BaseModel):
    city: str
    neighborhood: str
    rationale: str = ""
    commute_notes: str | None = None


class TransportLeg(BaseModel):
    from_city: str
    to_city: str
    mode: str
    duration_hours: float | None = None
    duration_note: str | None = None
    estimated_cost: float | None = None


class DayOrder(BaseModel):
    day_number: int = Field(ge=1)
    city: str
    focus_areas: list[str] = Field(default_factory=list)
    activity_ids: list[str] = Field(default_factory=list)
    notes: str | None = None


class LogisticsOutput(BaseModel):
    city_split: list[CitySplit] = Field(default_factory=list)
    stay_areas: list[StayArea] = Field(default_factory=list)
    intercity_transport: list[TransportLeg] = Field(default_factory=list)
    day_sequence: list[DayOrder] = Field(default_factory=list)
    buffer_notes: list[str] = Field(default_factory=list)
    rag_context: RAGMetadata | None = None


# Alias used in Review Agent input contract (§3.5)
LogisticsSummary = LogisticsOutput
