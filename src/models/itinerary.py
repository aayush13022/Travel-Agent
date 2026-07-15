"""Itinerary day and final trip plan (architecture §4.3)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Activity(BaseModel):
    name: str
    description: str = ""
    area: str | None = None
    best_time: str | None = None
    estimated_cost: float | None = None
    source_chunk_id: str | None = None
    recommendation_id: str | None = None


class MealSuggestion(BaseModel):
    name: str
    area: str
    description: str = ""
    estimated_cost: float | None = None
    source_chunk_id: str | None = None


class DayNotes(BaseModel):
    crowd_tactic: str = ""
    transit_note: str | None = None
    alternatives: list[str] = Field(default_factory=list)


class ItineraryDay(BaseModel):
    day_number: int = Field(ge=1)
    city: str
    morning: list[Activity] = Field(default_factory=list, min_length=0, max_length=2)
    afternoon: list[Activity] = Field(default_factory=list, min_length=0, max_length=2)
    evening: list[Activity] = Field(default_factory=list, min_length=0, max_length=2)
    meals: list[MealSuggestion] = Field(default_factory=list, min_length=0, max_length=2)
    hidden_gem: Activity | None = None
    notes: DayNotes = Field(default_factory=DayNotes)


class Itinerary(BaseModel):
    """Full trip itinerary assembled by the Orchestrator."""

    destination_country: str
    cities: list[str]
    total_days: int = Field(ge=1)
    days: list[ItineraryDay] = Field(default_factory=list)
    stay_areas_summary: list[str] = Field(default_factory=list)
    intercity_notes: list[str] = Field(default_factory=list)
    partially_validated: bool = False
    remaining_issues: list[str] = Field(default_factory=list)
