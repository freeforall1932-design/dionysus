# real-video-enhancer — cloud video enhancement runbook and plan linter

> **What this folder is for:** the cloud video-enhancement runbook for
> `TNTwise/REAL-Video-Enhancer-Colab` — RIFE / GMFSS / GIMMVFI interpolation
> plus SPAN / AnimeJaNai / Real-ESRGAN upscaling with FFmpeg or NVENC encode,
> executed on Google Colab (T4) and Kaggle (`GPU T4 x2`), with the single-GPU
> render, the two-GPU chunk-parallel render, the encoder presets and the
> PyTorch-versus-TensorRT rule.
>
> **Status (2026-12-25):** the runbook's verified facts are transcribed into
> `workbench/projects/real-video-enhancer/tools/runbook.py`, a render-plan linter checks a plan against them, and
> `tests/` holds 37 tests, all passing offline. **No render ran** — there is no
> GPU, no Colab account, no Kaggle account and no FFmpeg in this sandbox, and
> the runbook itself was never live-executed.

## Open this when

- The task is the cloud video-enhancement runbook for
  `TNTwise/REAL-Video-Enhancer-Colab`: Colab T4 setup, the port to Kaggle
  `GPU T4 x2`, encoder preset enums, PyTorch vs TensorRT, two-GPU
  chunk-parallel render, or the failure-mode table
- Choosing models, presets or an interpolation factor for a render
- Checking a render plan before spending a Colab or Kaggle session on it

## Skip when

- Any other project. And do not read a clean linter run as a successful
  render — the linter checks a plan against the runbook's *stated* facts, not
  whether a video was produced

## Where this lands, and the local/cloud split

The survey of all 62 `freeforall1932-design` repositories put this work in
**`freeforall1932-design/koboldcpp`** — the strongest fit of the 62, because
that repo already owns the owner's Colab GPU work (`colab.ipynb` at the root,
plus the `library-app/`, `manga-translator/` and `redraw-harness/` companions)
and already ships local video upscaling under `otherarch/sdcpp/`. No other
repository in the survey has a comparable media/encoder surface; `nh-dw-2.0`
has no video-related path at all.

**But the fit is partial, and the split is deliberate.** SD.cpp can upscale
locally and cannot interpolate at all — a source-wide search for RIFE, GMFSS,
GIMMVFI or any frame-interpolation path returns nothing. So:

| | KoboldCpp's SD.cpp path | This runbook |
|---|---|---|
| Where it runs | **local**, on your own GPU | **cloud** (Colab / Kaggle) |
| Frame interpolation | **none** | RIFE / GMFSS / GIMMVFI |
| Upscaling | 5 local upscalers | SPAN / AnimeJaNai / Real-ESRGAN / Nomos |

The runbook is therefore staged in KoboldCpp as a **clearly separated cloud
companion**: local SD.cpp encoding/upscale stays the local path, and
interpolation is cloud-only. Adding frame interpolation to SD.cpp is a
different and much larger project and is deliberately **not** attempted — it is
tracked as item **I-2** in the drop-in's `BACKLOG.md`, and the "which path do
I use" decision is checkpoint **CP-6**, a documentation checkpoint on purpose.

The prepared drop-in is a **six-file companion folder** at
`real-video-enhancer/`, following that repository's existing house convention
(the same shape as `library-app/`'s `HANDOFF.md`/`WORKLIST.md`/`WORKLOG.md` and
`redraw-harness/`'s `PLAN.md`/`BACKLOG.md`/`RESEARCH.md`):

| File | Role |
|---|---|
| `HANDOFF.md` | **start here** — the session-handoff brief for a fresh agent |
| `PLAN.md` | checkpoints CP-0…CP-6, each with an explicit gate |
| `BACKLOG.md` | every item not shipped, in house format |
| `RESEARCH.md` | model inventory, encoder presets, platform limits |
| `README.md` | the folder guide |
| `REAL-Video-Enhancer Colab & Kaggle Execution Plan.md` | the runbook, byte-identical to the Drive original |

## The source

`REAL-Video-Enhancer Colab & Kaggle Execution Plan.md` is the owner's runbook,
kept verbatim. It carries the exact preset enums, the verified model
filenames, the disk rules, the two-GPU split and the failure-mode table.

## The plan linter

The runbook's most fragile claims are exact strings, and they fail late and
expensively: an invalid preset aborts the render with `unrecognized arguments`
on the current `main` branch, an unknown model filename never downloads, and a
TensorRT backend on a small scratch disk dies part-way through. Those are all
checkable before a session is opened.

A *plan* is a small JSON document describing one render:

```json
{
  "backend": "pytorch",
  "video_encoder": "libx264",
  "audio_encoder": "copy_audio",
  "subtitle_encoder": "copy_subtitle",
  "interpolate_model": "rife4.25.pkl",
  "interpolate_factor": 2,
  "upscale_model": "2x_AnimeJaNai_V2_Compact_36k.pth",
  "scene_detect_method": "pyscenedetect",
  "scene_detect_threshold": 3.5,
  "output_container": "mkv",
  "free_disk_gb": 48
}
```

```sh
cd workbench/projects/real-video-enhancer
python3 tools/lint_runbook.py plans/anime-2x-pytorch.json
```

Exit status is 1 when any error is found. Two example plans ship in `plans/`:
`anime-2x-pytorch.json` (single GPU, RIFE + AnimeJaNai) and
`live-action-4k-tensorrt.json` (two GPUs, TensorRT, 4K).

What it checks, and where each rule comes from:

| Rule | Source |
|---|---|
| presets must be RVE preset strings, **not** raw FFmpeg encoder names (`h264_nvenc` is not `x264_nvenc`) | runbook §2.1 |
| `backend` is `pytorch` or `tensorrt` | runbook §2.1 |
| TensorRT needs ~16 GB free; PyTorch needs ~10 GB; 4K needs ~25 GB | runbook §2.3, §4.2 |
| model filenames must be one of the verified names | runbook §2.2 |
| an NVENC preset requires a passed NVENC preflight | runbook §4.2, §5 |
| interpolation factor is an integer ≥ 1 | runbook §2.1 |
| scene-detect method and threshold are valid | runbook §2.1 |
| output must fit Kaggle's 20 GB `/kaggle/working` cap | runbook §1, §4.7 |
| copied audio/subtitles into MP4 are flagged | runbook §5 |
| two-GPU mode expects exactly 2 segments | runbook §4.6 |

## The transcribed facts

`workbench/projects/real-video-enhancer/tools/runbook.py` holds the runbook's enums and thresholds as data, plus the
pure helpers the runbook relies on:

- `split_times(duration, parts)` — the `-segment_times` boundaries for the
  video-only split, so audio and subtitles stay untouched in the original and
  the halves meet with no overlap and no gap
- `stream_signatures_match(a, b)` — the pre-concat check from §4.6, comparing
  codec, width, height, pixel format and frame rate, because a mismatch
  silently produces a broken file
- `scene_detect_threshold()`, `interpolate_factor()`, `model_kind()`,
  `model_filename()`

`tests/test_runbook.py` re-reads the source Markdown and asserts every
transcribed preset and model filename still appears in it, so a future edit to
the runbook cannot silently drift away from the code.

## Tests

```sh
cd workbench/projects/real-video-enhancer
python3 -m unittest discover -s tests -q
```

37 tests: the enums still match the Markdown, the shipped plans lint clean,
and each rule has a negative test proving it fires. These run in the
`skills-gate` CI workflow.

## Not verifiable here

- **No render ran.** No GPU, no Colab session, no Kaggle session, no FFmpeg or
  `ffprobe` binary, no model downloaded, no `rve-backend.py` invoked, and no
  output file produced. The linter checks a plan, not a pipeline.
- **The upstream CLI flags were not verified.** The runbook guards optional
  flags (`--ffmpeg_path`, `--overwrite`) by inspecting `rve-backend.py --help`
  at run time because the `main` branch may rename them. That guard is
  in the runbook, not in the linter, and it still needs a live `--help`.
- **The NVENC behaviour of the December 2026 Kaggle image is unknown.** The
  linter can require a recorded preflight result; it cannot produce one.
- **Model availability is unverified.** The filenames are transcribed from the
  runbook; whether each release asset still exists was not checked.
- **Colab and Kaggle quotas, queue lengths and phone-verification rules are
  dated.** The runbook's §6 lists them as still-unverified items.
- **Kaggle's free tier is non-commercial** per its Terms of Use (22 June
  2025), so the Kaggle path is for personal use only.
