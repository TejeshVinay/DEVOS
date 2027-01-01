"""What a model provider is. To add one, subclass `Provider`, say what it can do, and register it (see llm/registry.py): that is the whole job.

A provider is a thin adapter over one vendor's SDK or HTTP API. It never retries, throttles or logs: the gateway (llm/structured.py, llm/throttle.py) does that the same way
for every provider. Only the three methods a provider actually supports need to be written; the rest raise `NotSupported`.

  chat     chat_client() -> an object with `stream(LLMRequest) -> AsyncIterator[LLMEvent]` (tool calling, used by the coding harness)
  json     complete(...) one structured/JSON answer (used by the meetings) and generate_json(...) a quick sync one (used by memory)
  embed    embed(texts, query) vectors (used by memory; optional, memory works without)"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from llm.errors import NotSupported


@dataclass
class ProviderConfig:
    """Everything a provider may need to connect. `extra` holds provider-specific options (a base URL, a region...)."""

    name: str = "gemini"
    api_key: str = field(default="", repr=False)
    model: str = ""
    embed_model: str = ""
    timeout_s: float = 600.0
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Completion:
    text: str
    prompt_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    cost: Optional[float] = None
    cached_input_tokens: Optional[int] = None
    reasoning_tokens: Optional[int] = None
    actual_model: Optional[str] = None


class Provider:
    name = "provider"
    capabilities: frozenset[str] = frozenset()  # any of: chat, json, embed

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config

    # --- chat with tools (the harness)
    def chat_client(self, model: Optional[str] = None, **options: Any) -> Any:
        raise NotSupported(f"{self.name} does not provide tool-calling chat")

    # --- structured answers (the meetings)
    def json_policy(self, model: str) -> dict[str, bool]:
        """Which request features this model accepts: native JSON mode, a response schema, thought summaries."""
        return {"json_mode": True, "schema": True, "thoughts": False}

    async def complete(
        self, prompt: str, *, system: str = "", schema: Any = None, model: str, json_mode: bool, use_schema: bool, thoughts: bool,
        max_tokens: int, temperature: float = 0.5, on_thought: Optional[Callable[[str], None]] = None, on_chunk: Optional[Callable[[str], None]] = None,
    ) -> Completion:
        raise NotSupported(f"{self.name} does not provide structured completion")

    # --- quick synchronous JSON and embeddings (memory)
    def generate_json(self, prompt: str, model: str) -> str:
        raise NotSupported(f"{self.name} does not provide quick JSON generation")

    def embed(self, texts: list[str], query: bool = False) -> list[list[float]]:
        raise NotSupported(f"{self.name} does not provide embeddings")

    def fallback_models(self) -> tuple[str, ...]:
        """Cheaper or less loaded models memory may try when the chosen one is overloaded."""
        return ()
