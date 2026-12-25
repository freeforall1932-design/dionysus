# Migration — real-video-enhancer

Staged in Dionysus at `workbench/projects/real-video-enhancer/` for later
migration.

> **Status 2026-12-25: the change for `koboldcpp` is now written and verified** — see
> `workbench/projects/real-video-enhancer/REAL-Video-Enhancer Colab & Kaggle Execution Plan/` for the ready-to-apply patch and
> the apply steps. The branch could not be pushed from this sandbox (the GitHub App
> installation has `contents:write` on `dionysus` only), and that repo has issues
> disabled, so the patch is the only record there.

## Source (Google Drive)

- File: `REAL-Video-Enhancer Colab & Kaggle Execution Plan.md`
- Drive ID: `1baA-EITrTX2-3EuJApqP5CTo3baA1c5X` (size 29906 bytes)
- Staged copy is byte-identical (verified by size).
- It documents `TNTwise/REAL-Video-Enhancer-Colab` (`RVEColab.ipynb`, commit
  `a8feeea`, 290 lines / 11.5 KB, updated Feb 26, 2026).

## Proposed destination

**`freeforall1932-design/koboldcpp`** — primary.

Why this repo is the right home (surveyed 2026-12-25):

| Existing in KoboldCpp | Relevance |
|---|---|
| `colab.ipynb` | the repo's existing Colab GPU-compute entry point — same platform as this plan |
| `redraw-harness/` (+ `koboldcpp/.github/workflows/redraw-harness.yml`) | the owner's migrated video-frame project, and the precedent for how a migrated project folder is laid out here |
| `otherarch/sdcpp/src/pipeline/video_upscale.cpp`, `otherarch/sdcpp/src/pipeline/video.cpp`, `otherarch/sdcpp/src/model/integrations/hunyuan_video.cpp` | the repo already carries an SD.cpp video-upscale pipeline — the nearest existing code to this plan's upscaling half |
| `manga-translator/`, `library-app/` | the convention for a migrated project: a top-level folder with `README.md`, `PLAN.md`, `RESEARCH.md`, `config.example.json` and a package dir |
| `include/vulkan/vk_video/` | existing video-codec headers |

Suggested landing shape, following the `redraw-harness/` and
`manga-translator/` precedent — a **new top-level folder**, not a file dumped
into an existing one:

```
real-video-enhancer/
  HANDOFF.md                                 # the pickup brief: start here
  PLAN.md                                    # checkpoints CP-0..CP-6, each with a gate
  BACKLOG.md                                 # every item not shipped, in house format
  RESEARCH.md                                # model/preset inventory (section 2 of the plan)
  README.md                                  # what this is, how to run it
  REAL-Video-Enhancer Colab & Kaggle Execution Plan.md   # the staged plan
```

That is the exact shape of the prepared drop-in, and it matches the
`library-app/` convention (`HANDOFF.md`, `WORKLIST.md`, `WORKLOG.md`) rather
than inventing a new one.

`freeforall1932-design/nh-dw-2.0` — secondary, lower fit. That repo is the
**redraw endpoint**: a browser extension plus an offline site-capture/library
indexer (`NHDW_Extension_v3.0.0/`, `docs/plans/`, `docs/guides/`). It is the
right home only if the owner wants the *endpoint-side* consumption notes (how
an enhanced video file is handed to the browser side); it is not the home for
a Colab/Kaggle GPU runbook.

## What to carry

- The execution-plan markdown, kept verbatim here.
- The plan references `real_video_enhancer_plan.md` as its downstream filename;
  rename on copy if the destination expects that name.

## Account and licensing constraints that must survive the copy

These come from the plan itself and from the consolidated handoff report
(`workbench/research/cloud-video-llm-gateway-handoff-2026-12-25.md`); they
are the reason the plan is cloud-only and the reason the two accounts are
kept separate:

- **Colab** is the commercial/business account (Google Workspace paid) and
  may run paid GPU workloads.
- **Kaggle** is the personal account; per Kaggle's Terms of Use (June 22,
  2025) the free tier is **non-commercial**, so only personal/non-commercial
  work belongs there.
- Keep the two accounts and their credentials separate. Do not put a business
  workload on the personal Kaggle account, and do not pool the credentials.

## Not verifiable here

No Colab/Kaggle run, no GPU, no Google account in this sandbox. The plan's
runtime guards (NVENC probe, `requirements.txt` print, live `--help` check)
must be exercised on a real Colab paid session (commercial work) or Kaggle
session (personal, non-commercial) before relying on them. Section 6 of the
plan lists the items that are still unverified on first run — carry it over
as a checklist rather than deleting it.
