"""Budget Agent (architecture §3.4)."""

from __future__ import annotations

from typing import Any

from src.agents.base import BaseAgent, LLMClientProtocol
from src.llm.prompts import budget as prompts
from src.models.budget import (
    Alternative,
    BudgetStatus,
    BudgetSummary,
    CostFlag,
)
from src.models.rag_metadata import RAGMetadata
from src.rag.retriever import Retriever
from src.storage.run_store import RunStore

_IMPACT_RANK = {"low": 0, "medium": 1, "high": 2}


class BudgetAgent(BaseAgent):
    name = "budget"
    store_key = "budget"
    rag_collections = ["budget"]
    output_model = BudgetSummary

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
        currency = constraints.get("currency") or "USD"
        return f"{cities} hotel price range mid-range {currency} accommodation food activities"

    def build_user_prompt(
        self,
        brief: dict[str, Any],
        *,
        rag_context: list[dict[str, Any]] | None = None,
    ) -> str:
        constraints = brief.get("constraints") or brief
        return prompts.build_user_prompt(
            constraints=constraints,
            city_split=brief.get("city_split"),
            transport_choices=brief.get("transport_choices"),
            activities=brief.get("activities"),
            rag_context=rag_context,
        )

    def post_process(
        self,
        output: BudgetSummary,  # type: ignore[override]
        *,
        brief: dict[str, Any],
        rag_meta: RAGMetadata,
    ) -> BudgetSummary:
        """Enforce overbudget protocol — never silently exceed."""
        constraints = brief.get("constraints") or brief
        budget_total = float(
            constraints.get("budget_total", output.budget_total) or output.budget_total
        )
        total = float(output.total_estimated)
        overage = round(total - budget_total, 2)

        assumptions = list(output.assumptions)
        if not any("per-person" in a.lower() or "per person" in a.lower() for a in assumptions):
            assumptions.append("Budget treated as per-person unless otherwise stated.")
        if not any("estimate" in a.lower() for a in assumptions):
            assumptions.append("All figures are estimates, not live prices.")

        flags = list(output.flags)
        alternatives = list(output.alternatives)

        if total > budget_total:
            status = BudgetStatus.OVER_BUDGET
            if overage <= 0:
                overage = round(total - budget_total, 2)
            if not flags:
                flags.append(
                    CostFlag(
                        category="accommodation",
                        issue="Estimated total exceeds stated budget",
                        mitigation="Downgrade lodging area/tier first",
                        severity="high",
                    )
                )
            # Ensure ≥2 alternatives per flagged category (architecture §3.4)
            alternatives = self._ensure_alternatives(flags, alternatives)
            # Rank by least experience impact first
            alternatives = sorted(
                alternatives,
                key=lambda a: _IMPACT_RANK.get(a.experience_impact.lower(), 9),
            )
        else:
            status = BudgetStatus.WITHIN_BUDGET
            overage = None

        return output.model_copy(
            update={
                "budget_total": budget_total,
                "status": status,
                "overage": overage,
                "assumptions": assumptions,
                "flags": flags,
                "alternatives": alternatives,
                "currency": constraints.get("currency") or output.currency or "USD",
            }
        )

    @staticmethod
    def _ensure_alternatives(
        flags: list[CostFlag],
        alternatives: list[Alternative],
    ) -> list[Alternative]:
        by_cat: dict[str, list[Alternative]] = {}
        for alt in alternatives:
            by_cat.setdefault(alt.category.lower(), []).append(alt)

        ensured = list(alternatives)
        defaults = [
            (
                "Stay in a less-central mid-range neighborhood",
                "low",
                150.0,
            ),
            (
                "Swap one premium dinner for a quality local izakaya",
                "low",
                40.0,
            ),
            (
                "Skip a paid attraction; keep free temple mornings",
                "medium",
                35.0,
            ),
            (
                "Use regular reserved Shinkansen instead of first class / extras",
                "low",
                50.0,
            ),
        ]
        for flag in flags:
            cat = flag.category.lower()
            existing = by_cat.get(cat, [])
            needed = max(0, 2 - len(existing))
            for i in range(needed):
                suggestion, impact, savings = defaults[i % len(defaults)]
                alt = Alternative(
                    category=flag.category,
                    original=flag.issue,
                    alternative=suggestion,
                    estimated_savings=savings,
                    experience_impact=impact,
                )
                ensured.append(alt)
                by_cat.setdefault(cat, []).append(alt)
        return ensured
