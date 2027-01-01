"""The OpenAI-style HTTP protocol (`/v1/chat/completions`, `/v1/embeddings`) over httpx: one implementation for every server that speaks it (Ollama, LM Studio, vLLM, OpenAI...).

A concrete provider is a few lines on top (see ollama.py): a default base URL, whether a key is needed, and a name. Everything vendor-neutral lives here: streaming chat with tool
calls for the harness, JSON answers for the meetings and memory, embeddings."""

from __future__ import annotations

import json
import logging
import time
from typing import Any, AsyncIterator, Callable, Optional

import httpx

from harness.ai import events as E
from harness.ai import types as T
from harness.ai.errors import AIError, classify_provider_failure, error as ai_error
from harness.session.usage import Usage
from llm.errors import AuthError, LLMError, ModelError, TransientError
from llm.provider import Completion, Provider, ProviderConfig

io = logging.getLogger("llm.io")
log = logging.getLogger("llm.openai_compat")

FINISH = {"stop": "stop", "length": "length", "tool_calls": "tool-calls", "function_call": "tool-calls", "content_filter": "content-filter"}


def _tool_result_text(part: T.ToolResultPart) -> str:
    r = part.result
    if r.type == "text":
        return r.value if isinstance(r.value, str) else json.dumps(r.value, default=str)
    if r.type == "content":
        return "\n".join(c.get("text", "") for c in r.value if c.get("type") == "text")
    if r.type == "error":
        v = r.value
        if isinstance(v, dict) and "error" in v:
            msg = v["error"].get("message", "") if isinstance(v["error"], dict) else str(v["error"])
            extra = "\n".join(c.get("text", "") for c in v.get("content", []) if c.get("type") == "text")
            return "\n".join(x for x in (msg, extra) if x)
        return v if isinstance(v, str) else json.dumps(v, default=str)
    return json.dumps(r.value, default=str)


def lower_messages(request: T.LLMRequest) -> list[dict[str, Any]]:
    """Our messages as OpenAI chat messages. A system message inside the conversation becomes a user message wrapped in <system-update> (servers differ on mid-conversation system roles)."""
    out: list[dict[str, Any]] = []
    system = "\n\n".join(p.text for p in request.system)
    if system:
        out.append({"role": "system", "content": system})
    for m in request.messages:
        if m.role == "system":
            out.append({"role": "user", "content": "<system-update>\n" + "".join(p.text for p in m.content if isinstance(p, T.TextPart)) + "\n</system-update>"})
        elif m.role == "user":
            parts: list[dict[str, Any]] = []
            for p in m.content:
                if isinstance(p, T.TextPart):
                    parts.append({"type": "text", "text": p.text})
                elif isinstance(p, T.MediaPart):
                    parts.append({"type": "image_url", "image_url": {"url": f"data:{p.media.media_type};base64,{p.media.data}"}})
            if parts:
                out.append({"role": "user", "content": parts[0]["text"] if len(parts) == 1 and parts[0]["type"] == "text" else parts})
        elif m.role == "assistant":
            text = "".join(p.text for p in m.content if isinstance(p, T.TextPart))
            calls = [{"id": p.id, "type": "function", "function": {"name": p.name, "arguments": json.dumps(p.input if isinstance(p.input, dict) else {"value": p.input}, default=str)}}
                     for p in m.content if isinstance(p, T.ToolCallPart)]
            if text or calls:
                msg: dict[str, Any] = {"role": "assistant", "content": text or None}
                if calls:
                    msg["tool_calls"] = calls
                out.append(msg)
        else:
            for p in m.content:
                if isinstance(p, T.ToolResultPart):
                    out.append({"role": "tool", "tool_call_id": p.id, "name": p.name, "content": _tool_result_text(p)})
    return out


def classify_http_error(status: int, body: str, base_url: str, model: str) -> Exception:
    """A failed HTTP answer as the harness's typed error."""
    try:
        data = json.loads(body)
        message = (data.get("error") or {}).get("message") if isinstance(data.get("error"), dict) else data.get("error")
    except (ValueError, AttributeError):
        data, message = None, None
    message = " ".join(str(message or body or f"HTTP {status}").split())[:400]
    if status == 404 and "model" in message.lower():
        message = f"{message} (is the model pulled? try `ollama pull {model}`)"
    return classify_provider_failure(message, status=status, raw_body=body[:2000], data=data)


def classify_transport(exc: BaseException, base_url: str) -> AIError:
    if isinstance(exc, httpx.ConnectError):
        return ai_error("Transport", f"cannot reach the model server at {base_url} ({exc}). Is it running? (for Ollama: `ollama serve`)", transport_operation="connect", code="ConnectError")
    if isinstance(exc, httpx.TimeoutException):
        return ai_error("Transport", f"the model server at {base_url} timed out", transport_operation="request", code="Timeout")
    return ai_error("Transport", f"{type(exc).__name__}: {exc}", transport_operation="read")


class ChatClient:
    """Streaming chat with tools: implements the harness's `LLMClient` (`stream(request) -> events`)."""

    def __init__(self, provider: "OpenAICompatProvider", model: str, temperature: Optional[float] = None) -> None:
        self.provider, self.model, self.temperature = provider, model, temperature

    def _body(self, request: T.LLMRequest) -> dict[str, Any]:
        body: dict[str, Any] = {"model": self.model, "messages": lower_messages(request), "stream": True, "stream_options": {"include_usage": True}}
        g = request.generation
        temperature = g.temperature if g and g.temperature is not None else self.temperature
        if temperature is not None:
            body["temperature"] = temperature
        if g is not None:
            if g.max_tokens is not None:
                body["max_tokens"] = g.max_tokens
            if g.top_p is not None:
                body["top_p"] = g.top_p
        if request.tools:
            body["tools"] = [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.input_schema or {"type": "object", "properties": {}}}} for t in request.tools]
            body["tool_choice"] = "none" if request.tool_choice == "none" else "auto"
        num_ctx = self.provider.config.extra.get("num_ctx")
        if num_ctx:
            body["options"] = {"num_ctx": num_ctx}  # Ollama reads this; other servers ignore it
        return body

    async def stream(self, request: T.LLMRequest) -> AsyncIterator[E.LLMEvent]:
        body = self._body(request)
        started = time.monotonic()
        text_open = reasoning_open = False
        text_log: list[str] = []
        calls: dict[int, dict[str, Any]] = {}
        finish_reason: Optional[str] = None
        usage: Optional[dict[str, Any]] = None
        io.debug("[chat] request model=%s tools=%s messages=%d\n%s", self.model, [t.name for t in request.tools], len(body["messages"]), json.dumps(body["messages"], ensure_ascii=False, default=str))
        try:
            async with self.provider.http.stream("POST", "/chat/completions", json=body) as resp:
                if resp.status_code >= 400:
                    raise classify_http_error(resp.status_code, (await resp.aread()).decode("utf-8", "replace"), self.provider.base_url, self.model)
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    try:
                        chunk = json.loads(payload)
                    except ValueError:
                        continue
                    if chunk.get("error"):
                        raise classify_provider_failure(str(chunk["error"].get("message") if isinstance(chunk["error"], dict) else chunk["error"])[:400], data=chunk)
                    usage = chunk.get("usage") or usage
                    for choice in chunk.get("choices") or []:
                        delta = choice.get("delta") or {}
                        thought = delta.get("reasoning") or delta.get("reasoning_content")
                        if thought:
                            if not reasoning_open:
                                reasoning_open = True
                                yield E.ReasoningStart()
                            yield E.ReasoningDelta(thought)
                        if delta.get("content"):
                            if reasoning_open:
                                reasoning_open = False
                                yield E.ReasoningEnd()
                            if not text_open:
                                text_open = True
                                yield E.TextStart()
                            text_log.append(delta["content"])
                            yield E.TextDelta(delta["content"])
                        for tc in delta.get("tool_calls") or []:
                            slot = calls.setdefault(tc.get("index", len(calls)), {"id": "", "name": "", "args": ""})
                            slot["id"] = tc.get("id") or slot["id"]
                            fn = tc.get("function") or {}
                            slot["name"] = fn.get("name") or slot["name"]
                            slot["args"] += fn.get("arguments") or ""
                        finish_reason = choice.get("finish_reason") or finish_reason
        except AIError:
            raise
        except httpx.HTTPError as exc:
            io.warning("[chat] failed after %.1fs: %s", time.monotonic() - started, exc)
            raise classify_transport(exc, self.provider.base_url) from None
        finally:
            io.debug("[chat] reply after %.1fs finish=%s\n--- text ---\n%s", time.monotonic() - started, finish_reason, "".join(text_log))
        if reasoning_open:
            yield E.ReasoningEnd()
        if text_open:
            yield E.TextEnd()
        made_call = False
        for index in sorted(calls):
            slot = calls[index]
            if not slot["name"]:
                continue
            call_id = slot["id"] or f"call_{index}_{int(time.time() * 1000) % 100000}"
            try:
                parsed = json.loads(slot["args"]) if slot["args"].strip() else {}
                if not isinstance(parsed, dict):
                    raise ValueError("arguments are not an object")
            except ValueError:
                yield E.ToolInputError(call_id, slot["name"], slot["args"])
                continue
            made_call = True
            yield E.ToolCall(call_id, slot["name"], parsed)
        normalized = "tool-calls" if made_call else FINISH.get(finish_reason or "", "stop" if finish_reason is None and text_log else "unknown")
        u = Usage()
        if usage:
            cached = ((usage.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0
            u = Usage(non_cached_input_tokens=max(0, (usage.get("prompt_tokens") or 0) - cached), visible_output_tokens=usage.get("completion_tokens") or 0, cache_read_input_tokens=cached)
        yield E.StepFinish(u, None, normalized, finish_reason)  # type: ignore[arg-type]
        yield E.Finish(normalized, finish_reason)  # type: ignore[arg-type]


class OpenAICompatProvider(Provider):
    name = "openai-compat"
    capabilities = frozenset({"chat", "json", "embed"})
    default_base_url = "https://api.openai.com/v1"
    key_required = True

    def __init__(self, config: ProviderConfig) -> None:
        super().__init__(config)
        self.base_url = str(config.extra.get("base_url") or self.default_base_url).rstrip("/")
        headers = {"Authorization": f"Bearer {config.api_key}"} if config.api_key else {}
        self.http = httpx.AsyncClient(base_url=self.base_url, headers=headers, timeout=httpx.Timeout(config.timeout_s, connect=10.0))
        self.sync_http = httpx.Client(base_url=self.base_url, headers=headers, timeout=httpx.Timeout(min(config.timeout_s, 120.0), connect=10.0))

    # --- chat with tools
    def chat_client(self, model: Optional[str] = None, **options: Any) -> Any:
        return ChatClient(self, model or self.config.model, options.get("temperature"))

    # --- structured answers: JSON mode, with the schema in the prompt (the structured client adds it, since `schema` is False below)
    def json_policy(self, model: str) -> dict[str, bool]:
        return {"json_mode": True, "schema": False, "thoughts": False}

    def _raise(self, exc: BaseException, model: str) -> Exception:
        if isinstance(exc, httpx.ConnectError):
            return TransientError(f"cannot reach the model server at {self.base_url} ({exc}). Is it running? (for Ollama: `ollama serve`)")
        if isinstance(exc, httpx.TimeoutException):
            return TransientError(f"the model server at {self.base_url} timed out")
        return exc

    async def complete(
        self, prompt: str, *, system: str = "", schema: Any = None, model: str, json_mode: bool, use_schema: bool, thoughts: bool,
        max_tokens: int, temperature: float = 0.5, on_thought: Optional[Callable[[str], None]] = None, on_chunk: Optional[Callable[[str], None]] = None,
    ) -> Completion:
        body: dict[str, Any] = {"model": model, "stream": True, "stream_options": {"include_usage": True}, "temperature": temperature, "max_tokens": max_tokens,
                                "messages": ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if self.config.name == "openrouter":
            body["reasoning"] = {"enabled": True}
        if self.config.extra.get("num_ctx"):
            body["options"] = {"num_ctx": self.config.extra["num_ctx"]}
        answer: list[str] = []
        usage: dict[str, Any] = {}
        actual_model = model
        try:
            async with self.http.stream("POST", "/chat/completions", json=body) as resp:
                if resp.status_code >= 400:
                    raw = (await resp.aread()).decode("utf-8", "replace")
                    err = classify_http_error(resp.status_code, raw, self.base_url, model)
                    err.code = resp.status_code  # type: ignore[attr-defined]  (the structured client classifies by status code)
                    raise err
                async for line in resp.aiter_lines():
                    if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(line[5:])
                    except ValueError:
                        continue
                    actual_model = chunk.get("model") or actual_model
                    usage = chunk.get("usage") or usage
                    for choice in chunk.get("choices") or []:
                        delta = choice.get("delta") or {}
                        thought = delta.get("reasoning") or delta.get("reasoning_content")
                        if thought and on_thought:
                            on_thought(thought)
                        if delta.get("content"):
                            answer.append(delta["content"])
                            if on_chunk:
                                on_chunk(delta["content"])
        except httpx.HTTPError as exc:
            raise self._raise(exc, model) from None
        return Completion(
            "".join(answer), usage.get("prompt_tokens"), usage.get("completion_tokens"),
            cost=usage.get("cost"),
            cached_input_tokens=(usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
            reasoning_tokens=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
            actual_model=actual_model,
        )

    # --- quick synchronous JSON and embeddings (memory)
    def generate_json(self, prompt: str, model: str) -> str:
        try:
            resp = self.sync_http.post("/chat/completions", json={"model": model, "temperature": 0.1, "response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": prompt}]})
        except httpx.HTTPError as exc:
            raise self._raise(exc, model) from None
        if resp.status_code >= 400:
            raise LLMError(f"{self.name} {resp.status_code}: {resp.text[:300]}")
        return (resp.json()["choices"][0]["message"].get("content")) or ""

    def embed(self, texts: list[str], query: bool = False) -> list[list[float]]:
        model = self.config.embed_model
        if not model:
            raise ModelError(f"no embedding model is set for {self.name}; set LLM_EMBED_MODEL (for Ollama, e.g. `ollama pull nomic-embed-text`)")
        out: list[list[float]] = []
        for start in range(0, len(texts), 32):
            batch = [t[:6000] for t in texts[start: start + 32]]
            try:
                resp = self.sync_http.post("/embeddings", json={"model": model, "input": batch})
            except httpx.HTTPError as exc:
                raise self._raise(exc, model) from None
            if resp.status_code >= 400:
                raise LLMError(f"{self.name} embeddings {resp.status_code}: {resp.text[:300]}")
            out.extend(item["embedding"] for item in sorted(resp.json()["data"], key=lambda d: d.get("index", 0)))
        return out
