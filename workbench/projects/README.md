# projects/ — project pointers and companion experiments (layer 3)

A project overlay — status register, handoff, task board, decision log, IDs,
versions, machine facts — **lives in the project's own repository**.

The three earlier portable project drop-in folders have been migrated out of
Dionysus into their destination repositories and removed here on 2026-10-23
(with the skills' own retrospective journal preserved at
`skills/SKILL_DEFECT_LOG.md`):

| Project | Repository | Status in Dionysus |
|---|---|---|
| gifscythe — Qt 6 / CMake / C++ GUI over the `gifsicle` CLI; proving ground for `skills/qt6-cmake-cpp` | https://github.com/freeforall1932-design/gifscythe | Migrated; local drop-in removed (`skills/SKILL_DEFECT_LOG.md` kept in `skills/`) |
| shotgun-king-anew — Lua 5.1/LuaJIT mod (`sk-rework`) for Shotgun King's SUGAR engine | https://github.com/freeforall1932-design/shotgun-king-anew | Migrated; local drop-in removed |
| Odysseus API model team kit — free-API AI team kit (provider pool, adaptive council, model scout + harness) | https://github.com/freeforall1932-design/odysseus-fork-but-api-dev | Migrated; local drop-in removed |
| redraw-harness — localized 2D manga/anime redraw with mask preservation | https://github.com/freeforall1932-design/koboldcpp (redraw project) and https://github.com/freeforall1932-design/nh-dw-2.0 (redraw endpoint) | Migrated; local project and workflow removed on 2026-12-24; live GPU/E2E remains unverified |
| binance-intel — stdlib Python that gathers free Binance data (spot, futures, TradFi stock perps, Ondo tokenized stocks, on-chain intel) plus SEC EDGAR company financials, and processes it into snapshots, signals, reports and alerts; plus a dated survey of Binance AI Pro / Bibi features | in-repo companion under `projects/binance-intel/` | Active here: `projects/binance-intel/README.md`, `projects/binance-intel/BINANCE_AI_PRO_FEATURES_2026-11-27.md`, `projects/binance-intel/ENDPOINTS.md` |
| browser-visit-archive — research scaffold for transparent, user-authorized visit logs, offline page snapshots, SPA route states, and USB export; no recorder implemented | in-repo companion under `projects/browser-visit-archive/` | Active here: `projects/browser-visit-archive/README.md`, `PLAN.md`, `RESEARCH_2026-12-13.md` |
| kobold-cli — KoboldCpp on Google Colab as a pooled API endpoint for the AI team | in-repo companion under `projects/kobold-cli/` (adapted from https://github.com/LostRuins/koboldcpp `concedo` @ `f41f621`) | Active here: `projects/kobold-cli/README.md`, `projects/kobold-cli/kobold-cli.ipynb`, `projects/kobold-cli/COLAB_LINK.txt`, `projects/kobold-cli/COLAB_NOTEBOOK_DISSECTION_2026-10-18.md` |
| kazusa — pinned multi-agent world simulator source and local-first/provider research | https://github.com/f1yingbanana/kazusa.git (submodule `upstream/` at `158ef70454b8beaa323fa1bcc02884b465de5d8a`) | Active here: `projects/kazusa/README.md`; source initialization and research limits are documented there |
| indicator-engine — clean-room indicator engine targeting numeric parity with TradingView's built-ins (Tier 1: SMA/EMA/RSI/MACD/BB/ATR/VWAP; Tier 2: Stochastic/ADX/Supertrend/Ichimoku) | in-repo companion under `projects/indicator-engine/` | Active here: `projects/indicator-engine/README.md`, `projects/indicator-engine/PLAN.md`, `projects/indicator-engine/STATUS.md` |
| foreign-dub-foundation — Windows-first foreign→English subtitle translator, near-live interpreter, and batch dub foundation (plan + M0 docs + PySide6 prototype) | in-repo companion under `projects/foreign-dub-foundation/` | Active here: `projects/foreign-dub-foundation/README.md`, `PLAN.md`, `docs/`, `prototype/` |
| gdrive-pdf-rescue — one TypeScript engine that rebuilds a PDF from Google Drive/Docs/Classroom view-only previews (page plan, virtualisation, invisible text layer), shipped as a desktop userscript, a 1DM/Android userscript, a console snippet, a bookmarklet and a Chromium extension; merges eight collected scripts with tests and a release gate | in-repo companion under `projects/gdrive-pdf-rescue/` | Active here: `projects/gdrive-pdf-rescue/README.md`, `CHANGELOG.md`, `docs/SOURCES.md`, `docs/1DM.md`, `docs/MEASUREMENTS.md` |
| soundboard-porter — use one server's custom soundboard sounds in another server's voice channel without Nitro: feasibility write-up over the official Soundboard REST surface (send-soundboard-sound + source_guild_id vs the support FAQ's Nitro gate), a port route (dropped: no bot access) and a no-leak fallback (local sound library played through a virtual microphone gated by push-to-talk); P0 extraction/library tool and P1 pad shipped (capture parser, hand-drop indexer, overlay + VB-Cable mixer with PTT mic ducking; 60 offline tests), Windows live test (R7) pending | in-repo companion under `projects/soundboard-porter/` | Active here: `projects/soundboard-porter/README.md`, `projects/soundboard-porter/PLAN.md`, `projects/soundboard-porter/soundboard_porter/`, `projects/soundboard-porter/tests/` |
| trading-stack — one folder, three upstream layers pointed at (not cloned): `fincept-data` (FinceptTerminal data core), `vibe-trading-hq` (Vibe-Trading processing headquarters), `camofox-fetch` (camofox-browser outside-data fetcher); pointer + diff workflow with pins in `manifest.json`, planning/feasibility/prior-art in `PLAN.md` | pointers to https://github.com/Fincept-Corporation/FinceptTerminal, https://github.com/HKUDS/Vibe-Trading, https://github.com/jo-inc/camofox-browser | Active here: `projects/trading-stack/README.md`, `PLAN.md`, `manifest.json` |

Cross-project historical sweep: `projects/CODEBASE_SWEEP_AUDIT_2026-10-18.md`
records the 2026-10-18 stale-file, missing-logic, upgrade, and bug sweep before
the migrated project folders were removed.
