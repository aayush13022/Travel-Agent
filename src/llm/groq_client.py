"""Shared Groq LLM client for all agents (architecture §2.1)."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from groq import Groq

from src.config import Settings, settings
from src.llm.logger import CallLogger
from src.llm.model_router import ModelRouter
from src.llm.response import LLMResponse
from src.llm.retry import RetryExhaustedError, with_retries
from src.storage.run_store import RunStore

logger = logging.getLogger(__name__)

_JSON_REPAIR_HINT = (
    "\n\nYour previous reply was not valid JSON. "
    "Reply again with ONLY a valid JSON object and no markdown fences."
)


class GroqClient:
    """Wraps the Groq SDK with routing, retries, JSON parsing, and call logging."""

    def __init__(
        self,
        *,
        cfg: Settings | None = None,
        router: ModelRouter | None = None,
        call_logger: CallLogger | None = None,
        store: RunStore | None = None,
        client: Groq | None = None,
    ) -> None:
        self._cfg = cfg or settings
        self._router = router or ModelRouter(self._cfg)
        self._logger = call_logger or CallLogger(store)
        if store is not None:
            self._logger.bind_store(store)
        if client is not None:
            self._client = client
        else:
            api_key = self._cfg.require_groq_api_key()
            self._client = Groq(
                api_key=api_key,
                timeout=float(self._cfg.groq_timeout_seconds),
            )

    def bind_store(self, store: RunStore) -> None:
        """Attach a RunStore so completions can append to llm_call_log."""
        self._logger.bind_store(store)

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
        """
        Run a chat completion for ``agent``.

        When ``response_format=\"json\"``, requests JSON mode and reparses once
        on invalid JSON. Retries transient rate-limit/timeout errors.
        """
        model = self._router.model_for(agent)
        full_user = self._inject_context(user_prompt, context)
        want_json = response_format.lower() in {"json", "json_object"}

        try:
            response = self._complete_with_retries(
                agent=agent,
                model=model,
                system_prompt=system_prompt,
                user_prompt=full_user,
                want_json=want_json,
                temperature=temperature,
            )
            self._logger.log(run_id=run_id, response=response)
            return response
        except RetryExhaustedError as exc:
            # Log the failure for auditability, but do NOT mark the PlanningRun
            # failed here — one agent/LLM blip must not kill the whole trip.
            # Orchestrator (Phase 9) owns run-level failure decisions.
            failed = LLMResponse(
                agent=agent,
                model=model,
                content="",
                parsed=None,
                latency_ms=0.0,
                attempts=self._cfg.groq_max_retries + 1,
                metadata={"error": str(exc)},
            )
            self._logger.log(run_id=run_id, response=failed, error=str(exc))
            logger.error(
                "LLM retries exhausted for agent=%s run_id=%s: %s",
                agent,
                run_id,
                exc,
            )
            raise

    # ── internals ───────────────────────────────────────────────────────

    def _complete_with_retries(
        self,
        *,
        agent: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        want_json: bool,
        temperature: float,
    ) -> LLMResponse:
        def once() -> LLMResponse:
            return self._once(
                agent=agent,
                model=model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                want_json=want_json,
                temperature=temperature,
            )

        return with_retries(once, max_retries=self._cfg.groq_max_retries)

    def _once(
        self,
        *,
        agent: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        want_json: bool,
        temperature: float,
    ) -> LLMResponse:
        started = time.perf_counter()
        raw = self._chat(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            want_json=want_json,
            temperature=temperature,
        )
        content = self._extract_content(raw)
        latency_ms = (time.perf_counter() - started) * 1000.0
        usage = self._extract_usage(raw)

        parsed: dict[str, Any] | list[Any] | None = None
        repaired = False
        if want_json:
            parsed = self._try_parse_json(content)
            if parsed is None:
                # One repair attempt (not counted as rate-limit retry)
                repair_started = time.perf_counter()
                raw = self._chat(
                    model=model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt + _JSON_REPAIR_HINT,
                    want_json=True,
                    temperature=0.0,
                )
                content = self._extract_content(raw)
                latency_ms += (time.perf_counter() - repair_started) * 1000.0
                usage = self._extract_usage(raw)
                parsed = self._try_parse_json(content)
                repaired = True
                if parsed is None:
                    raise ValueError(
                        f"Model returned non-JSON content for agent={agent}: "
                        f"{content[:200]!r}"
                    )

        return LLMResponse(
            agent=agent,
            model=model,
            content=content,
            parsed=parsed,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            total_tokens=usage.get("total_tokens"),
            latency_ms=latency_ms,
            raw=raw,
            repaired=repaired,
            attempts=1,
        )

    def _chat(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        want_json: bool,
        temperature: float,
    ) -> Any:
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
        }
        if want_json:
            kwargs["response_format"] = {"type": "json_object"}
        return self._client.chat.completions.create(**kwargs)

    @staticmethod
    def _inject_context(user_prompt: str, context: list[dict] | None) -> str:
        if not context:
            return user_prompt
        block = json.dumps(context, indent=2, default=str)
        return (
            f"{user_prompt.rstrip()}\n\n"
            f"### Retrieved RAG context\n{block}\n"
        )

    @staticmethod
    def _extract_content(raw: Any) -> str:
        try:
            return (raw.choices[0].message.content or "").strip()
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"Unexpected Groq response shape: {exc}") from exc

    @staticmethod
    def _extract_usage(raw: Any) -> dict[str, int | None]:
        usage = getattr(raw, "usage", None)
        if usage is None:
            return {
                "prompt_tokens": None,
                "completion_tokens": None,
                "total_tokens": None,
            }
        return {
            "prompt_tokens": getattr(usage, "prompt_tokens", None),
            "completion_tokens": getattr(usage, "completion_tokens", None),
            "total_tokens": getattr(usage, "total_tokens", None),
        }

    @staticmethod
    def _try_parse_json(content: str) -> dict[str, Any] | list[Any] | None:
        text = content.strip()
        if text.startswith("```"):
            # Strip optional markdown fences
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return None
        if isinstance(data, (dict, list)):
            return data
        return None
