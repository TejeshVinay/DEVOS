"""How the harness gets a model client when none is handed to it.

The harness itself knows no model vendor. The `llm` package (the one place that connects to models) registers a factory here; if nobody has, the first request imports
`llm` to do so. Tests and embedders simply pass their own client to `Harness(llm=...)`."""

from __future__ import annotations

import importlib
from typing import Any, Callable, Optional


class NoClient(Exception):
    """No model client could be made (usually: no API key is configured). The message says what to set."""


_factory: Optional[Callable[..., Any]] = None


def set_default_factory(factory: Callable[..., Any]) -> None:
    global _factory
    _factory = factory


def default_client(model: str, api_key: Optional[str] = None, role: str = "") -> Any:
    if _factory is None:
        importlib.import_module("llm").install()  # the llm package registers itself here
    if _factory is None:
        raise NoClient("No model provider is available: the llm package could not be loaded.")
    return _factory(model, api_key, role)
