# Which project fits each of the three Drive markdowns?

**Question.** The owner supplied three Google Drive markdowns — a REAL-Video-Enhancer
Colab/Kaggle runbook, an Oracle A1 LiteLLM + Redis + Postgres configuration, and a
consolidated agent handoff report — and asked **which project fits each one**.

**Method.** All **62** repositories under the owner were enumerated and read: each
repository's full file tree was fetched, then the trees were screened for the three
signals (LLM gateway/proxy/Postgres/Redis; video/FFmpeg/upscaling/interpolation and
Colab/Kaggle; and the specific model families — RIFE, Real-ESRGAN, AnimeJaNai, GMFSS,
GIMMVFI). Shortlisted repositories were then read at source level, not by filename:
the LiteLLM pin research, the generated router config, Kazusa's provider layer,
VoiceStudio's retime service, the SD.cpp upscaler tree, and the commit authorship of
every repository.

**Date:** 2026-12-25 · **Surveyed:** 62 repositories

---

## 0. The answer

| Drive file | Fits this project | How | Why that one |
|---|---|---|---|
| `REAL-Video-Enhancer Colab & Kaggle Execution Plan.md` | **`freeforall1932-design/koboldcpp`** | **new top-level folder** `real-video-enhancer/`, beside `redraw-harness/`, `manga-translator/`, `library-app/` | It already upscales video — SD.cpp ships five upscalers (`esrgan.hpp`, `flash_vsr.hpp` + three latent) with `pipeline/video_upscale.cpp` — but has **no frame interpolation at all**. The plan fills exactly that gap, and its anime weights suit this repo's own 2D art projects |
| `Oracle A1 LiteLLM + Redis + Postgres Configuration (v2).md` | **`freeforall1932-design/odysseus-fork-but-api-dev`** | **existing structure**: a `docs/` page + a `WORKLIST.md` track — *no new folder* | It already owns the LiteLLM story: `docs/LITELLM_PIN_RESEARCH.md`, `docs/KEY_POOL.md`, the generated `config/hermes_models.yaml` router config. The gateway's virtual-key / budget / rate-limit model is the deployment half of the key-pool work already in flight |
| `Consolidated Agent Handoff Report (v2).md` | **no application repository — it fits this research page** | stays a dated page here; its *rules* travel into the two above | It is a record of decisions and rejections (hard constraints, do-not-re-propose list, Colab/Kaggle/Oracle survey, backlog), not a procedure. Filing it in an application repo would make it look current when it is dated. The account-separation and cloud-only rules it carries belong in the other two |

**Where they sit in Dionysus meanwhile** (staged for the migration, not applied to
another repository):

| Drive file | Dionysus home |
|---|---|
| the RVE plan | `workbench/projects/real-video-enhancer/` (new project folder) |
| the LiteLLM config | `workbench/projects/litellm-gateway/` (new project folder) |
| the handoff report | `workbench/research/cloud-video-llm-gateway-handoff-2026-12-25.md` (research page) |

**The fit decisions that were considered and rejected**, so they are not re-litigated:

| Rejected home | Why not |
|---|---|
| `kobold-cli` (dionysus) for the RVE plan | it is a Colab *inference* endpoint for the AI team — a source search finds **zero** video, upscale or interpolation surface. Shared platform, unrelated domain |
| `foreign-dub-foundation` (dionysus) for the RVE plan | it translates subtitles and interprets speech; its ffmpeg/frame mentions are about muxing dubbed audio into a video, not enhancing frames. At most a *consumer* of an enhanced source video |
| `nh-dw-2.0` for the RVE plan | it is the redraw *endpoint* — a browser extension plus an offline site-capture/library indexer. No video pipeline |
| `koboldcpp` for the LiteLLM config | it is an inference server, not an API gateway; there is no key pool, budget or virtual-key layer to extend |
| `kazusa-fork` for the LiteLLM config | it is a *consumer* of the gateway, not its home: its provider layer stores a custom provider's **address** on the key's auth profile, which is exactly what an OpenAI-compatible gateway endpoint plugs into. It also has zero owner commits |
| `chatbox` / `SillyTavern` for the LiteLLM config | both are clients that could *point at* a gateway; neither hosts one |

---

## 1. Headline

| | Repositories | Fit |
|---|---|---|
| **Fit, confirmed from source** | `koboldcpp` (RVE plan), `odysseus-fork-but-api-dev` (LiteLLM config) | the two answers in §0 |
| **Fit, but the owner has no commits there** | `kazusa-fork`, `VoiceStudio`, `chatbox`, `universal-modder` | technically real; an upstream mirror, so it would be a PR to someone else's project |
| **No fit** | the other 56 | checked and dismissed, with the reason |

The decisive filter was **commit authorship**. A fork with zero owner commits is an
upstream mirror: putting the owner's material there is a pull request to someone
else's project, not a home for it. That is what separates `koboldcpp` (which has the
owner's `redraw-harness/`, `library-app/` and `manga-translator/` folders, and the
owner's commits from 15–21 December) from `universal-modder` (also a fork, also with
video tooling, zero owner commits).

## 1a. Where the material actually lives now

The survey answers *which project fits*. It does not mean the material has to sit
in another repository to be usable. The owner directed that the work stay in
`dionysus`, which is also the only repository the sandbox's GitHub App
installation can write to — a real ref-creation against `koboldcpp` and
`odysseus-fork-but-api-dev` returns `403 Resource not accessible by integration`
even though the repository metadata reports `admin: true` for the user.

So both markdowns are now **working artifacts inside this repository**, not only
migration patches:

| | Built here | What it does |
|---|---|---|
| `projects/litellm-gateway/` | `deploy/docker-compose.yml`, `deploy/litellm_config.yaml`, `deploy/.env.example`, `deploy/virtual_keys.json` | the deployable bundle, byte-identical to the fenced blocks in the Drive file |
| | `tools/lint_gateway.py` | checks the bundle against every hard rule in the source documents: no floating image tag, the split Redis eviction policies, Postgres mandatory for virtual keys, `enforce_model_rate_limits` on, a fallback on a *different* provider, the combined virtual-key RPM inside the shared 60 RPM tier, no secret in the example env |
| | `tools/gateway_yaml.py` | a standard-library YAML reader, because the gate installs no third-party packages; proven to agree with PyYAML on both real deploy files |
| | `tests/` | 56 tests, each rule paired with a negative test proving it fires |
| `projects/real-video-enhancer/` | `tools/runbook.py` | the runbook's exact preset enums, verified model filenames and disk rules, transcribed as data, plus the pure helpers for the two-GPU split and the pre-concat stream-signature check |
| | `tools/lint_runbook.py` | checks a render plan against those facts before a Colab or Kaggle session is spent on it |
| | `plans/` | two example render plans, one per backend |
| | `tests/` | 37 tests, including a check that every transcribed enum still appears in the source Markdown |

Both test suites run in the `skills-gate` CI workflow, so a bad edit fails the
gate rather than a live session.

The prepared patches for the two other repositories remain in place, under the
folders named after the Drive files, for a later migration the owner directs.

**Not verified here:** nothing was deployed and nothing was rendered. No Oracle
VM, Docker daemon, LiteLLM process, provider call, GPU, Colab session, Kaggle
session or FFmpeg binary was involved. The linters check the *shape and the
rules* of a plan or a bundle, never that it runs.

## 2. Change prepared and verified

### `odysseus-fork-but-api-dev` ← the LiteLLM gateway + the handoff constraints

**Why it fits.** This is the AI-team / API-dev repo, and it already holds the pieces
the gateway config completes: `docs/LITELLM_PIN_RESEARCH.md` (the LiteLLM version
audit), `docs/KEY_POOL.md`, and the generated `config/hermes_models.yaml` router
config that uses the same `LITELLM_MASTER_KEY` pattern. The owner's active work here
is *already* about keys and limits — Track B rotates pooled keys, B12 adds a
ciphertext-keyed fingerprint cache, Track E1 ships `enforce_model_rate_limits` — so
the gateway's virtual-key/budget/rate-limit model is the missing deployment half of
work already in flight. It is the owner's most active repository (commits on
2026-12-25).

**What it adds.** `docs/ORACLE_A1_LITELLM_GATEWAY.md`, plus Track F in `WORKLIST.md`,
plus a pointer from `docs/LITELLM_PIN_RESEARCH.md`, a README nav link, and
**`GATEWAY_HANDOFF.md`** — the pickup brief for a fresh agent session.

**The pickup brief.** The repository's own convention is that a fresh agent reads
`SESSION_HANDOFF.md` first and then `WORKLIST.md`. So the brief is reachable from
both entry points: the README nav links it, and the first line of Track F names it
as the entry point. `SESSION_HANDOFF.md` itself is deliberately **not** modified —
it is a living document rewritten every session, and replacing it wholesale would
risk discarding newer work. The brief adds no new task: it sequences the existing
F1–F5 items, states the acceptance line for each, and lists what must **not** be
claimed as verified.

**What the change had to get right** — both were found by reading the repo, not the
markdown:

1. **The pin conflicts.** The captured image tag `v1.108.35` sits **above** this
   repo's enforced floor (`1.100.4`) but **below** its tested/target version
   (`1.113.4`), and was never audited here. A config that pins an unaudited version
   of the same package is a regression against a repo that already reasons about
   advisories — so the decision (bump, or audit and pin it) is recorded as a
   blocking task, F1.
2. **The two LiteLLMs must not be merged.** `config/hermes_models.yaml` is generated
   from `.env` by `src/hermes_models.py`; the gateway's `litellm_config.yaml` is
   hand-maintained on another host. Conflating them is the obvious mistake, so the
   boundary is documented in both the doc and a guard task (F5).

**Staged for that project:** `workbench/projects/litellm-gateway/Oracle A1 LiteLLM + Redis + Postgres Configuration (v2)/` —
a folder named after the Drive file it comes from. It holds the `git format-patch`
(so the commit message survives `git am`), the **final-state tree** of all five
destination files at their destination paths, `drop-in/APPLY.md`, and
`drop-in/MANIFEST.sha256`. Verified end-to-end on 2026-12-25: a fresh clone of
`main` (`683ddbc`) + `git am` of the patch reproduces the stored tree exactly.
**Issue #36** was opened on the repo; the branch could not be pushed (see §5).

The patch was re-verified against **both** `683ddbc` (the base it was built on)
and the current `main` tip `e5238b9`, because `README.md`, `WORKLIST.md` and
`docs/LITELLM_PIN_RESEARCH.md` are byte-identical at those two commits — so the
patch applies cleanly either way, and the resulting tree matches the drop-in
byte-for-byte in both cases.

### `koboldcpp` ← the video runbook, because of a verified gap

**Why it fits.** The repo already upscales video locally: SD.cpp ships five
upscalers under `otherarch/sdcpp/src/model/upscaler/` — `esrgan.hpp` (Real-ESRGAN
class), `flash_vsr.hpp` (video upscaler), `h3_latent_upscaler.hpp`,
`ltx_latent_upscaler.hpp`, `mosr.hpp` — with the pipeline at
`otherarch/sdcpp/src/pipeline/video_upscale.cpp`.

It has **no frame interpolation**. A source-wide search across the tree for RIFE,
GMFSS, GIMMVFI or any frame-interpolation path returns nothing; every "interpolate"
hit is tensor/positional math (`ggml_interpolate`, context-length extrapolation,
latent upsampling), never optical-flow frame synthesis. The repo can make a
low-resolution clip bigger but cannot make a 24 fps clip *smooth* — no slow motion,
no frame-rate conversion, no judder removal. The plan fills exactly that gap, on
Colab T4 / Kaggle GPU T4 ×2.

Two further connections are specific to this repo rather than generic:

- The anime weights (**AnimeJaNai**, ModernSpanimation, SPAN/Nomos, BHI) are trained
  for 2D anime material, which is what this repo's own art-side projects deal with
  (`redraw-harness/` repairs black bars, blur and mosaic regions in 2D art;
  `manga-translator/` translates it). SD.cpp's generic ESRGAN is not.
- The repo already establishes the pattern this would follow: a top-level project
  folder (`redraw-harness/`, `manga-translator/`, `library-app/`) with `README.md`,
  `PLAN.md`, `BACKLOG.md`, `RESEARCH.md`, a `config.example.json`, and a CI workflow.

**The fit is partial, and the split is deliberate.** SD.cpp's video path is
**local**-GPU; the runbook is **cloud-only** by owner requirement. So the runbook is
staged in KoboldCpp as a *clearly separated cloud companion*: local SD.cpp
encoding/upscale stays the local path, and RIFE / GMFSS / GIMMVFI interpolation is
cloud-only. Adding frame interpolation to SD.cpp is a different and much larger
project and is deliberately **not** attempted — it is tracked as item **I-2** in the
drop-in's `BACKLOG.md`, and the "which path do I use" decision is checkpoint
**CP-6**, a documentation checkpoint on purpose. No other repository in the survey
has a stronger media/encoder/Colab home: `nh-dw-2.0` was checked and has no
video-related path at all.

**Staged for that project:** `workbench/projects/real-video-enhancer/REAL-Video-Enhancer Colab & Kaggle Execution Plan/` —
a folder named after the Drive file it comes from. It holds the `git format-patch`
(so the commit message survives `git am`), the **final-state tree** of all six
destination files at their destination paths, `drop-in/APPLY.md`, and
`drop-in/MANIFEST.sha256`. Verified end-to-end on 2026-12-25: a fresh clone of
`concedo` (`1c314e9`) + `git am` of the patch reproduces the stored tree exactly.

**The six files form a pickup brief, not just documentation.** They follow that
repository's existing companion-folder convention — the same shape as
`library-app/` (`HANDOFF.md`, `WORKLIST.md`, `WORKLOG.md`) and `redraw-harness/`
(`PLAN.md`, `BACKLOG.md`, `RESEARCH.md`):

| Destination path | Role |
|---|---|
| `real-video-enhancer/HANDOFF.md` | **start here** — the session-handoff brief for a fresh agent |
| `real-video-enhancer/PLAN.md` | checkpoints CP-0…CP-6, each with an explicit gate |
| `real-video-enhancer/BACKLOG.md` | every item not shipped, in house format |
| `real-video-enhancer/RESEARCH.md` | model inventory, encoder presets, platform limits |
| `real-video-enhancer/README.md` | the folder guide |
| `real-video-enhancer/REAL-Video-Enhancer Colab & Kaggle Execution Plan.md` | the runbook, byte-identical to the Drive original |

### The handoff report ← fits no application repository, by design

The consolidated report has **no target repository**, and that is a decision rather
than a gap. It is a dated record of what was decided and what was rejected, so it
belongs in `research/`, where it can be cited and where its age is visible; putting
it into an application repository would make it look current when it is not.

What does travel from it is the content that has to travel: the hard constraints, the
rejected architectures, the account rules, the deprecation watch and the reference
tables. Those are extracted into
`workbench/research/cloud-video-llm-gateway-handoff-2026-12-25/` — also a folder named
after the Drive file — with a table mapping **each constraint to the prepared change
that implements it**, so no rule is lost and each one is traceable.

**Retention decision: kept, not deleted.** It is not a third application change and
it is not a pending task. Its section 5 "Refinement Backlog for Next Agent" carries
four items, and each is now traceable into a prepared drop-in — so keeping the report
loses nothing operationally:

| Section 5 item | Where it lives now |
|---|---|
| 1. `cosign` signature + active OpenAI/Gemini slugs | `odysseus-fork-but-api-dev` → `WORKLIST.md` **F1** |
| 2. `asyncio`/Redis worker queue, backoff, jitter, Batch API dispatch | `odysseus-fork-but-api-dev` → `WORKLIST.md` **F3** |
| 3. Test the RVE runbook's Cell 2 (`requirements.txt`, `--help`) | `koboldcpp` → `real-video-enhancer/BACKLOG.md` **V-0**, and the **CP-0** gate |
| 4. Daily off-VM `pg_dump` | `odysseus-fork-but-api-dev` → `WORKLIST.md` **F2** |

What only the report holds is the *rejection history* — why local-GPU encoding, a
GitHub-Actions encoding target and a datacenter VPN/rotating-IP proxy were ruled
out. That is exactly the content a future agent would otherwise re-propose, so
deleting it would make the other two changes less trustworthy, not more.

## 3. Real fit, but not the owner's work

Each of these is a **technical** fit that the three markdowns genuinely support. None
has a single owner-authored commit, so each would be a pull request to an upstream
project rather than a home for the material. They are listed so the decision is the
owner's, not omitted.

| Repository | Fit | Evidence | Blocker |
|---|---|---|---|
| `kazusa-fork` | **The gateway's own second workload.** The handoff report names a "400-entity NPC/world sim" served by the gateway; this is the world simulator. Kazusa's provider layer (`apps/kazusa/plugins/kazusa/src/providers/custom.ts`) stores a custom provider's **address**, models and key on the key's auth profile — exactly the shape an OpenAI-compatible gateway address takes, and its `gateway-config.ts` is about the *OpenClaw agent gateway*, not an LLM proxy, so the two must not be conflated | read at source | 0 owner commits; the owner's Kazusa work lives in `projects/kazusa/` here and in a pinned submodule |
| `VoiceStudio` | **The retime problem.** `backend/services/video_retime.py` fits dub audio to video by stretching the video with ffmpeg `setpts` — which judders. RIFE-style frame interpolation is the correct way to re-time without judder. It also has `video_context.py`, `media_tools.py` and a bundled pinned-FFmpeg policy (`ffmpeg_utils.py`) that a runbook would need to respect | read at source | 0 owner commits; upstream is `debpalash/VoiceStudio` |
| `chatbox` | **An OpenAI-compatible consumer.** `src/shared/models/openai-compatible.ts` accepts a custom base URL, and this repo's Track D is the Chatbox work — the gateway is a natural stable endpoint for it | read at source | 6 owner commits, all binary uploads and a merge; the client needs no change, so the value is the gateway, not a patch here |
| `universal-modder` | **A showcase-video pipeline.** `examples/minecraft-gta5-passthrough/video/` (record, cut, cut_segments, director) plus a `showcase-video` skill; frame interpolation would help slow-motion capture | tree + skill read | 0 owner commits; upstream is `rehan-remade/universal-modder` |

Two further repos are **marginal** and were deliberately left alone: `ScreenToGif-fork`
(screen capture → animated GIF/video; interpolation is a different problem from GIF
encoding) and `Hentai-Park-fork` (a video *player*).

## 4. The other 56 — checked and dismissed

Grouped by why, with the check that decided it.

**Video-adjacent but not video-enhancement (6).** `gifscythe` and `Gem` (the same
Gifscythe tree) encode GIF/APNG/WebP and hand MP4 to FFmpeg — animated *image*
formats, not frame sequences to interpolate. `twitter-batch-download` looks video-heavy
(71 tree hits) but every hit is in `reference/scrapyard/rank-a-video-downloader/`; the
owner's own extension encodes APNG/GIF/WebP. `multi-site-archive-pawchive-booru-downloader`
has 26 video hits, all inside `reference/Droidbooru_2_0_9_apk/src_decompiled/` —
decompiled reference code, not the app. `ScreenToGif-fork` and `Hentai-Park-fork` are
covered in §3.

**LLM-adjacent but no gateway need (12).** `mem0-fork-` (5 LiteLLM mentions, upstream
memory layer), `Decepticon-fork-` (7 — and per odysseus Track E7 the owner already
decided the Decepticon gateway is a *separate add-on product*), `SillyTavern`,
`ChatDev`, `LMArena-fork`, `chatbox` (in §3), `I-ll-do-it-myself` (its only LLM trace
is a mock `ollama.json`), `dionysus`'s own `projects/kobold-cli`, `Gem`, `skills-repo`
(a skills catalogue, not an infra survey), `universal-modder` (in §3), and
`awesome-freellm-apis` — already tracked in odysseus Track E7, and the gateway's
provider set (Gemini, OpenAI) is paid, not in the free-tier catalogue.

**Game / RE / tooling (24).** `shotgun-king-anew`, `universal-modder` (§3),
`Skip_Wait_-_Bypass_Timers_-_Countdowns`, `secret-mashiro-fork`, `ai-game-modding-guides`,
`ida-mcp`, `ghidra-mcp`, `rea-fork`, `strix-fork`, `SkillOpt-fork`, `archify-fork`,
`Cpp2IL`, `ILSpy`, `AiPS5`/`AnyPS5`, `PortPS5`, `black-pc`, `SkyCraft-fork`,
`PukeyCheatMenu`, `project-churro`, `ai-trading-contest`, `home-equestria-fork`,
`Decepticon-fork-`, `sonarqube-fork`, `extensions-for-mihon`.

**Media / app forks with no owner work (8).** `KemonoDownloader`,
`Kemono-Downloader`, `gallery-dl`, `PixivBatchDownloader`, `nhentai-downloader`,
`Hitomi-Downloader`, `fork-hitomi-downloader-better`, `rule34video`,
`all-comic-doujin-website-archiver-for-offline-reading-GUI-Last`,
`twitter-batch-download`, `dsh-Go-fork`, `langcore-live2d-studio-fork`,
`RyzaChatAI-Assets-fork`, `ryza-ai-revive-fork`, `DiscordChatExporter`.

**Skills / other (6).** `skills`, `skills-repo`, `anti-slop-fork`, `no-ai-slop-fork`,
`Vaild` (not a repository), `odysseus-fork-but-api` — the *other* Odysseus fork, which
is the upstream mirror; the active one is `odysseus-fork-but-api-dev`, and adding the
same material to both would fork the fork.

**Duplicate Odysseus fork (1).** `odysseus-fork-but-api` — same upstream, no owner
commits on it, and `odysseus-fork-but-api-dev` already carries the team kit,
`docs/LITELLM_PIN_RESEARCH.md` and the active work. The gateway change belongs on
the `-dev` fork only.

**Verified non-fit for the *handoff report* specifically (all 62).** The report's
content is a dated architecture survey with hard constraints, a Colab-vs-Kaggle
comparison, Oracle Always Free specs, a two-account IP-separation rule, and a
refinement backlog. Its value is as a decision record, not as a procedure, so it
belongs in a dated research page (this repository) rather than in any of the 62
application repositories. The two constraints that *do* travel are the account
separation — Colab is the commercial account, Kaggle is the personal one and its free
tier is non-commercial per the Terms of Use (22 June 2025) — and the "never `:latest`"
supply-chain rule, and both are carried into the two prepared changes.

## 5. What blocked the push, and the workaround

The sandbox's GitHub App installation has **`contents:write` on `dionysus` only**.
Every other repository returns `403 Resource not accessible by integration` for a
branch write — verified individually for `odysseus-fork-but-api-dev`, `koboldcpp`,
`nh-dw-2.0`, `gifscythe` and `skills-repo`. Issue writes *are* permitted, so
**issue #36** was opened on `odysseus-fork-but-api-dev` with the full design and the
open decisions. `koboldcpp` has **issues disabled**, so there is nowhere to file it
there — its change is carried by the staged folder below.

Both changes are therefore staged here, each in a folder named after the Drive file it
comes from, following this workbench's own `research/skills-repo-compat/` convention
(`drop-in/` tree + `APPLY.md` + `MANIFEST.sha256` + a patch for review):

| Folder | Holds |
|---|---|
| `workbench/projects/litellm-gateway/Oracle A1 LiteLLM + Redis + Postgres Configuration (v2)/` | the `git format-patch`, the final-state tree of four destination files, `drop-in/APPLY.md`, `drop-in/MANIFEST.sha256` |
| `workbench/projects/real-video-enhancer/REAL-Video-Enhancer Colab & Kaggle Execution Plan/` | the `git format-patch`, the final-state tree of three destination files, `drop-in/APPLY.md`, `drop-in/MANIFEST.sha256` |
| `workbench/research/cloud-video-llm-gateway-handoff-2026-12-25/` | the travelling constraints and reference extracts, `drop-in/APPLY.md`, `drop-in/MANIFEST.sha256` — no patch, because this file proposes no repository change |

Each folder holds everything needed to rebuild the change from nothing: a fresh clone,
one `git am`, and the result is byte-identical to the stored tree. The scratch clones
the work was done in are ephemeral; **these folders are the durable record**, and the
`APPLY.md` files carry the rebuild commands.

## 6. Not verified here

- **No push was performed** to any repository other than this one, for the token
  reason in §5. The two patches were verified to apply cleanly to fresh upstream
  clones and to reproduce every file byte-identically, but they have **not** been
  reviewed by CI on those repositories.
- **No repository was run.** The odysseus change is documentation and worklist only,
  so no app/runtime validation was performed; the change states that gap explicitly.
  The koboldcpp change adds markdown only.
- **No Colab session, Kaggle session, Oracle instance, Docker daemon or provider key
  was available**, so the gateway stack has never been started and the video plan has
  never been executed. Both prepared documents carry that gap in their own text.
- **Vendor-side facts in the markdowns are dated, not verified**: the model slugs
  (`gemini/gemini-3.5-flash-lite`, `openai/gpt-4.1-mini`), the deprecation of
  `gemini-2.5-flash` (1 Dec 2026), the advisory counts for `v1.108.35`, the scope of
  the 21 Oct 2026 LiteLLM incident, and Kaggle's queue and phone-verification
  behaviour. Each needs re-checking on the deploy date; the prepared documents say
  so rather than asserting them.
- **The "0 owner commits" count** is from `gh api …/commits?per_page=100 --paginate`
  over the full history, matching commit-author names against
  `freeforall1932-design` / `free for all` / `arena*`. A repository with owner work
  under a different author spelling would be misclassified; none of the four §3
  repositories showed any owner commit under any of those spellings, and their
  recent commit lists are entirely upstream authors.
