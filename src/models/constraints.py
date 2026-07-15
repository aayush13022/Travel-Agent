"""Parsed travel constraints (architecture §4.1)."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class GroupType(str, Enum):
    SOLO = "solo"
    COUPLE = "couple"
    FAMILY = "family"
    GROUP = "group"


class Pace(str, Enum):
    RELAXED = "relaxed"
    MODERATE = "moderate"
    FAST = "fast"


class TravelerProfile(BaseModel):
    group_type: GroupType | None = None
    pace: Pace = Pace.MODERATE
    dietary: list[str] = Field(default_factory=list)


class Preferences(BaseModel):
    must_have: list[str] = Field(default_factory=list)
    nice_to_have: list[str] = Field(default_factory=list)


class Constraints(BaseModel):
    destination_country: str
    cities: list[str]
    total_days: int = Field(ge=1)
    budget_total: float = Field(ge=0)
    currency: str = "USD"
    preferences: Preferences = Field(default_factory=Preferences)
    avoidances: list[str] = Field(default_factory=list)
    traveler_profile: TravelerProfile | None = None
    season: str | None = None
    party_size: int = Field(default=1, ge=1)
