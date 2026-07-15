"""Logistics Agent (architecture §3.3)."""

from __future__ import annotations

from typing import Any

from src.agents.base import BaseAgent, LLMClientProtocol
from src.llm.prompts import logistics as prompts
from src.models.logistics import LogisticsOutput
from src.models.rag_metadata import RAGMetadata
from src.rag.retriever import Retriever
from src.storage.run_store import RunStore


class LogisticsAgent(BaseAgent):
    name = "logistics"
    store_key = "logistics"
    rag_collections = ["logistics"]
    output_model = LogisticsOutput

    def __init__(
        self,
        llm: LLMClientProtocol,
        retriever: Retriever,
        store: RunStore,
    ) -> None:
        super().__init__(llm=llm, retriever=retriever, store=store)

    def build_system_prompt(self, brief: dict[str, Any]) -> str:
        return prompts.SYSTEM_PROMPT

    def build_retrieval_query(self, brief: dict[str, Any]) -> str:
        constraints = brief.get("constraints") or brief
        cities = " ".join(constraints.get("cities") or [])
        days = constraints.get("total_days") or ""
        return f"{cities} travel time city split {days} days stay areas transit"

    def build_user_prompt(
        self,
        brief: dict[str, Any],
        *,
        rag_context: list[dict[str, Any]] | None = None,
    ) -> str:
        constraints = brief.get("constraints") or brief
        candidates = brief.get("candidate_places") or brief.get("activities")
        return prompts.build_user_prompt(
            constraints=constraints,
            candidate_places=candidates,
            rag_context=rag_context,
        )

    def post_process(
        self,
        output: LogisticsOutput,  # type: ignore[override]
        *,
        brief: dict[str, Any],
        rag_meta: RAGMetadata,
    ) -> LogisticsOutput:
        """Single-city trips drop intercity legs; ensure buffers on multi-city."""
        constraints = brief.get("constraints") or brief
        cities = constraints.get("cities") or []

        updates: dict[str, Any] = {}
        if len(cities) <= 1:
            updates["intercity_transport"] = []
        else:
            buffers = list(output.buffer_notes)
            travel_hint = "Add rest/transfer buffer on intercity travel day"
            if not any("buffer" in b.lower() or "transfer" in b.lower() for b in buffers):
                buffers.append(travel_hint)
                updates["buffer_notes"] = buffers

        # Cap implied fixed activities via day_sequence notes if overly long lists
        capped_days = []
        changed = False
        for day in output.day_sequence:
            if len(day.activity_ids) > 2:
                capped_days.append(
                    day.model_copy(update={"activity_ids": day.activity_ids[:2]})
                )
                changed = True
            else:
                capped_days.append(day)
        if changed:
            updates["day_sequence"] = capped_days

        return output.model_copy(update=updates) if updates else output
