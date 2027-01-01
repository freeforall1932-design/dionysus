"""Multi-provider router with character-fit model selection.

Extends the local+cloud adapter (``llm.py``) into the workflow the kazusa
character pool needs:

1. **Pick a provider list** — a pool of free, refillable, OpenAI-compatible
   endpoints (Google AI Studio, Groq, ModelScope, Cloudflare Workers AI,
   Heli, AIHubMix, Requesty, AMD Radeon Cloud, Token Harbor, Zro, …) whose
   RPM/TPM/RPD/TPD are not restrictive for serving a single character.
2. **Pick what model each provider uses** — a model catalog keyed by *model
   size* (``small`` / ``big``), so each provider serves the model that fits.
3. **Fallback chain** — if the chosen provider is unavailable, rate-limited
   (429/503), or unreachable, fall through to the next provider that serves
   the same (or a compatible-size) model, retry-aware.
4. **Character-fit "plus workflow"** — given a character's traits, decide how
   *much thinking* the character needs, then pick a model of the matching
   size:

   - **Doesn't need much thinking** (straightforward, energetic, friendly,
     honest) → a **small** model — **Gemma 4 31B** (the named pick) or an
     equal small model (Qwen3.8-27B, GPT-OSS-20B). Cheap, fast, no thinking
     step.
   - **Needs a thinking step / is complex** (a thinking nerd, analytical,
     strategic) → a **big** model — **DeepSeek** (V4-Pro / V4.1-Flash) or
     another big model (Kimi-K3.1-Pro). Big enough to reason in character.

The router is **stdlib-only** and **non-streaming**, inheriting the adapter's
idempotency guarantee: a request completes on one provider or falls through as
a whole — a partially generated tool call is never replayed on another
credential.

Reuses ``default_transport`` and ``estimate_tokens`` from ``llm.py`` so the
retry/budget behaviour stays in lockstep with the base adapter.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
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


# Model-size tiers. A character's traits map to how much thinking they need,
# which maps to a model size. The axis is SIZE, not reasoning depth: small
# models for characters that don't need much thinking; big models for
# characters that need a thinking step to be embodied.
THINKING_SMALL = "small"
THINKING_BIG = "big"


@dataclass(frozen=True)
class ModelSpec:
    """One model an endpoint can serve, and the model size it fits."""

    name: str
    size: str = THINKING_SMALL


@dataclass(frozen=True)
class ProviderSpec:
    """One endpoint in the pool, with the model it serves and its limits.

    The rate-limit fields are the *free-tier* figures from the provider
    catalogs (awesome-freellm-apis / Free-LLM-fork) and the off-site
    DeepSeek/Gemma free-key research. They are recorded so the router can
    order the chain by headroom and so a future policy can gate on them; they
    do not enforce anything the provider doesn't.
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

    The traits are free text; the router derives a model size from the
    presence of thinking/complex keywords vs. straightforward/simple ones.
    """

    name: str
    traits: str = ""
    size: str | None = None  # override; derived from traits if None


@dataclass(frozen=True)
class RouterConfig:
    """The pool, the model catalog, and the retry/budget policy."""

    providers: tuple[ProviderSpec, ...]
    # model name -> model size
    models: tuple[ModelSpec, ...] = ()
    request_timeout: float = 60.0
    max_input_tokens: int = 8192
    max_output_tokens: int = 2048
    max_retries: int = 2
    max_retry_after: float = 30.0

    def model_size(self, model: str) -> str:
        for m in self.models:
            if m.name == model:
                return m.size
        return THINKING_SMALL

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
        """Providers serving the *same model size* as ``model``, as backup.

        If no provider serves the exact model, the router can fall through to a
        different model of the same size — the character still gets an answer
        that fits their thinking budget.
        """
        size = self.model_size(model)
        size_models = {m.name for m in self.models if m.size == size}
        pool: list[ProviderSpec] = []
        for p in self.providers:
            if p.model == model or p.model in size_models:
                pool.append(p)
        return sorted(pool, key=lambda p: (p.rpm, p.rpd), reverse=True)


# ---------------------------------------------------------------- model-fit

# Traits that point toward a character that NEEDS a thinking step (a big
# model): complex, analytical, strategic, deep reasoning.
_BIG_HINTS = (
    "thinking", "reason", "nerd", "scholar", "strategic", "calculated",
    "analytical", "philosoph", "scientific", "complex", "deep", "calculating",
    "meticulous", "precise",
)
# Traits that point toward a character that DOESN'T need much thinking (a
# small model): straightforward, energetic, friendly, honest, simple.
_SMALL_HINTS = (
    "straightforward", "energetic", "friendly", "honest", "spontaneous",
    "simple", "quick", "bright", "cheerful", "blunt", "direct", "fun",
    "playful", "easygoing", "casual",
)


def derive_thinking(character: CharacterSpec) -> str:
    """Pick a model size from a character's traits (or the override).

    Returns ``THINKING_BIG`` when the character needs a thinking step (complex
    / analytical / strategic), ``THINKING_SMALL`` otherwise (including neutral
    traits, which default to the cheap small model).
    """
    if character.size:
        return character.size
    text = character.traits.lower()
    if any(h in text for h in _BIG_HINTS):
        return THINKING_BIG
    return THINKING_SMALL


def pick_model(config: RouterConfig, character: CharacterSpec) -> str:
    """The "plus workflow": choose the model that fits the character.

    Returns the *best* model of the character's size — the one with the most
    providers serving it (most fallback headroom). For a small-thinking
    character that is Gemma 4 31B (the named pick) with small alternatives;
    for a big-thinking character that is DeepSeek with big alternatives. If
    the size has no model in the catalog, falls back to the other size.
    """
    size = derive_thinking(character)
    candidates = [m for m in config.models if m.size == size]
    if not candidates:
        candidates = [
            m for m in config.models if m.size != size
        ] or list(config.models)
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
    chain (providers serving that model first, then same-size fallbacks), and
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
            "size": derive_thinking(character),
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
            # Each provider serves its own model: a same-size fallback may be
            # a different model (e.g. a Qwen 27B host when Gemma 4 31B was
            # picked), so send the model this provider actually serves, not the
            # originally-picked one (which it would reject).
            body["model"] = spec.model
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

    Drawn from the awesome-freellm-apis and Free-LLM-fork catalogs, plus
    off-site research into refillable DeepSeek / Gemma free keys (ModelScope,
    Cloudflare Workers AI, NVIDIA NIM, Google AI Studio, Heli, Groq). Every
    provider here is free, refills (resets) on a rolling window, and its
    free-tier RPM/TPM/RPD/TPD are not restrictive for serving a single
    character. Models are chosen per provider to cover the two sizes.

    Small tier (characters that don't need much thinking): Gemma 4 31B (the
    named pick) served by five free hosts (Google AI Studio, Heli, AIHubMix,
    Requesty, AMD Radeon Cloud), plus equal 27B alternatives (Qwen3.8-27B on
    Groq / ModelScope / Cloudflare, Qwen-SEA-LION-27B).

    Big tier (characters that need a thinking step): DeepSeek (V4-Pro,
    V4.1-Flash) on the refillable-free ModelScope, Cloudflare, Token Harbor,
    Zro, CheapLLM and MegaSeek.
    """
    providers = (
        # --- small tier: no thinking step, cheap/fast (energetic characters) ---
        # Gemma 4 31B is the named pick. Five free, no-card, refillable
        # providers serve it directly, plus equal 27B alternatives, so the
        # small tier is no longer a single point of failure.
        ProviderSpec(
            name="google-ai-studio",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            model="gemma-4-31b-it",
            rpm=0, rpd=0, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="heli",
            base_url="https://getheli.ru/v1",
            model="google/gemma-4-31b-it:free",
            rpm=10, rpd=100, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="aihubmix",
            base_url="https://aihubmix.com/v1",
            model="gemma-4-31b-it-free",
            rpm=5, rpd=100, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="requesty",
            base_url="https://router.requesty.ai/v1",
            model="google/gemma-4-31b-it",
            rpm=20, rpd=200, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="amd-radeon",
            base_url="https://developer.amd.com.cn/radeon/api/v1",
            model="Gemma-4-31B-IT",
            rpm=20, rpd=0, tpm=0, tpd=0,
        ),
        # Equal 27B alternatives (same capability class as Gemma 4 31B).
        ProviderSpec(
            name="groq-small-qwen",
            base_url="https://api.groq.com/v1",
            model="qwen/qwen3.8-27b",
            rpm=30, rpd=1000, tpm=8000, tpd=200000,
        ),
        ProviderSpec(
            name="modelscope-small-qwen",
            base_url="https://api-inference.modelscope.cn/v1",
            model="Qwen/Qwen3.8-27B",
            rpm=0, rpd=2000, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="cloudflare-small-qwen",
            base_url="https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run",
            model="@cf/qwen/qwen3.8-27b",
            rpm=300, rpd=0, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="sea-lion-small",
            base_url="https://api.sea-lion.ai/v1",
            model="aisingapore/Qwen-SEA-LION-v4.5-27B-IT",
            rpm=10, rpd=0, tpm=0, tpd=0,
        ),
        # --- big tier: a thinking step, big model (complex characters) ---
        # Verified free, no-card, REFILLABLE DeepSeek hosts (Dec 2026 research
        # + maybe.md). Cloudflare re-added: the user only hadn't tried it, not
        # excluded it, and the Dec 31 catalog confirms it is current/refillable.
        # Chutes (discontinued), NVIDIA (one-time credits), AxForge (card
        # check) remain excluded.
        ProviderSpec(
            name="modelscope-deepseek-pro",
            base_url="https://api-inference.modelscope.cn/v1",
            model="deepseek-ai/DeepSeek-V4-Pro",
            rpm=0, rpd=2000, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="modelscope-deepseek-flash",
            base_url="https://api-inference.modelscope.cn/v1",
            model="deepseek-ai/DeepSeek-V4.1-Flash",
            rpm=0, rpd=2000, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="cloudflare-deepseek",
            base_url="https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run",
            model="@cf/deepseek-ai/deepseek-v4.1-flash-1214",
            rpm=300, rpd=0, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="token-harbor-deepseek",
            base_url="https://tokenharbor.ai/v1",
            model="deepseek-v4.1-flash:free",
            rpm=60, rpd=0, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="zro-deepseek",
            base_url="https://zro.moonmath.ai/v1",
            model="deepseek-v4.1-flash",
            rpm=0, rpd=0, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="cheapllm-deepseek",
            base_url="https://api.cheapllm.io/v1",
            model="deepseek-v4.1-flash-1017",
            rpm=0, rpd=0, tpm=0, tpd=0,
        ),
        ProviderSpec(
            name="megaseek-deepseek",
            base_url="https://api.megaseek.io/v1",
            model="deepseek-v4.1-flash",
            rpm=10, rpd=0, tpm=0, tpd=0,
        ),
    )
    models = (
        # Small tier: characters that don't need much thinking. Gemma 4 31B
        # (the named pick) plus equal 27B alternatives.
        ModelSpec("gemma-4-31b-it", THINKING_SMALL),
        ModelSpec("google/gemma-4-31b-it:free", THINKING_SMALL),
        ModelSpec("gemma-4-31b-it-free", THINKING_SMALL),
        ModelSpec("qwen/qwen3.8-27b", THINKING_SMALL),
        ModelSpec("Qwen/Qwen3.8-27B", THINKING_SMALL),
        ModelSpec("@cf/qwen/qwen3.8-27b", THINKING_SMALL),
        ModelSpec("aisingapore/Qwen-SEA-LION-v4.5-27B-IT", THINKING_SMALL),
        # Big tier: characters that need a thinking step.
        ModelSpec("deepseek-ai/DeepSeek-V4-Pro", THINKING_BIG),
        ModelSpec("deepseek-ai/DeepSeek-V4.1-Flash", THINKING_BIG),
        ModelSpec("@cf/deepseek-ai/deepseek-v4.1-flash-1214", THINKING_BIG),
        ModelSpec("deepseek-v4.1-flash:free", THINKING_BIG),
        ModelSpec("deepseek-v4.1-flash", THINKING_BIG),
        ModelSpec("deepseek-v4.1-flash-1017", THINKING_BIG),
    )
    return RouterConfig(providers=providers, models=models)
