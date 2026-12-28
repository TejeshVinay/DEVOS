"""The two things memory needs from a model: a vector for a text (to find what means the same), and a structured answer (to extract, reconcile, rewrite and rerank).

Both are synchronous and small; callers run them in a worker thread. Nothing here is required: with no model, memory still works by words and by the graph.
The implementation over a real provider is in llm/memory_model.py; memory itself connects to no vendor."""

from __future__ import annotations

import json
import re
from typing import Any, Protocol


class MemoryModel(Protocol):
    embed_model: str

    def embed(self, texts: list[str], query: bool = False) -> list[list[float]]: ...

    def generate_json(self, prompt: str) -> Any: ...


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
