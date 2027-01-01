"""Configuration for the Kazusa provider adapter.

Reads the local (primary) OpenAI-compatible provider and the explicitly-owned
cloud fallback from the environment, plus the budgets and timeouts.

Nothing here pools credentials or evades rate limits: one local provider and
one owned cloud fallback, used only when local is unavailable or a policy
selects the cloud. The cloud is a fallback for the *same* world, not a second
authority.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    """One OpenAI-compatible endpoint: address, key, and the model it serves."""

    base_url: str
    key: str | None = None
    model: str = "default"


@dataclass(frozen=True)
class AdapterConfig:
    local: Provider
    cloud: Provider | None = None

    # Request timeout, in seconds, applied to every provider call.
    request_timeout: float = 60.0

    # Budgets, in tokens. max_input_tokens gates the prompt before it is sent
    # (a rough estimate — the provider enforces the true count); max_output_tokens
    # caps the model's reply and is sent as the request's max_tokens.
    max_input_tokens: int = 8192
    max_output_tokens: int = 2048

    # Retry / fallback policy. max_retries is the number of *extra* attempts on
    # the same provider after a 429/503 or transport failure; max_retry_after
    # caps how long a single Retry-After wait may be.
    max_retries: int = 2
    max_retry_after: float = 30.0

    # When false, a local failure raises instead of falling back to the cloud.
    cloud_fallback_enabled: bool = True

    @classmethod
    def from_env(cls, env: dict | None = None) -> "AdapterConfig":
        env = os.environ if env is None else env
        if not env.get("KAZUSA_LLM_LOCAL_BASE_URL"):
            raise RuntimeError(
                "set KAZUSA_LLM_LOCAL_BASE_URL (e.g. http://localhost:11434/v1)")
        local = Provider(
            base_url=env["KAZUSA_LLM_LOCAL_BASE_URL"],
            key=env.get("KAZUSA_LLM_LOCAL_API_KEY") or None,
            model=env.get("KAZUSA_LLM_LOCAL_MODEL", "default"),
        )
        cloud = None
        if env.get("KAZUSA_LLM_CLOUD_BASE_URL"):
            cloud = Provider(
                base_url=env["KAZUSA_LLM_CLOUD_BASE_URL"],
                key=env.get("KAZUSA_LLM_CLOUD_API_KEY") or None,
                model=env.get("KAZUSA_LLM_CLOUD_MODEL", "default"),
            )
        return cls(
            local=local,
            cloud=cloud,
            request_timeout=float(env.get("KAZUSA_LLM_TIMEOUT", "60")),
            max_input_tokens=int(env.get("KAZUSA_LLM_MAX_INPUT_TOKENS", "8192")),
            max_output_tokens=int(env.get("KAZUSA_LLM_MAX_OUTPUT_TOKENS", "2048")),
            max_retries=int(env.get("KAZUSA_LLM_MAX_RETRIES", "2")),
            max_retry_after=float(env.get("KAZUSA_LLM_MAX_RETRY_AFTER", "30")),
            cloud_fallback_enabled=(
                env.get("KAZUSA_LLM_CLOUD_FALLBACK", "1").lower()
                not in ("0", "false", "no")),
        )
