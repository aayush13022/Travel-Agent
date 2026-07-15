"""Offline/mock Groq client for unit tests (Phase 4)."""

from __future__ import annotations

import json
from typing import Any, Callable

from src.llm.logger import CallLogger
from src.llm.model_router import ModelRouter
from src.llm.response import LLMResponse
from src.storage.run_store import RunStore


class MockGroqClient:
    """Drop-in stand-in for GroqClient that returns canned JSON."""

    def __init__(
        self,
        responses: dict[str, dict[str, Any]] | None = None,
        *,
        default: dict[str, Any] | None = None,
        router: ModelRouter | None = None,
        store: RunStore | None = None,
        fail_times: int = 0,
        fail_exc: BaseException | None = None,
    ) -> None:
        self.responses = responses or {}
        self.default = default or {"ok": True}
        self._router = router or ModelRouter()
        self._logger = CallLogger(store)
        self.calls: list[dict[str, Any]] = []
        self._fail_times = fail_times
        self._fail_exc = fail_exc or RuntimeError("rate limit 429")
        self._handler: Callable[[str, str, str], dict[str, Any]] | None = None

    def bind_store(self, store: RunStore) -> None:
        self._logger.bind_store(store)

    def set_handler(self, handler: Callable[[str, str, str], dict[str, Any]]) -> None:
        self._handler = handler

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
        if self._fail_times > 0:
            self._fail_times -= 1
            raise self._fail_exc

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
        if self._handler is not None:
            parsed = self._handler(agent, system_prompt, user_prompt)
        else:
            parsed = self.responses.get(agent, self.default)

        model = self._router.model_for(agent)
        response = LLMResponse(
            agent=agent,
            model=model,
            content=json.dumps(parsed),
            parsed=parsed,
            prompt_tokens=10,
            completion_tokens=20,
            total_tokens=30,
            latency_ms=1.0,
        )
        self._logger.log(run_id=run_id, response=response)
        return response
