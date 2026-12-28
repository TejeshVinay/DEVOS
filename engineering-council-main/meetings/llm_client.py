"""What the meetings use from the model layer. The connection itself (providers, retries, rate limits, logging) is in the `llm` package; this module only gives the
meetings their names for it."""

from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

import llm as _llm
from llm.errors import AuthError, LLMError, LLMEvent, MalformedOutputError, ModelError, Observer, QuotaError, TransientError, classify_error, retry_delay_seconds
from llm.structured import BIG_STAGES, LLM, StructuredClient, extract_json

__all__ = [
    "AuthError", "BIG_STAGES", "LLM", "LLMError", "LLMEvent", "MalformedOutputError", "ModelError", "Observer", "QuotaError", "TransientError",
    "classify_error", "connect", "extract_json", "retry_delay_seconds",
]


def connect(settings: Any, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> StructuredClient:
    """The meetings' model client for the configured provider (LLM_PROVIDER; Gemini by default)."""
    return _llm.structured_client(settings, sleep=sleep)
