# Kazusa

This is the Dionysus project folder for the pinned Kazusa source audit.

- Upstream: https://github.com/f1yingbanana/kazusa.git
- Pinned revision: `158ef70454b8beaa323fa1bcc02884b465de5d8a`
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

### Not yet implemented or verified

- No Dionysus Kazusa overlay, live world, local model run, real provider call,
  or large-cast deployment has been completed.
- Exact locked dependency installation and main-plugin typecheck remain runtime
  gates; the feasibility report records the substitute-related typecheck failure.
- Account quotas, hardware capacity, Colab behavior, and redraw GPU/E2E remain
  unverified.

### Next implementation steps

1. Provision the exact Node/dependencies and rerun the locked tests and typecheck.
2. Start one authoritative world with a small active LLM cast and deterministic
   background NPCs, using local inference first.
3. Add a thin provider adapter and, only if needed, an explicitly owned cloud
   fallback with mocked failure and 429 tests.
4. Add reviewed attention, clock, and context overlays; measure calls, tokens,
   latency, and memory before scaling the cast.

## Dionysus research

- [Repository and provider audit](../../research/kazusa-town-2026-12-24.md)
- [Local-first authority comparison](../../research/kazusa-local-first-authority-2026-12-24.md)
- [Implementation feasibility](../../research/kazusa-implementation-feasibility-2026-12-24.md)
- [Free provider integrations](../../research/free-provider-integrations-2026-12-24.md)

The redraw migration evidence and remaining verification limits are recorded in
the local-first authority report.
