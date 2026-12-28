"""The two things memory needs from a model, over any provider: a vector for a text, and a quick structured answer.

Both are synchronous and small; callers run them in a worker thread. Nothing here is required: with no model, memory still works by words and by the graph, and a model that
is overloaded is skipped for a minute (and the provider's fallback models tried) so memory never slows the build."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Optional

from llm import config as cfg
from llm import registry
from llm.errors import NotSupported
from llm.provider import Provider

log = logging.getLogger("llm.memory")
io = logging.getLogger("llm.io")


def parse_json(text: str) -> Any:
    """The first JSON value in a model's reply (it may be wrapped in a code fence or in words)."""
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except ValueError:
        for opener, closer in (("{", "}"), ("[", "]")):
            start, end = text.find(opener), text.rfind(closer)
            if 0 <= start < end:
                try:
                    return json.loads(text[start: end + 1])
                except ValueError:
                    continue
    raise ValueError("the model's reply was not JSON")


class ProviderMemoryModel:
    """Implements memory.models.MemoryModel on a Provider."""

    def __init__(self, provider: Provider, model: str, embed_model: str = "", fallbacks: Optional[tuple[str, ...]] = None) -> None:
        self.provider, self.model = provider, model
        self.embed_model = embed_model or provider.config.embed_model
        self.models = [model, *[m for m in (provider.fallback_models() if fallbacks is None else fallbacks) if m != model]]
        self._down: dict[str, float] = {}  # model -> when it may be tried again: a model that just failed is skipped, not waited for
        self._embed_down = 0.0  # while embeddings are failing, calls are refused at once (memory then runs on words and the graph)

    @property
    def dimensions(self) -> int:
        return getattr(self.provider, "dimensions", 0)

    def embed(self, texts: list[str], query: bool = False) -> list[list[float]]:
        if time.time() < self._embed_down:
            raise RuntimeError("embeddings are unavailable for a moment")
        try:
            vectors = self.provider.embed(texts, query)
        except NotSupported:
            self._embed_down = time.time() + 3600
            raise
        except Exception:  # noqa: BLE001 - a hiccup: give up for a minute
            self._embed_down = time.time() + 60
            log.warning("embedding call failed; paused for 60s", exc_info=True)
            raise
        log.debug("embedded %d texts (query=%s) with %s", len(texts), query, self.embed_model)
        return vectors

    def generate_json(self, prompt: str) -> Any:
        """The first model that answers, in order; a model that failed is left alone for a minute."""
        last: Optional[Exception] = None
        for name in self.models:
            if time.time() < self._down.get(name, 0.0):
                continue
            try:
                io.debug("[memory] request model=%s\n%s", name, prompt)
                text = self.provider.generate_json(prompt, name)
                io.debug("[memory] reply model=%s\n%s", name, text)
                return parse_json(text)
            except Exception as exc:  # noqa: BLE001 - overloaded, not found, a reply that is not JSON: try the next one
                log.warning("memory model %s failed (%s: %s); skipped for 60s", name, type(exc).__name__, exc)
                self._down[name] = time.time() + 60
                last = exc
        raise last or RuntimeError("no memory model is available for a moment")


def default_model(api_key: Optional[str] = None, model: Optional[str] = None, provider: Optional[str] = None) -> Optional[ProviderMemoryModel]:
    """The memory model for the configured provider when a key is known; None otherwise (memory then runs on words and the graph alone)."""
    try:
        config = cfg.resolve(provider, api_key=api_key, model=model, role="memory")
        if not config.api_key and registry.entry(config.name).key_required:
            return None
        config.timeout_s = min(config.timeout_s, 45.0)  # a stuck call must not stall the build
        p = registry.create(config)
        if "json" not in p.capabilities and "embed" not in p.capabilities:
            return None
        return ProviderMemoryModel(p, config.model, config.embed_model)
    except Exception:  # noqa: BLE001
        log.warning("memory model unavailable", exc_info=True)
        return None
