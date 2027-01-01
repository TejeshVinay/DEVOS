"""Structured answers from any provider: one validated pydantic object per call, with the same retries, rate-limit handling and logging whatever the vendor.

This is what the meetings use. The provider only turns one request into one reply (`Provider.complete`); everything that makes a call dependable lives here."""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import time
from typing import Any, Awaitable, Callable, Optional, Protocol, TypeVar

from pydantic import BaseModel

from llm.errors import AuthError, LLMError, LLMEvent, MalformedOutputError, ModelError, Observer, QuotaError, TransientError, classify_error, retry_delay_seconds
from llm.provider import Provider

T = TypeVar("T", bound=BaseModel)
io = logging.getLogger("llm.io")  # every request and reply, in full
log = logging.getLogger("llm.structured")

# Stages whose output is legitimately large (whole specifications); every other stage gets the smaller token cap.
BIG_STAGES = ("spec", "repair", "revision", "design1:revise", "design2:revise", "decisions")


class LLM(Protocol):
    """What the rest of the app depends on. Tests provide a fake implementing this."""

    usage: list[dict]
    observer: Optional[Observer]

    async def generate(self, prompt: str, schema: type[T], *, stage: str, system: str = "") -> T: ...


def extract_json(text: str) -> str:
    """Strip markdown fences / chatter and return the outermost JSON object text."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("no JSON object found in model output")
    return text[start : end + 1]


def _rejects(exc: Exception, word: str) -> bool:
    low = str(exc).lower()
    return word in low and (isinstance(exc, (ValueError, TypeError)) or getattr(exc, "code", None) == 400)


def _short(value: object, limit: int = 400) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


class StructuredClient:
    """`settings` is duck-typed: model, request_timeout_s, max_attempts, max_quota_waits, max_output_tokens, max_turn_tokens and redact(text)."""

    def __init__(self, settings: Any, provider: Provider, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> None:
        self._settings = settings
        self._provider = provider
        self._sleep = sleep
        policy = provider.json_policy(settings.model)  # what this model accepts: native JSON mode, a schema, thought summaries
        self._json_mode, self._use_schema, self._use_thoughts = policy["json_mode"], policy["schema"], policy["thoughts"]
        self._pause_until = 0.0  # shared by all concurrent calls: one 429 slows everybody down
        self.usage: list[dict] = []
        self.observer: Optional[Observer] = None

    def _emit(self, kind: str, stage: str, attempt: int = 1, text: str = "", info: str = "") -> None:
        if kind in ("retry", "error", "start", "done"):
            log.debug("[%s] attempt %s %s %s", stage, attempt, kind, info)
        if self.observer:
            try:
                self.observer(LLMEvent(kind, stage, attempt, text, info))
            except Exception:  # a UI bug must never break the meeting
                pass

    async def _wait_for_shared_pause(self, stage: str, attempt: int) -> None:
        remaining = self._pause_until - time.monotonic()
        if remaining > 0:
            self._emit("retry", stage, attempt, info=f"waiting {remaining:.0f}s for the shared rate limit to clear")
            await self._sleep(remaining)

    async def generate(self, prompt: str, schema: type[T], *, stage: str, system: str = "") -> T:
        s = self._settings
        feedback = ""
        last: Optional[Exception] = None
        attempt = 0
        quota_hits = 0
        while attempt < s.max_attempts:
            attempt += 1
            await self._wait_for_shared_pause(stage, attempt)
            started = time.monotonic()
            self._emit("start", stage, attempt, info=f"{len(prompt) + len(system) + len(feedback)} chars in")
            io.debug("[%s] request attempt %s model=%s\n--- system ---\n%s\n--- prompt ---\n%s%s", stage, attempt, s.model, system, prompt, feedback)
            record = {"stage": stage, "model": s.model, "attempt": attempt, "status": "failed"}
            self.usage.append(record)
            try:
                text, tokens = await asyncio.wait_for(
                    self._call(prompt + feedback, schema, system, stage, attempt),
                    timeout=s.request_timeout_s + 15,
                )
            except Exception as exc:  # SDK, network and timeout errors
                record["seconds"] = round(time.monotonic() - started, 2)
                io.debug("[%s] attempt %s failed: %s: %s", stage, attempt, type(exc).__name__, s.redact(str(exc)))
                if not getattr(s, "allow_paid_retries", True):
                    self._emit("error", stage, attempt, info="Request failed; automatic replay disabled")
                    raise
                if self._use_schema and _rejects(exc, "schema"):
                    self._use_schema = False  # fall back to a prompt-embedded schema
                    attempt -= 1
                    continue
                if self._use_thoughts and _rejects(exc, "thinking"):
                    self._use_thoughts = False
                    attempt -= 1
                    continue
                kind, _ = classify_error(exc)
                msg = s.redact(str(exc))
                if kind == "transient" and time.monotonic() - started < 3 and (self._use_thoughts or self._use_schema or self._json_mode):
                    # An instant 5xx usually means the model dislikes a request option: drop the fanciest one and retry.
                    if self._use_thoughts:
                        self._use_thoughts = False
                    elif self._use_schema:
                        self._use_schema = False
                    else:
                        self._json_mode = False
                    self._emit("retry", stage, attempt, info="instant server error; retrying with simpler request options")
                    attempt -= 1
                    continue
                name = self._provider.name
                if kind == "auth":
                    self._emit("error", stage, attempt, info="API key rejected")
                    raise AuthError(f"{name} rejected the API key. Check LLM_API_KEY.") from None
                if kind == "model":
                    self._emit("error", stage, attempt, info="model unavailable")
                    raise ModelError(f"Model {s.model!r} is unavailable for this key. Set LLM_MODEL to a supported model.") from None
                if kind in ("bad_request", "unknown"):
                    self._emit("error", stage, attempt, info=_short(msg))
                    raise LLMError(f"{stage}: {name} request failed ({type(exc).__name__}): {_short(msg)}") from None
                if kind == "quota":
                    # Free-tier limits are per minute: honour the server's hint and give quota its own larger budget.
                    quota_hits += 1
                    wait = (retry_delay_seconds(msg) or min(90.0, 20.0 * quota_hits)) + 2 + random.random() * 3
                    self._pause_until = max(self._pause_until, time.monotonic() + wait)
                    last = QuotaError(f"{stage}: quota or rate limit hit after {quota_hits} waits: {_short(msg)}")
                    if quota_hits < s.max_quota_waits:
                        attempt -= 1  # quota waits do not consume the normal retry budget
                        self._emit("retry", stage, attempt + 1, info=f"rate limited (429); pausing all calls {wait:.0f}s")
                        continue
                    self._emit("error", stage, attempt, info="quota still exhausted after waiting")
                    raise last
                else:
                    last = TransientError(f"{stage}: network/server problem: {_short(msg)}")
                    if attempt < s.max_attempts:
                        wait = min(30.0, 2.0 * 2 ** (attempt - 1)) + random.random()
                        self._emit("retry", stage, attempt, info=f"{_short(msg, 120)} — retrying in {wait:.0f}s")
                        await self._sleep(wait)
                continue
            record.update(tokens, status="invalid", seconds=round(time.monotonic() - started, 2))
            io.debug("[%s] reply attempt %s tokens=%s\n%s", stage, attempt, tokens, text)
            try:
                obj = schema.model_validate_json(extract_json(text))
            except ValueError as exc:  # includes pydantic ValidationError and bad JSON
                last = MalformedOutputError(f"{stage}: model output failed validation: {_short(exc)}")
                self._emit("retry", stage, attempt, info=f"output failed validation: {_short(exc, 160)}")
                feedback = (
                    "\n\nYour previous reply was rejected by the validator:\n"
                    f"{_short(exc, 1500)}\nReturn a corrected JSON object only. Keep it SHORT: lists of at most 8 items, no enumerating of file or component names, no repeated entries."
                )
                continue
            seconds = round(time.monotonic() - started, 2)
            record.update(status="success", seconds=seconds)
            self._emit("done", stage, attempt, info=f"{seconds}s, {tokens.get('output_tokens')} tokens out")
            return obj
        self._emit("error", stage, attempt, info=_short(last or "no usable response"))
        raise last or LLMError(f"{stage}: {self._provider.name} did not return a usable response")

    async def _call(self, prompt: str, schema: type[BaseModel], system: str, stage: str, attempt: int) -> tuple[str, dict]:
        if not self._use_schema:
            prompt += "\n\nReturn ONE JSON object matching this JSON Schema exactly:\n" + json.dumps(schema.model_json_schema())
        done = await self._provider.complete(
            prompt, system=system, schema=schema, model=self._settings.model, json_mode=self._json_mode, use_schema=self._use_schema, thoughts=self._use_thoughts,
            max_tokens=self._settings.max_output_tokens if stage.startswith(BIG_STAGES) else self._settings.max_turn_tokens, temperature=0.5,
            on_thought=lambda piece: self._emit("thought", stage, attempt, text=piece), on_chunk=lambda piece: self._emit("chunk", stage, attempt, text=piece),
        )
        return done.text, {
            "model": done.actual_model or self._settings.model,
            "prompt_tokens": done.prompt_tokens, "output_tokens": done.output_tokens,
            "cost": done.cost, "cached_input_tokens": done.cached_input_tokens,
            "reasoning_tokens": done.reasoning_tokens,
        }
