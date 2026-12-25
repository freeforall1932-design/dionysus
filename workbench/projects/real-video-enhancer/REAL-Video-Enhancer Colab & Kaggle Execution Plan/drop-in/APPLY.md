# Drop-in for `freeforall1932-design/koboldcpp` — the video-enhancement runbook

Built 2026-12-25 against koboldcpp `concedo` tip `1c314e9`. **Nothing was pushed to
that repository** — the sandbox's GitHub App installation has `contents:write` on
`dionysus` only, and every other repository answers `403 Resource not accessible by
integration` for a branch write. This repo also has **issues disabled**, so the patch
plus this folder are the only record.

## Apply

Route A — patch (keeps the commit message):

```sh
git clone https://github.com/freeforall1932-design/koboldcpp.git
cd koboldcpp
git checkout -b feature/real-video-enhancer-runbook
git config user.name  "freeforall1932-design"
git config user.email "freeforall1932-design@users.noreply.github.com"
git am ../real-video-enhancer.patch
```

Route B — copy the files (same result, new commit message):

```sh
git clone https://github.com/freeforall1932-design/koboldcpp.git
cd koboldcpp
git checkout -b feature/real-video-enhancer-runbook
cp -r <this folder>/koboldcpp/real-video-enhancer .
git add -A && git commit -m "real-video-enhancer: capture the cloud video interpolation runbook"
```

All three files are **new**; nothing existing is modified or deleted. Route B and
Route A produce byte-identical trees — verified against the rebuilt clone.

`MANIFEST.sha256` hashes every file in `koboldcpp/`; run `sha256sum -c` from inside
that folder to verify the copy.

## What lands

| Destination path | State | What it is |
|---|---|---|
| `real-video-enhancer/README.md` | new | what this adds relative to SD.cpp, the scope boundary, the account rules, what is not verified |
| `real-video-enhancer/RESEARCH.md` | new | model inventory, encoder presets, backend rules, platform limits, failure modes |
| `real-video-enhancer/REAL-Video-Enhancer Colab & Kaggle Execution Plan.md` | new | the full runbook — byte-identical to the Drive original and to the copy in the parent folder |

## What changes in the repository's behaviour

**Nothing.** Three markdown files. No runtime dependency is added, no existing file is
touched, and `otherarch/sdcpp/src/pipeline/video_upscale.cpp` is neither replaced nor
re-implemented. This is an offline, cloud-side, bring-your-own-video pipeline; the
upstream tool and the model weights are fetched at run time, not vendored.

## Why this repository

The repo already upscales video — SD.cpp ships five upscalers under
`otherarch/sdcpp/src/model/upscaler/` (`esrgan.hpp`, `flash_vsr.hpp`, `h3_latent_upscaler.hpp`,
`ltx_latent_upscaler.hpp`, `mosr.hpp`) with the pipeline at
`otherarch/sdcpp/src/pipeline/video_upscale.cpp`. It has **no frame interpolation**:
a source-wide search for RIFE, GMFSS, GIMMVFI or any frame-interpolation path returns
nothing, and every "interpolate" hit in the tree is tensor/positional math, never
optical-flow frame synthesis. The repo can make a low-resolution clip bigger but
cannot make a 24 fps clip smooth.

The plan fills that gap, and its anime-specific weights (AnimeJaNai,
ModernSpanimation, SPAN/Nomos, BHI) suit this repo's own 2D art projects
(`redraw-harness/`, `manga-translator/`) better than SD.cpp's generic ESRGAN does.

## Verified before shipping

- Fresh clone of `concedo` (`1c314e9`) + `git am` of `real-video-enhancer.patch` →
  clean apply, commit message preserved, all three files byte-identical to
  `MANIFEST.sha256`.
- Route B (copy the tree) produces the same three files, byte-identical.
- The plan file's sha256 matches the Drive original: `ae66b77f146024d495bf29426f716501`.

## Not done here — the owner decides

- **Nothing was executed.** No Colab session, no Kaggle session, no GPU, no Google
  account. Section 6 of the plan is a first-run checklist, not a footnote.
- **The model slugs, the Kaggle queue/phone behaviour and the T4 end-of-support date
  are dated vendor facts** and need re-checking on the run date.
- **No CI was run on the target repository** — the branch could not be pushed, so the
  repository's own workflows have not seen this change.
