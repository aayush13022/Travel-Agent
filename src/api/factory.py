"""Shared factory for API + CLI runtime dependencies."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from src.config import settings
from src.llm.groq_client import GroqClient
from src.orchestrator.orchestrator import Orchestrator
from src.rag.retriever import Retriever
from src.storage.run_store import RunStore
from src.storage.trip_history import TripHistory

if TYPE_CHECKING:
    from src.agents.base import LLMClientProtocol

logger = logging.getLogger(__name__)

_store: RunStore | None = None
_orchestrator: Orchestrator | None = None
_llm: LLMClientProtocol | None = None


def get_store() -> RunStore:
    """Lazy singleton RunStore (shared across API requests)."""
    global _store
    if _store is None:
        settings.ensure_data_dirs()
        _store = RunStore()
        logger.info("RunStore ready at %s", _store.db_path)
    return _store


def get_orchestrator() -> Orchestrator:
    """Lazy singleton Orchestrator wired to Groq + Chroma retriever."""
    global _orchestrator, _llm
    if _orchestrator is None:
        store = get_store()
        settings.require_groq_api_key()
        _llm = GroqClient(store=store)
        retriever = Retriever()
        _orchestrator = Orchestrator(
            llm=_llm,
            store=store,
            retriever=retriever,
            trip_history=TripHistory(),
        )
        logger.info("Orchestrator ready")
    return _orchestrator


def reset_runtime() -> None:
    """Clear cached singletons (tests / process recycle)."""
    global _store, _orchestrator, _llm
    _store = None
    _orchestrator = None
    _llm = None


def set_orchestrator(orchestrator: Orchestrator) -> None:
    """Inject a pre-built orchestrator (tests / custom wiring)."""
    global _orchestrator, _store
    _orchestrator = orchestrator
    _store = orchestrator.store
