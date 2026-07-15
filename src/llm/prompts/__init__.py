"""Versioned system prompts for each agent (architecture §2.1 / §3)."""

from src.llm.prompts.budget import (
    SYSTEM_PROMPT as BUDGET_SYSTEM_PROMPT,
    build_user_prompt as build_budget_user_prompt,
)
from src.llm.prompts.destination import (
    SYSTEM_PROMPT as DESTINATION_SYSTEM_PROMPT,
    build_user_prompt as build_destination_user_prompt,
)
from src.llm.prompts.logistics import (
    SYSTEM_PROMPT as LOGISTICS_SYSTEM_PROMPT,
    build_user_prompt as build_logistics_user_prompt,
)
from src.llm.prompts.orchestrator import (
    PARSE_SYSTEM_PROMPT,
    SYNTHESIZE_SYSTEM_PROMPT,
    build_parse_user_prompt,
    build_synthesize_user_prompt,
)
from src.llm.prompts.review import (
    SYSTEM_PROMPT as REVIEW_SYSTEM_PROMPT,
    build_user_prompt as build_review_user_prompt,
)

PROMPT_VERSION = "2026-07-13-v1"

__all__ = [
    "BUDGET_SYSTEM_PROMPT",
    "DESTINATION_SYSTEM_PROMPT",
    "LOGISTICS_SYSTEM_PROMPT",
    "PARSE_SYSTEM_PROMPT",
    "PROMPT_VERSION",
    "REVIEW_SYSTEM_PROMPT",
    "SYNTHESIZE_SYSTEM_PROMPT",
    "build_budget_user_prompt",
    "build_destination_user_prompt",
    "build_logistics_user_prompt",
    "build_parse_user_prompt",
    "build_review_user_prompt",
    "build_synthesize_user_prompt",
]
