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

Reuses ``default_transport`` and ``estimate_request_tokens`` from ``llm.py`` so the
retry/budget behaviour stays in lockstep with the base adapter.
"""

from __future__ import annotations

import concurrent.futures
import datetime
import json
import re
import threading
import time
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime

from .config import Provider
from .llm import (
    AdapterError,
    BudgetExceeded,
    NoProviderAvailable,
    default_transport,
    estimate_request_tokens,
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
    DeepSeek/Gemma free-key research. They order the chain by headroom and
    gate pacing (token bucket + concurrency + daily/weekly budgets) in
    ``Router``. ``0`` means unknown/unlimited (no gate). They do not enforce
    anything the provider doesn't.
    """

    name: str
    base_url: str
    model: str
    key: str | None = None
    rpm: int = 0
    rpd: int = 0
    tpm: int = 0
    tpd: int = 0
    # Max concurrent in-flight calls on this lane (0 = no limit).
    conc: int = 0
    # Weekly token budget (0 = no weekly cap), e.g. dl.new 10M/week.
    weekly_tokens: int = 0
    # Whether the free tier refills (resets) rather than being one-shot.
    refillable: bool = True
    # Refill window, documentation only (e.g. "daily 00:00 UTC", "weekly Mon 00:00 UTC").
    reset: str = ""
    # True when the endpoint/model came from a third-party directory rather
    # than provider docs and has not been verified with a live call.
    unverified: bool = False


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


def _contains_hint(text: str, hints) -> bool:
    """Whole-word hint match (avoids "deep" in "deepseek", "fun" in "fundamental")."""
    for h in hints:
        # \b boundaries: hint must appear as its own word/phrase.
        if re.search(r"\b" + re.escape(h) + r"\b", text):
            return True
    return False


def derive_thinking(character: CharacterSpec) -> str:
    """Pick a model size from a character's traits (or the override).

    Returns ``THINKING_BIG`` when the character needs a thinking step (complex
    / analytical / strategic), ``THINKING_SMALL`` otherwise (including neutral
    traits, which default to the cheap small model). Hints match on word
    boundaries, so "deepseek fan" no longer misroutes to big.
    """
    if character.size:
        if character.size not in (THINKING_SMALL, THINKING_BIG):
            raise ValueError(
                f"unknown size {character.size!r} (expected {THINKING_SMALL!r} or {THINKING_BIG!r})")
        return character.size
    text = character.traits.lower()
    if _contains_hint(text, _BIG_HINTS):
        return THINKING_BIG
    # Small hints are now consulted (previously dead code): an explicit
    # small trait also routes small, same as the neutral default.
    if _contains_hint(text, _SMALL_HINTS):
        return THINKING_SMALL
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


@dataclass
class _Lane:
    """Per-provider pacing state (one lane = one provider account)."""

    bucket: float = 0.0
    # `last` is the clock reading of the previous refill. `None` = never
    # refilled yet (so the first refill must not credit the whole gap since 0).
    last: float | None = None
    inflight: int = 0
    day: str = ""
    req_today: int = 0
    tok_today: int = 0
    week: str = ""
    wtok: int = 0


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
        wall_clock=time.time,
        max_concurrent: int = 0,
        max_wait: float = 60.0,
        state_path: str | None = None,
    ):
        self.config = config
        self._transport = transport or default_transport
        self._clock = clock
        self._sleep = sleep
        # Wall clock for HTTP-date Retry-After math (epoch seconds). The
        # monotonic `clock` must NOT be used there: epoch - monotonic is
        # ~1.7B seconds, which benches a provider effectively forever.
        self._wall_clock = wall_clock
        # Providers that have recently 429'd, so the chain can deprioritise
        # them within a session without dropping them entirely.
        self._cool: dict[str, float] = {}
        self._lock = threading.Lock()
        # Pacing: one lane per provider (token bucket + concurrency +
        # daily/weekly budgets). `max_concurrent` caps total in-flight
        # across lanes (0 = no global cap; per-lane `conc` still applies).
        # `max_wait` bounds how long complete() waits for a lane to free
        # up before raising RateLimited. `state_path` optionally persists
        # daily/weekly counters to JSON so a restart doesn't reset a
        # weekly budget (e.g. dl.new 10M/week).
        self._max_concurrent = max_concurrent
        self._max_wait = max_wait
        self._state_path = state_path
        self._lanes: dict[str, _Lane] = {}
        self._global_inflight = 0
        self._load_state()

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
        thinking: str | None = None,
        tools: list | None = None,
    ) -> dict:
        """Return an OpenAI-shaped chat-completion response dict.

        If ``model`` is given, use it directly; otherwise pick the model that
        fits ``character`` (or the first provider's model). Walk the provider
        chain, retrying 429/503 and falling through on every other failure.
        Raises ``BudgetExceeded`` before any call if the prompt is over budget,
        and ``NoProviderAvailable`` if no provider can serve the request.
        """
        cfg = self.config
        self._check_input_budget(messages, tools)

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
        if tools:
            body["tools"] = tools
        if thinking is not None:
            # DeepSeek: `thinking: disabled` until reasoning store/replay
            # exists (see llm.py). Required for 2nd tool turns.
            body["thinking"] = thinking

        chain = self._chain(model)
        last_reason = f"no provider serves {model}"
        est_tokens = self._estimate(messages, tools)
        deadline = self._clock() + self._max_wait
        while True:
            waits: list[float] = []
            for spec in chain:
                # Each provider serves its own model: a same-size fallback may be
                # a different model (e.g. a Qwen 27B host when Gemma 4 31B was
                # picked), so send the model this provider actually serves, not the
                # originally-picked one (which it would reject).
                body["model"] = spec.model
                if not self._try_acquire(spec, est_tokens):
                    with self._lock:
                        lane = self._lane(spec)
                        self._roll(lane)
                        self._refill(spec, lane)
                        waits.append(self._wait_time(spec, lane, est_tokens))
                    continue
                try:
                    result = self._call_with_retry(spec, body)
                except _Fallback as exc:
                    last_reason = exc.reason
                    self._release(spec, est_tokens)
                    continue
                except BaseException:
                    # A bug or interrupt between acquire and success must not
                    # leak the lane's concurrency slot or daily counters.
                    self._release(spec, est_tokens)
                    raise
                self._record_success(spec, result, est_tokens)
                if spec.refillable:
                    with self._lock:
                        self._cool.pop(spec.name, None)
                return result
            # No lane was ready: wait for the soonest to free up, then
            # restart from the top of the chain (workhorse first again).
            if not waits:
                break
            soonest = min(waits)
            if self._clock() + soonest > deadline:
                break
            self._sleep(min(max(soonest, 0.05), 2.0))

        raise RateLimited(last_reason)

    def complete_many(
        self,
        jobs: list[dict],
        max_workers: int = 8,
    ) -> list:
        """Run many completions concurrently (cross-character job queue).

        Threads, not coroutines: a lane that is rate-limited blocks its thread
        in `time.sleep` (bounded by `max_wait`), so keep `max_workers` small
        and gate callers on the lane's own rpm/concurrency.

        Each job is a kwargs dict for :meth:`complete` (e.g.
        ``{"messages": [...], "character": spec}``). Returns results in
        input order; a failed job yields its exception (never raises).
        ``max_workers`` bounds total in-flight calls — start at 8
        (Drive `KAZUSA_PLAN.md` §2: 6,400 calls/day ≈ 4.4/min, <1 in
        flight on average at 10s/call) and raise only if the queue builds.
        """
        if max_workers < 1:
            raise ValueError("max_workers must be >= 1")
        if not jobs:
            return []
        results: list = [None] * len(jobs)

        def run(i: int, job: dict):
            try:
                results[i] = self.complete(**job)
            except Exception as exc:  # noqa: BLE001 — per-job isolation
                results[i] = exc

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
            list(ex.map(lambda ij: run(*ij), enumerate(jobs)))
        return results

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
        with self._lock:
            cool = dict(self._cool)
        return sorted(
            chain,
            key=lambda p: (
                0 if cool.get(p.name, -1e9) > now else 1,
                p.rpm,
                p.rpd,
            ),
            reverse=True,
        )

    # ------------------------------------------------------------------ pacing

    def _estimate(self, messages: list[dict], tools: list | None = None) -> int:
        return estimate_request_tokens(messages, tools)

    def _lane(self, spec: ProviderSpec) -> _Lane:
        lane = self._lanes.get(spec.name)
        if lane is None:
            burst = max(1, spec.rpm // 6) if spec.rpm else 1_000_000
            lane = _Lane(bucket=float(burst))
            self._lanes[spec.name] = lane
        return lane

    def _roll(self, lane: _Lane) -> None:
        now = datetime.datetime.now(datetime.timezone.utc)
        day = now.strftime("%Y-%m-%d")
        week = now.strftime("%G-%V")
        if lane.day != day:
            lane.day, lane.req_today, lane.tok_today = day, 0, 0
        if lane.week != week:
            lane.week, lane.wtok = week, 0

    def _refill(self, spec: ProviderSpec, lane: _Lane) -> None:
        now = self._clock()
        if lane.last is None:                 # first use: start at the burst cap
            lane.last = now
            return
        if spec.rpm:
            burst = max(1, spec.rpm // 6)
            lane.bucket = min(float(burst), lane.bucket + (now - lane.last) * spec.rpm / 60.0)
        else:
            lane.bucket = 1_000_000.0
        lane.last = now

    def _ready(self, spec: ProviderSpec, lane: _Lane, est_tokens: int) -> bool:
        if spec.rpd and lane.req_today >= spec.rpd:
            return False
        if spec.tpd and lane.tok_today + est_tokens > spec.tpd:
            return False
        if spec.weekly_tokens and lane.wtok + est_tokens > spec.weekly_tokens:
            return False
        if spec.tpm and est_tokens > spec.tpm:
            return False
        if spec.conc and lane.inflight >= spec.conc:
            return False
        if spec.rpm and lane.bucket < 1:
            return False
        return True

    def _wait_time(self, spec: ProviderSpec, lane: _Lane, est_tokens: int) -> float:
        wait = 0.0
        if spec.rpm and lane.bucket < 1:
            wait = max(wait, (1 - lane.bucket) * 60.0 / spec.rpm)
        if spec.conc and lane.inflight >= spec.conc:
            wait = max(wait, 0.25)
        if (spec.rpd and lane.req_today >= spec.rpd) or (
            spec.tpd and lane.tok_today + est_tokens > spec.tpd
        ) or (spec.weekly_tokens and lane.wtok + est_tokens > spec.weekly_tokens):
            # Daily/weekly budget exhausted: rest until reset (midnight UTC).
            now = datetime.datetime.now(datetime.timezone.utc)
            midnight = (now + datetime.timedelta(days=1)).replace(
                hour=0, minute=0, second=0, microsecond=0)
            wait = max(wait, (midnight - now).total_seconds())
        return wait

    def _try_acquire(self, spec: ProviderSpec, est_tokens: int) -> bool:
        with self._lock:
            if self._max_concurrent and self._global_inflight >= self._max_concurrent:
                return False
            lane = self._lane(spec)
            self._roll(lane)
            self._refill(spec, lane)
            if not self._ready(spec, lane, est_tokens):
                return False
            lane.bucket -= 1
            lane.inflight += 1
            lane.req_today += 1
            lane.tok_today += est_tokens
            lane.wtok += est_tokens
            self._global_inflight += 1
            return True

    def _release(self, spec: ProviderSpec, est_tokens: int) -> None:
        with self._lock:
            lane = self._lanes.get(spec.name)
            if lane is not None:
                lane.inflight = max(0, lane.inflight - 1)
                lane.req_today = max(0, lane.req_today - 1)
                lane.tok_today = max(0, lane.tok_today - est_tokens)
                lane.wtok = max(0, lane.wtok - est_tokens)
            self._global_inflight = max(0, self._global_inflight - 1)

    def _record_success(self, spec: ProviderSpec, result: dict, est_tokens: int) -> None:
        with self._lock:
            lane = self._lanes.get(spec.name)
            if lane is not None:
                lane.inflight = max(0, lane.inflight - 1)
                # Prefer the provider's real usage over the estimate.
                usage = result.get("usage") if isinstance(result, dict) else None
                real = usage.get("total_tokens") if isinstance(usage, dict) else None
                if isinstance(real, int) and real > 0:
                    lane.tok_today += real - est_tokens
                    lane.wtok += real - est_tokens
            self._global_inflight = max(0, self._global_inflight - 1)
            self._save_state()

    def _load_state(self) -> None:
        if not self._state_path:
            return
        try:
            with open(self._state_path, encoding="utf-8") as f:
                data = json.load(f)
            for name, s in (data or {}).items():
                lane = self._lane_by_name(name)
                lane.day = s.get("day", "")
                lane.req_today = int(s.get("req", 0))
                lane.tok_today = int(s.get("tok", 0))
                lane.week = s.get("week", "")
                lane.wtok = int(s.get("wtok", 0))
        except (OSError, ValueError, AttributeError):
            pass

    def _lane_by_name(self, name: str) -> _Lane:
        lane = self._lanes.get(name)
        if lane is None:
            lane = _Lane(bucket=1.0)
            self._lanes[name] = lane
        return lane

    def _save_state(self) -> None:
        if not self._state_path:
            return
        try:
            data = {
                name: {"day": lane.day, "req": lane.req_today, "tok": lane.tok_today,
                       "week": lane.week, "wtok": lane.wtok}
                for name, lane in self._lanes.items()
                if lane.day or lane.week or lane.req_today or lane.tok_today
            }
            with open(self._state_path, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except OSError:
            pass

    # ------------------------------------------------------------------- budget

    def _check_input_budget(self, messages: list[dict], tools: list | None = None) -> None:
        if not isinstance(messages, list) or any(not isinstance(m, dict) for m in messages):
            raise AdapterError("messages must be a list of message dicts")
        total = estimate_request_tokens(messages, tools)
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
                if not isinstance(resp, dict) or not resp.get("choices"):
                    raise _Fallback(
                        f"{spec.name}: empty response (no choices)")
                return resp

            if status in (429, 503) and attempt < attempts - 1:
                wait = self._retry_after(resp_headers)
                if wait is None:
                    wait = self._backoff(attempt)
                # Mark this provider cool so the next turn deprioritises it.
                with self._lock:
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
                return max(0.0, when.timestamp() - self._wall_clock())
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

    Refreshed 2027-01-01 from the Drive Jan 1 provider exports and
    ``router.mjs`` PRESETS: dl.new (weekly 10M), Vaaya (daily 200K tokens),
    OrcaRouter, Openference, UnoRouter and MegaSeek are now in the pool.
    Entries sourced from third-party directories are flagged ``unverified``;
    MegaSeek's advertised "100M/day" is explicitly flagged "test before
    relying". Munito AI, Inferaft (promo ends Jan 8, 2027), AetherComputee
    and SuperToken (shared pool) are documented in ``RUNBOOK.md`` but kept
    out until their base URLs / personal-key limits are verified.

    NOTE: the two Cloudflare entries contain a literal ``{account_id}``
    placeholder. Replace it with your Cloudflare account ID (or build your
    own ``RouterConfig``) before use — as shipped they cannot be called.
    Every provider model below is also listed in ``models`` so the fallback
    chain can reach it (see ``test_every_provider_model_is_in_catalog``).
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
            rpm=0, rpd=0, tpm=0, tpd=0, conc=2,
        ),
        ProviderSpec(
            name="heli",
            base_url="https://getheli.ru/v1",
            model="google/gemma-4-31b-it:free",
            rpm=10, rpd=100, tpm=0, tpd=0, conc=2,
        ),
        ProviderSpec(
            name="aihubmix",
            base_url="https://aihubmix.com/v1",
            model="gemma-4-31b-it-free",
            rpm=5, rpd=100, tpm=0, tpd=0, conc=2,
        ),
        ProviderSpec(
            name="requesty",
            base_url="https://router.requesty.ai/v1",
            model="google/gemma-4-31b-it",
            rpm=20, rpd=200, tpm=0, tpd=0, conc=3,
        ),
        ProviderSpec(
            name="amd-radeon",
            base_url="https://developer.amd.com.cn/radeon/api/v1",
            model="Gemma-4-31B-IT",
            rpm=20, rpd=0, tpm=0, tpd=0, conc=3,
        ),
        # Equal 27B alternatives (same capability class as Gemma 4 31B).
        ProviderSpec(
            name="groq-small-qwen",
            base_url="https://api.groq.com/v1",
            model="qwen/qwen3.8-27b",
            rpm=30, rpd=1000, tpm=8000, tpd=200000, conc=2,
        ),
        ProviderSpec(
            name="modelscope-small-qwen",
            base_url="https://api-inference.modelscope.cn/v1",
            model="Qwen/Qwen3.8-27B",
            rpm=0, rpd=2000, tpm=0, tpd=0, conc=3,
        ),
        ProviderSpec(
            name="cloudflare-small-qwen",
            base_url="https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run",
            model="@cf/qwen/qwen3.8-27b",
            rpm=300, rpd=0, tpm=0, tpd=0, conc=3,
        ),
        ProviderSpec(
            name="sea-lion-small",
            base_url="https://api.sea-lion.ai/v1",
            model="aisingapore/Qwen-SEA-LION-v4.5-27B-IT",
            rpm=10, rpd=0, tpm=0, tpd=0, conc=2,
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
            rpm=0, rpd=2000, tpm=0, tpd=0, conc=3,
        ),
        ProviderSpec(
            name="modelscope-deepseek-flash",
            base_url="https://api-inference.modelscope.cn/v1",
            model="deepseek-ai/DeepSeek-V4.1-Flash",
            rpm=0, rpd=2000, tpm=0, tpd=0, conc=3,
        ),
        ProviderSpec(
            name="cloudflare-deepseek",
            base_url="https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run",
            model="@cf/deepseek-ai/deepseek-v4.1-flash-1214",
            rpm=300, rpd=0, tpm=0, tpd=0, conc=3,
        ),
        ProviderSpec(
            name="token-harbor-deepseek",
            base_url="https://tokenharbor.ai/v1",
            model="deepseek-v4.1-flash:free",
            rpm=60, rpd=0, tpm=0, tpd=0, conc=4,
        ),
        ProviderSpec(
            name="zro-deepseek",
            base_url="https://zro.moonmath.ai/v1",
            model="deepseek-v4.1-flash",
            rpm=0, rpd=0, tpm=0, tpd=0, conc=2,
        ),
        ProviderSpec(
            name="cheapllm-deepseek",
            base_url="https://api.cheapllm.io/v1",
            model="deepseek-v4.1-flash-1017",
            rpm=0, rpd=0, tpm=0, tpd=0, conc=2,
        ),
        ProviderSpec(
            name="megaseek-deepseek",
            base_url="https://api.megaseek.io/v1",
            model="deepseek-v4.1-flash",
            rpm=10, rpd=0, tpm=0, tpd=0, conc=3,
            reset="daily", unverified=True,  # "100M/day" flagged: test before relying
        ),
        # --- Jan 1 Drive research: best daily/weekly refill picks ---
        # Endpoints/models below come from third-party directories and
        # Drive's router.mjs PRESETS, NOT from provider-verified docs; all
        # are marked unverified until a live call succeeds. Excluded for now
        # (no verified base URL): Munito AI, Inferaft (promo ends Jan 8),
        # AetherComputee, SuperToken (shared 200M/day pool). See README.md.
        ProviderSpec(
            name="dlnew-deepseek",
            base_url="https://api.dl.new/v1",
            model="deepseek-v4.1-flash",
            rpm=20, rpd=0, tpm=0, tpd=0, conc=3, weekly_tokens=10_000_000,
            reset="weekly Mon 00:00 UTC", unverified=True,
        ),
        ProviderSpec(
            name="vaaya-deepseek",
            base_url="https://vaaya.ai/api/llm/v1",
            model="deepseek-v4.1-flash:free",
            rpm=25, rpd=0, tpm=0, tpd=200_000, conc=2,
            reset="daily midnight IST", unverified=True,
        ),
        ProviderSpec(
            name="orcarouter-deepseek",
            base_url="https://api.orcarouter.ai/v1",
            model="deepseek-v4.1-flash-1214",
            rpm=10, rpd=50, tpm=0, tpd=0, conc=2,
            reset="daily 00:00 UTC", unverified=True,
        ),
        ProviderSpec(
            name="openference-deepseek",
            base_url="https://api.openference.com/v1",
            model="deepseek-v4.1-flash-1214",
            rpm=0, rpd=0, tpm=0, tpd=0, conc=2,
            reset="daily (429 includes resets_at)", unverified=True,
        ),
        ProviderSpec(
            name="unorouter-deepseek",
            base_url="https://api.unorouter.com/v1",
            model="deepseek-v4.1-flash-1214",
            rpm=0, rpd=0, tpm=0, tpd=0, conc=2,
            reset="unpublished", unverified=True,
        ),
        ProviderSpec(
            name="unorouter-gemma",
            base_url="https://api.unorouter.com/v1",
            model="gemma-4-31b-humanlike-chat:free",
            rpm=0, rpd=0, tpm=0, tpd=0, conc=2,
            reset="unpublished", unverified=True,
        ),
    )
    models = (
        # Small tier: characters that don't need much thinking. Gemma 4 31B
        # (the named pick) plus equal 27B alternatives.
        ModelSpec("gemma-4-31b-it", THINKING_SMALL),
        ModelSpec("google/gemma-4-31b-it:free", THINKING_SMALL),
        ModelSpec("gemma-4-31b-it-free", THINKING_SMALL),
        ModelSpec("google/gemma-4-31b-it", THINKING_SMALL),
        ModelSpec("Gemma-4-31B-IT", THINKING_SMALL),
        ModelSpec("qwen/qwen3.8-27b", THINKING_SMALL),
        ModelSpec("Qwen/Qwen3.8-27B", THINKING_SMALL),
        ModelSpec("@cf/qwen/qwen3.8-27b", THINKING_SMALL),
        ModelSpec("aisingapore/Qwen-SEA-LION-v4.5-27B-IT", THINKING_SMALL),
        ModelSpec("gemma-4-31b-humanlike-chat:free", THINKING_SMALL),
        # Big tier: characters that need a thinking step.
        ModelSpec("deepseek-ai/DeepSeek-V4-Pro", THINKING_BIG),
        ModelSpec("deepseek-ai/DeepSeek-V4.1-Flash", THINKING_BIG),
        ModelSpec("@cf/deepseek-ai/deepseek-v4.1-flash-1214", THINKING_BIG),
        ModelSpec("deepseek-v4.1-flash:free", THINKING_BIG),
        ModelSpec("deepseek-v4.1-flash", THINKING_BIG),
        ModelSpec("deepseek-v4.1-flash-1017", THINKING_BIG),
        ModelSpec("deepseek-v4.1-flash-1214", THINKING_BIG),
    )
    return RouterConfig(providers=providers, models=models)
