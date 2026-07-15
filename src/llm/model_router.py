"""Map agent names to Groq model IDs (architecture §2.1)."""

from __future__ import annotations

from src.config import Settings, settings

# Agents that need stronger reasoning
_REASONING_AGENTS = frozenset({"orchestrator", "research", "destination", "review"})
# Agents that prefer low-latency structured work
_FAST_AGENTS = frozenset({"logistics", "budget"})


class ModelRouter:
    """Selects Groq model per agent type."""

    def __init__(self, cfg: Settings | None = None) -> None:
        self._cfg = cfg or settings

    def model_for(self, agent: str) -> str:
        key = agent.strip().lower()
        # "destination" research agent aliases to research routing
        if key in _REASONING_AGENTS or key == "destination_research":
            return self._cfg.groq_model_orchestrator
        if key in _FAST_AGENTS:
            return self._cfg.groq_model_fast
        # Default to reasoning model for unknown agents
        return self._cfg.groq_model_orchestrator
