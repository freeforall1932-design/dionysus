# Reference tables — cloud platforms and upstream repositories

The lookup half of the consolidated handoff report (sections 1–4), separated from the
decision half in `CONSTRAINTS.md`.

**Source:** `Consolidated Agent Handoff Report (v2).md`, Google Drive file
`1XCHuGF5dq-SU___E4VxFzjRKQx4DngcK`, 13,360 bytes · **Extracted:** 2026-12-25

---

## 1. Colab vs Kaggle free tier

| Factor | Google Colab | Kaggle Notebooks (`GPU T4 ×2`) |
|---|---|---|
| **Best for** | clips already in Drive, under ~1–2 h, tab kept open | overnight/long renders, dual-clip or split-video batches, unattended commits |
| GPU | 1× Tesla T4 (~15 GB usable VRAM; availability-dependent) | 2× Tesla T4 (16 GB each; P100 retired 15 Sep 2026) |
| CPU / RAM | ~2 vCPU, ~12.7 GiB | 4 cores, ~29 GB |
| Weekly quota | unpublished dynamic quota (multi-day lockouts reported) | ~30 GPU h/week, resets Sat 00:00 UTC |
| Max single run | up to 12 h, stops if the browser tab disconnects | 12 h via **Save & Run All (Commit)**, browser may be closed |
| Interactive idle cutoff | ~30–90 min observed | docs conflict 20 vs 60 min — **plan for 20** |
| Persistent disk | none on the VM (native Drive mount) | 20 GB in `/kaggle/working`; ephemeral `/tmp` |
| Policy | standard Google account | phone verification required; free queues can exceed 2,000 at peak; free notebooks are **personal, non-commercial only** (ToS, 22 Jun 2025) |

**Hardware encoder note:** the T4 supports H.264 (`x264_nvenc` / `h264_nvenc`) and
H.265/HEVC (`x265_nvenc` / `hevc_nvenc`). It does **not** support hardware AV1 encoding.

## 2. Oracle Cloud Always Free (December 2026)

| Resource | Spec |
|---|---|
| `VM.Standard.A1.Flex` (Ampere ARM) | **2 OCPUs, 12 GB RAM** — `1,500 OCPU-hr / 9,000 GB-hr` monthly. Doc metadata changed **June 2026**; older 4-OCPU/24-GB guides and lagging 3K/18K pricing pages are **stale** |
| `VM.Standard.E2.1.Micro` (AMD) | up to **2** VMs, `1/8 OCPU`, 1 GB RAM, 1 VNIC with 1 public IP, up to 50 Mbps |
| Block storage | **200 GB** total — boot volumes consume ~47–50 GB each; `1× A1 + 2× micro` leaves ~59 GB spare, `2× A1 + 2× micro` leaves ~12 GB |
| Egress | **10 TB/month** outbound |

**Gotchas.** The OCI **home region is permanent** (Always Free compute exists only
there). A1 capacity errors (`out of host capacity`) are routine. Idle reclamation
triggers when the 7-day 95th-percentile CPU, network **and** A1 memory are all under
**20%**. Signup requires a mobile phone and a standard credit card.

## 3. Model deprecation watch

| Model | Status at 25 Dec 2026 |
|---|---|
| `gemini-2.5-flash` | **deprecated and removed** from AI Studio and OpenRouter (`google/gemini-2.5-flash`) |
| `gemini-2.5-flash-lite` | restricted to prior active users |
| `gemini-3.5-flash-lite` | the active slug to use in new configs |
| `openai/gpt-4.1-mini` | the direct-OpenAI fallback used by the gateway |

## 4. Upstream repositories referenced for Colab work

The report's inventory of pre-made Colab repositories for encoding, interpolation and
upscaling. The one this workbench actually adopted in full is the first:

| Repository | Role |
|---|---|
| `TNTwise/REAL-Video-Enhancer-Colab` | the runbook staged here — RIFE/GMFSS/GIMMVFI interpolation + Real-ESRGAN-family upscaling, Colab and Kaggle ports |
| `HeylonNHP/RIFE-Colab` | RIFE interpolation |
| `yuvraj108c/RIFE-video-interpolator-colab` | RIFE interpolation |
| `yuvraj108c/4k-video-upscaler-colab` | 4× upscaling |
| `JoelJohnsonThomas/AnimeLoom` | anime-oriented upscaling |
| `Kemono`-adjacent / `kodxana/VapourSynthColab` | VapourSynth pipeline in Colab |
| `dropcreations/FFmpeg-in-Google-Colab` | FFmpeg provisioning |
| `DivanoDova/FFmpeg-HEVC-AAC-Google-Colab` | HEVC/AAC FFmpeg build |
| `NaufalRizqullah/opensource-clipping` (`kaggle-studio-server.ipynb`) | Kaggle-side clipping |
| `krisarisk/real-esrgan-video-upscale-parallel-gpu` (Kaggle notebook) | parallel-GPU Real-ESRGAN on Kaggle |

Only the first is staged and prepared in this workbench; the rest are recorded as
alternatives considered, not as material carried.

## 5. Verified primary and reference URLs

**LiteLLM**
- Security incident (21 Oct 2026) — <https://docs.litellm.ai/blog/security-incident-oct-21-2026>
- `v1.108.35` release notes — <https://docs.litellm.ai/release_notes/v1.108.35/v1-108-35>
- Virtual keys — <https://docs.litellm.ai/docs/proxy/virtual_keys>
- Load balancing — <https://docs.litellm.ai/docs/proxy/load_balancing>
- Health endpoints — <https://docs.litellm.ai/docs/proxy/health>
- Redis cache — <https://docs.litellm.ai/docs/proxy/caching_redis>

**Providers**
- Gemini deprecations — <https://aistudio.google.com/docs/deprecations>
- Gemini 2.5 Flash-Lite — <https://aistudio.google.com/docs/models/gemini-2.5-flash-lite>
- OpenRouter Gemini 2.5 Flash — <https://openrouter.ai/google/gemini-2.5-flash>

**Platforms and policy**
- Kaggle Terms of Use — <https://www.kaggle.com/terms>
- Kaggle P100 retirement — <https://www.kaggle.com/discussions/product-announcements/735239>
- Google Cloud T4 end-of-support — <https://docs.cloud.google.com/compute/docs/eol/t4-eos>
- Colab CLI PR #86 (Windows) — <https://github.com/googlecolab/google-colab-cli/pull/86>

**Trackers and alternatives**
- Oracle free-tier tracker — <https://fastero.com/blog/oracle-cloud-free-tier>
- Colab compute-units tracker — <https://fastero.com/blog/colab-compute-units>
- Lightning AI pricing diff — <https://pricingsaas.com/companies/lightning/diffs/2026W52>
- Modal free cloud GPU — <https://aimultiple.com/free-cloud-gpu>

## 6. Not verified here

This is an extract of the report's own tables, re-checked against nothing. The tracker
links in section 5 are live-tracking pages that change daily; the OCI numbers in
section 2 and the model statuses in section 3 are as of 25 December 2026 and go stale.
