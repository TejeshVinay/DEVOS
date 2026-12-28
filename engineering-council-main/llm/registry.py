"""The registry of providers: the one place that knows which vendors exist.

Adding a provider (say OpenAI):
  1. write `llm/providers/openai.py` with a `Provider` subclass;
  2. end it with `register("openai", OpenAIProvider, key_env=("OPENAI_API_KEY",), model_env=("OPENAI_MODEL",), default_model="gpt-5")`.
Every module in `llm/providers/` is imported on first use, so there is nothing else to edit. A provider kept outside this repository is loaded by naming its module in
LLM_PLUGINS=my_pkg.my_provider (comma separated); that module calls `register` the same way. Then select it with LLM_PROVIDER=openai."""

from __future__ import annotations

import importlib
import logging
import os
import pkgutil
from dataclasses import dataclass
from typing import Callable

from llm.errors import LLMError
from llm.provider import Provider, ProviderConfig

log = logging.getLogger("llm.registry")


@dataclass
class Entry:
    name: str
    factory: Callable[[ProviderConfig], Provider]
    key_env: tuple[str, ...] = ()  # environment variables that may hold the key, best first
    model_env: tuple[str, ...] = ()
    default_model: str = ""
    default_embed_model: str = ""
    key_required: bool = True  # a local server needs no key
    base_url_env: tuple[str, ...] = ()  # environment variables that may hold the server address, best first
    default_base_url: str = ""


_entries: dict[str, Entry] = {}
_loaded = False


def register(name: str, factory: Callable[[ProviderConfig], Provider], *, key_env: tuple[str, ...] = (), model_env: tuple[str, ...] = (), default_model: str = "", default_embed_model: str = "",
             key_required: bool = True, base_url_env: tuple[str, ...] = (), default_base_url: str = "") -> None:
    _entries[name.lower()] = Entry(name.lower(), factory, tuple(key_env), tuple(model_env), default_model, default_embed_model, key_required, tuple(base_url_env), default_base_url)


def _load() -> None:
    global _loaded
    if _loaded:
        return
    _loaded = True
    import llm.providers as pkg

    for info in pkgutil.iter_modules(pkg.__path__):
        if info.name.startswith("_"):
            continue
        try:
            importlib.import_module(f"llm.providers.{info.name}")
        except Exception as exc:  # noqa: BLE001 - a provider whose SDK is not installed is just not available
            log.debug("provider module %s not loaded: %s", info.name, exc)
    for module in filter(None, (m.strip() for m in os.environ.get("LLM_PLUGINS", "").split(","))):
        try:
            importlib.import_module(module)
        except Exception as exc:  # noqa: BLE001
            log.warning("LLM_PLUGINS module %s failed to load: %s", module, exc)


def entry(name: str) -> Entry:
    _load()
    try:
        return _entries[name.lower()]
    except KeyError:
        raise LLMError(f"unknown LLM provider {name!r}; available: {', '.join(sorted(_entries)) or 'none'}") from None


def available() -> list[str]:
    _load()
    return sorted(_entries)


def create(config: ProviderConfig) -> Provider:
    provider = entry(config.name).factory(config)
    log.info("provider %s ready (model %s)", config.name, config.model)
    return provider
