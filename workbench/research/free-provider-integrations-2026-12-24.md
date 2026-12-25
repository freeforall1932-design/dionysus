# Free API-key provider integrations and limits audit — 2026-12-24

## Scope, revisions, and evidence rules

**Question:** which free API-key provider integrations are actually present in Dionysus and its linked provider projects, what public limits do their official documentation publish, and which limits remain account-specific?

**Repository examined:** `arena/2eb1d9ec-dionysus`, HEAD `641db039aba4f64c396814529d562905b75d1dab` (`641db03`). The local `kazusa/` directory is empty and `.gitmodules` is untracked; no Kazusa tree exists at this HEAD. The pinned Kazusa source was therefore read directly from GitHub rather than inferred from the empty directory.

Four scopes are kept separate:

1. **Current Dionysus checkout:** files under `workbench/projects/` and the dated research already in this checkout.
2. **Pinned Kazusa revision:** `f1yingbanana/kazusa` at `158ef70454b8beaa323fa1bcc02884b465de5d8a`. This is a source inspection of that revision, not a claim about the currently hosted production deployment; the empty local `kazusa/` directory is not evidence about the remote tree.
3. **Linked Odysseus integration repository:** `freeforall1932-design/odysseus-fork-but-api-dev`, `main` at `ec6bcdb02a922215be2469c37ef2ba1f65d36b0e`. Its presets and provider specifications are reference material, not integrations in the current Dionysus runtime.
4. **External catalog:** `freeforall1932-design/awesome-freellm-apis`, `main` at `eb7cfdf7cf11beb67da272fa228a97ce8d3dd03c`. `status.json` was generated 2026-12-13 and claims 23 providers/296 free models; the README uses “296+ free LLM APIs from 23 providers,” so even its units are not consistent. This scope is catalog-only: it supplies candidate names/endpoints, not evidence of a Dionysus integration or an official quota. Its “free,” “unlimited,” RPM, and automatic 429 failover/key-rotation claims (including its Lapwing advertisement) are not adopted or treated as verified quota evidence.

**Safety and method:** no real API key was supplied, requested, read, or used. No real provider credential, user settings JSON, or credential store was read or used. Source files such as `app/settings.py` were inspected statically. No live inference, quota, billing, dashboard, Colab, or other provider API call was made. The final HTTP simulations cleared the process environment before imports and used only explicit fake credentials, synthetic prompts, and patched `urllib.request.urlopen` functions returning canned responses. Public documentation was fetched on 2026-12-24; account-specific quotas were not read.

## Executive findings

- The current checkout has a real Gemini HTTP translation path and an offline mock, but the UI default remains **mock**. The generic Binance-intel client can call any OpenAI-compatible endpoint; it does not contain provider-specific OpenRouter or NVIDIA/NIM configuration. Kobold/Colab is a local-model/tunnel pattern, not a hosted free API-key quota.
- The pinned Kazusa source contains OpenRouter, OpenRP, TypeSafe, and arbitrary user-supplied compatible-provider routes. The inspected Kazusa files do not establish a dedicated NVIDIA/NIM or direct Google/Gemini adapter. OpenClaw's external bundled provider catalog was not executed or fully audited.
- TypeSafe is **not a free fallback**: its official documentation describes prepaid usage and says there are no free or trial credits. OpenRP's website advertises free chats with selected models, but that does not establish an API quota for Kazusa's `/systemone` route.
- Google limits are project/model/tier-specific, not one universal per-key free quota. OpenRouter's documented `:free` variants have separate caps. Mistral Free mode has no API usage. Together and Hugging Face router access also require purchased credits or a paid plan for normal use. These are material corrections to generic “free API” lists.
- The oldest local Colab design should not be treated as an approved always-on fallback. Google's official Colab FAQ says free resources are not guaranteed or unlimited and lists restrictions on web-service/API use outside interactive notebook compute. The notebook's password generation does not resolve those terms or its tunnel/security review.
- Preserve the prior architecture decision: **one authoritative world, local-first inference, and an explicitly owned cloud fallback**. No large-cast/500-agent capacity claim, decentralized-authority design, key pooling/rotation, VPN/IP hopping, or quota/detection evasion is validated or approved here.

## Integration inventory

### Current Dionysus checkout

In the table below, `...` means `workbench/projects/foreign-dub-foundation/prototype/`.

| Project / file | What is actually implemented | Configuration and credential handling | Audit status |
|---|---|---|---|
| `workbench/projects/foreign-dub-foundation/prototype/app/providers/gemini_stub.py` | Native Google `generateContent` HTTP call to `{GEMINI_API_BASE}/models/{model}:generateContent?key=...`; injectable transport for tests; 429 becomes a `ProviderError` | `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_API_BASE`; default model `gemini-2.5-flash`; key is placed in the URL query string | Live path exists in source. The default model is deprecated/routed according to current Google documentation; do not rely on the alias without an explicit migration decision. |
| `.../app/providers/mock.py` | Deterministic offline pseudo-translation | No key and no network | Default UI provider; useful for offline tests. |
| `.../app/settings.py`, `.../app/ui/settings_dialog.py` | Local settings and provider/key dialog | `AppSettings.provider` defaults to `mock`; key field has `repr=False`; saves to `~/.foreign-dub-foundation/settings.json` with attempted mode `0600` | User settings JSON was not read. The dialog still says “M0 gate,” while the provider module contains the live HTTP implementation; documentation/UI drift should be reconciled separately. |
| `.../app/assistant.py`, `.../app/providers/__init__.py`, `.../app/providers/base.py` | Translation provider selection; offline command handling; abstract transcription/speech/live interfaces | Only `mock` and `gemini` translation implementations are present; unknown names fall back to mock | Transcription, speech synthesis, and live translation are later-milestone abstractions, not additional cloud integrations. Free-form assistant chat remains offline/gated in the inspected code. |
| `workbench/projects/binance-intel/bintel/llm.py` | Generic OpenAI-compatible `POST {base}/chat/completions`; optional Bearer token; sends compact processed metrics, not raw data dumps | `BINTEL_LLM_BASE_URL`, `BINTEL_LLM_MODEL`, `BINTEL_LLM_API_KEY` | No provider-specific OpenRouter, NVIDIA/NIM, Groq, or other hosted preset was found locally. It is an adapter pattern, not a quota router. |
| `workbench/projects/kobold-cli/kobold-cli.ipynb`, `README.md`, `COLAB_NOTEBOOK_DISSECTION_2026-10-18.md` | Adapted KoboldCpp notebook that downloads a model/binary and can expose an OpenAI-compatible tunnel; generated password support | `KCPP_PASSWORD`, `KCPP_ADMINPASSWORD`; remote tunnel and optional LocalTunnel fallback; latest unpinned binary/model downloads | No real Colab run, GPU allocation, tunnel reachability, or live model test was performed. This is local inference behind a tunnel, not evidence of a hosted free API quota. See the Colab warning below. |
Other local credential/configuration names found in `binance-intel` are data-plane settings, not LLM-provider integrations: `BINANCE_API_KEY` (read-only Binance `X-MBX-APIKEY` header for selected equity endpoints), `BINTEL_HOST_{SPOT,FAPI,WWW,WEB3,DQUERY,SEC,SECDATA}` host overrides, and `BINTEL_SEC_USER_AGENT` for SEC EDGAR. No real values for these were read or used.

The foreign-dub `live.py`, `s2st.py`, and `media.py` files contain mock ASR/TTS/live-session scaffolds and planned Gemini Live/Transcribe/TTS names; those planned names are not additional live cloud integrations. The actual translation provider registry only constructs `mock` or `gemini`.

### Pinned Kazusa integration inventory (separate revision)

The inspected paths are under `apps/kazusa/plugins/kazusa/src/`. `models/config.ts` prefers `openrp` then `openrouter`; `decisions/jev.ts` has OpenRouter, TypeSafe, OpenRP, and custom `/systemone` routes; `providers/custom.ts` discovers arbitrary compatible endpoints; `providers/keys.ts` uses OpenClaw auth profiles. Provider IDs and user-supplied addresses/keys are configuration, not Dionysus environment variables. OpenRouter/OpenRP/TypeSafe are concrete pinned-source integration points. No dedicated NVIDIA/NIM adapter was confirmed in the inspected files; this is not a proof that every external OpenClaw plugin lacks one.

File/config details:

- `models/config.ts` prefers `openrp` then `openrouter` for provider selection and also lists preferred model names for chat, console, decision, embedding, and picture roles.
- `decisions/jev.ts` defines OpenRouter `jev-latest`, TypeSafe `jev-latest`, and OpenRP `typesafe/jev-1.14.0` routes to `/systemone`, followed by user-supplied compatible endpoints.
- `providers/custom.ts` discovers arbitrary compatible endpoints and binds a saved key to the exact saved address; `providers/keys.ts` stores credentials as OpenClaw auth profiles named `<provider>:manual` in the shared OpenClaw store (`.state/state/openclaw.sqlite`). The inspected files do not introduce a separate `GEMINI_API_KEY` or `OPENROUTER_API_KEY` environment-variable convention.
- `providers/catalog.test.ts`, `providers/http.ts`, and the provider UI/settings files were present in the pinned tree. A prior contents request for `providers/catalog.ts` returned 404; the current tree query lists `catalog.test.ts` but not `catalog.ts`. That 404 is not evidence that provider support is absent.

### External Odysseus presets (reference only)

At `ec6bcdb02a922215be2469c37ef2ba1f65d36b0e`, `src/provider_presets.py` defines these preset IDs:

`openrouter`, `chatboxai`, `google`, `openai`, `anthropic`, `groq`, `mistral`, `deepseek`, `together`, `cerebras`, `nvidia`, `xai`, `huggingface`, `ollama`, `lmstudio`, and `custom`.

The hosted presets include OpenRouter, Google Gemini, OpenAI, Anthropic, Groq, Mistral, DeepSeek, Together AI, Cerebras, NVIDIA NIM, xAI, and Hugging Face. `ollama` and `lmstudio` are local endpoints; `custom` accepts an arbitrary compatible URL. Cloudflare Workers AI appears in Odysseus provider specifications and the external catalog, but is not one of these 16 preset IDs and no current Dionysus integration was confirmed.

The same external revision contains `src/key_pool.py` and `docs/KEY_POOL.md`. Those files document downstream key-pool/rotation behavior. They are not part of this audit's approved design and were not executed.

**Odysseus configuration/credential details:** the inspected hosted presets use fixed base URLs and request-body fields `provider`, `api_key`, and `base_url`; `routes/provider_routes.py` saves the selected endpoint/key through the existing model-endpoint route. They do not define a set of hosted-provider environment variables in `provider_presets.py`. Local discovery additionally reads `OLLAMA_BASE_URL`, `OLLAMA_URL`, `LM_STUDIO_URL`, and `LLM_HOSTS` in `src/model_discovery.py`; `src/key_pool.py` reads `ODYSSEUS_KEY_POOL_DISABLED`, and `routes/model_routes.py` reads `MODELENDPOINT_BLOCK_PRIVATE_IPS`. Other provider/client settings found in the pinned source include `OPENAI_API_KEY` (`src/constants.py`), `LLM_HOST`, `ODYSSEUS_LOCAL_MODEL_GATE`, `LLM_CONNECT_TIMEOUT`, `ODYSSEUS_FIRST_TOKEN_TIMEOUT`, `ODYSSEUS_MISTRAL_REASONING_EFFORT`, `ODYSSEUS_DEEPSEEK_REASONING_EFFORT`, and `ODYSSEUS_DEBUG_LLM_SHAPE`. `LOCALHOST_BYPASS` is an authentication-related switch in `src/auth_helpers.py`; it was not used. These are Odysseus-only settings, not variables wired into the current Dionysus checkout.

### Catalog-only provider inventory

The catalog's `status.json` contains these 23 entries: NVIDIA NIM, ModelScope, Cloudflare Workers AI, OpenRouter, OpenCode Zen, Kilo Code, Google Gemini, LLM7.io, Mistral AI, Cohere, Groq, OVHcloud AI Endpoints, Agnes AI, Aion Labs, Gonka Broker, Z AI (Zhipu AI), Perch AI, Chutes.ai, Glhf.chat, Grok (xAI), SiliconFlow, Ollama Cloud, and Cline.

Only entries with a concrete local file, pinned Kazusa route, or Odysseus preset/spec are treated as integration candidates above. The remaining catalog-only names—ModelScope, OpenCode Zen, Kilo Code, LLM7.io, Cohere, OVHcloud AI Endpoints, Agnes AI, Aion Labs, Gonka Broker, Z AI, Perch AI, Chutes.ai, Glhf.chat, SiliconFlow, and Cline—have **no confirmed integration in the current Dionysus checkout** and their numerical free quotas were not established in this pass. This is an evidence boundary, not a claim that those providers are paid or unavailable. The catalog's per-provider counts and taglines are not copied into the official-limit matrix.

The catalog README's copy/paste examples name client-specific variables `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`, and `ANTHROPIC_API_KEY` (the example says the last must be empty). Its Lapwing advertisement uses a local `127.0.0.1:8399` gateway and automatic 429 failover. These are third-party configuration examples, not variables consumed by Dionysus or evidence of a working integration; none was executed.

## Public limits versus account-specific quotas

**Reading the matrix:** “documented” means a public official rule was fetched. “Account check” means the authoritative value requires the owner's real account/project/org and was not queried. “Not established” means this audit did not find enough current official evidence to state a numerical free quota; it does not mean the provider is free or paid.

| Provider / route | Public documentation found on 2026-12-24 | Account-specific check and scope |
|---|---|---|
| **Google / Gemini** (local `gemini_stub.py`) | Google says rate limits are **per project, not per API key**, vary by model/tier, and actual capacity may vary; daily limits reset at midnight Pacific. The models page says `gemini-2.5-flash` is deprecated, is no longer selectable, and automatically routes to `gemini-3.5-flash-lite`; some 2.5 models are restricted to users who previously used them. The pricing page lists free input/output for several models, including `gemini-3.5-flash-lite` (paid standard rates shown as $0.30 input/$2.50 output per million tokens when fetched), and says Free-tier content may be used to improve Google products; Paid-tier content is not used for that purpose. Sources: [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits), [models](https://ai.google.dev/gemini-api/docs/models), [pricing](https://ai.google.dev/gemini-api/docs/pricing). | No universal interactive RPM/TPM/RPD was established for the local default or its replacement. The rate-limits page gives a 10,000,000 batch-enqueued-token value for Gemini 3.5 Flash-Lite on Tier 1, but that is a batch queue limit, not a free interactive quota; the project's AI Studio model/tier limits are authoritative. The existing public/YouTube-only privacy policy remains in force; free-tier data use is not permission to send private media. No account quota was read. |
| **OpenRouter** (local generic client possible; pinned Kazusa route; Odysseus preset) | For model IDs ending in `:free`: **20 RPM**; **50 RPD** below 10 all-time purchased credits, or **1,000 RPD** at 10 or more. The documentation grants the higher ceiling starting at 9 credits to absorb rounding/top-up fees. It explicitly says additional accounts or API keys do not affect rate limits because capacity is governed globally. Credit/budget and provider-side limits are separate. Sources: [limits](https://openrouter.ai/docs/api_reference/limits), [key metadata](https://openrouter.ai/docs/api_reference/limits#checking-your-limits). | `GET /api/v1/key` exposes key-scoped usage, per-key limits/budgets, and `free_model_daily_requests`; it does **not** return total account credit balance. `GET /api/v1/credits` requires the appropriate management/admin key. The exact route, account tier, BYOK exemptions, and remaining counters were not queried. |
| **NVIDIA hosted NIM API** (Odysseus preset; catalog only locally) | NVIDIA's hosted `build.nvidia.com` FAQ says models are free to prototype, with **up to 40 RPM for most models** and no per-token billing; the personal limit appears in the dashboard. The NIM product FAQ says Developer Program access is for prototyping/research/development/testing; downloadable NIMs permit self-hosted experimentation on up to 16 GPUs. Production, including serving real end-users, requires an NVIDIA AI Enterprise license. Sources: [hosted FAQ](https://build.nvidia.com/api/runtime/content/help-center-faq.yaml), [NIM product FAQ](https://docs.api.nvidia.com/nim/docs/product), [hosted LLM API](https://docs.api.nvidia.com/nim/reference/llm-apis). | Hosted per-model/personal limits and self-hosted hardware/licensing are different. No personal dashboard limit, model availability, or production entitlement was read. |
| **Groq** (Odysseus preset; catalog only locally) | Limits apply at **organization level**, not individual users; exact current limits are in account settings. The official page's high-level table lists `openai/gpt-oss-120b` and `openai/gpt-oss-20b` at **10 RPM, 100 RPD, 8K TPM, 200K TPD**, while explicitly warning that the table has exceptions and describing base Developer-plan limits. Sources: [rate limits](https://console.groq.com/docs/rate-limits). | Do not turn those table examples into a universal free-tier guarantee. The organization's exact model limits, plan, and response headers were not queried. |
| **Cloudflare Workers AI** (Odysseus spec/catalog only locally) | Default text generation is **300 RPM** unless the model requires the Workers Paid plan. Paid models have per-account/per-model limits of **20 RPM** with standard Workers AI billing or **50 RPM** with prepaid AI Gateway credits. The free allocation is **10,000 Neurons/day**, resetting at **00:00 UTC**; consumption is model-specific and some models require paid billing. Sources: [limits](https://developers.cloudflare.com/workers-ai/platform/limits/), [pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/). | Account balance, model eligibility, neuron use, and paid-plan state were not read. A 300 RPM default is not a promise of free capacity for every model. |
| **Mistral** (Odysseus preset; catalog only locally) | Official usage/rate-limit documentation says Free mode includes a monthly allowance for Vibe and Studio but **no API usage**. API requests with keys fail with **HTTP 402, code 2314**, until pay-as-you-go with prepaid credits or a Pro, Max, or Team plan with API usage is enabled. Organization/model limits are shown in the Admin Panel. Source: [usage and rate limits](https://docs.mistral.ai/admin/billing-usage/usage-limits). | No free API quota exists in Free mode according to this documentation. Account plan and exact model limits were not queried. This supersedes older secondary/catalog claims of free Mistral API models. |
| **TypeSafe / Jev** (pinned Kazusa direct route) | Official models documentation lists Jev input-token pricing and output tokens as free of charge, but TypeSafe's help center says there are **no free or trial credits**; prepaid credits are used and a depleted balance returns 402. The help center states starting values of **100k tokens/second and 80 requests/second**; current organization limits are in the developer console. Rate limits are measured in tokens/second and requests/second, with 429 responses requiring backoff. Default Jev context is 64k tokens per request and 32k per question. The standard price is $0.042 per million input tokens (50% introductory discount for Jev 1.16 through 2026-12-31 UTC, then $0.042 from 2027-01-01); output tokens are free. Sources: [models](https://docs.typesafe.ai/models), [errors](https://docs.typesafe.ai/api/errors), [pricing help](https://help.typesafe.ai/articles/5187202169-how-much-does-jev-cost). | TypeSafe is not a free fallback. The pinned Kazusa `jev-latest` alias can move; the response's versioned model ID should be logged and the exact account limits checked before use. No account quota was read. |
| **OpenRP** (pinned Kazusa route) | OpenRP's official homepage advertises a **$0/month Free** plan with “Unlimited characters” and “Unlimited messages with our free AI models,” and says to purchase credits for advanced models. Sources: [OpenRP](https://openrp.ai/). No official API rate-limit page for Kazusa's `https://openrp.ai/api/v1/systemone` route was established in this audit. | The website claim is not an API quota. The exact route, model availability, and account limits remain **not established**; do not use it as a validated free fallback without owner review and documentation. |
| **Ollama local / Ollama Cloud** (Odysseus local preset and catalog) | Local Ollama inference has no hosted API quota; capacity is hardware/model dependent. Ollama Cloud direct API requires an account/API key. The pricing page advertises a **$0 Pay as you go** tier with **3 concurrent requests**, pay-per-token cloud models, and usage credits; Pro includes **$60/month** of usage credits and 3 concurrent requests, Max **$300/month** and 10, and Team **$1,000/month** shared with 10. It says local models are always unlimited on your own hardware. Sources: [cloud API](https://docs.ollama.com/cloud/api), [usage](https://docs.ollama.com/cloud/usage), [pricing](https://ollama.com/pricing). | No universal free cloud-model token allowance was established. The account's included/purchased balance, model eligibility, and plan were not queried. Concurrency is a queue limit, not a guarantee of free inference capacity; local inference remains the preferred fallback when hardware permits. |
| **OpenAI** (Odysseus preset only locally) | Official rate limits apply to organizations and projects and vary by model/tier. The current usage-tier table lists a Free tier for allowed geographies with a **$100/month approved usage limit**; this is not a universal per-key RPM/TPM allowance or a promise of $100 of free inference. Current model limits are in the organization console. Source: [rate limits](https://developers.openai.com/api/docs/guides/rate-limits). | Exact organization/project/model limits and model access were not queried. |
| **Anthropic** (Odysseus preset only locally) | Limits are organization/tier based and current values are in the Claude Console; new organizations may start with lower Evaluation-tier limits. Spend caps and rate limits are separate. Source: [rate limits](https://platform.claude.com/docs/en/api/rate-limits). | No universal free inference quota was established; account tier and model limits were not queried. |
| **Together AI** (Odysseus preset only locally) | Serverless inference is best-effort and can return 429/503 under high demand; there is no fixed universal RPM in the fetched page. A new organization on the Limited tier cannot run inference until its first credit purchase of at least **$15**; billing and quotas are organization-level. Sources: [rate limits](https://docs.together.ai/docs/serverless/rate-limits), [billing](https://docs.together.ai/docs/administration/billing). | No free-tier inference allowance was established. Account credits, model access, and current limits were not queried. |
| **xAI / Grok** (Odysseus preset only locally) | Each team has per-model RPS and TPM limits; tiers are based on cumulative API spend since 2026-01-01, with Tier 0 at $0 by default. Current personalized limits are in the Grok Console. Source: [rate limits](https://docs.grok.com/developers/rate-limits). | Tier 0 does not by itself prove that a particular model is free or available. Exact model/team limits were not queried. |
| **Hugging Face Inference Providers** (Odysseus preset only locally) | Free users have no included monthly inference credits and must purchase credits or upgrade to PRO; PRO includes $2/month and Team/Enterprise includes $2 per seat, with pay-as-you-go beyond included credits. Source: [pricing and billing](https://huggingface.co/docs/inference-providers/pricing). | No permanent free router quota was established. The router can select/fail over providers, but that does not eliminate the underlying provider's account or model limits. |
| **DeepSeek, Cerebras, Chatbox AI, LM Studio, custom compatible endpoints** | These appear as Odysseus presets, but this audit did not establish a current official numerical free quota for each. LM Studio and local/custom inference are hardware/endpoint dependent rather than a hosted free API allowance. | Marked **not established** rather than assigning numbers. Any custom endpoint's own authentication, terms, and limits apply. |

### Google key/model configuration findings

- Google's current [API-key documentation](https://ai.google.dev/gemini-api/docs/api-key) says new AI Studio keys are authorization keys by default, unrestricted standard keys are rejected, and newly created authorization keys can take up to one minute to activate. The local provider reads only `GEMINI_API_KEY`; although Google client libraries also recognize `GOOGLE_API_KEY`, this code does not read that alternate variable.
- Google's [API reference](https://ai.google.dev/api) requires the `x-goog-api-key` header for REST requests. The local implementation instead appends `?key=...`; the mocked test verified construction only, not live authentication.
- The model default and the planned Live/Transcribe/TTS names in foreign-dub documentation are migration/configuration risks, not evidence of working cloud ASR, speech, or live translation. Those paths remain mock/scaffold in the inspected source.

## Mocked validation performed

The following checks were run locally on 2026-12-24 (the final simulation rerun cleared the environment):

- A patched-HTTP Gemini simulation exercised the real URL/body construction with a fake key and synthetic subtitle cues, then returned a canned two-line response: **PASS; no network**.
- The offline mock provider processed synthetic input without a key or network: **PASS**.
- The Binance generic client was called with fake `BINTEL_LLM_*` values and a patched HTTP function returning a canned chat response: **PASS; no network**.
- A build-only Binance data-client check used a fake `BINANCE_API_KEY` and verified the `X-MBX-APIKEY` header without making a request: **PASS; no network**.
- `python3 -m unittest -v workbench/projects/foreign-dub-foundation/prototype/tests/test_gemini_provider.py`: **5 tests passed**.

Abbreviated mocked-only pattern (the executed checks used canned response objects and synthetic cues):

```python
# Run with binance-intel on sys.path. Explicit fake values only.
import json
import os
from unittest.mock import patch
from bintel.llm import ask
from bintel.http import Client

class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return self.payload

def fake_urlopen(req, timeout):
    assert req.full_url == "https://mock.invalid/v1/chat/completions"
    return FakeResponse({"choices": [{"message": {"content": "synthetic answer"}}]})

with patch.dict(os.environ, {
    "BINTEL_LLM_BASE_URL": "https://mock.invalid/v1",
    "BINTEL_LLM_MODEL": "mock-model",
    "BINTEL_LLM_API_KEY": "MOCK-BINTEL-NOT-A-REAL-KEY",
}, clear=True):
    with patch("urllib.request.urlopen", fake_urlopen):
        answer = ask("synthetic question", [{"value": 1.0}])
    assert answer == "synthetic answer"

# Build-only check; no HTTP request is made.
with patch.dict(os.environ, {"BINANCE_API_KEY": "MOCK-BINANCE-NOT-A-REAL-KEY"}, clear=True):
    headers = Client().build("equity.quote", params={"symbol": "SYNTHETIC"})[2]
    assert headers["X-MBX-APIKEY"] == "MOCK-BINANCE-NOT-A-REAL-KEY"
```

For Gemini, the injectable transport provides a smaller offline example (with the foreign-dub prototype on `sys.path`):

```python
from app.cues import Cue
from app.providers import TranslationRequest
from app.providers.gemini_stub import GeminiTranslationProvider

def fake_transport(model, payload):
    assert model == "gemini-3.5-flash-lite"
    assert "synthetic line" in payload["prompt"]
    return {"candidates": [{"content": {"parts": [{"text": "Hello 0"}]}}]}

provider = GeminiTranslationProvider(
    api_key="MOCK-GEMINI-NOT-A-REAL-KEY",
    model="gemini-3.5-flash-lite",
    transport=fake_transport,
)
result = provider.translate(TranslationRequest(cues=[
    Cue(id="1", start=0.0, end=1.0, source_text="synthetic line"),
]))
assert result.translated == ["Hello 0"]
```

The executed HTTP-level Gemini check additionally patched `urlopen` and verified the fake key was present only in the constructed request; it returned a two-line canned `generateContent` response and made no network call.

These are focused offline checks, not live provider acceptance, a full repository test run, or validation of account quotas. No secret value was printed.

## Colab/Kobold terms and security caution

The local notebook's generated `KCPP_PASSWORD`/`KCPP_ADMINPASSWORD` defaults protect text endpoints when configured, but they do not make a public tunnel an approved quota mechanism. KoboldCpp's official security documentation says a remote tunnel should have a password, and that some endpoints (including image generation) are not password-protected. Google Colab's official FAQ says free resources are not guaranteed or unlimited and lists disallowed activities including web-service offerings unrelated to interactive compute and bypassing the notebook UI to interact primarily through a web UI on free managed runtimes. Sources: [KoboldCpp passwords/security](https://koboldcpp.net/docs/api/passwords-and-security/), [Colab FAQ](https://research.google.com/colaboratory/faq.html).

Therefore this audit does **not** approve the notebook's always-on public API tunnel as a free fallback. The prior W-021/Q14 terms question remains open; a real Colab run and a terms/security review are required before relying on it. No such run was performed.

## Required next actions and guardrails

1. **Model migration decision:** the owner should choose an explicitly supported Gemini model and update the local default and stale M0 documentation/UI in a separate reviewed change. Do not silently depend on `gemini-2.5-flash` automatic routing.
2. **Credential-handling hardening:** `gemini_stub.py` currently puts the key in the URL query string. A reviewed hardening change should use Google's `x-goog-api-key` header instead, reducing the chance of key leakage through URL logs; this was not live-tested here.
3. **Account verification before any live fallback:** the owner must inspect the exact provider/model/project/org dashboard using their own credentials. This audit did not read those values. Record the model ID, plan/tier, reset window, remaining quota, and billing state before scheduling work.
4. **Do not adopt the external key-pool/rotation design:** no key pooling, rotation, account clustering, VPN/IP hopping, or quota/detection evasion. Honor `Retry-After`, use bounded backoff, keep routes sticky where needed, and do not replay partially generated tool calls on another credential.
5. **Kazusa fallback:** keep one authoritative world and local-first inference. An owned cloud fallback must be explicitly selected and validated; TypeSafe is not free, OpenRP's API quota is unverified, and no NVIDIA/NIM or direct Google adapter was confirmed in the inspected Kazusa files.
6. **Deferred claims:** no 350-character + 150-NPC, 500-agent, BTC-like decentralized-authority, hardware-capacity, or live concurrency claim is made. Those require separate measurement and validation.

## Sources and provenance

Official documentation fetched on 2026-12-24:

- Google Gemini: [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits), [models](https://ai.google.dev/gemini-api/docs/models), [pricing](https://ai.google.dev/gemini-api/docs/pricing), [API keys](https://ai.google.dev/gemini-api/docs/api-key), [API reference](https://ai.google.dev/api).
- OpenRouter: [limits and key metadata](https://openrouter.ai/docs/api_reference/limits).
- NVIDIA: [hosted FAQ](https://build.nvidia.com/api/runtime/content/help-center-faq.yaml), [NIM product FAQ](https://docs.api.nvidia.com/nim/docs/product), [LLM APIs](https://docs.api.nvidia.com/nim/reference/llm-apis).
- Groq: [rate limits](https://console.groq.com/docs/rate-limits).
- Cloudflare: [Workers AI limits](https://developers.cloudflare.com/workers-ai/platform/limits/), [pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/).
- Mistral: [usage and rate limits](https://docs.mistral.ai/admin/billing-usage/usage-limits).
- TypeSafe: [models](https://docs.typesafe.ai/models), [errors](https://docs.typesafe.ai/api/errors), [Jev pricing help](https://help.typesafe.ai/articles/5187202169-how-much-does-jev-cost).
- OpenRP: [homepage](https://openrp.ai/).
- Ollama: [cloud API](https://docs.ollama.com/cloud/api), [cloud usage](https://docs.ollama.com/cloud/usage), [pricing](https://ollama.com/pricing).
- OpenAI: [rate limits](https://developers.openai.com/api/docs/guides/rate-limits).
- Anthropic: [rate limits](https://platform.claude.com/docs/en/api/rate-limits).
- Together AI: [rate limits](https://docs.together.ai/docs/serverless/rate-limits), [billing](https://docs.together.ai/docs/administration/billing).
- xAI/Grok: [rate limits](https://docs.grok.com/developers/rate-limits).
- Hugging Face: [Inference Providers pricing](https://huggingface.co/docs/inference-providers/pricing).
- Colab: [FAQ](https://research.google.com/colaboratory/faq.html).
- KoboldCpp: [passwords and security](https://koboldcpp.net/docs/api/passwords-and-security/).

Source-code provenance:

- Dionysus HEAD: `641db039aba4f64c396814529d562905b75d1dab`.
- Odysseus `main`: `ec6bcdb02a922215be2469c37ef2ba1f65d36b0e` — [repository](https://github.com/freeforall1932-design/odysseus-fork-but-api-dev).
- Kazusa pinned revision: `158ef70454b8beaa323fa1bcc02884b465de5d8a` — [repository](https://github.com/f1yingbanana/kazusa).
- Catalog `main`: `eb7cfdf7cf11beb67da272fa228a97ce8d3dd03c` — [repository](https://github.com/freeforall1932-design/awesome-freellm-apis); catalog claims were not used as quota proof.

**Not verifiable here:** real account/project/org quotas, live model availability and pricing at call time, the hosted Kazusa production revision/settings, actual Colab GPU/tunnel behavior, local hardware/model capacity, and 500-agent or decentralized-world feasibility.
