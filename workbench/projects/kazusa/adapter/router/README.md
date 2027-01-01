# Kazusa multi-provider router (character-fit model selection)

A stdlib-only extension of the provider adapter (`../llm.py`) that implements
the full **pick a provider → pick a model → fallback → loop** workflow the
kazusa character pool needs, drawn from two curated free-LLM catalogs:

- **awesome-freellm-apis** (`freeforall1932-design/awesome-freellm-apis`) —
  243+ free LLM APIs from 20 providers, probed daily.
- **Free-LLM-fork** (`freeforall1932-design/Free-LLM-fork`) — 92 free providers
  / 570+ free models with rate limits, plus a failover router.

## The workflow

```
character traits
      │
      ▼
 derive_thinking()      ── straight/energetic → flash
      │                ── calm/steady      → standard
      │                ── thinking/nerd    → reasoning
      ▼
 pick_model()           ── the model that fits the character's tier
      │
      ▼
 build provider chain    ── providers serving that model (by RPM/RPD headroom)
      │                ── then same-tier compatible fallbacks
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
   model to each endpoint; `ModelSpec.thinking` tags each model with a tier.
3. **Fallback chain** — if the chosen provider is unavailable, rate-limited
   (429/503), or unreachable, the router falls through to the **next provider**
   in the chain. Same-tier compatible models are backups: if no provider serves
   the exact model, a different model in the same thinking tier still answers.
4. **Character-fit "plus workflow"** — `pick_model()` chooses the model that
   fits the character. **Uzawa Reisa** (straightforward, energetic, friendly,
   honest) → **flash** tier → **`deepseek-ai/DeepSeek-V4.1-Flash`** (the named
   preference) or **`openai/gpt-oss-120b`** (a big MoE). A *thinking nerd* →
   **reasoning** tier → `moonshotai/kimi-k3.1-pro`.

## The free provider pool (from the two catalogs)

| Provider | Model served | Tier | Free-tier rate (from catalog) | Why it's here |
|---|---|---|---|---|
| **Groq** | `openai/gpt-oss-120b` | flash | 30 RPM, 1,000 RPD, 8,000 TPM, 200k TPD | fastest inference; big MoE; not restrictive for 1 char |
| **ModelScope** | `deepseek-ai/DeepSeek-V4.1-Flash` | flash | 2,000 RPD | the named DeepSeek Flash preference |
| **Token Harbor** | `deepseek-v4.1-flash:free` | flash | 60 RPM / 1,800/hr | free DeepSeek Flash, generous RPM |
| **AxForge** | `deepseek-v4.1-flash` | flash | 120 RPM/key | very high RPM; DeepSeek Flash |
| **Cloudflare Workers AI** | `@cf/openai/gpt-oss-20b` | standard | 300 RPM text, 10k neurons/day | huge RPM, no card |
| **NVIDIA NIM** | `z-ai/glm-5.3-flash` | standard | ~40 RPM | no card, 1M context |
| **NVIDIA NIM** | `moonshotai/kimi-k3.1-pro` | reasoning | ~40 RPM | a thinking model for nerd characters |

All endpoints are OpenAI-compatible (`/chat/completions`), free, and refill
daily. Keys are passed per-`ProviderSpec` (not stored here); the router sends
each key only to its own provider's address.

## Uzawa Reisa — the pick

```
CharacterSpec("uzawa-reisa", "straightforward, energetic, friendly and honest")
   → derive_thinking  →  flash
   → pick_model       →  deepseek-ai/DeepSeek-V4.1-Flash
   → chain            →  axforge → token-harbor → groq → modelscope
```

DeepSeek-V4.1-Flash is a big MoE flash model: it answers **without heavy
reasoning**, which fits a straightforward, energetic, honest character — no
overthinking, fast, in character. The chain gives four fallbacks so a 429 or
outage on one provider never stops the character.

A contrasting example (the "thinking nerd"):

```
CharacterSpec("nerd", "a thinking nerd, analytical and strategic")
   → reasoning → moonshotai/kimi-k3.1-pro → nvidia-nim
```

## Using it

```python
from adapter.router import Router, CharacterSpec, default_pool

router = Router(default_pool())

# Inspect the plan without making a call:
print(router.plan(CharacterSpec("uzawa-reisa",
    "straightforward, energetic, friendly and honest")))
# {'character': 'uzawa-reisa', 'thinking': 'flash',
#  'model': 'deepseek-ai/DeepSeek-V4.1-Flash',
#  'chain': ['axforge', 'token-harbor', 'groq', 'modelscope']}

# Make a call (pass a key per provider via ProviderSpec, or inject a transport):
resp = router.complete(
    [{"role": "user", "content": "Hey Reisa, how's it going?"}],
    character=CharacterSpec("uzawa-reisa",
        "straightforward, energetic, friendly and honest"))
```

To add real keys, build a `RouterConfig` with `ProviderSpec(key=...)` per
endpoint. To add more providers/models from the catalogs, extend
`default_pool()`.

## Tests

```sh
cd workbench/projects/kazusa
python3 -m unittest discover -s adapter/tests
```

21 router tests + 19 adapter/server tests = **40, all offline**. The router
tests cover: thinking-tier derivation, model-fit (uzawa → flash, nerd →
reasoning), chain ordering by headroom, same-tier compatible fallbacks,
failover on 429/transport-error, cool-provider deprioritisation, budget
gating, and the default pool (uzawa → DeepSeek Flash, all providers refillable).

## Inherits from the base adapter

- **Non-streaming, idempotent.** A request completes on one provider or falls
  through as a whole — a partially generated tool call is never replayed on
  another credential (no duplicated world mutation).
- **Retry-After-aware.** 429/503 retried per provider, honoring `Retry-After`
  (seconds or HTTP-date), exponential backoff otherwise.
- **Per-provider key isolation.** Each key goes only to its own endpoint.
- **Stdlib-only.** No dependencies; the transport is injectable for hermetic
  tests.
