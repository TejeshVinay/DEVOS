"""Which provider, model and key to use, resolved in one place from the environment (and a local .env).

  LLM_PROVIDER          gemini (default) or any registered provider
  LLM_API_KEY           the key; if unset, the provider's own variable (GEMINI_API_KEY, OPENAI_API_KEY...) is used
  LLM_MODEL             the main model; if unset, the provider's own variable (GEMINI_MODEL...), then the provider's default
  LLM_MODEL_<ROLE>      a different model for one role: COMPACTION, MEMORY, TITLE
  LLM_EMBED_MODEL       the embedding model (memory)
  LLM_TIMEOUT_S         request timeout
  LLM_BASE_URL          the server address for providers that have one (Ollama: or OLLAMA_HOST)
  LLM_CONTEXT           context window to ask a local server for (num_ctx)"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

from llm import registry
from llm.errors import AuthError
from llm.provider import ProviderConfig


def provider_name(explicit: Optional[str] = None) -> str:
    return (explicit or os.environ.get("LLM_PROVIDER") or "gemini").strip().lower()


def _first(names: tuple[str, ...]) -> str:
    for n in names:
        v = os.environ.get(n, "").strip()
        if v:
            return v
    return ""


def _base_url(value: str) -> str:
    """`localhost:11434`, `http://host:11434` or a full `.../v1` URL, as a base URL ending in /v1."""
    value = value.strip().rstrip("/")
    if "://" not in value:
        value = "http://" + value
    return value if value.endswith("/v1") else value + "/v1"


def resolve(provider: Optional[str] = None, *, api_key: Optional[str] = None, model: Optional[str] = None, role: str = "", env_file: Optional[Path] = None) -> ProviderConfig:
    """The connection settings for `provider` (default: LLM_PROVIDER). Explicit arguments win over the environment."""
    load_dotenv(env_file or Path.cwd() / ".env", override=False)
    name = provider_name(provider)
    e = registry.entry(name)
    key = (api_key or os.environ.get("LLM_API_KEY", "") or _first(e.key_env)).strip()
    chosen = (model or (os.environ.get(f"LLM_MODEL_{role.upper()}", "") if role else "") or os.environ.get("LLM_MODEL", "") or _first(e.model_env) or e.default_model).strip()
    if "/" in chosen and chosen.split("/", 1)[0].lower() == name:  # accept the "provider/model" spelling; the vendor API wants the bare name
        chosen = chosen.split("/", 1)[1]
    if name == "gemini" and chosen.startswith("google/"):
        chosen = chosen[len("google/"):]
    timeout = float(os.environ.get("LLM_TIMEOUT_S", "") or 600)
    extra: dict = {}
    base = _first(e.base_url_env) or e.default_base_url
    if base:
        extra["base_url"] = _base_url(base)
    if os.environ.get("LLM_CONTEXT"):
        extra["num_ctx"] = int(os.environ["LLM_CONTEXT"])
    return ProviderConfig(name=name, api_key=key, model=chosen, embed_model=os.environ.get("LLM_EMBED_MODEL", "") or e.default_embed_model, timeout_s=timeout, extra=extra)


def require_key(config: ProviderConfig) -> ProviderConfig:
    e = registry.entry(config.name)
    if e.key_required and not config.api_key:
        raise AuthError(f"No API key for provider {config.name!r}. Set LLM_API_KEY" + (f" or {e.key_env[0]}" if e.key_env else "") + " in your environment or a local .env file (see .env.example).")
    return config
