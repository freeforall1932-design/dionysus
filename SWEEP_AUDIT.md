# Security hardening sweep — 2026-12-26

Branch: `arena/849a59c4-dionysus`
Base: `fc642e215867dd58376bbe91f0f7e6a6be2d2908`
Status: 13 audit findings implemented across five areas; not yet merged.

> **Read the 2026-12-26 sweep below first.** The 2026-12-25 record that
> follows is kept as dated history: its counts describe that revision, not
> this one.

## 2026-12-26 sweep

Thirteen findings were selected for implementation and split into five
clusters: the web archive's SSRF and download path, the foreign-dub media
lifecycle, the Google Drive PDF rescue delivery chain, the Qt 6 / CMake
template restoration, and Android lifecycle safety.

### Web Archive (`web-archive/`)

- **SSRF default-deny.** The crawler no longer fetches loopback, private,
  link-local or otherwise reserved targets. `ARCHIVE_ALLOW_PRIVATE=1` is the
  single, explicit override; the default is to refuse.
- Malformed request fields are rejected with **HTTP 400** instead of
  surfacing as a dropped connection.
- Downloads are **streamed** to disk with a `Content-Length` and bounded
  chunked reads, not loaded whole into memory.
- `fetch_ytdlp.py` installs a **pinned** yt-dlp and verifies its SHA-256
  before use. Pin: `2026.12.12`; Linux
  `64dc23fcd1838b1c085d20b4e60c63add7d8847f93348f58f28dc91ddf9a07cf`;
  Windows
  `4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6`.

Local result: **24/24 unittest tests passed** (up from 12/12), covering SSRF,
malformed input, streaming, redirects, jobs and the pin.

### Subtitle Studio (`workbench/projects/foreign-dub-foundation/prototype/`)

- Media lifecycle: a **total quota** (optional and unlimited by default, so
  videos stay uncapped), **retention** of completed outputs, and cleanup that
  removes stale **scratch and work** directories without touching a completed
  output. The scratch root is managed, not caller-supplied.

Local result: **76/76 tests passed** (up from 67/67).

### Drive/PDF Rescue (`workbench/projects/gdrive-pdf-rescue/`)

- Four delivery targets now exist (desktop userscript, 1DM userscript, console
  bundle, bookmarklet) plus a **Chromium MV3 extension** with a popup bridge;
  the 1DM userscript uses its own transport.
- The release build is **reproducible**, **scrubs CDN references** from the
  shipped bundles, and writes a `SHA256SUMS.txt`. The release gate refuses a
  bundle that still points at a CDN, uses `@require`, `eval(` or
  `new Function(`.
- CI is split into separate unit/type and release-build/smoke jobs, with
  reproducibility verification and artifact upload.
- **Ignore-rule fix:** `workbench/.gitignore` ignores every `build/`
  directory, which silently excluded the project's own
  `build/build.mjs` — the script `npm run build:release` runs. It was never
  committed, so the release job would have failed on any fresh checkout with
  "module not found". The project's `.gitignore` now re-includes it, and the
  script is committed. A fresh-clone build is part of the verification below.

Local results: **24/24 unit tests**, **9/9 built-artifact smoke checks**,
`npx tsc --noEmit` clean, and `release gate: ok`. Two consecutive builds
produced an identical `SHA256SUMS.txt`. Eight shipped-file digests are
verified by the smoke test.

### Qt 6 / CMake template (`skills/qt6-cmake-cpp/templates/`)

- The template is **restored**: a Qt-free `app_core` (argv builder, settings,
  engine discovery, the CLI exit-code contract), a Widgets GUI that drives an
  engine through `QProcess`, a CLI port of the same contract, real-process
  fixture engines, and an offscreen GUI harness that drives the real window by
  `objectName`.
- The engine is always called with a **structured argv**, never a shell
  string. The engine discovery order is explicit (override → next to the app →
  PATH) and the winning source is reported.
- Startup failure, non-zero exit, crash, cancel and timeout are each handled
  and each **report exactly one outcome** — cancel and timeout are latches set
  before the child is killed, so the child's own `finished` handler only
  cleans up.
- The output is written to a **pending** path and promoted only after exit 0
  **and** output verification; a failure, crash, cancel or timeout keeps the
  previous good output. Promotion moves the old file aside and restores it if
  the rename fails.
- The offscreen harness covers nine blocks: defaults, argv, startup failure,
  non-zero exit, crash, success, streaming, cancel, timeout.
- The **packaging** is fail-closed (manifest-driven, no archive on failure)
  and is checked a **second** time by an independent script; the guard is
  proven able to fail by five negative tests.
- `CMakePresets.json` was corrected: the documented `linux-clang-asan` preset
  now exists and really uses clang; `linux-gcc`, `linux-debug` and `linux-ci`
  were added.

Local result: the **Qt-free half** builds with warnings-as-errors and passes
**81/81** core checks; the fixture engines build and behave as designed
(`ok` writes the output, `fail` exits 2 leaving an **empty** file, `crash`
aborts, `slow` streams and never finishes); `qt_lint.py` reports **no
findings** and its selftest passes; the packaging guard passes all eight
checks; `cmake --preset linux-ci` configures, builds and tests cleanly.

**Not verifiable here:** the Widgets target, the CLI binary and the offscreen
harness have **never been compiled in this environment** — no Qt 6 SDK was
reachable (apt needs root, `aqt` could not reach any Qt mirror, and the PyPI
PyQt6 wheel ships bindings but no C++ headers or CMake package config). They
are compiled and exercised by
`.github/workflows/qt-template-gate.yml`, which has **not been run yet**. The
Windows and macOS lanes are likewise unrun. No local Qt compilation result
is claimed.

What *was* checked locally, as a partial substitute: every Qt API name the
template calls was verified to exist in the Qt 6 API, using the `.pyi` stubs
that the PyQt6 wheel ships (they are generated from the real Qt headers). The
checker was itself validated against a deliberately bogus call. That proves
the API names exist; it does **not** prove the code compiles, and it is not a
substitute for the workflow run.

### Android (`saucenao-android/`)

- Provider and read-grant state are restored across process death, with
  cancellation and version guards; the image pipeline handles bitmaps in a
  worker-safe way.

These are source/test changes only. **No Android runtime, Gradle, emulator or
Robolectric run was available** (no Java/Gradle/Android SDK toolchain), so
this still needs a device test. The workflow now has an explicit JUnit-XML
gate that refuses a run whose Robolectric suites were skipped.

### Repository-level checks

- Workbench skill validation **499/499**, portable layout **80/80**, drop-in
  packaging **5/5**, and `package_dropins.py` verifies the archive after
  extraction.
- The canonical skill and the dated drop-in copy under
  `workbench/research/skills-repo-compat/` are byte-identical again after the
  restoration.

### Legal hygiene

- The Google Drive bundles carry their MIT metadata block, and the bundled
  jsPDF is MIT; the README states this.
- The web archive records yt-dlp's pinned version and SHA-256 and states that
  yt-dlp is Unlicense and that archived media keeps its own rights.
- The Qt template's packaging manifest names the **LGPL notices** (LGPLv3, the
  companion GPLv3, `QT_NOTICE.txt`) that a real distribution must ship.

### Outstanding verification / follow-up

1. Run `.github/workflows/qt-template-gate.yml` — it is the only proof the
   Widgets target, the CLI and the offscreen harness compile and pass.
2. Run the Android unit/Robolectric and device tests, especially provider
   restoration, read grants and process death.
3. Run real-browser checks for the archive and Subtitle Studio; jsdom does not
   exercise all browser cookie, CSP, navigation or canvas behavior.
4. Run the changed GitHub Actions workflows on the final revision; **no remote
   CI success is claimed here**.
5. Review the diff and commit on owner direction; do not merge automatically.

---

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
