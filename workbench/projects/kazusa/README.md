# Kazusa

This is the Dionysus project folder for the pinned Kazusa source audit.

## Authoritative plan (2027-01-01)

**Google Drive `KAZUSA_PLAN.md`** (Dec 31, 2026,
[open doc](https://docs.google.com/document/d/1Zg3jdFp7wki7LlnDILwAM8k3xsuCBzS4/edit))
is the **single authoritative plan** for the Kazusa thread. It supersedes and
replaces the older `PLAN` / `PROVIDERS` / `SWARM` documents:

- Drive `SWARM_PLAN.md` — historical, superseded design draft (archived).
- `FACILITATION_PLAN.md` (in-repo, Dec 29) — **archived** historical snapshot;
  useful context, not a source of current requirements.
- `WORKLIST.md` (in-repo) — executable tracking list derived from the
  authoritative plan (P0–P3, with the parallelism plan summarized there).

When a conflict exists, Drive `KAZUSA_PLAN.md` wins; open questions are
tracked in `WORKLIST.md`.

## Quick start

```sh
bash workbench/projects/kazusa/scripts/bootstrap.sh  # pinned submodule + overlay deps + checks
make -C workbench/projects/kazusa check               # offline test suites only
```

See `RUNBOOK.md` for keys, runtime setup, "Thinking at once" sizing, the
shareable public live-view link, and the owner-gate checklist; `.env.example`
lists the environment variables. See `INTEGRATION.md` for how this harness
relates to your `freeforall1932-design/kazusa-fork` and how to test both.

## Related Dionysus projects — read before adding a gateway/pool/link

Work on Kazusa does **not** happen in isolation; these sibling projects exist in
this repository and already solve adjacent problems. Do not duplicate them:

| Path | What it is | Boundary |
|---|---|---|
| `workbench/projects/litellm-gateway/` | Oracle A1 LiteLLM proxy + Postgres virtual keys + split Redis, with declarative key-pool rotation (`deploy/rotation_plan.json`), linter, 134 offline tests (132 passed, 2 skipped), and its own `.github/workflows/litellm-gateway.yml` | **Production gateway** for customer service + the 400-entity NPC sim. Staged for migration to `freeforall1932-design/odysseus-fork-but-api-dev` (`MIGRATION.md`). Never merge it into this folder's Python `adapter/router.py` or Odysseus's embedded Hermes Lite router (Odysseus `GATEWAY_HANDOFF.md` F5). |
| `workbench/projects/kobold-cli/` | Colab-hosted, password-protected KoboldCpp OpenAI-style API endpoint (`COLAB_LINK.txt`) | A pooled **inference endpoint** for the AI team — not a viewer link. Koboldcpp itself has no read-only live-view URL. |
| `workbench/research/hermes-koboldcpp-live-viewer-2027-01-01.md` | Hermes/Odysseus/koboldcpp research, duplicate-feature audit, feasibility verdict, shareable-link answer | Start here before designing rotation, swarms, or live viewing. |
| `workbench/research/post-p3-findings-and-tasks-2027-01-01.md` | Cross-repo task board (A–D), withdrawn asks, evidence index | Check before starting any new Kazusa feature. |

- Upstream: https://github.com/f1yingbanana/kazusa.git
- Pinned upstream submodule revision: `158ef70454b8beaa323fa1bcc02884b465de5d8a`
- Your fork checkout: `fork/` at `6dfdbc2b057a` — **gitignored**, never committed
  (see `INTEGRATION.md` §1.1 for how its viewer model differs from the pin)
- Source submodule: `upstream/`

From the repository root, initialize the source with:

```sh
git submodule update --init --recursive
```

The submodule is source material, not a live deployment. No Kazusa application,
live provider call, or large-cast capacity claim is made by this handoff.

## Progress and handoff — 2026-12-24

**Status: the research handoff is complete; the Kazusa prototype itself is not
implemented yet.** The next session should reuse the pinned source and the
reports below rather than restart the audit.

### Completed

- Pinned and registered the upstream source, and documented its initialization.
- Completed the repository/provider, local-first authority, implementation-
  feasibility, and free-provider audits.
- Identified reusable source machinery: simulation clock/activity leases and
  arrival timers, perception coalescing, context/model selection, and brain/run
  limits.
- Recorded a focused upstream unit-test checkpoint of **615 passed, 1 skipped**
  using a temporary npm SDK substitute. This is not exact-lock or live-world
  certification.

**Re-verified 2026-12-30:** the full suite was re-run under the registry
substitute (see the runtime-gate status below) and reached **2861 passed,
3 skipped, 1 expected-fail** (2871 total; 6 failures confined to `apps/web` UI
assertion tests, not the Kazusa plugin core). This supersedes the earlier
615-passed checkpoint as the current verified signal, and is still not
exact-lock or live-world certification.

### Not yet implemented or verified

- No Dionysus Kazusa overlay, live world, local model run, real provider call,
  or large-cast deployment has been completed.
- Exact locked dependency installation and main-plugin typecheck remain runtime
  gates; the feasibility report records the substitute-related typecheck failure.
- Account quotas, hardware capacity, Colab behavior, and redraw GPU/E2E remain
  unverified.

### Runtime gate status — re-checked 2026-12-30

The submodule is initialized at the pinned revision `158ef70454b8beaa323fa1bcc02884b465de5d8a`
(`git submodule update --init --recursive` succeeds; `github.com` is reachable).
Two environment blockers are confirmed, not assumed:

- **Exact locked `npm ci` is blocked here.** The `openclaw` dependency in
  `apps/kazusa/package.json` is a direct GitHub release tarball URL
  (`github.com/f1yingbanana/nakedclaw/releases/download/.../openclaw-...tgz`). The
  sandbox cannot fetch/verify that release asset — `npm ci` fails with
  `UNABLE_TO_VERIFY_LEAF_SIGNATURE` on the download. This is a network-policy
  limit, not a Kazusa defect.
- **Node 24.16+ is not provisionable here.** Kazusa requires Node 24.16+ (or
  26.1+); the sandbox has Node 22.22.3 and `nodejs.org` is not reachable, so the
  documented runtime cannot be installed in place.

The only executable path in this sandbox is the registry substitute (point the
`openclaw` dep at the npm-registry `2026.10.5` tarball, `--ignore-scripts`), which
is what produced the verified result above. It is **not** the exact locked
install and its main-plugin typecheck is known to fail under the substitute. The
next real runtime gate (exact locked install + Node 24 + clean typecheck) must run
in an environment with `github.com` release-asset and `nodejs.org` access.

### Implemented this session

- **Step 3 — provider adapter (`adapter/`).** A stdlib-only OpenAI-compatible
  endpoint Kazusa points a custom provider's address at: local-first with an
  owned cloud fallback, explicit timeouts and input/output token budgets,
  Retry-After-aware retries, sticky per-session fallback, and idempotent
  non-streaming retries (no partial tool-call replay). 19 offline tests. See
  [`adapter/README.md`](adapter/README.md).

### Next implementation steps

1. Provision the exact Node/dependencies and rerun the locked tests and typecheck.
2. Start one authoritative world with a small active LLM cast and deterministic
   background NPCs, using local inference first.
3. ~~Add a thin provider adapter~~ — **done** (`adapter/`), pending wiring into a
   live world once the runtime gate clears.
4. Add reviewed attention, clock, and context overlays; measure calls, tokens,
   latency, and memory before scaling the cast.

## Dionysus research

- [Repository and provider audit](../../research/kazusa-town-2026-12-24.md)
- [Local-first authority comparison](../../research/kazusa-local-first-authority-2026-12-24.md)
- [Implementation feasibility](../../research/kazusa-implementation-feasibility-2026-12-24.md)
- [Free provider integrations](../../research/free-provider-integrations-2026-12-24.md)

The redraw migration evidence and remaining verification limits are recorded in
the local-first authority report.
