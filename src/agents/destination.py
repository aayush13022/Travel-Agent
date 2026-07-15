"""Destination Research Agent (architecture §3.2)."""

from __future__ import annotations

from typing import Any

from src.agents.base import BaseAgent, LLMClientProtocol
from src.llm.prompts import destination as prompts
from src.models.destination import DestinationOutput
from src.models.rag_metadata import RAGMetadata
from src.models.recommendation import CrowdLevel, Priority, Recommendation
from src.rag.retriever import Retriever
from src.storage.run_store import RunStore


class DestinationResearchAgent(BaseAgent):
    name = "research"
    store_key = "destination"
    rag_collections = ["destinations", "hidden_gems"]
    output_model = DestinationOutput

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
        prefs = constraints.get("preferences") or {}
        must = " ".join(prefs.get("must_have") or [])
        nice = " ".join(prefs.get("nice_to_have") or [])
        avoid = " ".join(constraints.get("avoidances") or [])
        return f"{cities} {must} {nice} {avoid} neighborhoods temples food".strip()

    def build_user_prompt(
        self,
        brief: dict[str, Any],
        *,
        rag_context: list[dict[str, Any]] | None = None,
    ) -> str:
        constraints = brief.get("constraints") or brief
        return prompts.build_user_prompt(
            constraints=constraints,
            rag_context=rag_context,
        )

    def post_process(
        self,
        output: DestinationOutput,  # type: ignore[override]
        *,
        brief: dict[str, Any],
        rag_meta: RAGMetadata,
    ) -> DestinationOutput:
        """Apply crowd-avoidance heuristics and fill priority_labels."""
        constraints = brief.get("constraints") or brief
        avoidances = [a.lower() for a in (constraints.get("avoidances") or [])]
        hates_crowds = any("crowd" in a for a in avoidances)

        def _tune(rec: Recommendation) -> Recommendation:
            updates: dict[str, Any] = {}
            if hates_crowds and rec.crowd_level == CrowdLevel.HIGH and not rec.best_time:
                updates["best_time"] = "early morning on a weekday"
            if hates_crowds and not rec.alternatives and rec.crowd_level == CrowdLevel.HIGH:
                updates["vibe_notes"] = (
                    (rec.vibe_notes + " " if rec.vibe_notes else "")
                    + "Consider lesser-known alternatives and off-peak hours."
                ).strip()
            # Prefer RAG chunk ids when model left them empty and we have sources
            if rec.source_chunk_id is None and rag_meta.sources:
                # Best-effort: first source from matching collection
                for src in rag_meta.sources:
                    if src.collection in ("destinations", "hidden_gems"):
                        updates["source_chunk_id"] = src.chunk_id
                        break
            return rec.model_copy(update=updates) if updates else rec

        lists = {
            "temples_shrines": [_tune(r) for r in output.temples_shrines],
            "food_areas": [_tune(r) for r in output.food_areas],
            "nightlife": [_tune(r) for r in output.nightlife],
            "adventure": [_tune(r) for r in output.adventure],
            "hidden_gems": [_tune(r) for r in output.hidden_gems],
        }

        labels = dict(output.priority_labels)
        for group in lists.values():
            for rec in group:
                if rec.id not in labels:
                    labels[rec.id] = rec.priority

        return output.model_copy(update={**lists, "priority_labels": labels})
