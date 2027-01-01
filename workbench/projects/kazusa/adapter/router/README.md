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

## The free provider pool (from the two catalogs + off-site research)

### Small tier — characters that don't need much thinking

| Provider | Model served | Free-tier rate (from catalog) | Why it's here |
|---|---|---|---|
| **Google AI Studio** | `gemma-4-31b-it` | Varies by model/account; 1M context, no card | canonical home of Gemma 4 31B |
| **Heli** | `google/gemma-4-31b-it:free` | 10 RPM, 100 RPD | refillable free Gemma 4 31B |
| **Groq** | `qwen/qwen3.8-27b` | 30 RPM, 1,000 RPD, 8,000 TPM | fast small model; big fallback headroom |
| **Groq** | `openai/gpt-oss-20b` | 30 RPM, 1,000 RPD, 8,000 TPM | small MoE alternative |

### Big tier — characters that need a thinking step

| Provider | Model served | Free-tier rate (from catalog/off-site) | Why it's here |
|---|---|---|---|
| **ModelScope** | `deepseek-ai/DeepSeek-V4-Pro` | 2,000 RPD, no card | **off-site refillable DeepSeek** — gold site |
| **ModelScope** | `deepseek-ai/DeepSeek-V4.1-Flash` | 2,000 RPD, no card | **off-site refillable DeepSeek** — fast big model |
| **Cloudflare Workers AI** | `@cf/deepseek-ai/deepseek-v4.1-flash` | 300 RPM, 10,000 neurons/day | **off-site refillable DeepSeek** — huge RPM |
| **NVIDIA NIM** | `moonshotai/kimi-k3.1-pro` | ~40 RPM, 1,000 free credits | big thinking model, no card |

All endpoints are OpenAI-compatible (`/chat/completions`), free, and refill
daily. Keys are passed per-`ProviderSpec` (not stored here); the router sends
each key only to its own provider's address.

## Off-site DeepSeek free-key research (refillable, good RPM/TPM)

The official DeepSeek API (`platform.deepseek.com`) has **no free tier** — it's
pay-per-token with a prepaid balance, and it publishes **concurrency** limits
(2,500 for `deepseek-flash`, 500 for `deepseek-v4-pro`), not RPM/TPM. So free,
**refillable** DeepSeek comes from these off-site hosts instead:

- **ModelScope** (Alibaba) — `api-inference.modelscope.cn/v1`. **2,000 RPD**,
  email signup, no card. Serves `deepseek-ai/DeepSeek-V4-Pro` and
  `deepseek-ai/DeepSeek-V4.1-Flash`. Refills daily. **Best refillable DeepSeek
  pick.**
- **Cloudflare Workers AI** — **300 RPM** text, 10,000 neurons/day free.
  Serves `@cf/deepseek-ai/deepseek-v4.1-flash`. Refills daily. Huge RPM.
- **NVIDIA NIM** — 1,000 free inference credits on signup, ~40 RPM, hosts
  DeepSeek V4.1 Flash. No card.
- **SiliconFlow** (`api.siliconflow.cn/v1`) — the **most generous** free-tier
  throughput tracked: **1,000 RPM / 50,000 TPM**, no card. Caveat: DeepSeek
  itself is **paid** there; its free tier is small models (Qwen3-8B, etc.), so
  it's a small-model host, not a DeepSeek host.
- **Chutes.ai** (`llm.chutes.ai/v1`) — free DeepSeek-R1 (671B), no card, but
  EU-blocked and its data policy is unclear. Use with a VPN and caution.

## Uzawa Reisa — the pick

```
CharacterSpec("uzawa-reisa", "straightforward, energetic, friendly and honest")
   → derive_thinking  →  small   (doesn't need much thinking)
   → pick_model       →  gemma-4-31b-it
   → chain            →  groq-small-qwen → groq-small-oss → heli → google-ai-studio
```

Uzawa Reisa is straightforward, energetic, friendly, and honest — she **doesn't
need much thinking** to be embodied, so a **small model** (Gemma 4 31B) is the
right fit: cheap, fast, in character, no thinking-step overhead. The chain
gives four small-model fallbacks so a 429 or outage on one provider never stops
her.

A contrasting example (the thinking nerd):

```
CharacterSpec("nerd", "a thinking nerd, analytical and strategic")
   → big → deepseek-ai/DeepSeek-V4-Pro → cloudflare-deepseek → nvidia-nim-kimi → modelscope
```

A complex character that **needs a thinking step** to be embodied gets a **big
model** (DeepSeek) — enough capacity to reason in character — with refillable
big-model fallbacks.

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

22 router tests + 19 adapter/server tests = **41, all offline**. The router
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
