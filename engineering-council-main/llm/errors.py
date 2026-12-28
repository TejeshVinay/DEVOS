"""What can go wrong with a model call, and what a screen is told while one is in flight. The same for every provider."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import Callable, Optional


class LLMError(Exception):
    """Base class for model-call failures that the CLI can show to the user."""


class AuthError(LLMError):
    pass


class ModelError(LLMError):
    pass


class QuotaError(LLMError):
    pass


class TransientError(LLMError):
    pass


class MalformedOutputError(LLMError):
    pass


class NotSupported(LLMError):
    """The provider cannot do this (for example, it has no embeddings). Callers that can do without catch it."""


@dataclass
class LLMEvent:
    """What the UI sees while a call is in flight. kind: start|thought|chunk|retry|done|error."""

    kind: str
    stage: str
    attempt: int = 1
    text: str = ""
    info: str = ""


Observer = Callable[[LLMEvent], None]


def retry_delay_seconds(message: str) -> Optional[float]:
    """Pull the server's suggested wait out of a 429 body, e.g. 'retry in 34.5s' or retryDelay '34s'."""
    m = re.search(r"retry in ([\d.]+)\s*s", message, re.IGNORECASE) or re.search(r"retryDelay['\"]?\s*:\s*['\"]?([\d.]+)s", message)
    return float(m.group(1)) if m else None


def classify_error(exc: Exception) -> tuple[str, bool]:
    """Return (kind, retryable). kind in auth|model|quota|bad_request|transient|unknown."""
    code = getattr(exc, "code", None)
    low = str(exc).lower()
    if code in (401, 403) or "api key" in low or "api_key_invalid" in low or "permission_denied" in low:
        return "auth", False
    if code == 404 or "is not found" in low or "not supported for generatecontent" in low:
        return "model", False
    if code == 429 or "resource_exhausted" in low or "quota" in low:
        return "quota", True
    if isinstance(code, int) and 500 <= code < 600:
        return "transient", True
    if isinstance(code, int) and 400 <= code < 500:
        return "bad_request", False
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError, ConnectionError, OSError)):
        return "transient", True
    name = type(exc).__name__.lower()
    if any(k in name for k in ("timeout", "connect", "network", "protocol", "remote")):
        return "transient", True
    return "unknown", False
