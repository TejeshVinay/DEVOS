"""The one place that connects to a language model.

Everything else in the codebase asks this package for a client and never imports a vendor SDK:

  chat_client()         tool-calling chat for the coding harness (`stream(request)`)
  structured_client()   validated pydantic answers for the meetings (`generate(prompt, schema, stage=...)`)
  memory_model()        embeddings and quick JSON for memory (or None: memory works without)
  throttled()           a shared limit on requests in flight when many developers use one key

Which vendor is used is a setting (LLM_PROVIDER, LLM_API_KEY, LLM_MODEL; see llm/config.py). A new vendor is one file in llm/providers/ plus a `register(...)` line
(see llm/registry.py); nothing else changes."""

from __future__ import annotations

from typing import Any, Optional

from llm import config, registry
from llm.errors import AuthError, LLMError, LLMEvent, MalformedOutputError, ModelError, NotSupported, QuotaError, TransientError
from llm.memory_model import ProviderMemoryModel, default_model as memory_model
from llm.provider import Completion, Provider, ProviderConfig
from llm.registry import available, register
from llm.structured import LLM, StructuredClient
from llm.throttle import ThrottledLLM

__all__ = [
    "AuthError", "Completion", "LLM", "LLMError", "LLMEvent", "MalformedOutputError", "ModelError", "NotSupported", "Provider", "ProviderConfig", "ProviderMemoryModel",
    "QuotaError", "StructuredClient", "ThrottledLLM", "TransientError", "available", "chat_client", "install", "memory_model", "provider", "register", "structured_client", "throttled",
]


def provider(name: Optional[str] = None, *, api_key: Optional[str] = None, model: Optional[str] = None, role: str = "") -> Provider:
    """A connected provider (the configured one unless `name` is given). Raises AuthError when no key is known."""
    return registry.create(config.require_key(config.resolve(name, api_key=api_key, model=model, role=role)))


def chat_client(model: Optional[str] = None, *, api_key: Optional[str] = None, provider_name: Optional[str] = None, role: str = "", **options: Any) -> Any:
    """Tool-calling chat for the harness. `role` ("compaction", "title") picks LLM_MODEL_<ROLE> when set."""
    p = provider(provider_name, api_key=api_key, model=model, role=role)
    return p.chat_client(**options)


def structured_client(settings: Any, provider_name: Optional[str] = None, sleep: Any = None) -> StructuredClient:
    """Structured answers for the meetings. `settings` is meetings.config.Settings (model, key and limits)."""
    import asyncio

    p = provider(provider_name, api_key=getattr(settings, "api_key", None) or None, model=getattr(settings, "model", None) or None)
    return StructuredClient(settings, p, sleep or asyncio.sleep)


def throttled(client: Any, max_concurrent: int = 4, min_interval: float = 0.0) -> ThrottledLLM:
    return ThrottledLLM(client, max_concurrent, min_interval)


def install() -> None:
    """Tells the harness how to make its default client (the harness itself imports no model vendor)."""
    from harness.ai import factory

    def make(model: Optional[str], api_key: Optional[str] = None, role: str = "") -> Any:
        try:
            return chat_client(model, api_key=api_key, role=role)
        except AuthError as exc:
            raise factory.NoClient(str(exc)) from None

    factory.set_default_factory(make)
