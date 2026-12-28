"""Ollama: models running on your own machine, through its OpenAI-compatible endpoint (http://localhost:11434/v1). No key needed.

  LLM_PROVIDER=ollama
  LLM_MODEL=qwen2.5            any model you have pulled (`ollama list`)
  LLM_EMBED_MODEL=nomic-embed-text   optional: memory's vector search (`ollama pull nomic-embed-text`); without it memory runs on words and the graph
  OLLAMA_HOST=...              if the server is not on this machine (e.g. 192.168.1.5:11434)

Ollama's default context window is small (2048-4096 tokens) and the coding agent's prompts are not. Give the model a bigger one, either for the whole server
(`set OLLAMA_CONTEXT_LENGTH=16384` before `ollama serve`) or for one model (see ollama/Modelfile.qwen2.5 and `ollama create`)."""

from __future__ import annotations

from llm.provider import ProviderConfig
from llm.providers.openai_compat import OpenAICompatProvider
from llm.registry import register


class OllamaProvider(OpenAICompatProvider):
    name = "ollama"
    default_base_url = "http://localhost:11434/v1"
    key_required = False

    def fallback_models(self) -> tuple[str, ...]:
        return ()  # a local machine has one model loaded; do not make it swap models mid-build


register(
    "ollama", OllamaProvider, key_env=("OLLAMA_API_KEY",), model_env=("OLLAMA_MODEL",), default_model="qwen2.5", default_embed_model="nomic-embed-text",
    key_required=False, base_url_env=("LLM_BASE_URL", "OLLAMA_HOST"), default_base_url="http://localhost:11434/v1",
)
