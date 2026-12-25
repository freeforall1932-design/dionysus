# real-video-enhancer — cloud video interpolation / upscaling / encoding

Staging folder for a Google Drive idea: **`REAL-Video-Enhancer Colab & Kaggle
Execution Plan.md`** (source: `TNTwise/REAL-Video-Enhancer-Colab`, commit
`a8feeea`). It is a complete runbook for running REAL-Video-Enhancer
(RIFE/GMFSS/GIMMVFI interpolation + SPAN/AnimeJaNai/Real-ESRGAN upscaling +
FFmpeg NVENC encode) on Google Colab (T4) and Kaggle (`GPU T4 x2`), with
hardware/ToS constraints and a failure-mode table.

## Why a new folder (not an existing dionysus project)

Dionysus has **no in-repo video project**. The earlier redraw work that touched
video frames was already migrated **out** of Dionysus to:

- `freeforall1932-design/koboldcpp` (redraw project)
- `freeforall1932-design/nh-dw-2.0` (redraw endpoint)

REAL-Video-Enhancer is a distinct, general cloud video-enhancement workload
(interpolation + upscaling + encoding), not the localized 2D redraw pipeline.
It needs its own home rather than being folded into a Colab-LLM project like
`kobold-cli`. So this is a **new staging folder**, pending migration.

## Migration target (later, owner-directed)

**`freeforall1932-design/koboldcpp`** — primary. That repo already hosts the
owner's Colab GPU notebook (`colab.ipynb`), the migrated `redraw-harness/`
project, and an SD.cpp video-upscale pipeline, and it already shows the
top-level-project-folder convention a new `real-video-enhancer/` folder would
follow.

**`freeforall1932-design/nh-dw-2.0`** — secondary only: that is the redraw
*endpoint* (a browser extension plus a site-capture library indexer), so it
fits the endpoint-side consumption notes, not a GPU runbook.

Confirm the exact destination before copying. See [MIGRATION.md](MIGRATION.md).

## Status

Staged only. Not yet part of any build, CI, or live service. No Colab/Kaggle
run was executed here (no GPU / Google account in this sandbox).
