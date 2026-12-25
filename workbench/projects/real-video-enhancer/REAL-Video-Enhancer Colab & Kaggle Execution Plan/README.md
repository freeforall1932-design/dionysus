# Prepared change — `koboldcpp`

Everything here was produced against a **fresh clone** of
`freeforall1932-design/koboldcpp` at `concedo` tip `1c314e9`, and **nothing was pushed
to that repository** — the sandbox's GitHub App installation has `contents:write` on
`dionysus` only. The scratch clone is gone after the session; this folder is the
durable record, and it holds enough to rebuild the change from scratch.

| File | What it is |
|---|---|
| `real-video-enhancer.patch` | `git format-patch` output — applies with `git am`, so the commit message survives |
| `drop-in/koboldcpp/real-video-enhancer/` | the **final-state tree**: the three files exactly as they land in the target repo, at their destination paths |
| `drop-in/APPLY.md` | the apply commands, what changes, what was verified, what is left to the owner |
| `drop-in/MANIFEST.sha256` | a sha256 for every file in the tree — `sha256sum -c` from inside `drop-in/koboldcpp/` |

## Rebuild it from nothing

```sh
git clone --depth 1 --branch concedo https://github.com/freeforall1932-design/koboldcpp.git /tmp/kob
cd /tmp/kob
git checkout -b feature/real-video-enhancer-runbook
git config user.name  "freeforall1932-design"
git config user.email "freeforall1932-design@users.noreply.github.com"
git am <path>/real-video-enhancer.patch
```

That reproduces the branch exactly. The tree in `drop-in/koboldcpp/` is the same thing
if you would rather copy the files than apply a patch.

## The change in one line

Adds `real-video-enhancer/` — the owner's captured runbook for
`TNTwise/REAL-Video-Enhancer-Colab` — and records what it adds relative to what this
repo already has. Three new markdown files; nothing existing is modified, no runtime
dependency is added, and SD.cpp's own video upscaling is neither replaced nor
re-implemented.

## Why this repo — the gap is verified, not assumed

The repo already upscales video (SD.cpp: `esrgan.hpp`, `flash_vsr.hpp` and three
latent upscalers under `otherarch/sdcpp/src/model/upscaler/`, plus
`otherarch/sdcpp/src/pipeline/video_upscale.cpp`). It has **no frame interpolation**:
a source-wide search for RIFE, GMFSS, GIMMVFI or any frame-interpolation path returns
nothing, and every "interpolate" hit in the tree is tensor/positional math, never
optical-flow frame synthesis. It can make a clip bigger; it cannot make it smooth.

## What is not done here

Nothing was executed — no Colab session, no Kaggle session, no GPU, no Google account —
and the target repository's CI has not seen the change, because the branch could not
be pushed. Both facts are stated in `drop-in/APPLY.md` and in the documents themselves.
