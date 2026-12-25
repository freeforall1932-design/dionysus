# Hard constraints and rejected paths

Extracted from the consolidated handoff report (section 0, section 3 and section 4) so
the rules that travel with the other two drop-ins are in one place, and so a rejected
path is not re-proposed by a later session.

**Source:** `Consolidated Agent Handoff Report (v2).md`, Google Drive file
`1XCHuGF5dq-SU___E4VxFzjRKQx4DngcK`, 13,360 bytes. The report itself is the sibling
file `cloud-video-llm-gateway-handoff-2026-12-25.md` in the parent folder.

**Date:** 2026-12-25 · **Status:** the rules below are the owner's decisions, not
suggestions. The vendor facts they cite are dated — see `REFERENCES.md`.

---

## 1. Hard constraints

```yaml
constraints:
  video_compute: cloud_only          # offline/local laptop GPU routing explicitly excluded
  accounts: 2                        # personal + business, must avoid cross-account ban risk
  workloads:
    - customer_service_backend       # single-server production API traffic
    - world_simulation_side_project  # 300 characters + 100 NPCs = 400 entities
  primary_risk_priority: prevent_account_ban_and_loss_of_prepaid_balance_or_data
```

Read plainly:

- **Video compute is cloud-only.** Routing encodes through the local RTX 3050 Ti
  Mobile is excluded by owner requirement, not by capability.
- **Two accounts, kept separate.** One personal, one business. The risk being managed
  is an account ban and the loss of prepaid balance or data, not throughput.
- **Two workloads.** The customer-service backend is production traffic on a single
  server; the world simulation is a side project with 300 characters and 100 NPCs
  (400 entities total).

## 2. Rejected architectures — do not re-propose

| Rejected option | Why |
|---|---|
| Local/offline GPU encoding (RTX 3050 Ti Mobile) | Excluded by owner requirement for strictly cloud-based encoding |
| Pairing Oracle Cloud CPU or GitHub Actions CPU with Google Colab GPU | Colab already bundles its own CPU/RAM; splitting raw/intermediate video buffers across providers causes severe network bottlenecks; free Colab prohibits SSH, tunnels and distributed workers |
| GitHub Actions Free hosted runners for standalone video encoding | No GPU (`*_nvenc` unavailable), 2 vCPU Linux x64 (~2,000 min / $12 credit on private repos; public free), 500 MB artifact cap; unrelated standalone workloads violate policy |
| Oracle Cloud VPS configured as a VPN/rotating-IP proxy for multi-key evasion or personal logins | Datacenter ASN proxy/VPN endpoints resemble bot/evasion traffic; anti-circumvention tracks projects/billing/cards/usage patterns, not IP alone |
| Free Kaggle Notebooks for commercial business video workloads | Kaggle Terms of Use (22 June 2025) restrict free notebooks to internal, personal, non-commercial use |

## 3. Where each constraint lands

| Constraint | Lands in |
|---|---|
| Cloud-only video compute | the video runbook drop-in (`koboldcpp`) — Colab/Kaggle only, no local-GPU path is described |
| Two accounts, kept separate | **both** drop-ins — the video runbook names Colab as the commercial account and Kaggle as the personal, non-commercial one; the gateway doc names the commercial customer-service workload on the Oracle host |
| Commercial on Oracle, personal on residential IP | the gateway drop-in (`odysseus-fork-but-api-dev`) — §3.3 "isolate by hosting, not VPN tunneling" |
| Official org constructs (Gemini/OpenAI Projects, Anthropic Workspaces) | the gateway drop-in — the provider keys are project-scoped, and the Gemini key is restricted to `generativelanguage.googleapis.com` |
| Fall back to a **different provider** on `429`, never to duplicate accounts or Google-hosted OpenRouter mirrors | the gateway drop-in — `fallback-model` is `openai/gpt-4.1-mini` on a direct OpenAI key, deliberately not Google via OpenRouter |
| Off-VM backups (`pg_dump`, simulation state) | the gateway drop-in — daily off-VM `pg_dump` and the salt-key backup rule |
| Never a floating image tag | the gateway drop-in — the pin section forbids `:latest`, `:main-latest`, `:main-stable` and requires `cosign` on the exact digest |
| Active model slugs only | the gateway drop-in — `gemini/gemini-3.5-flash-lite` and `openai/gpt-4.1-mini`; `gemini-2.5-flash` is deprecated and must not be resurrected |

## 4. The ban triggers this is guarding against

From section 3.1 — the things that actually cause suspensions, as distinct from the
things that merely look suspicious:

- Quota circumvention across duplicate projects or accounts — 0 RPM suspensions were
  reported on `discuss.ai.google.dev` between July and October 2026.
- Switching consumer/IDE accounts on one PC or IP.
- Datacenter VPN/proxy traffic on a personal account.
- Ignoring `429` backoffs.
- Identity and billing correlation — cards, phone numbers, email domains.

And the reassuring counterpoint: official API limits operate per **project/organisation**
(RPM, TPM, RPD, and 10-minute spend caps on Gemini), **not** per consumer login IP. A
production backend serving thousands of calls from one static server IP is normal.

## 5. Not verified here

This is an extract, not a re-verification. Every vendor-side fact in it — the deprecation
dates, the queue behaviour, the OCI spec numbers, the price and quota trackers — is as
dated as the report that carries it (25 December 2026). Re-check before relying on it.
