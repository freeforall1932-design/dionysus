# Kazusa provider adapter

A thin, **stdlib-only** OpenAI-compatible provider adapter that sits between
Kazusa's custom-provider layer and the actual model endpoints. It implements
plan step 3 ("a thin provider adapter and, only if needed, an explicitly owned
cloud fallback with mocked failure and 429 tests") and closes the
multi-provider pacing gap the harness check identified: the upstream brain-slot
gate limits *how many* characters think at once, but has no per-provider rate
handling, no token budgets, and no fallback. This adapter adds those.

Kazusa's custom-provider layer stores an OpenAI-compatible **address + key** and
calls `/v1/models` + `/v1/chat/completions` directly
(`apps/kazusa/plugins/kazusa/src/providers/custom.ts`). Point a custom
provider's address at this server and Kazusa sees a normal OpenAI-compatible
endpoint.

## What it does

- **Local-first, owned cloud fallback.** One local provider (Ollama / LM Studio
  / KoboldCpp / any OpenAI-compatible endpoint) is tried first; one explicitly
  owned cloud provider is used only when local is unreachable or a policy
  selects it. No credential pooling, account clustering, or quota evasion.
- **Explicit timeouts and token budgets.** A request timeout bounds every call;
  `max_input_tokens` gates the prompt before it is sent (a rough estimate — the
  provider enforces the true count); `max_output_tokens` caps the reply.
- **Retry-After-aware retries.** 429/503 responses are retried on the same
  provider, honoring `Retry-After` (seconds or HTTP-date), falling back to
  exponential backoff when absent. Other 4xx/5xx fall through to the cloud.
- **Sticky fallback.** Once a session falls back to the cloud, it stays on the
  cloud — no oscillation.
- **Idempotent retries.** Non-streaming by design: the full response is
  returned only after a provider completes, so a request is completed on one
  provider or retried/fell back as a whole. A partially generated tool call is
  never replayed on another credential (which would duplicate a world mutation).

## Files

- `config.py` — `AdapterConfig` / `Provider`, loaded from the environment.
- `llm.py` — `ProviderAdapter`, the local-first client with fallback/budget/
  retry logic. The transport is injectable so the paths are tested with no
  network.
- `router.py` — the **multi-provider router** with character-fit model
  selection (free, refillable provider pool, per-provider models, a failover
  chain on 429/503/unavailable, and a "plus workflow" that picks the model
  that fits a character's thinking tier). See [`router/README.md`](router/README.md).
- `server.py` — the HTTP server exposing `/v1/models` and `/v1/chat/completions`.
- `tests/` — hermetic tests for the client, the router, and the HTTP layer.

## Run the server

```sh
export KAZUSA_LLM_LOCAL_BASE_URL=http://localhost:11434/v1   # Ollama
export KAZUSA_LLM_LOCAL_MODEL=qwen2.5:7b
# Optional owned cloud fallback:
export KAZUSA_LLM_CLOUD_BASE_URL=https://your-gateway/v1
export KAZUSA_LLM_CLOUD_API_KEY=...
export KAZUSA_LLM_CLOUD_MODEL=gemini-...

python3 -m workbench.projects.kazusa.adapter.server --port 8787
```

Then add a custom provider in Kazusa pointing its **address** at
`http://127.0.0.1:8787/v1` with the model name above. The session id can be
passed via the `X-Kazusa-Session` header so fallback stickiness is per
character/session.

## Configuration

| Env var | Default | Meaning |
|---|---|---|
| `KAZUSA_LLM_LOCAL_BASE_URL` | — (required) | Local OpenAI-compatible base URL |
| `KAZUSA_LLM_LOCAL_API_KEY` | — | Local bearer key (if any) |
| `KAZUSA_LLM_LOCAL_MODEL` | `default` | Local model name |
| `KAZUSA_LLM_CLOUD_BASE_URL` | — | Owned cloud fallback base URL |
| `KAZUSA_LLM_CLOUD_API_KEY` | — | Cloud bearer key |
| `KAZUSA_LLM_CLOUD_MODEL` | `default` | Cloud model name |
| `KAZUSA_LLM_TIMEOUT` | `60` | Per-call timeout (seconds) |
| `KAZUSA_LLM_MAX_INPUT_TOKENS` | `8192` | Input token budget (gating) |
| `KAZUSA_LLM_MAX_OUTPUT_TOKENS` | `2048` | Output token cap |
| `KAZUSA_LLM_MAX_RETRIES` | `2` | Extra attempts on 429/503 |
| `KAZUSA_LLM_MAX_RETRY_AFTER` | `30` | Cap on a single Retry-After wait |
| `KAZUSA_LLM_CLOUD_FALLBACK` | `1` | `0` disables cloud fallback |

## Tests

```sh
cd workbench/projects/kazusa
python3 -m unittest discover -s adapter/tests
```

14 adapter + 5 server tests, 23 router tests, 19 P0/P1 regression tests,
4 P2 path tests, 3 contract tests, 6 P3 tests, 6 probe tests, 7 public-view contract tests, 7 owner-gates tests = **94 tests, all offline** (counts
verified 2027-01-01; recount with the command above). The
adapter tests cover: local success with no cloud call, transport failure →
cloud fallback, 429 with `Retry-After` (retry then fallback), 503 backoff,
input/output budget gating, sticky routing, credential isolation (local key
never sent to cloud), idempotent retry (identical full body, no partial
replay), and the HTTP routes (`/v1/models`, `/v1/chat/completions`,
400/404/502). The router tests cover character→thinking derivation,
model-fit (uzawa → flash, nerd → reasoning), chain ordering by headroom,
same-tier compatible fallbacks, failover on 429/transport-error, cool-provider
deprioritisation, budget gating, and the default free pool.

## Deliberate non-goals

- **Streaming.** Non-streaming is what makes the idempotency guarantee hold;
  streaming would re-open the partial-replay problem the plan forbids.
- **Credential pools / evasion.** One local + one owned cloud, explicit.
- **Cross-process coordination.** The brain-slot gate stays in Kazusa; this
  adapter is per-process. A shared limiter (e.g. Redis-backed) is a scale
  follow-up, not needed for the small-cast prototype.

## Status

Implemented and unit-tested. Not wired into a live Kazusa world and no real
provider call has been made — that is the next step after the exact locked
runtime is available (see the parent `README.md`).
