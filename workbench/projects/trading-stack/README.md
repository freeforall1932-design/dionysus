# trading-stack — one project folder, three layers (pointers, not clones)

Three upstream repos, pointed at (not cloned), each with a distinct role in a
trading-agent stack. Full rationale, feasibility and prior art: [PLAN.md](PLAN.md).
Exact pins: [manifest.json](manifest.json).

| Folder | Upstream repository | Role |
|---|---|---|
| `fincept-data/` | https://github.com/Fincept-Corporation/FinceptTerminal | **Data** — market/financial data core |
| `vibe-trading-hq/` | https://github.com/HKUDS/Vibe-Trading | **Headquarters** — processing: research, strategy, backtest, agent teams |
| `camofox-fetch/` | https://github.com/jo-inc/camofox-browser | **Outside fetcher** — stealth browser for bot-walled/JS/login pages |

```
camofox-fetch/  ── outside web data (local & unlimited; Jina read_url is ──┐
                   only the keyless 20 RPM fast path)                     ▼
fincept-data/   ── market/financial data core (free path) ──►  vibe-trading-hq/
                                                             (processing HQ)
```

## Working model: pointers + diffs (no clones)

The folders are namespaces for **our** files; upstream is fetched on demand.

- **Edit a repo's file:** fetch the pristine copy at the pinned sha into
  `<layer>/.base/<path>` (via `gh api repos/<owner>/<repo>/contents/<path>?ref=<sha>`),
  keep our edited copy at `<layer>/<path>`, and the diff is
  `git diff --no-index <layer>/.base/<path> <layer>/<path>`.
- **Upstream shipped a commit:** detect with a commits API call, re-fetch the
  files we touch into `.base/`, three-way reconcile with
  `git merge-file <working> <old-base> <new-base>`, then re-pin `pinned_sha`
  in `manifest.json`.
- **New files from no repo:** inside the matching layer's folder if they
  belong to exactly one upstream repo; otherwise shared glue at this folder's
  root (e.g. `integrations/`).
- **Need to build/run something:** materialize a temporary checkout under
  `materialized/` (gitignored), apply our patchset there, test, port results
  back as diffs. Fork upstream instead once a change exceeds ~10 files.

## Fetch status / pins (2026-12-12)

| Layer | Pinned commit | Date | License |
|---|---|---|---|
| `fincept-data/` | `2ab7fe8463a52b2e51937cf69c38739901fdd92a` (main) | 2026-12-10 | AGPL-3.0 |
| `vibe-trading-hq/` | `c7cd7c46a82762206e60f6db00f437e9456f9cdd` (main) | 2026-12-11 | MIT |
| `camofox-fetch/` | `31376c27db94204ffdc635ae71a7f61328e91a5e` (master) | 2026-11-10 | MIT |

## Repo hygiene

- Everything in this folder is tracked in Dionysus — our diffs are the
  deliverable. Upstream content appears only as `.base/` copies of files we
  actually touch, plus temporary `materialized/` checkouts (gitignored).
- FinceptTerminal is **AGPL-3.0** (strong copyleft on distribution); Vibe and
  camofox are **MIT**. See PLAN.md §3.
