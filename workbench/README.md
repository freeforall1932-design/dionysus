> **2026-10-23 cleanup update:** the three portable project drop-in folders
> (`gifscythe`, `shotgun-king-anew`, and `Odysseus API model team kit`) have been
> migrated to their own repositories and removed from Dionysus. Root `skills/`
> remains the live canonical skills catalog (including `skills/SKILL_DEFECT_LOG.md`),
> and `workbench/skills` remains its compatibility symlink.

# workbench — everything in this fork that is not upstream Dionysus

Upstream `pewdiepie-archdaemon/dionysus` is a Hyprland dotfiles repository
(`assets/`, `dotfiles/`). This fork keeps reusable skills in root `skills/` and
remaining experiments/tools under `workbench/` (gated by
`.github/workflows/skills-gate.yml`). All unit paths below are relative to
`workbench/`.

## Triage first — what to open, what to skip

Each unit below is self-contained: one skill, one project, one research page,
one tool. Nothing here needs another unit except the always-on process layer.
`index.json` holds the same table machine-readably (`read_when` / `skip_when`
per unit) and the gate fails if a unit is missing from it or from this page.

| Unit | Open it when | Skip it when |
|---|---|---|
| `skills/universal-agent-context` | every session in one of the owner's repos | never (always on) |
| `skills/lua-game-modding` | Lua mod hooks, engine boundaries, input safety or fake-engine tests | no Lua game mod involved |
| `skills/qt6-cmake-cpp` | the build entry point is CMake + `find_package(Qt6 …)` | no Qt 6 CMake target |
| `projects/binance-intel` | gathering/processing Binance crypto or stock data for free (incl. SEC EDGAR company financials), or what Binance AI Pro / Bibi can do | anything not about Binance market data |
| `projects/browser-visit-archive` | transparent, user-authorized browser visit logging, offline page snapshots, SPA route states, and USB export research | anything else; no stealth capture, profile extraction, credential collection, or bypass of rental-PC controls |
| `projects/foreign-dub-foundation` | foreign→English subtitles, near-live speech translation, or batch dubbing foundation; M0 Google research; the PySide6 prototype under that folder | any other project; treating free-tier Google quotas or Live Translate as already verified |
| `projects/gdrive-pdf-rescue` | saving a view-only/download-disabled Google Drive, Docs or Classroom PDF, the 1DM Android userscript, or the capture engine itself (page plan, virtualisation, searchable text, measured comparison against the eight collected scripts) | any other project; do not treat live `drive.google.com` behaviour as verified — its tests use fixtures, there is no browser here |
| `projects/indicator-engine` | the multi-timeframe indicator, pattern-recall and news trading-system handoff, its plan, or adoption versus a custom build | any other project; expecting a running trading bot or the removed TradingView chart application |
| `projects/kobold-cli` | the task is KoboldCpp-on-Colab as a pooled endpoint for the AI team, or its owner test notebook | any other project; relying on the endpoint until W-021 terms evidence exists |
| `projects/litellm-gateway` | the production LLM gateway behind the customer-service backend and the 400-entity NPC/world simulation — LiteLLM proxy with PostgreSQL virtual keys and budgets, split Redis cache vs rate-limit state, the two capped key tiers, the Oracle Always Free A1 Flex deployment, rotation (a rotation plan with per-step key pools and per-key rpm/tpm budgets → generated config → drift check → deploy runbook in `projects/litellm-gateway/docs/ROTATION.md`), or checking the deploy bundle against the owner's constraints with the linter in `projects/litellm-gateway/tools/` | any other project; the bundle, linter and rotation build are built and tested but not deployed — no Oracle VM, Docker daemon, LiteLLM process, provider key, provider call or observed rotation happened here, and the v1.108.35 image pin sits above the Odysseus floor 1.100.4 but below its tested 1.113.4 — resolve the pin before deploying |
| `projects/real-video-enhancer` | the cloud video-enhancement runbook for `TNTwise/REAL-Video-Enhancer-Colab` — Colab T4 setup, the port to Kaggle GPU T4 x2, encoder preset enums, PyTorch vs TensorRT backend, two-GPU chunk-parallel render, the failure-mode table, or checking a render plan against the runbook's facts with the linter in `projects/real-video-enhancer/tools/` | any other project; the plan linter is built and tested but nothing was rendered — no GPU, Colab or Kaggle session, FFmpeg binary, model download or `rve-backend.py` run happened here, a clean linter run is not a successful render, and Kaggle's free tier is non-commercial per its Terms of Use |
| `projects/kazusa` | the task involves the pinned Kazusa project, its local-first/world-authority research, provider integrations, or the redraw migration handoff | any other project; do not treat the submodule as a live deployment or validated large-cast capacity |
| `projects/soundboard-porter` | using a server's soundboard sounds in another voice channel without Nitro: Discord Soundboard REST facts (send-soundboard-sound with source_guild_id, guild sound CRUD, CDN), the port-sounds-per-server route, the virtual-mic + push-to-talk no-leak fallback, or the sound acquisition tooling | any other project; do not treat cross-guild playback without Nitro as verified (research R1 is open), and no client mods or user-token automation without explicit owner risk acceptance |
| `projects/trading-stack` | wiring the three trading layers — `fincept-data` (FinceptTerminal data core), `vibe-trading-hq` (Vibe-Trading processing headquarters), `camofox-fetch` (camofox-browser outside-data fetcher) — via pointers + diffs (manifest.json, PLAN.md): editing a pinned upstream file, reconciling an upstream commit, MCP integration planning | any other project; cloning the upstreams or treating `materialized/` checkouts as source of truth |
| `research/modding-engines-2026-10-14.md` | choosing modding/RE tooling or a route | not about modding |
| `research/skills-repo-and-unified-2026-10-14.md` | deciding where skills live or how the process layer composes with a writing register | inside-project work |
| `research/harness-skill-support-2026-10-14.md` | installing the skills into a harness, or adding a harness profile — real skill dirs vs read-by-path vs paste-only, with sources | not about harness installation |
| `research/kazusa-town-2026-12-24.md` | what Kazusa/provider code is reusable, which upstream is current, and which parts of a 500-agent free-tier plan are safe or feasible | not about Kazusa, agent-world simulation, or provider quota architecture |
| `research/kazusa-local-first-authority-2026-12-24.md` | comparing central versus decentralized world authority, interaction approval, local-first inference with cloud fallback, and relevant upstream/downstream forks | not about Kazusa, agent-world architecture, provider routing, or fork/version selection |
| `research/kazusa-implementation-feasibility-2026-12-24.md` | what can be implemented on Kazusa, whether a small local prototype or large cast is feasible, and which runtime/provider gates apply | not about Kazusa implementation feasibility, agent-world capacity, or provider/runtime planning |
| `research/free-provider-integrations-2026-12-24.md` | auditing Gemini/OpenRouter/NVIDIA-NIM and other provider integrations across Dionysus, pinned Kazusa, linked Odysseus, and the awesome-freellm-apis catalog; environment variables, mocked tests, and official versus account-specific limits | not about implementing a provider, using real keys/live quota calls, key rotation, Colab deployment, or large-cast/decentralized-capacity claims |
| `research/cloud-video-llm-gateway-handoff-2026-12-25.md` | the consolidated cloud architecture decision behind the video-enhancement work and the LLM gateway — Colab vs Kaggle free-tier comparison, Oracle Always Free A1 specs, the two-account IP separation rule, hard constraints and rejected paths, and the next-agent refinement backlog | not about cloud GPU video work or the LiteLLM gateway; a dated survey, so re-verify every vendor claim, model slug and quota before relying on it |
| `research/repo-benefit-audit-2026-12-25.md` | which of the 62 repositories under `freeforall1932-design` needs or can benefit from the three Google Drive markdowns — the survey, the commit-authorship filter behind it, the two prepared changes, and the token-scope blocker | not asking which repository should hold the material; the prepared changes live in `projects/litellm-gateway/Oracle A1 LiteLLM + Redis + Postgres Configuration (v2)/` and `projects/real-video-enhancer/REAL-Video-Enhancer Colab & Kaggle Execution Plan/` |
| `research/trading-vision-harness-2026-12-25.md` | evaluating market-data/chart/vision/agent-harness repositories and choosing an offline data-to-chart-to-review vertical slice | not about live trading, credentials, remote-control harnesses, or claiming that a surveyed project implements all 11 timeframes and shape recall |
| `research/repo-audit-2026-12-25.md` | whether PR #21 and PR #22 clashed or deleted each other's work, and which linter rules, CI steps, guards and counts in this repository were wrong — the confirmed defect list, the fixes, and the validation evidence | not auditing the delivered material itself; use `projects/litellm-gateway/` and `projects/real-video-enhancer/` for that |
| `research/c1-c2-300-character-capacity-and-decision-2027-01-01.md` | sizing kazusa chat prompts against the 300-character rule or implementing the C1/C2 authoritative-world decision — a decision memo with evidence-tagged numbers, no live call behind them | not about kazusa prompt capacity or the authoritative-world decision; re-verify the arithmetic before relying on it |
| `research/hermes-koboldcpp-live-viewer-2027-01-01.md` | designing Hermes-style credential-pool slots, a 300-character swarm prompt or a live koboldcpp viewer website — crawled sources, duplicate-feature audit, feasibility | not about provider pools, koboldcpp or the live viewer; crawled vendor facts go stale |
| `research/post-p3-findings-and-tasks-2027-01-01.md` | picking up the post-P3 kazusa/gateway board — shipped A1–A4/D1 state, retracted asks, the fork checkout layout, cross-repo sync | not working that backlog; dated snapshot, re-verify current state first |
| `research/pr-review-2027-01-01.md` | auditing PR #31 file by file — the defects its review found and fixed, the test gaps it closed | not reviewing PR #31's delivered material |
| `research/repo-review-2027-01-02.md` | why skills-gate went red on the default branch, why the committed gdrive-pdf-rescue userscripts were stale, and the ranked 2027-01-02 fix list | not triaging the 2027-01-02 findings; read its resolution notes for what already shipped |
| `tools/magnet-excavator` | working on that tool | everything else |
| `tools/opera-sync-export` | exporting data out of Opera Sync (sync.opera.com) or processing its captures — reverse-engineered panel facts, ranked capture routes, git-ignored `inbox/` drop zone | not about Opera Sync data (its `inbox/` is private: never commit or web-upload captures) |
| `tools/project-scaffold` | creating or auditing a workbench unit — `index.json` entry, triage and project rows, the `provision.json` section/check contract | work inside an existing unit's content; every other task |

## Directory map

| Directory | What it is | Start at |
|---|---|---|
| `skills/` | **Agent skills** (compatibility symlink to root `skills/`) — the process layer (`universal-agent-context`, wrapping `UNIVERSAL_AGENT_CONTEXT_v4.md`), workload skills (`qt6-cmake-cpp`, `lua-game-modding`), and the skills defect journal (`skills/SKILL_DEFECT_LOG.md`). Gated by `skills/validate_skills.py` and `.github/workflows/skills-gate.yml`. | `skills/README.md` |
| `projects/` | In-repo companion projects (`projects/binance-intel/`, `projects/browser-visit-archive/`, `projects/foreign-dub-foundation/`, `projects/gdrive-pdf-rescue/`, `projects/indicator-engine/`, `projects/kobold-cli/`, `projects/kazusa/`, `projects/litellm-gateway/`, `projects/real-video-enhancer/`, `projects/soundboard-porter/`, `projects/trading-stack/`) and historical codebase sweep audit (`projects/CODEBASE_SWEEP_AUDIT_2026-10-18.md`). The migrated projects (`gifscythe`, `shotgun-king-anew`, `Odysseus API model team kit`, and redraw) live in their own repositories. | `projects/README.md` |
| `research/` | **Dated surveys and assessments** that back a decision, verified on the stated day; executed artefacts for one live in `research/skills-repo-compat/`. | `research/README.md` |
| `tools/magnet-excavator/` | Stdlib-only Python tool that pulls magnet links out of saved pages, with a local GUI and 156 tests (added by PR #1, moved here from the repo root). | `tools/magnet-excavator/README.md` |
| `tools/opera-sync-export/` | Research + guided-capture unit for getting personal data out of Opera Sync: verified protocol/IndexedDB facts from the panel's own JS, ranked export routes, and a git-ignored `inbox/` drop zone whose README is the owner-facing capture guide. No runnable code yet (decoders are next session's work). | `tools/opera-sync-export/README.md` |
| `tools/project-scaffold/` | Provisions and audits workbench units: writes the directory, README, `index.json` entry and both triage rows in one transaction, runs the real `validate_skills.py` gate, rolls back on failure, and re-checks each `provision.json` contract (`audit --run`). 21 tests, offline. | `tools/project-scaffold/README.md` |
| `AGENTS.md` = `CLAUDE.md` | The loader paragraph harnesses read when they work inside this folder. | — |

## Skills in one paragraph

The universal skill says *how to work* in any repo (evidence ranking, verification
ladder, truth maintenance, reporting). A workload skill says *what this kind of
work needs* (Qt 6 build/test/package facts, Lua mod safety, patterns, a lint that
can fail). The project's own repo says *where this project is* (status,
decisions, IDs). Load in that order; repository evidence outranks all three; the
owner's latest instruction outranks every document. Nothing in `skills/` names a
machine path — `validate_skills.py` fails if it does.

## Running the gate locally

```bash
python3 skills/validate_skills.py                       # frontmatter, links, machine paths, universal hash, pointers, lint self-test
python3 skills/qt6-cmake-cpp/scripts/qt_lint.py --selftest
python3 skills/qt6-cmake-cpp/scripts/qt_lint.py <path-to-a-qt-project>/src   # exit 1 on new warnings
```

No Qt, CMake or network is needed for the gate. The Qt *templates* are compiled
only inside a consuming project's CI.
