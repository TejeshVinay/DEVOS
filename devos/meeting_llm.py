"""Provider boundary for planning calls."""
from collections import deque
from dataclasses import dataclass
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_DEFAULT_MODEL = "openai/gpt-oss-20b"
MEETING_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
SETTING_NAMES = {
    "DEVOS_MEETING_BASE_URL", "DEVOS_MEETING_MODEL", "DEVOS_MEETING_API_KEY",
    "DEVOS_MEETING_TEMPERATURE", "GROQ_MODEL", "GROQ_API_KEY", "GROQ_TEMPERATURE",
}


def read_settings(path):
    """Read literal meeting settings without exporting them to child processes."""
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return {}
    settings = {}
    for line in lines:
        name, separator, value = line.strip().partition("=")
        name = name.strip()
        if not separator or name not in SETTING_NAMES:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] in ("'", '"') and value[-1] == value[0]:
            value = value[1:-1]
        settings[name] = value
    return settings


@dataclass(frozen=True)
class Reply:
    content: str
    prompt_count: int | None
    completion_count: int | None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class HTTPAdapter:
    timeout = 25

    def __init__(self, base_url, model, api_key, *, temperature=None):
        url = urlsplit(base_url)
        if (not url.hostname or url.username or url.password or url.query or url.fragment
                or (url.scheme != "https" and not (url.scheme == "http" and
                    url.hostname in ("localhost", "127.0.0.1", "::1")))):
            raise ValueError("Use an HTTPS meeting endpoint or a loopback HTTP endpoint.")
        if not model or not api_key:
            raise ValueError("Configure DEVOS_MEETING_MODEL and DEVOS_MEETING_API_KEY.")
        if temperature is not None and not 0 <= temperature <= 2:
            raise ValueError("Meeting temperature must be between 0 and 2.")
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.api_key = api_key
        self.temperature = temperature

    @classmethod
    def from_env(cls):
        settings = read_settings(MEETING_ENV_FILE)

        def pick(*names):
            return next((source[name] for source in (os.environ, settings)
                         for name in names if source.get(name)), None)

        base = pick("DEVOS_MEETING_BASE_URL") or GROQ_BASE_URL
        if base.rstrip("/") == GROQ_BASE_URL:
            model = pick("DEVOS_MEETING_MODEL", "GROQ_MODEL") or GROQ_DEFAULT_MODEL
            key = pick("DEVOS_MEETING_API_KEY", "GROQ_API_KEY")
            temperature = pick("DEVOS_MEETING_TEMPERATURE", "GROQ_TEMPERATURE") or "0.2"
            if not key:
                raise ValueError("Set GROQ_API_KEY in the DevOS .env file or your environment.")
        else:
            model = pick("DEVOS_MEETING_MODEL")
            key = pick("DEVOS_MEETING_API_KEY")
            temperature = pick("DEVOS_MEETING_TEMPERATURE")
        if temperature is not None:
            try:
                temperature = float(temperature)
            except ValueError as exc:
                raise ValueError("Meeting temperature must be a number between 0 and 2.") from exc
        return cls(base, model, key, temperature=temperature)

    def complete(self, instructions, context, *, cap):
        body = {
            "model": self.model, "n": 1, "stream": False,
            "max_completion_tokens": cap,
            "messages": [{"role": "system", "content": instructions},
                         {"role": "user", "content": json.dumps(context, ensure_ascii=False)}],
        }
        if self.temperature is not None:
            body["temperature"] = self.temperature
        if (self.url == GROQ_BASE_URL + "/chat/completions"
                and self.model in {"openai/gpt-oss-20b", "openai/gpt-oss-120b"}):
            body["response_format"] = {"type": "json_object"}
            body["reasoning_effort"] = "low"
        request = Request(self.url, data=json.dumps(body).encode(), headers={
            "Content-Type": "application/json", "Authorization": "Bearer " + self.api_key,
            "User-Agent": "DevOS/0.1", "Accept": "application/json",
        })
        try:
            with build_opener(NoRedirect()).open(request, timeout=self.timeout) as response:
                raw = json.loads(response.read(2_000_001))
            choice = raw["choices"][0]
            usage = raw.get("usage") or {}
            content = choice["message"]["content"] if choice.get("finish_reason") == "stop" else ""
            # The provider's completion total already includes reasoning tokens.
            completion = usage.get("completion_tokens")
            details = usage.get("completion_tokens_details") or {}
            reasoning = details.get("reasoning_tokens")
            if type(reasoning) is int and type(completion) is int and reasoning > completion:
                completion = None
            return Reply(content, usage.get("prompt_tokens"), completion)
        except HTTPError as exc:
            raise ValueError(f"Meeting provider returned HTTP {exc.code}. Check endpoint access and configuration.") from exc
        except (URLError, OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise ValueError("Meeting provider request failed. Check endpoint compatibility and configuration.") from exc


class ScriptedAdapter:
    def __init__(self, replies):
        self.replies = deque(replies)
        self.calls = []

    def complete(self, instructions, context, *, cap):
        self.calls.append((instructions, context, cap))
        if not self.replies:
            raise ValueError("Scripted meeting responses exhausted.")
        reply = self.replies.popleft()
        if callable(reply):
            reply = reply(context)
        return reply if isinstance(reply, Reply) else Reply(json.dumps(reply), 60, 20)
