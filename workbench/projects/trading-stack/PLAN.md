# trading-stack — PLAN: planning, feasibility, prior art (v0.1, 2026-12-12)

**Status: planning only — no integration code written yet.** This answers three
questions: (1) how the pointer + diff workflow works without clones, (2) how
feasible the stack is and what should change to make it more feasible, (3)
whether someone already built it.

## 1. The stack (unchanged)

| Layer | Folder | Upstream | Role |
|---|---|---|---|
| Data | `fincept-data/` | Fincept-Corporation/FinceptTerminal | market/financial data core |
| HQ | `vibe-trading-hq/` | HKUDS/Vibe-Trading | processing: research, strategy, backtest, agent teams |
| Outside fetch | `camofox-fetch/` | jo-inc/camofox-browser | stealth browser for data the plain fetchers cannot reach |

## 2. Working model — pointers + diffs, no clones

### 2.1 Pointers
`manifest.json` pins each layer: repo, default branch, commit sha, license, and
the integration seam. The three folders are **namespaces for our files**, not
checkouts: a file we edit lives at its upstream-relative path inside the
matching folder (e.g. a patch to a Vibe config lives under `vibe-trading-hq/`).

### 2.2 Editing a file that belongs to a repo
1. **Fetch the pristine copy** at the pinned sha and keep it as the base:
   `gh api "repos/<owner>/<repo>/contents/<path>?ref=<pinned_sha>" --jq .content | base64 -d > <layer>/.base/<path>`
   (also record upstream blob sha in `manifest.json` under `files`)
2. **Copy to the working location and edit there**: `<layer>/<path>`
3. **The diff** = working copy vs `.base/` copy:
   `git diff --no-index <layer>/.base/<path> <layer>/<path>` — or just
   `git diff` inside Dionysus once both are committed.

### 2.3 Upstream shipped a commit — sync & reconcile
1. **Detect**: `gh api repos/<owner>/<repo>/commits/<branch> --jq .sha`
   differs from `pinned_sha` → upstream moved.
2. **Re-base**: re-fetch each file we touch from `manifest.json.files` at the
   new sha into `.base/` (old base stays as the merge ancestor).
3. **Reconcile** three-way: `git merge-file <working> <old-base> <new-base>`
   — clean merge = done; conflict = human decision.
4. **Re-pin**: update `pinned_sha` in `manifest.json`; `git diff` now shows
   exactly our reconciled patchset vs the new upstream.

### 2.4 New files that come from no repo
- Belongs to one layer's concern → **inside that layer's folder**
  (`fincept-data/…`, `vibe-trading-hq/…`, `camofox-fetch/…`).
- Shared glue between layers (wiring, configs, orchestration) → **outside the
  three folders**, at `trading-stack/` root (e.g. `integrations/`).
- Rule of thumb: if the file's purpose names exactly one upstream repo, it goes
  in that repo's folder; otherwise it is shared glue at the root.

### 2.5 Evidence (measured 2026-12-12, in this sandbox)
- Single-file fetch `gh api .../contents/package.json` → OK (content + blob sha + size).
- Pinned-sha fetch `?ref=<sha>` → OK.
- Commit-sha lookup for all three repos → OK (shas in `manifest.json`).
- Ceiling: GitHub API rate limits (~5,000 req/h authenticated) — irrelevant at
  our edit scale (a few file fetches per change).

## 3. Feasibility — honest read

### Where the pointer model fits
Surgical work — docs, configs, bug fixes, small features, and all of the
MCP wiring in §5 (which is config, not code). Diffs stay small, reviewable, and
live in Dionysus git alongside this plan.

### Where it strains — and the changes that make it more feasible
1. **You cannot build or run what you cannot check out.** Fincept is a C++
   Qt6 app; Vibe is a Python package; camofox needs `npm install`. Fix:
   hybrid materialization — when a layer must be compiled/tested, create a
   temporary shallow checkout under `trading-stack/materialized/`
   (gitignored), apply our patchset there, test, and port results back as
   diffs. Never hand-edit a large build tree in pointer mode without testing.
2. **Hand-reconciled diffs hit a ceiling.** Rule: if a layer needs more than
   ~10 files changed or a feature branch, fork it
   (`freeforall1932-design/<repo>`) and work on a branch with normal PR flow.
   Pointer mode stays for small cross-cutting tweaks; forks take over for real
   feature work. This is the main change vs. a pure diff-everything plan.
3. **Integrate before you patch.** All three seams are native MCP (§5), so
   Phase 1 is configuration with zero code patches — the cheapest, most
   feasible path. Patch only gaps that P1 exposes.
4. **Licenses constrain distribution, not local use.** FinceptTerminal is
   AGPL-3.0: local edits are fine; distributing a modified build (or serving
   it to others) obliges publishing those changes. Vibe and camofox are MIT.

### Verdict
**Feasible as planned, with the hybrid rules above.** A pure pointer+diff-only
approach would NOT be feasible for build-level work — materialization-on-demand
and the fork threshold are the two changes that close that gap.

## 4. Prior art — has anyone already built this?

Searches run 2026-12-12 (queries: Vibe-Trading + stealth/camofox; Fincept +
MCP; trading agent + stealth browser; Fincept + Vibe-Trading combine; Vibe
external MCP config).

1. **No one has built the exact three-part stack.** Zero results combining
   Fincept + Vibe-Trading + camofox; community roundups list Vibe-Trading and
   Camofox as separate entries, not an assembled pipeline ([Reddit roundup](https://www.reddit.com/r/WebAfterAI/comments/1swa0yj/10_mindblowing_opensource_ai_agent_repos_that/)).
2. **Closest prior art: QuantVibe** — Microsoft Qlib as the data/ML brain
   feeding Vibe-Trading through a ~600-line FastMCP stdio bridge with signed
   signal artifacts ([Ax3lsk3r3/QuantVibe](https://github.com/Ax3lsk3r3/QuantVibe)).
   Different data brain, same architecture pattern: *external system → MCP →
   Vibe HQ*. Proves the pattern is real and small.
3. **Vibe-Trading already fetches outside data itself — but through a
   quota-bounded cloud service.** `web_search`, `read_url` and `read_document`
   ship among its ~86 MCP tools
   ([MCP server docs](https://vibetrading.wiki/docs/latest/reference/mcp-server)),
   and `read_url` forwards every URL to Jina Reader (`r.jina.ai`) **with no
   API key in the code** — verified in
   [web_reader_tool.py at our pinned sha](https://github.com/HKUDS/Vibe-Trading/blob/c7cd7c46a82762206e60f6db00f437e9456f9cdd/agent/src/tools/web_reader_tool.py),
   i.e. the keyless **20 RPM per-IP tier that refreshes each minute**
   ([Jina Reader](https://jina.ai/reader/)). A free key adds a **one-time
   10M tokens** (≈1,300 pages) that does *not* refresh and is
   **non-commercial-only** ([pricing breakdown](https://keirolabs.cloud/blog/jina-reader-api-pricing));
   Jina itself states a paid key **does not unlock blocked sites**
   ([Jina FAQ](https://jina.ai/reader/)). Vibe's own web-reader skill warns
   that SPA pages may return only skeleton HTML and that full URLs (incl.
   query strings) leave the host to Jina
   ([web-reader skill at pinned sha](https://github.com/HKUDS/Vibe-Trading/blob/c7cd7c46a82762206e60f6db00f437e9456f9cdd/agent/src/skills/web-reader/SKILL.md)).
   → camofox is **first-class, not optional** (owner correction, 2026-12-12):
   unlimited local fetches, no per-request quota, URLs stay on-host, a real
   browser for SPA/bot-wall/login pages. Jina remains only the fast path
   *while under* its 20 RPM budget.
4. **Fincept already exposes its data as a service** — a hosted MCP server
   (440 tools + 15 quant engines, OAuth) at `enterprise.fincept.in/mcp`, but
   it requires a **paid Exclusive Pro plan** ([fincept.in/mcp](https://fincept.in/mcp),
   [fincept-mcp-docs](https://github.com/Fincept-Corporation/fincept-mcp-docs));
   a separate Data API (500+ REST endpoints, free tier with an account) and
   the AGPL repo's 100+ connectors + in-app MCP bridge are the free/self-host
   alternatives ([review](https://www.ithub.directory/trading-market-analytics/fincept-terminal)).
5. **Vibe-Trading natively consumes external MCP servers** —
   `~/.vibe-trading/agent.json` `mcpServers` injects remote tools into every
   run as `mcp_<server>_<tool>`, and swarm workers accept operator-configured
   MCP tools with the trust boundary pinned
   ([PR #142](https://github.com/HKUDS/Vibe-Trading/pull/142),
   [docs mirror](https://skills.lc/muhamedsohaib/Vibe-Trading/muhamedsohaib-vibe-trading-agent-skill-md)).
   → Fincept MCP and camofox MCP plug into the HQ **as configuration**.
6. **The stealth-browser field is crowded but none is trading-paired** —
   [browser-use](https://github.com/browser-use/browser-use),
   [crawl4ai](https://github.com/unclecode/crawl4ai),
   [Firecrawl](https://github.com/firecrawl/firecrawl),
   [obscura](https://github.com/h4ckf0r0day/obscura) all offer agent-grade
   scraping. Camofox stays a sound pick (C++-level fingerprint spoofing, REST
   + MCP surface) but is swappable if it underdelivers.

**Verdict:** the combination is novel; every seam already exists as MCP; the
nearest built system (QuantVibe) wires a *different* data brain into the same
HQ. We are mostly configuring, then patching only real gaps — which is the
most feasible version of this idea.

## 5. Proposed phased plan (for owner approval)

- **P0 — done today:** clones removed; pointers + `manifest.json` + this plan;
  three namespace folders in place.
- **P1 — config-only wiring (no code):** wire the **free** Fincept path —
  Data API free tier (free account) or self-hosted AGPL connectors, paid
  hosted MCP explicitly out of scope — plus camofox as an external
  MCP/HTTP tool in Vibe's `agent.json`. Smoke tests: (a) one prompt pulling
  market data through the free Fincept path, (b) one bot-walled/SPA page
  fetched through camofox where `read_url` (Jina, keyless 20 RPM) fails or
  returns a skeleton, (c) confirm the Jina fast path still works within its
  RPM budget.
- **P2 — gap patches via the pointer-diff workflow (§2):** only what P1
  reveals (e.g. a `fetch_via_camofox` wrapper tool, output normalization).
- **P3 — materialize on demand** (`materialized/`, gitignored) whenever a
  patched layer must build or run.

## 6. Decisions log and open questions

**Decided 2026-12-12 (owner):**
- **Fincept path = FREE.** Data API free tier with a free account, or
  self-hosting the AGPL repo's connectors. The paid hosted MCP (Exclusive
  Pro plan) is out of scope.
- **Fetch order: camofox first-class, Jina fast-path-only.** Jina's
  keyless 20 RPM quota refreshes per minute but is a hard throughput cap,
  its free-key 10M tokens are a one-time non-refreshing NC-licensed grant,
  and it cannot open bot-walled pages at any price — so camofox (local,
  unlimited, private) carries outside fetching; Jina is used opportunistically
  under budget. (Corrects the earlier "Jina covers most pages, camofox
  fallback" framing.)

**Still open:**
- **Overlap:** Vibe's 29 free loaders already cover US/HK/CN/crypto/futures —
  when should the Fincept layer win? (deeper history, filings, macro series,
  15 quant engines) Define 2–3 scenarios where Fincept is the required source.
- **Do we ever need the Fincept desktop app itself?** Pointer mode cannot run
  a Qt build — if yes, that layer always materializes.
- **Rate limits:** GitHub API per-file fetches are fine at our scale; bulk
  operations should materialize instead. Camofox's first run downloads a
  ~300 MB engine (one-time, local, no quota).

## 7. References

- Fincept Terminal: https://github.com/Fincept-Corporation/FinceptTerminal
- Fincept MCP: https://fincept.in/mcp · https://github.com/Fincept-Corporation/fincept-mcp-docs
- Vibe-Trading: https://github.com/HKUDS/Vibe-Trading · https://vibetrading.wiki
- Vibe external-MCP PR: https://github.com/HKUDS/Vibe-Trading/pull/142
- camofox-browser: https://github.com/jo-inc/camofox-browser
- QuantVibe (closest prior art): https://github.com/Ax3lsk3r3/QuantVibe
