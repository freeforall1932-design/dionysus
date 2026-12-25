# REAL-Video-Enhancer — cloud video interpolation / upscaling

**Status:** runbook captured; **nothing has been run**. No Colab session, no Kaggle
session, no GPU and no Google account were available while this folder was written.
The plan in this folder has never been executed end-to-end.

**Date:** 2026-12-25 · **Origin:** owner-side execution plan for
`TNTwise/REAL-Video-Enhancer-Colab` (`RVEColab.ipynb`, commit `a8feeea`, 290 lines),
staged in `freeforall1932-design/dionysus` at
`workbench/projects/real-video-enhancer/` and brought here.

| Document | What it is |
|---|---|
| [`HANDOFF.md`](HANDOFF.md) | **Start here.** The session-handoff brief for a fresh agent: what this is, the constraints, what to do next, and what is not verified |
| [`PLAN.md`](PLAN.md) | Checkpoints CP-0…CP-6 with per-checkpoint gates, the hard constraints, and the failure modes |
| [`BACKLOG.md`](BACKLOG.md) | Every item not shipped, in this repo's house format — IDs, status legend, depends-on column |
| [`RESEARCH.md`](RESEARCH.md) | The reusable part — model inventory, encoder presets, platform limits, account rules |
| `REAL-Video-Enhancer Colab & Kaggle Execution Plan.md` | The full runbook: Colab T4 setup, a complete port to Kaggle GPU T4 ×2, encoder presets, PyTorch vs TensorRT, single- and dual-GPU render, failure-mode table, and the audit of still-unverified items |

The folder follows this repository's existing companion-folder convention — the
same shape as `library-app/` (which has `HANDOFF.md`, `WORKLIST.md`, `WORKLOG.md`)
and `redraw-harness/` (which has `PLAN.md`, `BACKLOG.md`, `RESEARCH.md`).

---

## What this adds to this repo

This repo already **upscales** video locally. SD.cpp ships five upscalers under
`otherarch/sdcpp/src/model/upscaler/` — `esrgan.hpp` (Real-ESRGAN class),
`flash_vsr.hpp` (video upscaler), `h3_latent_upscaler.hpp`,
`ltx_latent_upscaler.hpp`, `mosr.hpp` — plus the video pipeline at
`otherarch/sdcpp/src/pipeline/video_upscale.cpp`.

It has **no frame interpolation**. A source-wide search for RIFE, GMFSS, GIMMVFI or
any frame-interpolation path finds nothing; every "interpolate" hit in this repo is
tensor/positional math (`ggml_interpolate`, context-length extrapolation, latent
upsampling), never optical-flow frame synthesis. So the repo can make a low-resolution
clip bigger, but it cannot make a 24 fps clip *smooth* — no slow-motion, no
frame-rate conversion, no judder removal.

REAL-Video-Enhancer fills exactly that gap, and it fills it in the cloud:

| Capability | In this repo today | Added by this plan |
|---|---|---|
| Image/video upscaling | ✅ SD.cpp: ESRGAN, FlashVSR, latent upscalers | (redundant) plus **anime-specific** 2×/4× models — AnimeJaNai, SPAN/Nomos, BHI |
| **Frame interpolation** | ❌ **absent** | ✅ RIFE 4.6/4.7/4.18/4.22/4.25, GMFSS, GMFSS_PRO, GIMMVFI_RAFT |
| Motion smoothness for animation | ❌ | ✅ anime-tuned: `rife4.22.pkl`, `GMFSS.pkl`, `GMFSS_PRO.pkl` |
| Live-action realism | ❌ | ✅ `rife4.18.pkl`, `GIMMVFI_RAFT.pth` |
| Hardware encode | ✅ NVENC/AMF/QSV in the recorder | ✅ T4 NVENC presets (`x264_nvenc`, `x265_nvenc`), with `libx264`/`libx265` fallback |

The anime upscalers matter here specifically because this repo's own art-side
projects are 2D manga/anime: `redraw-harness/` repairs black bars, blur and mosaic
regions in 2D art, and `manga-translator/` translates it. AnimeJaNai and the SPAN
family are trained for that material; SD.cpp's generic ESRGAN is not.

## Scope boundary — do not mix this up

| Part | Where it lives | In this folder? |
|---|---|---|
| The **runbook** (this folder) | `real-video-enhancer/` | ✅ here |
| The **models** | `https://github.com/TNTwise/real-video-enhancer-models/releases/download/models/` | downloaded at run time, **not vendored here** |
| The **upstream tool** | `https://github.com/TNTwise/REAL-Video-Enhancer-Colab` | cloned at run time, **not vendored here** |
| SD.cpp video upscaling | `otherarch/sdcpp/` (this repo) | ❌ **not here — do not move or re-implement it** |

This is an **offline, cloud-side, bring-your-own-video** pipeline. It does not replace
`otherarch/sdcpp/src/pipeline/video_upscale.cpp`, does not touch `redraw-harness/`,
`manga-translator/` or `library-app/`, and does not add a runtime dependency to this
repo. Nothing here runs inside KoboldCpp.

## Accounts — keep the two separate

Two rules from the plan, and they are not optional:

- **Colab is the commercial/business account** (Google Workspace, paid). Paid GPU
  work belongs there.
- **Kaggle is the personal account.** Per Kaggle's Terms of Use (22 June 2025) the
  free tier is **personal, non-commercial** use only. Only personal work belongs there.

Do not run a business workload on the personal Kaggle account, and do not pool the
two accounts' credentials. The plan's two platforms are chosen on exactly this split:
Colab for commercial clips already in Drive, Kaggle for personal/overnight renders.

## Not verified here

Nothing in this folder has been executed. Specifically unproven: that the stack
boots on a T4; that the pinned `RVEColab.ipynb` strings still match the upstream
`main` branch (the plan prints `rve-backend.py --help` and `requirements.txt` live
precisely because the CLI flags can drift); that the Kaggle container's NVENC works
against the bundled FFmpeg (the plan runs a 3-second synthetic NVENC test and falls
back to `libx264`/`libx265`); the exact `/tmp` free space; and the interactive idle
cutoff, where Kaggle's own docs conflict (20 min vs 60 min) — plan for 20. Section 6
of the plan is the full audit list and should be treated as a first-run checklist, not
as a footnote.

The two-GPU path additionally assumes identical output specs from both halves before
the lossless concat; a `Stream mismatch before concat` failure means the two halves
disagreed on fps/pix_fmt/resolution, not that the concat was wrong.
