# Consolidated Research & Architecture Report (v2 — Agent Handoff Specification)

**Report Date:** December 25, 2026  
**Purpose:** Patched, machine-digestible consolidation incorporating all audit corrections (Kaggle non-commercial ToS, Oracle June 2026 doc date, Colab PAYG derived hourly cost, Gemini 2.5 deprecation, RVE commit `a8feeea` details, and primary source URLs).

---

## 0. Hard Constraints & Rejected Paths (Do Not Re-Propose)

```yaml
constraints:
  video_compute: cloud_only          # Offline/local laptop GPU routing explicitly excluded by user
  accounts: 2                        # Personal account + Business account (must avoid cross-account ban risk)
  workloads:
    - customer_service_backend       # Single-server production API traffic
    - world_simulation_side_project  # 300 characters + 100 NPCs (400 entities total)
  primary_risk_priority: prevent_account_ban_and_loss_of_prepaid_balance_or_data

rejected_architectures:
  - option: Local/offline GPU encoding (RTX 3050 Ti Mobile)
    reason: Excluded by user requirement for strictly cloud-based encoding.
  - option: Pairing Oracle Cloud CPU or GitHub Actions CPU with Google Colab GPU
    reason: Colab already bundles its own CPU/RAM; splitting raw/intermediate video buffers across providers causes severe network bottlenecks; free Colab prohibits SSH, tunnels, and distributed workers.
  - option: GitHub Actions Free hosted runners for standalone video encoding
    reason: No GPU (*_nvenc unavailable), 2 vCPU Linux x64 (~2,000 min / $12 credit on private repos; public free), 500 MB artifact cap; unrelated standalone workloads violate policy.
  - option: Oracle Cloud VPS configured as a VPN/rotating-IP proxy for multi-key evasion or Personal logins
    reason: Datacenter ASN proxy/VPN endpoints resemble bot/evasion traffic; anti-circumvention tracks projects/billing/cards/usage patterns, not IP alone.
  - option: Free Kaggle Notebooks for commercial Business video workloads
    reason: Kaggle Terms of Use (June 22, 2025) restrict free notebooks to internal, personal, non-commercial use.
```

---

## 1. Pre-Made GitHub Repositories for Google Colab (Encoding, Interpolation, Upscaling)

### 1.1 Repository Inventory

| Category | Repository / Link | Capabilities | Activity / Adoption | Known Caveats |
| :--- | :--- | :--- | :--- | :--- |
| **Batch Encoding** | [DivanoDova/FFMPEG-HEVC-AAC-Google-Colab](https://github.com/DivanoDova/FFMPEG-HEVC-AAC-Google-Colab) | Reads videos from Google Drive; batch-encodes multiple files using `hevc_nvenc` / HEVC + AAC | 25★ (22 forks) *(unre-verified)* | Encoding only; no AI interpolation or upscaling |
| **General FFmpeg** | [dropcreations/FFmpeg-in-Google-Colab](https://github.com/dropcreations/FFmpeg-in-Google-Colab) | Installs latest FFmpeg; Drive mount, remuxing, trimming, H.264 CRF/2-pass, HDR-to-SDR tone mapping, HDR10 x265 | 26★ (5 forks) *(unre-verified)* | Encoding/processing only; verify NVENC flags |
| **All-in-One (Interpolation + Upscaling + Encoding)** | [TNTwise/REAL-Video-Enhancer-Colab](https://github.com/tntwise/REAL-Video-Enhancer-Colab) | Commit `a8feeea` (Feb 26, 2026); **RIFE / GMFSS / GIMMVFI** + **SPAN / AnimeJaNai / Real-ESRGAN-family** + scene detect + FFmpeg; outputs to `My Drive/RVE/`; `KILL_RUNTIME_AFTER_RENDER`; PyTorch or TensorRT (`~16 GB` free disk + standalone Python 3.12.9 tarball) | 25★ | Uses wrapper encoder enums (`x264_nvenc` / `x265_nvenc`, not `h264_nvenc`); see `real_video_enhancer_plan.md` |
| **4K Upscaling Only** | [yuvraj108c/4k-video-upscaler-colab](https://github.com/yuvraj108c/4k-video-upscaler-colab) | Real-ESRGAN up to 4K (`RealESRGAN_x4plus`, `RealESRGAN_x4plus_anime_6B`, `realesr-animevideov3`) | 231★ (29 forks) *(unre-verified)* | Upscaling only |
| **RIFE Interpolation Only (Feature-Rich)** | [HeylonNHP/RIFE-Colab](https://github.com/HeylonNHP/RIFE-Colab) | Drive mount, batch folder mode, duplicate frame handling, scene-change detection, NVENC output toggle | Older repo | Higher likelihood of Python/PyTorch/CUDA dependency breakage |
| **RIFE Interpolation Only (Minimal)** | [yuvraj108c/RIFE-video-interpolator-colab](https://github.com/yuvraj108c/RIFE-video-interpolator-colab) | Minimal RIFE interpolation notebook | 8★ *(unre-verified)* | Interpolation only |
| **VapourSynth Pipeline** | [kodxana/VapourSynthColab](https://github.com/kodxana/VapourSynthColab) | Custom VapourSynth filtering/upscaling scripts in Colab | Last updated Aug 2021 | Very likely requires dependency pins/fixes |

### 1.2 Colab Execution Constraints & Notes
* **Mandatory scratch-disk rule:** Never encode directly over Google Drive FUSE. Copy inputs to local `/content` first, encode, validate with `ffprobe`, copy back to Drive, then disconnect runtime.
* **NVENC tuning (Tesla T4):** T4 supports `h264_nvenc` / `hevc_nvenc` (RVE wrapper: `x264_nvenc` / `x265_nvenc`), **not** `av1_nvenc`. Use `-rc vbr -cq 24 -b:v 0`.
* **Windows CLI status:** Check merge/release status of [google-colab-cli PR #86](https://github.com/googlecolab/google-colab-cli/pull/86) (*"Add native Windows support"*).

---

## 2. Kaggle Notebooks vs. Google Colab Free (December 2026 Report)

### 2.1 Direct Verdict
* **For personal/non-commercial workloads:** Kaggle offers equal max single session (12 hrs), **higher transparent weekly GPU quota (30 hrs/week)**, **2× Tesla T4**, **~29 GB RAM**, and **browser-closed commits (`Save & Run All`)**. Free queues can exceed **2,000** at peak times (Dec 2026).
* **For commercial/Business workloads:** **Do not use free Kaggle.** Kaggle's [Terms of Use](https://www.kaggle.com/terms) (June 22, 2025) restrict free notebooks to internal, personal, non-commercial use. Use **Google Colab Pay As You Go** or **Modal** instead.

### 2.2 Side-by-Side Comparison Matrix

| Dimension | Kaggle Notebooks (Free) | Google Colab (Free / PAYG) | Advantage |
| :--- | :--- | :--- | :--- |
| **GPU Hardware** | **2× Tesla T4** (16 GB VRAM each; [P100 retired Sept 15, 2026](https://www.kaggle.com/discussions/product-announcements/735239)) | **1× Tesla T4** (~15 GB usable VRAM; availability-dependent) | **Kaggle** |
| **CPU / System RAM** | 4 CPU cores, ~29 GB RAM with GPU | ~2 vCPUs, 12.7 GiB RAM, ~60 GiB disk *(3rd-party measured; unguaranteed)* | **Kaggle** |
| **Weekly Quota / Cost** | **30 hrs/week** (resets Sat 00:00 UTC) | Free: unpublished dynamic quota. **PAYG:** `$9.99 / 100 CU` (~`1.07–1.19 CU/hr` measured → **`~84–93 hrs` / `~$0.11–$0.12/hr` on T4**; units expire after 90 days) | **Colab PAYG** for low-cost commercial T4; **Kaggle** for free personal |
| **Max Single Session** | 12 hours | Up to 12 hours | Tie |
| **Interactive Idle Timeout** | Docs conflict: 20 min vs. 60 min (plan for 20 min) | Unpublished (~30–90 min observed) | Slight: **Kaggle** |
| **Browser-Closed Runs** | **Yes** (`Save & Run All` commit, up to 12 hrs) | Free: **No** (Pro+ $49.99/mo adds 24 hr background runs) | **Kaggle** |
| **Commercial Use** | **Prohibited** on free tier | Permitted on paid tiers | **Colab PAYG** |
| **Storage** | 20 GB persistent `/kaggle/working`; ~57 GB `/tmp` *(single Reddit report, Dec 12, 2026)* | No persistent VM storage; native Google Drive mount | Split |

### 2.3 Secondary Cloud-Only Options
* **Modal Starter (Serverless CLI + Hardware AV1):** $0/mo + **$30/mo credits** (payment method required; overages billed past $30/mo). Base rates: T4 `$0.000150/sec` (~$0.54/hr, H.264/H.265) and L4 `$0.000206/sec` (~$0.74/hr, adds `av1_nvenc`). Derived runtime (+2 cores + 8 GiB RAM): **~43 hrs/mo (T4, ~$0.698/hr)** or **~33 hrs/mo (L4, ~$0.900/hr)**.
* **Lightning AI:** Free-tier GPU credits dropped **Dec 13, 2026** to CPU-only free Studios (corroborated by [PricingSaaS 2026W52](https://pricingsaas.com/companies/lightning/diffs/2026W52)).
* **T4 End-of-Support Signal:** Google Cloud [T4 EOS](https://docs.cloud.google.com/compute/docs/eol/t4-eos) (Dec 17, 2026) sets **August 1, 2027** EOL across Compute Engine, GKE, Colab Enterprise, Gemini Enterprise Agent Platform, Cloud Workstations, Dataflow, Apache Spark, Deep Learning VMs, and P4 GPUs. Consumer Colab free tier has no matching notice yet.

### 2.4 Pre-Made Kaggle Video Repositories
1. [kisarak/real-esrgan-video-upscale-parallel-gpu](https://www.kaggle.com/code/kisarak/real-esrgan-video-upscale-parallel-gpu/input) — Parallel-GPU Real-ESRGAN video upscaling.
2. [NaufalRizqullah/opensource-clipping (`notebooks/kaggle-studio-server.ipynb`)](https://github.com/NaufalRizqullah/opensource-clipping/blob/main/notebooks/kaggle-studio-server.ipynb) — Python 3.12 setup, temp scratch-disk routing, `apt-get install ffmpeg`, backend orchestration.
3. [JoelJohnsonThomas/AnimeLoom](https://github.com/JoelJohnsonThomas/AnimeLoom) — RIFE, Real-ESRGAN, GFPGAN, OpenCV, FFmpeg, Kaggle scripts.

---

## 3. Oracle Cloud VPS, Multi-Account IP Separation & API Safety

### 3.1 Policy & Threat-Model Findings
1. **API quotas vs. IP address:** Production backends routinely serve thousands of customer calls from a single static server IP. Official API limits operate per **project/organization** (RPM, TPM, RPD, and 10-min spend caps on Gemini), not consumer login IP.
2. **Actual ban triggers:** Quota circumvention across duplicate projects/accounts (0 RPM suspensions reported on `discuss.ai.google.dev` Jul–Oct 2026), consumer/IDE account switching on one PC/IP, datacenter VPN/proxy traffic on Personal accounts, ignoring `429` backoffs, and identity/billing correlation (cards, phone numbers, email domains).
3. **Model deprecation alert (Dec 1, 2026):** `gemini-2.5-flash` is deprecated and removed from AI Studio / OpenRouter (`google/gemini-2.5-flash`). `gemini-2.5-flash-lite` is restricted to prior active users. Use active models (e.g., `gemini-3.5-flash-lite`) in all new configs.

### 3.2 Oracle Cloud Always Free Specs (December 2026)
* **`VM.Standard.A1.Flex` (Ampere ARM):** **2 OCPUs, 12 GB RAM** (`1,500 OCPU-hr / 9,000 GB-hr` monthly). *(Doc metadata changed **June 2026**; older 4 OCPU / 24 GB guides and lagging 3K/18K pricing pages are stale.)*
* **`VM.Standard.E2.1.Micro` (AMD):** Up to **2 VMs**, `1/8 OCPU`, `1 GB RAM`, 1 VNIC with `1 public IP`, up to `50 Mbps` internet.
* **Storage & Network:** **200 GB** total block storage (**boot volumes consume ~47–50 GB each**; `1× A1 + 2× micro` leaves ~59 GB spare; `2× A1 + 2× micro` leaves ~12 GB spare); **10 TB/month** outbound egress.
* **Gotchas:** OCI **home region is permanent** (Always Free compute exists only there); A1 capacity errors (`out of host capacity`); idle reclamation if 7-day 95th-pct CPU, network, **and** A1 memory are all under **20%**; signup requires mobile phone + standard credit card.

### 3.3 Recommended Compliant Target Architecture
1. **Isolate by hosting, not VPN tunneling:** Host Business customer-service app on Oracle A1 Flex (static Oracle IP); keep Personal logins/dev on home residential IP.
2. **Use official org constructs:** Gemini **Projects** (key restricted to `generativelanguage.googleapis.com` since June 19, 2026), OpenAI **Projects**, Anthropic **Workspaces**.
3. **Gateway throttling:** Deploy **`oracle_a1_litellm_redis_config_v2.md`** (pinned `ghcr.io/berriai/litellm-database:v1.108.35`, PostgreSQL, split Redis, `enforce_model_rate_limits`).
4. **Legitimate overflow:** Fall back to a **different provider** (e.g., OpenAI) on `429` rather than rotating duplicate accounts or Google-hosted OpenRouter mirrors.
5. **Backups & hygiene:** Separate browser profiles for Personal vs. Business web logins; run automated off-VM `pg_dump` and simulation state backups.

---

## 4. Verified Primary & Reference URLs
* **LiteLLM Security Incident (Oct 21, 2026):** https://docs.litellm.ai/blog/security-incident-oct-21-2026
* **LiteLLM `v1.108.35` Release Notes:** https://docs.litellm.ai/release_notes/v1.108.35/v1-108-35
* **Gemini Deprecations:** https://aistudio.google.com/docs/deprecations
* **Gemini 2.5 Flash-Lite:** https://aistudio.google.com/docs/models/gemini-2.5-flash-lite
* **OpenRouter Gemini 2.5 Flash:** https://openrouter.ai/google/gemini-2.5-flash
* **Kaggle Terms of Use:** https://www.kaggle.com/terms
* **Kaggle P100 Retirement:** https://www.kaggle.com/discussions/product-announcements/735239
* **Google Cloud T4 EOS:** https://docs.cloud.google.com/compute/docs/eol/t4-eos
* **Colab CLI PR #86 (Windows):** https://github.com/googlecolab/google-colab-cli/pull/86
* **Oracle Free Tier Tracker:** https://fastero.com/blog/oracle-cloud-free-tier
* **Colab Compute Units Tracker:** https://fastero.com/blog/colab-compute-units
* **Lightning AI Pricing Diff:** https://pricingsaas.com/companies/lightning/diffs/2026W52
* **Modal Free Cloud GPU:** https://aimultiple.com/free-cloud-gpu

---

## 5. Refinement Backlog for Next Agent
1. Verify `cosign` signature on `ghcr.io/berriai/litellm-database:v1.108.35` and confirm exact active OpenAI/Gemini slugs before deploying `oracle_a1_litellm_redis_config_v2.md`.
2. Add a lightweight Python `asyncio`/Redis worker queue upstream of LiteLLM for the 400-entity NPC simulation (backoff + jitter + Batch API dispatch).
3. Test `real_video_enhancer_plan.md` Cell 2 (`requirements.txt` & `--help`) in Colab PAYG (commercial) or Kaggle (personal non-commercial only).
4. Set up daily off-VM `pg_dump` backups on the Oracle A1 host.