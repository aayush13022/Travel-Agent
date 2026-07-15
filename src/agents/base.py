"""Shared base for specialist travel agents."""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from src.models.rag_metadata import RAGMetadata
from src.rag.chunker import Chunk
from src.rag.retriever import Retriever
from src.storage.run_store import RunStore

logger = logging.getLogger(__name__)


class LLMClientProtocol(Protocol):
    def complete(
        self,
        agent: str,
        system_prompt: str,
        user_prompt: str,
        context: list[dict] | None = None,
        response_format: str = "json",
        *,
        run_id: str | None = None,
        temperature: float = 0.2,
    ) -> Any: ...

    def bind_store(self, store: RunStore) -> None: ...


class BaseAgent(ABC):
    """
    Specialist agent skeleton (architecture §3):

    1. RAG retrieve (if ``rag_collections`` set)
    2. Groq complete with context
    3. Validate against the agent output model
    4. Persist agent output (+ RAG sources via RunStore merge)
    """

    name: str
    """LLM router / logging agent key (e.g. research, logistics, budget)."""

    store_key: str
    """RunStore agent_outputs field: destination | logistics | budget | review."""

    rag_collections: list[str] = []
    output_model: type[BaseModel]

    def __init__(
        self,
        llm: LLMClientProtocol,
        retriever: Retriever | None,
        store: RunStore,
    ) -> None:
        self.llm = llm
        self.retriever = retriever
        self.store = store
        try:
            self.llm.bind_store(store)
        except Exception:  # noqa: BLE001 — mocks may be noop
            pass

    async def run(self, run_id: str, brief: dict[str, Any]) -> BaseModel:
        """Async entrypoint — runs blocking LLM/RAG work in a thread."""
        return await asyncio.to_thread(self.run_sync, run_id, brief)

    def run_sync(self, run_id: str, brief: dict[str, Any]) -> BaseModel:
        chunks, rag_meta = self._retrieve(brief)
        context = self._chunks_to_context(chunks)
        system_prompt = self.build_system_prompt(brief)
        user_prompt = self.build_user_prompt(brief, rag_context=context)

        response = self.llm.complete(
            agent=self.name,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            context=context or None,
            response_format="json",
            run_id=run_id,
        )
        raw = response.parsed
        if not isinstance(raw, dict):
            raise ValueError(
                f"{self.name} agent expected JSON object, got {type(raw).__name__}"
            )

        output = self._validate(raw)
        output = self.post_process(output, brief=brief, rag_meta=rag_meta)
        output = self._attach_rag(output, rag_meta)

        self.store.save_agent_output(run_id, self.store_key, output)
        logger.info(
            "Agent %s finished run_id=%s rag_chunks=%s",
            self.name,
            run_id,
            rag_meta.chunks_retrieved,
        )
        return output

    def _retrieve(self, brief: dict[str, Any]) -> tuple[list[Chunk], RAGMetadata]:
        if not self.rag_collections or self.retriever is None:
            return [], RAGMetadata(
                collections_queried=[],
                chunks_retrieved=0,
                knowledge_version="",
                sources=[],
            )
        query = self.build_retrieval_query(brief)
        try:
            return self.retriever.retrieve(self.rag_collections, query)
        except Exception:  # noqa: BLE001 — fall back to parametric knowledge
            logger.exception("RAG retrieve failed for agent=%s", self.name)
            return [], RAGMetadata(
                collections_queried=list(self.rag_collections),
                chunks_retrieved=0,
                knowledge_version="",
                sources=[],
            )

    @staticmethod
    def _chunks_to_context(chunks: list[Chunk]) -> list[dict[str, Any]]:
        return [
            {
                "chunk_id": c.chunk_id,
                "title": c.title,
                "collection": c.collection,
                "text": c.text,
                "metadata": c.metadata,
            }
            for c in chunks
        ]

    def _validate(self, raw: dict[str, Any]) -> BaseModel:
        try:
            return self.output_model.model_validate(raw)
        except ValidationError:
            # Strip unknown rag_context from model JSON if LLM invented a bad one;
            # we always attach real RAG metadata ourselves.
            cleaned = {k: v for k, v in raw.items() if k != "rag_context"}
            return self.output_model.model_validate(cleaned)

    def _attach_rag(self, output: BaseModel, rag_meta: RAGMetadata) -> BaseModel:
        if hasattr(output, "rag_context"):
            return output.model_copy(update={"rag_context": rag_meta})
        return output

    # ── subclass hooks ──────────────────────────────────────────────────

    @abstractmethod
    def build_system_prompt(self, brief: dict[str, Any]) -> str: ...

    @abstractmethod
    def build_user_prompt(
        self,
        brief: dict[str, Any],
        *,
        rag_context: list[dict[str, Any]] | None = None,
    ) -> str: ...

    def build_retrieval_query(self, brief: dict[str, Any]) -> str:
        """Default query built from cities + preferences in the brief."""
        constraints = brief.get("constraints") or brief
        cities = constraints.get("cities") or []
        prefs = constraints.get("preferences") or {}
        must = prefs.get("must_have") or []
        avoid = constraints.get("avoidances") or []
        parts = [str(c) for c in cities] + [str(m) for m in must] + [str(a) for a in avoid]
        return " ".join(parts) if parts else "travel recommendations"

    def post_process(
        self,
        output: BaseModel,
        *,
        brief: dict[str, Any],
        rag_meta: RAGMetadata,
    ) -> BaseModel:
        """Optional agent-specific cleanup / guardrails."""
        return output
