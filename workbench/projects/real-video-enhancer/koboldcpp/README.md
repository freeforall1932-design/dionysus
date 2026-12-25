# Staged PR — koboldcpp

A complete, ready-to-apply change for `freeforall1932-design/koboldcpp`, prepared
on 2026-12-25 and **not yet pushed** (see *Why it is not pushed* below).

| File | What it is |
|---|---|
| `real-video-enhancer.patch` | The full diff against the repo's `concedo` tip (`1c314e9`): one new top-level folder with three files |

## What the change does

Adds `real-video-enhancer/` — the owner's captured runbook for
`TNTwise/REAL-Video-Enhancer-Colab` — and, more importantly, records **what it
adds relative to what this repo already has**.

| File | Change |
|---|---|
| `real-video-enhancer/README.md` | **new** — the gap analysis, scope boundary, account rules, and what is not verified |
| `real-video-enhancer/RESEARCH.md` | **new** — the reusable lookup: model inventory, encoder presets, backend rules, platform limits, failure modes |
| `real-video-enhancer/REAL-Video-Enhancer Colab & Kaggle Execution Plan.md` | **new** — the full runbook, byte-identical to the Drive original and to the copy in the parent folder |

## Why this repo — the gap is real and verified

This repo **already upscales** video: SD.cpp ships five upscalers under
`otherarch/sdcpp/src/model/upscaler/` — `esrgan.hpp` (Real-ESRGAN class),
`flash_vsr.hpp` (video upscaler), `h3_latent_upscaler.hpp`,
`ltx_latent_upscaler.hpp`, `mosr.hpp` — plus the pipeline at
`otherarch/sdcpp/src/pipeline/video_upscale.cpp`.

It has **no frame interpolation at all**. A source-wide search across the tree for
RIFE, GMFSS, GIMMVFI or any frame-interpolation path returns nothing: every
"interpolate" hit is tensor/positional math (`ggml_interpolate`, context-length
extrapolation, latent upsampling), never optical-flow frame synthesis. So the repo
can make a low-resolution clip bigger but cannot make a 24 fps clip *smooth* — no
slow motion, no frame-rate conversion, no judder removal.

The plan fills exactly that gap, on Colab T4 / Kaggle GPU T4 ×2: RIFE
4.6/4.7/4.18/4.22/4.25, GMFSS, GMFSS_PRO and GIMMVFI_RAFT for interpolation, plus
the anime-specific 2×/4× weights (AnimeJaNai, ModernSpanimation, SPAN/Nomos, BHI)
that SD.cpp's generic ESRGAN does not cover — which matters because this repo's own
art-side projects are 2D manga/anime (`redraw-harness/`, `manga-translator/`).

## Scope boundary

Nothing is vendored beyond the three markdown files: the upstream tool and the
model weights are fetched at run time. No runtime dependency is added, and
`otherarch/sdcpp/src/pipeline/video_upscale.cpp` is **not** touched or replaced.
This is an offline, cloud-side, bring-your-own-video pipeline.

## Why it is not pushed

The sandbox's GitHub App installation has **`contents:write` on `dionysus` only**;
`koboldcpp` returns `403 Resource not accessible by integration` for a branch
write. That repo also has **issues disabled**, so there is no issue to file
there either — this README plus the patch are the record.

## How to apply it

```bash
git clone https://github.com/freeforall1932-design/koboldcpp.git
cd koboldcpp
git checkout -b feature/real-video-enhancer-runbook
git apply /path/to/workbench/projects/real-video-enhancer/koboldcpp/real-video-enhancer.patch
git commit -m "real-video-enhancer: capture the cloud video interpolation runbook"
```

The patch was verified to apply cleanly to the `concedo` tip (`1c314e9`) and to
reproduce all three files byte-identically.
