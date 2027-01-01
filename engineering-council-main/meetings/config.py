"""Settings: Gemini key/model plus every limit in one place. Secrets are never printed."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


class ConfigError(Exception):
    """Raised for missing or invalid configuration."""


@dataclass(frozen=True)
class Settings:
    api_key: str = field(default="", repr=False)  # repr=False keeps the key out of logs
    model: str = "gemini-3.6-flash"
    request_timeout_s: float = 600.0  # large structured outputs on big models can be slow
    max_attempts: int = 6  # per call: transient errors and malformed output share this budget
    allow_paid_retries: bool = True  # strict live launcher disables fallback and stage-level replay too
    max_quota_waits: int = 8  # separate budget for 429s, which are waited out rather than failed
    max_output_tokens: int = 32768  # spec, repair and revision calls
    max_turn_tokens: int = 8192  # every other call: a developer or scrum-master answer is never this long, so a runaway ends early
    parallel_technical_spec: bool = False
    max_concurrency: int = 2  # free-tier quotas are per minute; two calls at a time is gentler
    min_quorum: int = 4  # proposals required to continue the meeting (of six developers)
    conversation_max_turns: int = 2  # cap on speaking turns (was 60); the conversation normally ends earlier by itself
    conversation_min_turns_each: int = 2  # everyone speaks at least this often before wrapping up is allowed
    design_review_rounds: int = 2  # sign-off rounds on directory structure and architecture
    scrum_every: int = 6  # the scrum master checks in after this many turns
    max_disputes_per_turn: int = 3
    max_questions: int = 5
    max_disputes_per_reviewer: int = 6
    # repository reconnaissance limits
    repo_max_depth: int = 4
    repo_max_files: int = 400
    repo_max_file_bytes: int = 12_000
    repo_total_bytes: int = 90_000
    clone_timeout_s: int = 120

    def for_team(self, n: int) -> "Settings":
        """The limits that depend on how many developers there are: the quorum is a majority (never above four), and the scrum master checks in once round the table."""
        from dataclasses import replace

        n = max(1, n)
        quorum = n if n <= 2 else min(self.min_quorum, max(2, (n * 2 + 2) // 3))
        return replace(self, min_quorum=quorum, scrum_every=max(2, n),
                       conversation_max_turns=max(self.conversation_max_turns, n * self.conversation_min_turns_each))

    def redact(self, text: str) -> str:
        return text.replace(self.api_key, "***") if self.api_key else text


def load_settings(require_key: bool = True, env_file: Path | None = None) -> Settings:
    load_dotenv(env_file or Path.cwd() / ".env", override=False)
    from llm import config as llm_config
    from llm import registry

    chosen = llm_config.resolve(env_file=env_file)  # the provider, key and model come from one place (LLM_PROVIDER, LLM_API_KEY, LLM_MODEL, or the provider's own variables)
    if require_key and registry.entry(chosen.name).key_required and not chosen.api_key:
        raise ConfigError(
            f"No API key for the {chosen.name} provider. Put LLM_API_KEY (or the provider's own variable, e.g. GEMINI_API_KEY) in your environment or in a local .env file "
            "(see .env.example), or use a local model: LLM_PROVIDER=ollama."
        )
    return Settings(api_key=chosen.api_key, model=chosen.model or Settings.model)
