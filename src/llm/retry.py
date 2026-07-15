"""Retry helper with exponential backoff for transient Groq failures."""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable
from typing import TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class RetryExhaustedError(RuntimeError):
    """Raised when all retry attempts fail."""

    def __init__(self, message: str, *, last_error: BaseException | None = None) -> None:
        super().__init__(message)
        self.last_error = last_error


def is_retryable(exc: BaseException) -> bool:
    """Return True for rate limits, timeouts, and transient API errors."""
    name = type(exc).__name__.lower()
    msg = str(exc).lower()

    retry_tokens = (
        "rate limit",
        "rate_limit",
        "429",
        "timeout",
        "timed out",
        "503",
        "502",
        "500",
        "overloaded",
        "temporarily unavailable",
        "connection",
        "unavailable",
    )
    if any(token in msg for token in retry_tokens):
        return True
    if any(token in name for token in ("ratelimit", "timeout", "apiconnection", "internalserver")):
        return True

    # groq SDK / httpx style attributes
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status in {408, 429, 500, 502, 503, 504}:
        return True
    return False


def with_retries(
    fn: Callable[[], T],
    *,
    max_retries: int = 3,
    base_delay_seconds: float = 0.5,
    max_delay_seconds: float = 8.0,
    retryable: Callable[[BaseException], bool] = is_retryable,
) -> T:
    """
    Execute ``fn`` with exponential backoff.

    ``max_retries`` is the number of *retries* after the first attempt
    (total attempts = max_retries + 1), matching GROQ_MAX_RETRIES semantics.
    """
    attempts = max_retries + 1
    last_error: BaseException | None = None

    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except BaseException as exc:  # noqa: BLE001 — classify then re-raise/retry
            last_error = exc
            if attempt >= attempts or not retryable(exc):
                break
            delay = min(max_delay_seconds, base_delay_seconds * (2 ** (attempt - 1)))
            delay *= 0.5 + random.random()  # jitter
            logger.warning(
                "Retryable LLM error on attempt %s/%s: %s; sleeping %.2fs",
                attempt,
                attempts,
                exc,
                delay,
            )
            time.sleep(delay)

    assert last_error is not None
    raise RetryExhaustedError(
        f"LLM call failed after {attempts} attempts: {last_error}",
        last_error=last_error,
    ) from last_error
