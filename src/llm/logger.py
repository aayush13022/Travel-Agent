"""Persist LLM call metrics to the Run State Store."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from src.models.run import LLMCallLogEntry

if TYPE_CHECKING:
    from src.llm.response import LLMResponse
    from src.storage.run_store import RunStore

logger = logging.getLogger(__name__)


class CallLogger:
    """Writes per-call token/latency entries onto a PlanningRun."""

    def __init__(self, store: RunStore | None = None) -> None:
        self._store = store

    def bind_store(self, store: RunStore) -> None:
        self._store = store

    def log(
        self,
        *,
        run_id: str | None,
        response: LLMResponse,
        error: str | None = None,
    ) -> LLMCallLogEntry:
        entry = LLMCallLogEntry(
            agent=response.agent,
            model=response.model,
            prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,
            latency_ms=response.latency_ms,
            error=error,
        )
        if run_id and self._store is not None:
            try:
                self._store.append_llm_log(run_id, entry)
            except Exception as exc:  # noqa: BLE001 — logging must not break inference
                logger.error("Failed to append LLM log for run %s: %s", run_id, exc)
        else:
            logger.debug(
                "LLM call agent=%s model=%s tokens=%s/%s latency_ms=%.1f",
                entry.agent,
                entry.model,
                entry.prompt_tokens,
                entry.completion_tokens,
                entry.latency_ms or 0.0,
            )
        return entry
