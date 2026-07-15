"""Mock Groq client for offline / unit tests."""

from __future__ import annotations

import json
import time
from typing import Any

from src.llm.logger import CallLogger
from src.llm.model_router import ModelRouter
from src.llm.response import LLMResponse
from src.config import settings


class MockGroqClient:
    """Drop-in stand-in for GroqClient that returns canned JSON."""

    def __init__(
        self,
        responses: dict[str, dict[str, Any]] | None = None,
        *,
        router: ModelRouter | None = None,
        call_logger: CallLogger | None = None,
        fail_times: int = 0,
        fail_exc: BaseException | None = None,
    ) -> None:
        self._responses = responses or {}
        self._router = router or ModelRouter()
        self._logger = call_logger or CallLogger()
        self._fail_times = fail_times
        self._fail_exc = fail_exc or RuntimeError("rate limit 429")
        self.calls: list[dict[str, Any]] = []

    def set_response(self, agent: str, payload: dict[str, Any]) -> None:
        self._responses[agent] = payload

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
    ) -> LLMResponse:
        self.calls.append(
            {
                "agent": agent,
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "context": context,
                "response_format": response_format,
                "run_id": run_id,
                "temperature": temperature,
            }
        )
        if self._fail_times > 0:
            self._fail_times -= 1
            raise self._fail_exc

        model = self._router.model_for(agent)
        payload = self._responses.get(agent) or self._default_for(agent)
        content = json.dumps(payload)
        started = time.perf_counter()
        # tiny sleep so latency_ms > 0 in tests that care
        latency_ms = (time.perf_counter() - started) * 1000.0
        response = LLMResponse(
            content=content,
            parsed=payload,
            agent=agent,
            model=model,
            prompt_tokens=10,
            completion_tokens=20,
            total_tokens=30,
            latency_ms=latency_ms,
        )
        self._logger.log_response(run_id=run_id, response=response)
        return response

    @staticmethod
    def _default_for(agent: str) -> dict[str, Any]:
        if agent == "orchestrator":
            return {
                "destination_country": "Japan",
                "cities": ["Tokyo", "Kyoto"],
                "total_days": 5,
                "budget_total": 3000,
                "currency": "USD",
                "preferences": {"must_have": ["food", "temples"], "nice_to_have": []},
                "avoidances": ["crowds"],
                "traveler_profile": None,
                "season": None,
                "party_size": 1,
            }
        return {"ok": True, "agent": agent}


# Ensure settings module is importable for type checkers / fixtures
_ = settings
