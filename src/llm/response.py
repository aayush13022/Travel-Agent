"""LLM response envelope returned by GroqClient."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class LLMResponse:
    """Normalized completion result for agents."""

    agent: str
    model: str
    content: str
    parsed: dict[str, Any] | list[Any] | None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms: float = 0.0
    raw: Any = None
    repaired: bool = False
    attempts: int = 1
    metadata: dict[str, Any] = field(default_factory=dict)
