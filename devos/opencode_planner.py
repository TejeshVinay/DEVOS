"""A short-lived, read-only OpenCode planning turn. Only validated JSON leaves it."""
import asyncio
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from .local_run import MODEL, binary
from .permissions import background_service

HYDROGEN = "openrouter/google/gemini-4-hydrogen"


def planning_failure(model, messages):
    errors = [message.get("error") or {} for message in messages]
    for error in reversed(errors):
        if error.get("type") == "provider.quota":
            if "prepayment credits are depleted" in str(error.get("message", "")).lower():
                return f"{model}: prepaid credits are depleted. Select another model or add credits."
            return f"{model} reached the provider's quota. Select another model or retry later."
        if error.get("type") == "provider.free-limit":
            return f"{model} reached its free usage limit. Select another model or retry later."
    return f"OpenCode planning failed for {model}. Check the OpenCode session or select another model."


def available_models():
    """List Hydrogen and free OpenCode models without requesting an inference turn."""
    result = subprocess.run([str(binary()), "models"], capture_output=True, timeout=20, check=True)
    models = result.stdout.decode("utf8").splitlines()
    supported = {name for name in models if name == HYDROGEN or re.fullmatch(r"opencode/[a-zA-Z0-9._-]+-free", name)}
    return sorted(supported, key=lambda name: (name != HYDROGEN, name != MODEL, name))


class OpenCodePlanner:
    def __init__(self, model=MODEL, *, timeout=480):
        self.model = model
        self.timeout = timeout

    async def generate(self, prompt, schema, *, stage, system):
        return await asyncio.to_thread(self._generate, prompt, schema, system)

    def _generate(self, prompt, schema, system):
        provider, model = self.model.split("/", 1)
        rules = [{"action": "*", "resource": "*", "effect": "deny"},
                 {"action": "read", "resource": "approved.json", "effect": "allow"}]
        # The background service may retain a Windows directory handle after the turn.
        with TemporaryDirectory(ignore_cleanup_errors=True) as folder, background_service(Path(folder)) as (api, _):
            (Path(folder) / "approved.json").write_text(prompt, encoding="utf8")
            session = api("/api/session", {
                "agent": "build", "permissions": rules, "location": {"directory": folder},
                "model": {"providerID": provider, "id": model}
            })["data"]
            sid = session["id"]
            if (not re.fullmatch(r"ses_[\w-]+", sid) or session["permissions"] != rules
                    or session["model"]["id"] != model or session["model"]["providerID"] != provider
                    or Path(session["location"]["directory"]).resolve() != Path(folder).resolve()):
                raise ValueError("Unexpected OpenCode planner binding")
            path = "/api/session/" + sid
            text = (system + "\nReturn only one JSON object matching this schema. The only permitted "
                    "tool is reading approved.json, which contains the same inputs shown below.\n"
                    + json.dumps(schema.model_json_schema()) + "\nInputs:\n" + prompt)
            # The approved documents can exceed Windows' command-line length limit.
            try:
                result = subprocess.run(
                    [str(binary()), "run", "--session", sid, "--model", self.model, "--format", "json"],
                    input=text.encode("utf8"), cwd=folder, capture_output=True, timeout=self.timeout)
            except subprocess.TimeoutExpired:
                raise ValueError(f"{self.model} did not finish planning in {self.timeout} seconds. "
                                 "Your approved documents are saved. Retry or select another model.") from None
            messages = api(path + "/message")["data"]
            final = api(path)["data"]
            if final["permissions"] != rules or final["model"]["id"] != model or final["model"]["providerID"] != provider:
                raise ValueError("OpenCode planner binding changed")
            if result.returncode or final.get("outcome") != "succeeded":
                raise ValueError(planning_failure(self.model, messages))
            replies = [m for m in messages if m.get("type") == "assistant"]
            if not replies:
                raise ValueError("No OpenCode planning response")
            answer = "".join(p["text"] for p in replies[-1]["content"] if p["type"] == "text").strip()
            if answer.startswith("```json") and answer.endswith("```"):
                answer = answer[7:-3].strip()
            try:
                return schema.model_validate_json(answer)
            except ValueError:
                raise ValueError(f"{self.model} returned an invalid plan. Retry or select another model.") from None
