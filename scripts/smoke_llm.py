"""Live smoke test for the Groq LLM layer.

Usage:
  .venv/bin/python scripts/smoke_llm.py

Requires GROQ_API_KEY in `.env` (save the file if you just edited it).
Does not print the API key.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.config import reload_settings  # noqa: E402
from src.llm.groq_client import GroqClient  # noqa: E402
from src.llm.prompts import PARSE_SYSTEM_PROMPT, build_parse_user_prompt  # noqa: E402
from src.storage.run_store import RunStore  # noqa: E402


def main() -> int:
    cfg = reload_settings()
    if not cfg.groq_api_key:
        print("GROQ_API_KEY is missing or .env is unsaved/empty.")
        print("Add your key to .env, save the file, then re-run.")
        return 1

    store = RunStore()
    request = (
        "Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget. "
        "Love food and temples, hate crowds."
    )
    run = store.create(request)
    client = GroqClient(cfg=cfg, store=store)
    result = client.complete(
        agent="orchestrator",
        system_prompt=PARSE_SYSTEM_PROMPT,
        user_prompt=build_parse_user_prompt(request),
        response_format="json",
        run_id=run.run_id,
    )

    print("agent:", result.agent)
    print("model:", result.model)
    print("latency_ms:", round(result.latency_ms, 1))
    print("prompt_tokens:", result.prompt_tokens)
    print("completion_tokens:", result.completion_tokens)
    print("parsed:")
    print(json.dumps(result.parsed, indent=2))
    print("llm_call_log_entries:", len(store.get(run.run_id).llm_call_log))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
