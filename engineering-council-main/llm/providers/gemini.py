"""Google Gemini: the only module that imports the google-genai SDK for structured answers, quick JSON and embeddings (tool-calling chat is in gemini_chat.py, the same SDK)."""

from __future__ import annotations

from typing import Any, Callable, Optional

from llm.provider import Completion, Provider, ProviderConfig
from llm.registry import register

DIMENSIONS = 768  # the embedding is asked for at this size: close to the full quality, a quarter of the cost to store and compare


class GeminiProvider(Provider):
    name = "gemini"
    capabilities = frozenset({"chat", "json", "embed"})
    FALLBACKS = ("gemini-3.5-flash-lite", "gemini-3-flash-preview", "gemini-flash-lite-latest")  # tried in turn when the chosen model is overloaded
    dimensions = DIMENSIONS

    def __init__(self, config: ProviderConfig) -> None:
        super().__init__(config)
        from google import genai  # imported here so tests and --help work without the SDK configured
        from google.genai import types

        self.types = types
        self.client = genai.Client(api_key=config.api_key, http_options=types.HttpOptions(timeout=int(config.timeout_s * 1000)))

    # --- chat with tools
    def chat_client(self, model: Optional[str] = None, **options: Any) -> Any:
        from llm.providers.gemini_chat import GeminiClient

        return GeminiClient(self.config.api_key, model or self.config.model, timeout_s=self.config.timeout_s, client=self.client, **options)

    # --- structured answers
    def json_policy(self, model: str) -> dict[str, bool]:
        # Gemma rejects JSON mode / response_schema on large prompts with an instant 500, so for it the schema is embedded in the prompt and the reply parsed locally.
        # Thought summaries only exist on Gemini thinking models; Gemma answers a thinking config with a 500.
        gemini = model.lower().startswith("gemini")
        return {"json_mode": gemini, "schema": gemini, "thoughts": gemini}

    async def complete(
        self, prompt: str, *, system: str = "", schema: Any = None, model: str, json_mode: bool, use_schema: bool, thoughts: bool,
        max_tokens: int, temperature: float = 0.5, on_thought: Optional[Callable[[str], None]] = None, on_chunk: Optional[Callable[[str], None]] = None,
    ) -> Completion:
        t = self.types
        kwargs: dict[str, Any] = dict(
            system_instruction=system or None,
            response_mime_type="application/json" if json_mode else None,
            response_schema=schema if use_schema else None,
            temperature=temperature,
            max_output_tokens=max_tokens,
        )
        if thoughts:
            kwargs["thinking_config"] = t.ThinkingConfig(include_thoughts=True)
        stream = await self.client.aio.models.generate_content_stream(model=model, contents=prompt, config=t.GenerateContentConfig(**kwargs))
        answer: list[str] = []
        meta = None
        async for chunk in stream:
            meta = getattr(chunk, "usage_metadata", None) or meta
            for cand in getattr(chunk, "candidates", None) or []:
                content = getattr(cand, "content", None)
                for part in getattr(content, "parts", None) or []:
                    piece = getattr(part, "text", None)
                    if not piece:
                        continue
                    if getattr(part, "thought", False):
                        if on_thought:
                            on_thought(piece)
                    else:
                        answer.append(piece)
                        if on_chunk:
                            on_chunk(piece)
        return Completion("".join(answer), getattr(meta, "prompt_token_count", None), getattr(meta, "candidates_token_count", None))

    # --- quick JSON and embeddings (memory)
    def generate_json(self, prompt: str, model: str) -> str:
        reply = self.client.models.generate_content(model=model, contents=prompt, config=self.types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1))
        return reply.text or ""

    def embed(self, texts: list[str], query: bool = False) -> list[list[float]]:
        import time

        out: list[list[float]] = []
        for start in range(0, len(texts), 64):
            batch = [t[:6000] for t in texts[start: start + 64]]
            for attempt in range(2):
                try:
                    reply = self.client.models.embed_content(
                        model=self.config.embed_model, contents=batch,
                        config=self.types.EmbedContentConfig(task_type="RETRIEVAL_QUERY" if query else "RETRIEVAL_DOCUMENT", output_dimensionality=self.dimensions),
                    )
                    out.extend(list(e.values) for e in reply.embeddings)
                    break
                except Exception:  # noqa: BLE001 - a hiccup: one more try
                    if attempt == 1:
                        raise
                    time.sleep(1.0)
        return out

    def fallback_models(self) -> tuple[str, ...]:
        return self.FALLBACKS


register("gemini", GeminiProvider, key_env=("GEMINI_API_KEY", "GOOGLE_API_KEY"), model_env=("GEMINI_MODEL",), default_model="gemini-3.6-flash", default_embed_model="gemini-embedding-001")
