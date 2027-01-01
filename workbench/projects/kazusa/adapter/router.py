"""Multi-provider router with character-fit model selection.

Extends the local+cloud adapter (``llm.py``) into the workflow the kazusa
character pool needs:

1. **Pick a provider list** — a pool of free, refillable, OpenAI-compatible
   endpoints (Groq, Cloudflare Workers AI, NVIDIA NIM, OpenRouter, ModelScope,
   Z.AI, Token Harbor, AxForge, …) whose RPM/TPM/RPD/TPD are not restrictive
   for serving a single character.
2. **Pick what model each provider uses** — a model catalog keyed by thinking
   tier (``flash`` / ``standard`` / ``reasoning``), so each provider serves the
   model that fits.
3. **Fallback chain** — if the chosen provider is unavailable, rate-limited
   (429/503), or unreachable, fall through to the next provider that serves the
   same (or a compatible) model, retry-aware.
4. **Character-fit "plus workflow"** — given a character's traits, derive a
   thinking tier, then pick the model that embodies them. Uzawa Reisa
   (straightforward, energetic, friendly, honest) is *low-thinking* → a big
   MoE flash model (DeepSeek-V4.1-Flash, GPT-OSS) that answers without heavy
   reasoning. A "thinking nerd" character is *high-thinking* → a reasoning
   model.

The router is **stdlib-only** and **non-streaming**, inheriting the adapter's
idempotency guarantee: a request completes on one provider or falls through as
a whole — a partially generated tool call is never replayed on another
credential.

Reuses ``default_transport`` and ``estimate_tokens`` from ``llm.py`` so the
retry/budget behaviour stays in lockstep with the base adapter.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime

from .config import Provider
from .llm import (
    AdapterError,
    BudgetExceeded,
    NoProviderAvailable,
    default_transport,
    estimate_tokens,
)

# A transport performs one POST and returns (status, headers, body).
Transport = "callable[[str, dict, dict, float], tuple[int, dict, dict]]"


class RateLimited(AdapterError):
    """Every provider in the chain is rate-limited or unavailable."""


# Thinking tiers. A character's traits map to one; the model catalog maps a
# tier to the model(s) that should serve it.
THINKING_FLASH = "flash"
THINKING_STANDARD = "standard"
THINKING_REASONING = "reasoning"


@dataclass(frozen=True)
class ModelSpec:
    """One model an endpoint can serve, and the thinking tier it fits."""

    name: str
    thinking: str = THINKING_STANDARD


@dataclass(frozen=True)
class ProviderSpec:
    """One endpoint in the pool, with the model it serves and its limits.

    The rate-limit fields are the *free-tier* figures from the provider
    catalogs (awesome-freellm-apis / Free-LLM-fork). They are recorded so the
    router can order the chain by headroom and so a future policy can gate on
    them; they do not enforce anything the provider doesn't.
    """

    name: str
    base_url: str
    model: str
    key: str | None = None
    rpm: int = 0
    rpd: int = 0
    tpm: int = 0
    tpd: int = 0
    # Whether the free tier refills (resets) rather than being one-shot.
    refillable: bool = True


@dataclass(frozen=True)
class CharacterSpec:
    """A character and the traits that drive model selection.

    The traits are free text; the router derives a thinking tier from the
    presence of thinking/heavy keywords vs. straightforward/energetic ones.
    """

    name: str
    traits: str = ""
    thinking: str | None = None  # override; derived from traits if None


@dataclass(frozen=True)
class RouterConfig:
    """The pool, the model catalog, and the retry/budget policy."""

    providers: tuple[ProviderSpec, ...]
    # model name -> thinking tier
    models: tuple[ModelSpec, ...] = ()
    request_timeout: float = 60.0
    max_input_tokens: int = 8192
    max_output_tokens: int = 2048
    max_retries: int = 2
    max_retry_after: float = 30.0

    def model_tier(self, model: str) -> str:
        for m in self.models:
            if m.name == model:
                return m.thinking
        return THINKING_STANDARD

    def providers_for_model(self, model: str) -> list[ProviderSpec]:
        """Providers that serve ``model``, ordered by rate-limit headroom.

        Headroom is a rough composite of RPM and RPD: a provider with more
        requests/minute and a bigger daily cap goes first, so the chain
        prefers the least-restrictive endpoint.
        """
        return sorted(
            (p for p in self.providers if p.model == model),
            key=lambda p: (p.rpm, p.rpd),
            reverse=True,
        )

    def compatible_fallbacks(self, model: str) -> list[ProviderSpec]:
        """Providers serving the *same thinking tier* as ``model``, as backup.

        If no provider serves the exact model, the router can fall through to a
        different model in the same tier — the character still gets an answer
        that fits their thinking budget.
        """
        tier = self.model_tier(model)
        tier_models = {m.name for m in self.models if m.thinking == tier}
        pool: list[ProviderSpec] = []
        for p in self.providers:
            if p.model == model or p.model in tier_models:
                pool.append(p)
        return sorted(pool, key=lambda p: (p.rpm, p.rpd), reverse=True)


# ---------------------------------------------------------------- model-fit

# Traits that point toward heavy reasoning (a "thinking nerd").
_THINKING_HINTS = (
    "thinking", "reason", "nerd", "scholar", "strategic", "calculated",
    "analytical", "philosoph", "scientific", "deep", "calculating",
)
# Traits that point toward a fast, low-overhead answer.
_FLASH_HINTS = (
    "straightforward", "energetic", "friendly", "honest", "spontaneous",
    "quick", "bright", "cheerful", "blunt", "direct", "fun", "playful",
)


def derive_thinking(character: CharacterSpec) -> str:
    """Pick a thinking tier from a character's traits (or the override)."""
    if character.thinking:
        return character.thinking
    text = character.traits.lower()
    if any(h in text for h in _THINKING_HINTS):
        return THINKING_REASONING
    if any(h in text for h in _FLASH_HINTS):
        return THINKING_FLASH
    return THINKING_STANDARD


def pick_model(config: RouterConfig, character: CharacterSpec) -> str:
    """The "plus workflow": choose the model that fits the character.

    Returns the *best* model name for the character's thinking tier — the one
    with the most providers serving it (most fallback headroom). If the tier
    has no model in the catalog, falls back to the standard tier.
    """
    tier = derive_thinking(character)
    candidates = [m for m in config.models if m.thinking == tier]
    if not candidates:
        candidates = [m for m in config.models if m.thinking == THINKING_STANDARD]
    if not candidates:
        if config.providers:
            return config.providers[0].model
        raise NoProviderAvailable("no models in the catalog")

    def headroom(m: ModelSpec) -> int:
        return len(config.providers_for_model(m.name))

    return max(candidates, key=headroom).name


# --------------------------------------------------------------------- router


@dataclass
class _Fallback(Exception):
    reason: str


class Router:
    """Multi-provider completions with character-fit model selection.

    For a turn: pick the model that fits the character, build the provider
    chain (providers serving that model first, then same-tier fallbacks), and
    walk it — retry 429/503 per Retry-After on each provider, fall through to
    the next on any other failure or exhaustion.
    """

    def __init__(
        self,
        config: RouterConfig,
        transport=None,
        clock=time.monotonic,
        sleep=time.sleep,
    ):
        self.config = config
        self._transport = transport or default_transport
        self._clock = clock
        self._sleep = sleep
        # Providers that have recently 429'd, so the chain can deprioritise
        # them within a session without dropping them entirely.
        self._cool: dict[str, float] = {}

    # ------------------------------------------------------------------- public

    def plan(self, character: CharacterSpec) -> dict:
        """The full routing plan for a character, without making a call.

        Useful for inspecting the pick → model → fallback chain before a turn.
        """
        model = pick_model(self.config, character)
        chain = self._chain(model)
        return {
            "character": character.name,
            "thinking": derive_thinking(character),
            "model": model,
            "chain": [p.name for p in chain],
        }

    def complete(
        self,
        messages: list[dict],
        character: CharacterSpec | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> dict:
        """Return an OpenAI-shaped chat-completion response dict.

        If ``model`` is given, use it directly; otherwise pick the model that
        fits ``character`` (or the first provider's model). Walk the provider
        chain, retrying 429/503 and falling through on every other failure.
        Raises ``BudgetExceeded`` before any call if the prompt is over budget,
        and ``NoProviderAvailable`` if no provider can serve the request.
        """
        cfg = self.config
        self._check_input_budget(messages)

        if model is None:
            if character is None:
                if not cfg.providers:
                    raise NoProviderAvailable("no providers configured")
                model = cfg.providers[0].model
            else:
                model = pick_model(cfg, character)

        out_cap = min(max_tokens or cfg.max_output_tokens, cfg.max_output_tokens)
        body: dict = {
            "model": model,
            "messages": messages,
            "max_tokens": out_cap,
        }
        if temperature is not None:
            body["temperature"] = temperature

        chain = self._chain(model)
        last_reason = f"no provider serves {model}"
        for spec in chain:
            try:
                result = self._call_with_retry(spec, body)
            except _Fallback as exc:
                last_reason = exc.reason
                continue
            if spec.refillable:
                self._cool.pop(spec.name, None)
            return result

        raise RateLimited(last_reason)

    # -------------------------------------------------------------------- plan

    def _chain(self, model: str) -> list[ProviderSpec]:
        """Providers to try, most-preferred first, with cool providers last."""
        cfg = self.config
        chain = cfg.compatible_fallbacks(model)
        if not chain:
            chain = list(cfg.providers)
        # Deprioritise providers that are still cooling down from a 429, but
        # keep them (they refill). `reverse=True` puts the not-cooling (1)
        # providers first and the cooling (0) providers last.
        now = self._clock()
        return sorted(
            chain,
            key=lambda p: (
                0 if self._cool.get(p.name, -1e9) > now else 1,
                p.rpm,
                p.rpd,
            ),
            reverse=True,
        )

    # ------------------------------------------------------------------- budget

    def _check_input_budget(self, messages: list[dict]) -> None:
        total = sum(
            estimate_tokens(str(m.get("content", ""))) for m in messages)
        if total > self.config.max_input_tokens:
            raise BudgetExceeded(
                f"prompt estimates {total} tokens, over the "
                f"{self.config.max_input_tokens}-token input budget")

    # -------------------------------------------------------------------- call

    def _call_with_retry(self, spec: ProviderSpec, body: dict) -> dict:
        cfg = self.config
        provider = Provider(base_url=spec.base_url, key=spec.key, model=spec.model)
        url = provider.base_url.rstrip("/") + "/chat/completions"
        headers = {"Content-Type": "application/json"}
        if provider.key:
            headers["Authorization"] = f"Bearer {provider.key}"

        attempts = cfg.max_retries + 1
        last_status = None
        for attempt in range(attempts):
            try:
                status, resp_headers, resp = self._transport(
                    url, body, headers, cfg.request_timeout)
            except Exception as exc:
                raise _Fallback(f"{spec.name}: {exc}")

            last_status = status
            if 200 <= status < 300:
                return resp

            if status in (429, 503) and attempt < attempts - 1:
                wait = self._retry_after(resp_headers)
                if wait is None:
                    wait = self._backoff(attempt)
                # Mark this provider cool so the next turn deprioritises it.
                self._cool[spec.name] = self._clock() + wait
                self._sleep(min(wait, cfg.max_retry_after))
                continue

            raise _Fallback(f"{spec.name}: HTTP {status}")

        raise _Fallback(f"{spec.name}: HTTP {last_status} after {attempts} attempts")

    def _retry_after(self, headers: dict) -> float | None:
        raw = headers.get("Retry-After") or headers.get("retry-after")
        if not raw:
            return None
        text = str(raw).strip()
        try:
            return max(0.0, float(text))
        except ValueError:
            pass
        try:
            when = parsedate_to_datetime(text)
            if when is not None:
                return max(0.0, when.timestamp() - self._clock())
        except (TypeError, ValueError):
            pass
        return None

    def _backoff(self, attempt: int) -> float:
        return float(2 ** attempt)


# --------------------------------------------------------- default free pool

def default_pool() -> RouterConfig:
    """A curated pool of free, refillable, OpenAI-compatible endpoints.

    Drawn from the awesome-freellm-apis and Free-LLM-fork catalogs. Every
    provider here is free, refills (resets) on a rolling window, and its
    free-tier RPM/TPM/RPD/TPD are not restrictive for serving a single
    character. Models are chosen per provider to cover the thinking tiers.

    Uzawa Reisa (straightforward/energetic/friendly/honest → flash tier) is
    served by DeepSeek-V4.1-Flash (the named preference) and GPT-OSS (a big
    MoE) on the flash-tier providers; a thinking-nerd character is served by
    the reasoning-tier model (Kimi-K3.1-Pro on NVIDIA NIM).
    """
    providers = (
        # --- flash tier: big MoE, fast, low overhead (energetic characters) ---
        ProviderSpec(
            name="groq", base_url="https://api.groq.com/v1",
            model="openai/gpt-oss-120b",
            rpm=30, rpd=1000, tpm=8000, tpd=200000,
        ),
        ProviderSpec(
            name="modelscope", base_url="https://api-inference.modelscope.cn/v1",
            model="deepseek-ai/DeepSeek-V4.1-Flash",
            rpm=0, rpd=2000, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="token-harbor", base_url="https://tokenharbor.ai/v1",
            model="deepseek-v4.1-flash:free",
            rpm=60, rpd=0, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="axforge", base_url="https://api.axforge.ai/v1",
            model="deepseek-v4.1-flash",
            rpm=120, rpd=0, tpm=0, tpd=0,
        ),
        # --- standard tier ---
        ProviderSpec(
            name="cloudflare", base_url="https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run",
            model="@cf/openai/gpt-oss-20b",
            rpm=300, rpd=0, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="nvidia-nim", base_url="https://integrate.api.nvidia.com/v1",
            model="z-ai/glm-5.3-flash",
            rpm=40, rpd=0, tpm=0, tpd=0,
        ),
        # --- reasoning tier (thinking nerd) ---
        ProviderSpec(
            name="nvidia-nim-reason", base_url="https://integrate.api.nvidia.com/v1",
            model="moonshotai/kimi-k3.1-pro",
            rpm=40, rpd=0, tpm=0, tpd=0,
        ),
    )
    models = (
        # Flash: big MoE, low thinking overhead. DeepSeek-V4.1-Flash is the
        # named preference for energetic/honest characters; GPT-OSS-120b is
        # the other big MoE with the most fallback headroom.
        ModelSpec("deepseek-ai/DeepSeek-V4.1-Flash", THINKING_FLASH),
        ModelSpec("deepseek-v4.1-flash:free", THINKING_FLASH),
        ModelSpec("deepseek-v4.1-flash", THINKING_FLASH),
        ModelSpec("openai/gpt-oss-120b", THINKING_FLASH),
        ModelSpec("@cf/openai/gpt-oss-20b", THINKING_STANDARD),
        ModelSpec("z-ai/glm-5.3-flash", THINKING_STANDARD),
        # Reasoning: a thinking model for analytical/strategic characters.
        ModelSpec("moonshotai/kimi-k3.1-pro", THINKING_REASONING),
    )
    return RouterConfig(providers=providers, models=models)
