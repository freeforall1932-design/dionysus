# Kazusa multi-provider router (character-fit model selection)

A stdlib-only extension of the provider adapter (`../llm.py`) that implements
the full **pick a provider → pick a model → fallback → loop** workflow the
kazusa character pool needs, drawn from two curated free-LLM catalogs and
off-site research into refillable DeepSeek / Gemma free keys:

- **awesome-freellm-apis** (`freeforall1932-design/awesome-freellm-apis`) —
  243+ free LLM APIs from 20 providers, probed daily.
- **Free-LLM-fork** (`freeforall1932-design/Free-LLM-fork`) — 92 free providers
  / 570+ free models with rate limits, plus a failover router.
- **Off-site free-key research** — ModelScope, SiliconFlow, Cloudflare Workers
  AI, NVIDIA NIM, Google AI Studio, Heli, Chutes.ai (see the DeepSeek / Gemma
  table below).

## The workflow

```
character traits
      │
      ▼
 derive_thinking()      ── doesn't need much thinking → small
      │                ── needs a thinking step      → big
      ▼
 pick_model()           ── the model of the matching size
      │
      ▼
 build provider chain    ── providers serving that model (by RPM/RPD headroom)
      │                ── then same-size compatible fallbacks
      ▼
 complete()             ── try provider 1 (retry 429/503) → fall through → …
      │                ── on 429: cool that provider, try next
      ▼
 response               ── one provider completes the request, or RateLimited
```

1. **Pick a provider list** — `default_pool()` is a curated set of **free,
   refillable** OpenAI-compatible endpoints whose RPM/TPM/RPD/TPD are **not
   restrictive for serving a single character**. Every provider refills on a
   rolling window (daily reset, not one-shot).
2. **Pick what model each provider uses** — `ProviderSpec.model` assigns a
   model to each endpoint; `ModelSpec.size` tags each model with a size
   (`small` / `big`).
3. **Fallback chain** — if the chosen provider is unavailable, rate-limited
   (429/503), or unreachable, the router falls through to the **next provider**
   in the chain. Same-size compatible models are backups: if no provider serves
   the exact model, a different model of the same size still answers.
4. **Character-fit "plus workflow"** — `pick_model()` chooses the model that
   fits the character **by how much thinking they need**:
   - **Doesn't need much thinking** (straightforward, energetic, friendly,
     honest) → **small** model → **Gemma 4 31B** (the named pick) or an equal
     small model (Qwen3.8-27B, GPT-OSS-20B).
   - **Needs a thinking step / is complex** (a thinking nerd, analytical,
     strategic) → **big** model → **DeepSeek** (V4-Pro / V4.1-Flash) or another
     big model (Kimi-K3.1-Pro).

## The free provider pool (verified Dec 2026)

Mine of the two repos (awesome-freellm-apis, Free-LLM-fork `providers.json`,
103 providers) for models equal/higher than Gemma 4 31B, plus off-site
DeepSeek checks.

### Small tier — characters that don't need much thinking

Gemma 4 31B is the named pick. **Five** free, no-card, refillable providers
serve it directly, plus equal 27B alternatives — no single point of failure.

| Provider | Model served | Free-tier rate | Refill |
|---|---|---|---|
| **Google AI Studio** | `gemma-4-31b-it` | Varies; 1M ctx, no card | ✅ |
| **Heli** | `google/gemma-4-31b-it:free` | 10 RPM, 100 RPD | ✅ |
| **AIHubMix** | `gemma-4-31b-it-free` | 5 RPM, 100 RPD | ✅ |
| **Requesty** | `google/gemma-4-31b-it` | 20 RPM, 200 RPD | ✅ |
| **AMD Radeon Cloud** | `Gemma-4-31B-IT` | 20 RPM/key, daily cap | ✅ |
| **Groq** | `qwen/qwen3.8-27b` | 30 RPM, 1,000 RPD, 8K TPM | ✅ |
| **ModelScope** | `Qwen/Qwen3.8-27B` | 2,000 RPD (Magicubes) | ✅ |
| **Cloudflare Workers AI** | `@cf/qwen/qwen3.8-27b` | 300 RPM, 10k neurons/day | ✅ |
| **SEA-LION API** | `aisingapore/Qwen-SEA-LION-v4.5-27B-IT` | 10 RPM | ✅ |

### Big tier — characters that need a thinking step (DeepSeek)

All verified **free, no-card, refillable** as of Dec 2026 (from the two catalogs
+ `maybe.md` + fresh checks).

| Provider | Model served | Free-tier rate | Refill |
|---|---|---|---|
| **ModelScope** | `deepseek-ai/DeepSeek-V4-Pro` | 2,000 RPD (≤500/model), no card | daily ✅ |
| **ModelScope** | `deepseek-ai/DeepSeek-V4.1-Flash` | 2,000 RPD (≤500/model), no card | daily ✅ |
| **Cloudflare Workers AI** | `@cf/deepseek-ai/deepseek-v4.1-flash-1214` | 300 RPM, 10k neurons/day | daily ✅ |
| **Token Harbor** | `deepseek-v4.1-flash:free` | 60 RPM / 1,800 RPH, no card | rolling 7-day ✅ |
| **Zro (MoonMath)** | `deepseek-v4.1-flash` | daily allowance, no card | daily ✅ |
| **CheapLLM** | `deepseek-v4.1-flash-1017` | 25K in + 2K out tokens/hr, no card | hourly ✅ |
| **MegaSeek** | `deepseek-v4.1-flash` | 100M tokens/day, 10 RPM, no card | daily ✅ |

All endpoints are OpenAI-compatible (`/chat/completions`), free, and refill.
Keys are passed per-`ProviderSpec` (not stored here); the router sends each key
only to its own provider's address.

## Off-site DeepSeek free-key research (refillable, no card)

The official DeepSeek API (`platform.deepseek.com`) has **no free tier** — it's
pay-per-token with a prepaid balance, and it publishes **concurrency** limits
(2,500 for `deepseek-flash`, 500 for `deepseek-v4-pro`), not RPM/TPM. So free,
**refillable** DeepSeek comes from these off-site hosts. Verified against
`maybe.md` (Drive) + the two catalogs + fresh Dec 2026 checks:

**Included (verified free, no card, refillable):**
- **ModelScope** (Alibaba) — `api-inference.modelscope.cn/v1` (CN) /
  `api-inference.modelscope.ai/v1` (Global). **2,000 RPD** total (≤500/model),
  no card. Serves `DeepSeek-V4-Pro` + `DeepSeek-V4.1-Flash`. **Best refillable
  DeepSeek pick.** Caveat: CN signup needs an Alibaba account/phone.
- **Cloudflare Workers AI** — **300 RPM**, 10,000 neurons/day, no card.
  Serves `@cf/deepseek-ai/deepseek-v4.1-flash-1214`. Verified current per the
  Dec 31 catalog. Re-added: the user hadn't tried it, not excluded it.
- **Token Harbor** — `tokenharbor.ai/v1`. `deepseek-v4.1-flash:free`, 60 RPM /
  1,800 RPH, rolling 7-day allowance, no card. Free route must be enabled in
  the dashboard; prompts may be retained for diagnostics.
- **Zro (MoonMath)** — `zro.moonmath.ai/v1`. DeepSeek V4.1 Flash, daily
  refill, no card. Requests may be retained.
- **CheapLLM** — `deepseek-v4.1-flash-1017`, 25K in + 2K out tokens **per
  hour** (hourly refill), no card.
- **MegaSeek** — DeepSeek V4.1 Flash, **100M tokens/day**, 10 RPM, no card.

**Excluded (and why — verified, not guessed):**
- **Chutes.ai** — **discontinued**; free tier retired **March 15, 2026**
  (per `maybe.md`). Not a current option.
- **NVIDIA NIM** — 1,000 free credits are a **one-time grant**, not a recurring
  refill. Excluded on the refill requirement.
- **AxForge** — now **requires a card check** (not no-card). Excluded.
- **Venice.ai** — web-UI only (10 prompts/day); the API Playground gives
  **0 free credits/day**. Not an API-key host.
- **OpenRouter** — only 50 RPD and no frontier DeepSeek free. Too restrictive.
- **SiliconFlow** — 1,000 RPM / 50k TPM but **DeepSeek is paid** there; free
  tier is small models only. Not a DeepSeek host.

## Fork of `alistaitsacle/free-llm-api-keys`

The original repo `alistaitsacle/free-llm-api-keys` is **blocked by GitHub
(TOS)** and no longer accessible. The live same-named successor is:

- **`freellms/free-llm-api-keys`** — https://github.com/freellms/free-llm-api-keys
  (113 stars, 13 forks, pushed 2026-12-22). Same purpose: a directory of free
  LLM API keys (23 providers, no card, OpenAI-compatible) for Cursor, Codex,
  Claude Code, Aider, Cline. Its forks are listed at the repo's forks page.
  Full provider list at https://freellms.org/providers.

## Uzawa Reisa — the pick

```
CharacterSpec("uzawa-reisa", "straightforward, energetic, friendly and honest")
   → derive_thinking  →  small   (doesn't need much thinking)
   → pick_model       →  gemma-4-31b-it
   → chain            →  cloudflare-small-qwen → groq-small-qwen → heli
                        → sea-lion-small → aihubmix → modelscope-small-qwen
                        → google-ai-studio
```

Uzawa Reisa is straightforward, energetic, friendly, and honest — she **doesn't
need much thinking** to be embodied, so a **small model** (Gemma 4 31B) is the
right fit: cheap, fast, in character, no thinking-step overhead. Five
providers serve Gemma 4 31B directly and four more serve equal 27B models, so a
429 or outage on one provider never stops her.

A contrasting example (the thinking nerd):

```
CharacterSpec("nerd", "a thinking nerd, analytical and strategic")
   → big → deepseek-v4.1-flash
   → chain: cloudflare-deepseek → token-harbor-deepseek → megaseek-deepseek
            → modelscope-deepseek-pro → modelscope-deepseek-flash
            → zro-deepseek → cheapllm-deepseek
```

A complex character that **needs a thinking step** to be embodied gets a **big
model** (DeepSeek) — enough capacity to reason in character — with seven
refillable, no-card DeepSeek fallbacks so a 429 or outage on one host never
stops the character.

## Using it

```python
from adapter.router import Router, CharacterSpec, default_pool

router = Router(default_pool())

# Inspect the plan without making a call:
print(router.plan(CharacterSpec("uzawa-reisa",
    "straightforward, energetic, friendly and honest")))
# {'character': 'uzawa-reisa', 'size': 'small',
#  'model': 'gemma-4-31b-it',
#  'chain': ['groq-small-qwen', 'groq-small-oss', 'heli', 'google-ai-studio']}

# Make a call (pass a key per provider via ProviderSpec, or inject a transport):
resp = router.complete(
    [{"role": "user", "content": "Hey Reisa, how's it going?"}],
    character=CharacterSpec("uzawa-reisa",
        "straightforward, energetic, friendly and honest"))
```

To add real keys, build a `RouterConfig` with `ProviderSpec(key=...)` per
endpoint. To add more providers/models from the catalogs or off-site hosts,
extend `default_pool()`.

## Tests

```sh
cd workbench/projects/kazusa
python3 -m unittest discover -s adapter/tests
```

23 router tests + 14 adapter + 5 server tests + 19 P0/P1 regression tests
+ 4 P2 path tests + 3 contract tests + 6 P3 tests + 6 probe tests + 7 public-view contract tests + 7 owner-gates tests = **94, all offline** (counts verified
2027-01-01; recount with the command above). The router
tests cover: model-size derivation, model-fit (uzawa → small/Gemma, nerd →
big/DeepSeek), chain ordering by headroom, same-size compatible fallbacks,
failover on 429/transport-error, cool-provider deprioritisation, budget
gating, and the default pool (uzawa → Gemma 4 31B, nerd → DeepSeek, all
providers refillable).

## Inherits from the base adapter

- **Non-streaming, idempotent.** A request completes on one provider or falls
  through as a whole — a partially generated tool call is never replayed on
  another credential (no duplicated world mutation).
- **Retry-After-aware.** 429/503 retried per provider, honoring `Retry-After`
  (seconds or HTTP-date), exponential backoff otherwise.
- **Per-provider key isolation.** Each key goes only to its own endpoint.
- **Stdlib-only.** No dependencies; the transport is injectable for hermetic
  tests.
