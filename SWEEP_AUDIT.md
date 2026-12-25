# Security hardening sweep — 2026-12-25

Branch: `arena/f3322d9d-dionysus`
Base: `bffae82c64ccb5556bf80160a5231f3d85767560`
Status: security sweep prepared for pull request review.

> **Scope update (2026-12-25):** `workbench/projects/indicator-engine/` was
> repurposed into a handoff/planning project for a multi-timeframe trading system.
> The Indicator Engine section and its old commands below are historical audit
> evidence, not instructions for the current project.

This is a local security/regression sweep, not a claim that every application has
been exercised in a real browser or on Android. Tests used temporary directories
and loopback HTTP servers; no live third-party archive, exchange, or Google
service was used as a test target.

## Verified changes

### Web Archive (`web-archive/`)

- Restored crawl controls for asset mode, deduplication, minimum asset size,
  request delay, and seed-host cookie input.
- Added crawl lifecycle routing for pause/resume/cancel/retry/session resume,
  normalized saved state and assets, and preserved links-only behavior.
- Added URL/cookie host validation, job/path containment, bounded request
  handling, export/delete/view protections, and safe DOM rendering.
- Non-loopback serving now requires `ARCHIVE_API_TOKEN`. The UI exchanges a
  token at `/api/auth`, stores the bearer value only in session storage, removes
  it from the URL fragment, and sets an HttpOnly `SameSite=Strict` cookie for
  ordinary same-origin archived-page links. Bearer and cookie authentication
  are both checked by the server.
- Added offline security/crawl regressions, including cookie issuance and
  authenticated API access.

Local result: **12/12 unittest tests passed**. Python compilation, inline
JavaScript syntax checking, and the absolute-path jsdom UI smoke passed
(`ARCHIVE UI SMOKE PASS`). The jsdom smoke is not a real-browser certification.

### Subtitle Studio (`workbench/projects/foreign-dub-foundation/prototype/`)

- Hardened static-asset and media containment, authenticated blob downloads,
  non-loopback bearer authentication, Host/Origin checks, and browser token
  handling. Public static assets remain available without weakening media or
  API authorization.

Local result: **67/67 tests passed**, including the positive non-loopback token
API regression. Inline JavaScript syntax checking passed.

### Magnet Excavator (`workbench/tools/magnet-excavator/`)

- Added validated HTTP(S) redirects, fail-closed qBittorrent redirects,
  bounded streamed/decompressed/API reads, gzip limits, and CLI/GUI URL,
  upload, tracker, and qBittorrent validation.
- Added loopback redirect, gzip, qBittorrent, and GUI security regressions.

Local result: **152/152 tests passed** across the core, GUI, and security suites.

### Indicator Engine (`workbench/projects/indicator-engine/`)

- Made synthetic interval fallback truthful, including re-timing and explicit
  source/requested-interval metadata.
- Hardened chart/settings rendering of persisted values. Study settings are
  normalized against their schemas; malformed preset/store entries are dropped
  or normalized instead of reaching the UI, and preset dictionary names cannot
  mutate its prototype.

Local result: `npm run check` passed end to end: schema/doc/backlog checks,
**130/130 Node tests**, jsdom smoke, parity self-test, render check, and five
visual regressions with zero changed pixels. JavaScript syntax checks and
`git diff --check` passed. This remains jsdom/canvas verification, not a real
browser run.

### Binance Intel and Soundboard Porter

- Binance processed-name sanitization and Soundboard extraction/library/runner
  containment and state handling were hardened with regression tests.

Local results: **Binance 59/59** and **Soundboard 66/66** tests passed. The
Soundboard suite prints expected missing-file diagnostics while passing.

### Android (`saucenao-android/`)

- Added WebView file/content access restrictions, cross-origin iframe blocking,
  cookie pair scoping, persistable document URI handling, and restoration checks
  for saved image permissions.

These are source/test changes only. **No Android runtime or Robolectric run was
available in this environment** (no usable Java/Gradle/Android SDK toolchain was
found), so cookie, WebView, URI, and document-grant behavior still needs an
Android/device test.

### Drive/PDF Rescue (`workbench/projects/gdrive-pdf-rescue/`)

- Locked dependencies installed; unit tests and strict TypeScript checking
  passed.

Local results: **24/24 unit tests passed** and `npx tsc -p tsconfig.json
--noEmit` passed. The documented `build/build.mjs` and shipped extension/build
sources are absent, so the build/release/smoke path remains unverified rather
than being represented as passing.

## CI and documentation

- `.github/workflows/skills-gate.yml` now includes `test_magnet_security.py`.
- Added `.github/workflows/web-archive.yml` for compile/offline tests and launcher
  syntax.
- Added `.github/workflows/gdrive-pdf-rescue.yml` for locked-install unit tests
  and strict TypeScript checking. Its comments explicitly leave the missing
  build/release path as a follow-up.
- Existing subtitle and Android workflows were inspected; no remote CI run was
  performed in this session.
- Root packaging checks passed: **5/5 tests**, workbench skill validation
  **450/450**, and portable skill validation **74/74**. The generated ZIP was
  verified after extraction with SHA-256 `d2dfe96e13ebccc107dfb5e7baef64f9a90c7afac8a1e6b01dd6f0fa7ba2cf9c`.

## Reproduce the main local checks

Run these from the repository root; each project command uses a subshell so its
working directory does not affect the next command:

```sh
(cd web-archive && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q)
(cd workbench/projects/foreign-dub-foundation/prototype && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q)
(cd workbench/tools/magnet-excavator && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -q test_magnet_excavator test_magnet_excavator_gui test_magnet_security)
# Historical only: the old Indicator Engine command was removed after repurposing.
(cd workbench/projects/binance-intel && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q)
(cd workbench/projects/soundboard-porter && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q)
(cd workbench/projects/gdrive-pdf-rescue && npm ci --ignore-scripts --no-audit --no-fund && npm test && npx tsc -p tsconfig.json --noEmit)
python3 -m unittest -v test_package_dropins
python3 skills/validate_skills.py --quiet
python3 skills/validate_skills.py --root . --layout portable --quiet
git diff --check
```

Generated dependencies and artifacts remain ignored and are not deliverables.

## Outstanding verification / follow-up

1. Run the Android unit/Robolectric and device tests, especially WebView
   cookies, iframe navigation, URI grants, and process restoration.
2. Run real-browser checks for the archive and Subtitle Studio; jsdom does not
   exercise all browser cookie, CSP, navigation, or canvas behavior. The old
   Indicator UI was removed when that project was repurposed.
3. Restore or intentionally remove the missing Drive/PDF `build/build.mjs` and
   extension sources, then run the shipped build and release smoke test.
4. Run the new/changed GitHub Actions workflows on the final revision and review
   their results; no remote CI success is claimed here.
5. Review the pull request and merge only on owner direction; do not merge
   automatically as part of this sweep.
