"""Orchestrator — full planning lifecycle (architecture §3.1 / §5)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from src.agents.base import LLMClientProtocol
from src.agents.budget import BudgetAgent
from src.agents.destination import DestinationResearchAgent
from src.agents.logistics import LogisticsAgent
from src.agents.review import ReviewAgent
from src.config import settings
from src.models.itinerary import Itinerary
from src.models.review import Correction, ReviewVerdict
from src.models.run import PlanningRun, RunStatus
from src.orchestrator.parser import ConstraintParser
from src.orchestrator.synthesizer import PRIORITY_NOTE, ItinerarySynthesizer
from src.rag.retriever import Retriever
from src.storage.run_store import RunStore
from src.storage.trip_history import TripHistory

logger = logging.getLogger(__name__)


class Orchestrator:
    """
    State machine:

    Parsing → Delegating → (Awaiting) → Synthesizing → Reviewing
      ↺ on NEEDS_REVISION (max ``max_revisions`` cycles)
      → Finalizing → Done
    """

    def __init__(
        self,
        *,
        llm: LLMClientProtocol,
        store: RunStore,
        retriever: Retriever,
        trip_history: TripHistory | None = None,
        max_revisions: int | None = None,
        parser: ConstraintParser | None = None,
        synthesizer: ItinerarySynthesizer | None = None,
        destination_agent: DestinationResearchAgent | None = None,
        logistics_agent: LogisticsAgent | None = None,
        budget_agent: BudgetAgent | None = None,
        review_agent: ReviewAgent | None = None,
    ) -> None:
        self.llm = llm
        self.store = store
        self.retriever = retriever
        self.trip_history = trip_history
        self.max_revisions = (
            max_revisions if max_revisions is not None else settings.max_revisions
        )

        self.parser = parser or ConstraintParser(llm, store)
        self.synthesizer = synthesizer or ItinerarySynthesizer(llm, store)
        self.destination = destination_agent or DestinationResearchAgent(
            llm, retriever, store
        )
        self.logistics = logistics_agent or LogisticsAgent(llm, retriever, store)
        self.budget = budget_agent or BudgetAgent(llm, retriever, store)
        self.review = review_agent or ReviewAgent(llm, store)

        try:
            self.llm.bind_store(store)
        except Exception:  # noqa: BLE001
            pass

    async def plan(self, raw_request: str) -> PlanningRun:
        """Create a run and execute the full pipeline; return the finished PlanningRun."""
        run = self.store.create(raw_request)
        return await self.execute(run.run_id)

    async def execute(self, run_id: str) -> PlanningRun:
        """Continue an existing run through the full pipeline (used by async UI flow)."""
        run = self.store.get(run_id)
        raw_request = run.raw_request
        logger.info("Orchestrator started run_id=%s", run_id)

        try:
            # 1. Parse & Normalize
            constraints = self.parser.parse(run_id, raw_request)
            # save_constraints already sets status=delegating

            # 2. Delegate specialists in parallel (architecture §5.2)
            await self._delegate_parallel(run_id, constraints)

            # 3–4. Synthesize → Review loop
            corrections: list[Correction] | None = None
            while True:
                self.store.update_status(run_id, RunStatus.SYNTHESIZING)
                run = self.store.get(run_id)
                destination = run.agent_outputs.destination
                logistics = run.agent_outputs.logistics
                budget = run.agent_outputs.budget
                if destination is None or logistics is None or budget is None:
                    raise RuntimeError(
                        f"run {run_id} missing specialist outputs after delegation"
                    )

                draft = self.synthesizer.synthesize(
                    run_id,
                    constraints=constraints,
                    destination=destination,
                    logistics=logistics,
                    budget=budget,
                    corrections=corrections,
                )

                # 4. Review
                review_result = await self.review.run(run_id)

                if review_result.verdict == ReviewVerdict.PASS:
                    break

                # NEEDS_REVISION — save_review already incremented revision_count
                run = self.store.get(run_id)
                if run.revision_count >= self.max_revisions:
                    logger.warning(
                        "Revision cap hit for run_id=%s count=%s; "
                        "returning partially_validated itinerary",
                        run_id,
                        run.revision_count,
                    )
                    remaining = [
                        f"{c.area}: {c.issue}" for c in review_result.corrections
                    ] or [c.reason for c in review_result.checklist if not c.passed]
                    best_effort = draft.model_copy(
                        update={
                            "partially_validated": True,
                            "remaining_issues": list(
                                dict.fromkeys(
                                    [*draft.remaining_issues, *remaining, PRIORITY_NOTE]
                                )
                            ),
                        }
                    )
                    self.store.finalize(run_id, best_effort)
                    self._maybe_save_trip_history(run_id)
                    return self.store.get(run_id)

                corrections = list(review_result.corrections)
                logger.info(
                    "Revising run_id=%s cycle=%s corrections=%s",
                    run_id,
                    run.revision_count,
                    len(corrections),
                )

            # 5. Finalize (PASS path — save_review may already have set final/approved)
            run = self.store.get(run_id)
            if run.status != RunStatus.APPROVED or run.final_itinerary is None:
                approved = (
                    run.agent_outputs.review.approved_itinerary
                    if run.agent_outputs.review
                    else None
                ) or run.draft_itinerary
                if approved is None:
                    raise RuntimeError(f"run {run_id} has no itinerary to finalize")
                self.store.finalize(run_id, approved)

            self._maybe_save_trip_history(run_id)
            finished = self.store.get(run_id)
            logger.info(
                "Orchestrator finished run_id=%s status=%s revisions=%s",
                run_id,
                finished.status.value,
                finished.revision_count,
            )
            return finished

        except Exception as exc:
            logger.exception("Orchestrator failed run_id=%s", run_id)
            self.store.mark_failed(run_id, str(exc))
            raise

    async def _delegate_parallel(self, run_id: str, constraints: Any) -> None:
        """Fan out Research, Logistics, Budget via asyncio.gather."""
        self.store.update_status(run_id, RunStatus.DELEGATING)
        brief: dict[str, Any] = {
            "constraints": constraints.model_dump(mode="json"),
        }

        # Internal "Awaiting" — stay on DELEGATING while specialists run concurrently
        results = await asyncio.gather(
            self.destination.run(run_id, brief),
            self.logistics.run(run_id, brief),
            self.budget.run(run_id, brief),
            return_exceptions=True,
        )

        errors = [r for r in results if isinstance(r, BaseException)]
        if errors:
            msgs = "; ".join(f"{type(e).__name__}: {e}" for e in errors)
            raise RuntimeError(f"Specialist agent failure(s): {msgs}")

        logger.info("Parallel specialists completed for run_id=%s", run_id)

    def _maybe_save_trip_history(self, run_id: str) -> None:
        if self.trip_history is None:
            return
        run = self.store.get(run_id)
        if run.final_itinerary is None or run.constraints is None:
            return
        try:
            self.trip_history.save_from_run(
                run_id=run_id,
                destination=run.constraints.destination_country,
                cities=list(run.constraints.cities),
                itinerary=run.final_itinerary,
                budget_summary=run.agent_outputs.budget,
            )
        except Exception:  # noqa: BLE001 — trip history is optional
            logger.exception("Failed to persist trip history for run_id=%s", run_id)

    def plan_sync(self, raw_request: str) -> PlanningRun:
        """Synchronous wrapper around :meth:`plan`."""
        return asyncio.run(self.plan(raw_request))
