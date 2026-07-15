"""Phase 4 LLM layer tests (mocked; optional live test gated on GROQ_API_KEY)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.config import settings
from src.llm.groq_client import GroqClient
from src.llm.model_router import ModelRouter
from src.llm.prompts import PARSE_SYSTEM_PROMPT, build_parse_user_prompt
from src.llm.retry import RetryExhaustedError, is_retryable, with_retries
from src.models.run import RunStatus
from src.storage.run_store import RunStore
from tests.mocks import MockGroqClient


# ── Model router ────────────────────────────────────────────────────────


def test_model_router_mapping() -> None:
    router = ModelRouter()
    orch = settings.groq_model_orchestrator
    fast = settings.groq_model_fast
    assert router.model_for("orchestrator") == orch
    assert router.model_for("research") == orch
    assert router.model_for("destination") == orch
    assert router.model_for("review") == orch
    assert router.model_for("logistics") == fast
    assert router.model_for("budget") == fast


# ── Retry ───────────────────────────────────────────────────────────────


def test_is_retryable_rate_limit() -> None:
    assert is_retryable(RuntimeError("Error 429 rate_limit exceeded"))
    assert is_retryable(TimeoutError("timed out"))
    assert not is_retryable(ValueError("bad json"))


def test_with_retries_eventually_raises() -> None:
    calls = {"n": 0}

    def boom() -> None:
        calls["n"] += 1
        raise RuntimeError("429 rate limit")

    with pytest.raises(RetryExhaustedError):
        with_retries(boom, max_retries=2, base_delay_seconds=0.01, max_delay_seconds=0.02)
    assert calls["n"] == 3  # 1 initial + 2 retries


def test_with_retries_succeeds_after_transient() -> None:
    calls = {"n": 0}

    def flaky() -> str:
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("503 overloaded")
        return "ok"

    assert with_retries(flaky, max_retries=3, base_delay_seconds=0.01) == "ok"
    assert calls["n"] == 3


# ── GroqClient with fake SDK ────────────────────────────────────────────


class _FakeCompletions:
    def __init__(self, contents: list[str], *, fail_first: int = 0) -> None:
        self.contents = list(contents)
        self.fail_first = fail_first
        self.calls = 0

    def create(self, **kwargs: Any) -> Any:
        self.calls += 1
        if self.fail_first > 0:
            self.fail_first -= 1
            err = RuntimeError("Error code: 429 - rate_limit")
            err.status_code = 429  # type: ignore[attr-defined]
            raise err
        content = self.contents.pop(0) if self.contents else "{}"
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
            usage=SimpleNamespace(prompt_tokens=11, completion_tokens=22, total_tokens=33),
        )


class _FakeChat:
    def __init__(self, completions: _FakeCompletions) -> None:
        self.completions = completions


class _FakeGroq:
    def __init__(self, completions: _FakeCompletions) -> None:
        self.chat = _FakeChat(completions)


def test_groq_client_complete_parses_json_and_logs(tmp_path: Path) -> None:
    store = RunStore(db_path=tmp_path / "runs.db")
    run = store.create("Plan a trip")
    payload = {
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
    fake = _FakeGroq(_FakeCompletions([json.dumps(payload)]))
    client = GroqClient(client=fake, store=store)  # type: ignore[arg-type]

    result = client.complete(
        agent="orchestrator",
        system_prompt=PARSE_SYSTEM_PROMPT,
        user_prompt=build_parse_user_prompt("Plan a 5-day trip to Japan..."),
        response_format="json",
        run_id=run.run_id,
    )

    assert result.parsed == payload
    assert result.model == settings.groq_model_orchestrator
    assert result.prompt_tokens == 11
    assert result.completion_tokens == 22
    assert result.latency_ms >= 0

    logged = store.get(run.run_id).llm_call_log
    assert len(logged) == 1
    assert logged[0].agent == "orchestrator"
    assert logged[0].model == settings.groq_model_orchestrator
    assert logged[0].prompt_tokens == 11


def test_groq_client_json_repair_retry(tmp_path: Path) -> None:
    store = RunStore(db_path=tmp_path / "runs.db")
    fake = _FakeGroq(
        _FakeCompletions(["not-json", json.dumps({"repaired": True})])
    )
    client = GroqClient(client=fake, store=store)  # type: ignore[arg-type]
    result = client.complete(
        agent="budget",
        system_prompt="sys",
        user_prompt="user",
        response_format="json",
    )
    assert result.parsed == {"repaired": True}
    assert result.repaired is True
    assert result.model == settings.groq_model_fast


def test_groq_client_retries_on_429_then_raises(tmp_path: Path) -> None:
    store = RunStore(db_path=tmp_path / "runs.db")
    run = store.create("should stay parsing/not failed")
    fake = _FakeGroq(_FakeCompletions([], fail_first=10))
    # Use tiny retries via monkeypatched settings object
    from dataclasses import replace

    cfg = replace(settings, groq_max_retries=2, groq_api_key="test-key")
    client = GroqClient(cfg=cfg, client=fake, store=store)  # type: ignore[arg-type]

    # Patch sleep to no-op for speed
    import src.llm.retry as retry_mod

    original_sleep = retry_mod.time.sleep
    retry_mod.time.sleep = lambda _s: None  # type: ignore[assignment]
    try:
        with pytest.raises(RetryExhaustedError):
            client.complete(
                agent="orchestrator",
                system_prompt="sys",
                user_prompt="user",
                response_format="json",
                run_id=run.run_id,
            )
    finally:
        retry_mod.time.sleep = original_sleep  # type: ignore[assignment]
    assert fake.chat.completions.calls == 3
    # Critical: LLM layer must not kill the whole planning run
    got = store.get(run.run_id)
    assert got.status != RunStatus.FAILED
    assert got.error is None
    assert len(got.llm_call_log) == 1
    assert got.llm_call_log[0].error is not None


def test_groq_client_injects_rag_context() -> None:
    captured: dict[str, Any] = {}

    class CapturingCompletions(_FakeCompletions):
        def create(self, **kwargs: Any) -> Any:  # noqa: ANN401
            captured["messages"] = kwargs["messages"]
            return super().create(**kwargs)

    comps = CapturingCompletions([json.dumps({"ok": True})])
    client = GroqClient(client=_FakeGroq(comps))  # type: ignore[arg-type]
    client.complete(
        agent="research",
        system_prompt="sys",
        user_prompt="Find temples",
        context=[{"chunk_id": "c1", "text": "Quiet temple in Kyoto"}],
        response_format="json",
    )
    user_msg = captured["messages"][1]["content"]
    assert "Retrieved RAG context" in user_msg
    assert "Quiet temple in Kyoto" in user_msg


def test_mock_groq_client_logs_to_store(tmp_path: Path) -> None:
    store = RunStore(db_path=tmp_path / "runs.db")
    run = store.create("x")
    mock = MockGroqClient(
        responses={"orchestrator": {"cities": ["Tokyo"]}},
        store=store,
    )
    mock.complete(
        agent="orchestrator",
        system_prompt="s",
        user_prompt="u",
        run_id=run.run_id,
    )
    assert len(store.get(run.run_id).llm_call_log) == 1


@pytest.mark.live
def test_live_groq_parse_constraints() -> None:
    """Live smoke test — requires a non-empty GROQ_API_KEY in .env."""
    from src.config import reload_settings

    cfg = reload_settings()
    if not cfg.groq_api_key:
        pytest.skip("GROQ_API_KEY not set in .env (save the file if you edited it)")

    store = RunStore()
    run = store.create(
        "Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget. "
        "Love food and temples, hate crowds."
    )
    client = GroqClient(cfg=cfg, store=store)
    result = client.complete(
        agent="orchestrator",
        system_prompt=PARSE_SYSTEM_PROMPT,
        user_prompt=build_parse_user_prompt(run.raw_request),
        response_format="json",
        run_id=run.run_id,
    )
    assert isinstance(result.parsed, dict)
    assert result.prompt_tokens is not None
    assert "Tokyo" in str(result.parsed.get("cities", []))
    assert store.get(run.run_id).llm_call_log
