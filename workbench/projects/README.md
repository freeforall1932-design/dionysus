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
| binance-intel — stdlib Python that gathers free Binance data (spot, futures, TradFi stock perps, Ondo tokenized stocks, on-chain intel) plus SEC EDGAR company financials, and processes it into snapshots, signals, reports and alerts; plus a dated survey of Binance AI Pro / Bibi features | in-repo companion under `projects/binance-intel/` | Active here: `projects/binance-intel/README.md`, `projects/binance-intel/BINANCE_AI_PRO_FEATURES_2026-11-27.md`, `projects/binance-intel/ENDPOINTS.md` |
| kobold-cli — KoboldCpp on Google Colab as a pooled API endpoint for the AI team | in-repo companion under `projects/kobold-cli/` (adapted from https://github.com/LostRuins/koboldcpp `concedo` @ `f41f621`) | Active here: `projects/kobold-cli/README.md`, `projects/kobold-cli/kobold-cli.ipynb`, `projects/kobold-cli/COLAB_LINK.txt`, `projects/kobold-cli/COLAB_NOTEBOOK_DISSECTION_2026-10-18.md` |
| redraw-harness — standalone, embeddable localized 2D manga/anime redraw with two API endpoints and strict outside-mask preservation | in-repo companion under `projects/redraw-harness/`; optional KoboldCpp/ComfyUI backends | Foundation + CP-1 adapters/scheduler, 75 fake-server tests: `projects/redraw-harness/README.md`, `PLAN.md`, `BACKLOG.md`, `RESEARCH.md`, `redraw_harness/`, `tests/` (live model/GPU still unverified) |
| indicator-engine — clean-room indicator engine targeting numeric parity with TradingView's built-ins (Tier 1: SMA/EMA/RSI/MACD/BB/ATR/VWAP; Tier 2: Stochastic/ADX/Supertrend/Ichimoku) | in-repo companion under `projects/indicator-engine/` | Active here: `projects/indicator-engine/README.md`, `projects/indicator-engine/PLAN.md`, `projects/indicator-engine/STATUS.md` |
| foreign-dub-foundation — Windows-first foreign→English subtitle translator, near-live interpreter, and batch dub foundation (plan + M0 docs + PySide6 prototype) | in-repo companion under `projects/foreign-dub-foundation/` | Active here: `projects/foreign-dub-foundation/README.md`, `PLAN.md`, `docs/`, `prototype/` |
| trading-stack — one folder, three upstream layers pointed at (not cloned): `fincept-data` (FinceptTerminal data core), `vibe-trading-hq` (Vibe-Trading processing headquarters), `camofox-fetch` (camofox-browser outside-data fetcher); pointer + diff workflow with pins in `manifest.json`, planning/feasibility/prior-art in `PLAN.md` | pointers to https://github.com/Fincept-Corporation/FinceptTerminal, https://github.com/HKUDS/Vibe-Trading, https://github.com/jo-inc/camofox-browser | Active here: `projects/trading-stack/README.md`, `PLAN.md`, `manifest.json` (upstream fetched on demand via `gh api`, never cloned) |

Cross-project historical sweep: `projects/CODEBASE_SWEEP_AUDIT_2026-10-18.md`
records the 2026-10-18 stale-file, missing-logic, upgrade, and bug sweep before
the three migrated project folders were removed.
