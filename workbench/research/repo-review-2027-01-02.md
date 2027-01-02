# Repository review — 2027-01-02

Branch reviewed: `dionysus` @ `36e2cc3` (merge of PR #31), cloned at depth 1, then unshallowed to 258 commits for history work.
Scope: every tracked file, plus local execution of the gate suites that can run in this sandbox.

All 15 current `validate_skills` failures were reproduced locally and traced to root causes;
the two headline findings (red gate, stale release artifacts) are backed by CI data from GitHub.

---

## Ranked findings — highest value first

### 1. The repo's own gate is red on the default branch, and PRs are merged with it failing

**Files:** `.github/workflows/skills-gate.yml`, `workbench/index.json`, `skills/validate_skills.py`, `workbench/projects/kazusa/INTEGRATION.md`, `workbench/projects/kazusa/RUNBOOK.md`, `workbench/projects/litellm-gateway/README.md`

**Evidence:**
- Run `53140769163` (`skills-gate` on `dionysus` @ `36e2cc3`): **failure**, step "validate_skills" exited 1; every later step in the job was skipped. The same failure red on PR #30 and PR #31; **PR #31 was merged anyway** (`gh pr view 31` shows two FAILURE `gate` checks and `mergedAt: 2027-01-01T12:49:09Z`).
- Reproduced locally: `python3 skills/validate_skills.py` → **545 passed, 15 failed, exit 1**.
- Branch protection could not be read from this sandbox (`gh api .../branches/dionysus/protection` → 403), so whether the gate is a *required* check is **not verifiable here** — but the merge happened with the check failing, so either it is not required or it was overridden.

**Why it matters:** this repository's whole premise (per `AGENTS.md`, `skills/README.md`, `SWEEP_AUDIT.md`) is that promises are enforced mechanically and gates are quoteable evidence. A default-branch gate that has been red for two merges converts every green run on other workflows into noise and makes the gate useless as a triage signal. This is the single highest-value fix; items 2–4 are its three root causes.

**Fix:** land items 2–4, re-run `skills-gate` until green, then make `gate` a required check (or stop merging with it red).

---

### 2. `validate_skills.py` judges backticked paths without the document's own directory → 6 of the 15 failures are false failures on files that exist

**File:** `skills/validate_skills.py` — `check_paths_in()`

**Evidence:** for markdown *links* the resolver tries `[workbench, repo root, doc's own dir]`; for *backticked* repo paths it tries only `[workbench, repo root]`. Project docs live at `workbench/projects/<name>/…` and habitually use project-relative shorthand, so existing files are reported missing:

| Reported failure | The file actually exists at |
|---|---|
| `projects/kazusa/WORKLIST.md: backticked path exists: scripts/bootstrap.sh` | `workbench/projects/kazusa/scripts/bootstrap.sh` ✓ |
| `projects/kazusa/WORKLIST.md: ../adapter/` | `workbench/projects/kazusa/adapter/` ✓ |
| `projects/kazusa/story-overlay/README.md: ../adapter/` | `workbench/projects/kazusa/adapter/` ✓ |
| `projects/kazusa/story-overlay/embodiment/…: ../adapter/` | `workbench/projects/kazusa/adapter/` ✓ |
| `projects/kazusa/adapter/router/README.md: ../llm.py` | `workbench/projects/kazusa/adapter/llm.py` ✓ |
| `projects/litellm-gateway/README.md: tools/pin_digests.py` | `workbench/projects/litellm-gateway/tools/pin_digests.py` ✓ |

**Why it matters:** the gate is failing *because the checker is wrong*, not the docs — the worst possible failure mode for a trust-building tool, and it is what masked the real regressions in item 3/4. One-line class of fix.

**Fix:** in `check_paths_in`, add `os.path.dirname(md_path)` to the bases used for backticked tokens (exactly what links already get). That clears 6 of the 11 path failures. The seventh (`RUNBOOK.md`'s shorthand `tools/pin_digests.py`, which actually means `workbench/projects/litellm-gateway/tools/pin_digests.py`) needs a one-word doc edit to spell the full path.

---

### 3. `workbench/index.json` no longer covers 4 committed research docs — the "register every unit" rule fired exactly as designed, and the process around it ignored the result

**File:** `workbench/index.json` (rule enforced by `check_index()` in `skills/validate_skills.py`)

**Evidence:** committed in PR #31 but absent from `index.json`:
- `workbench/research/c1-c2-300-character-capacity-and-decision-2027-01-01.md`
- `workbench/research/hermes-koboldcpp-live-viewer-2027-01-01.md`
- `workbench/research/post-p3-findings-and-tasks-2027-01-01.md`
- `workbench/research/pr-review-2027-01-01.md`

`index.json` itself was last touched 2026-12-29 (`fa316dd`), so these four docs landed five days later with no registration.

**Why it matters:** the triage table is the load-bearing "read only what matches the task" index for agent sessions; an unregistered unit is invisible to it. The rule worked; the merge proceeded despite it failing (item 1).

**Fix:** add the four units to `index.json` (or drop the docs if they are superseded — `post-p3-findings-and-tasks-2027-01-01.md` and `pr-review-2027-01-01.md` may be candidates for consolidation).

---

### 4. Docs reference paths that cannot exist in a fresh clone (kazusa `fork/`), with no allowlist

**Files:** `workbench/projects/kazusa/INTEGRATION.md` (lines 3, 14), `workbench/projects/kazusa/RUNBOOK.md` (lines 28, 206), and `scripts/verify-image.sh` references (INTEGRATION line 32, RUNBOOK line 45) — the fork-only paths (gitignored checkout)

**Evidence:** `workbench/projects/kazusa/fork/` is deliberately gitignored (root `.gitignore` documents it as "local working copy only — never committed") (gitignored checkout). The docs reference it 2× by path plus `scripts/verify-image.sh`, which lives inside that fork. `skills/validate_skills.py` has machinery for exactly this situation (`FOREIGN_TREE_DIRS` for `drop-in/`, the `"(machine-specific example)"` tag escape) but nothing for this one, so 4 of the 15 failures are by-design references the checker cannot ever satisfy on a fresh checkout.

**Why it matters:** same failure mode as item 2 — a permanently-red check trains everyone to ignore red.

**Fix (pick one):**
- teach the validator an escape tag (reuse the existing `"(machine-specific example)"` pattern, e.g. append `"(gitignored local checkout)"` on those lines), or
- add `fork` to a per-project allowlist in the validator, or
- reword the docs so the path is not a bare backticked repo path (e.g. `kazusa-fork clone (gitignored, not committed)`).

---

### 5. The committed gdrive-pdf-rescue userscripts are stale: `src/` was hardened after the last dist rebuild, and CI structurally cannot catch this

**Files:** `workbench/projects/gdrive-pdf-rescue/dist/gdrive-pdf-rescue.user.js`, `dist/gdrive-pdf-rescue.1dm.user.js`, `src/`, `build/build.mjs`; `.github/workflows/gdrive-pdf-rescue.yml` ("The build is reproducible" step)

**Evidence:**
- History: dist was last rebuilt in `b47317c` (2026-12-26, "Implement the 13 selected audit findings"). Then `80b3abe` (2026-12-27, "Harden provider, lifecycle, and packaging safeguards") changed `src/` — **without rebuilding dist**.
- Verified locally: `npm ci` (exact lockfile, esbuild 0.25.0 pinned) + `npm run build:release` → three consecutive builds are byte-identical to each other (the build *is* deterministic), but **differ from both committed userscripts**: `a28f2d5f…`/`95179c23…` committed vs `20289ede…`/`0ab94eda…` built; +2,014 bytes; esbuild symbol tables differ (`ff/j0/rc…` vs `gf/V0/sc…`) — i.e. different input source, same `@version 2.0.0`.
- The workflow's "The build is reproducible" step compares two *fresh* builds against each other; it never compares against the *committed* dist, so committed-vs-source drift passes CI green. The `gdrive-pdf-rescue-tests` job (tests + `tsc --noEmit`) also never touches dist.

**Why it matters:** these two files are the actual installable deliverables ("kept because they are the installable deliverables", per `dist/.gitignore` comment). Whoever installs them today gets the 2026-12-26 engine, missing the 2026-12-27 hardening — while every check the repo runs is green. This is the same false-green class as item 1, in a release artifact.

**Fix (pick one):**
- add a CI step: rebuild release, then `git diff --exit-code -- dist/` (fails the build when committed deliverables drift from source), or
- stop committing `dist/` entirely and consume the workflow's uploaded artifact (`upload-artifact` step already ships the full dist), which removes the drift class.

---

### 6. Qt template: the `macos` preset and MSVC remain advertised but never proven (carried from SWEEP_AUDIT, still true)

**Files:** `skills/qt6-cmake-cpp/templates/CMakePresets.json` (macos preset), `.github/workflows/qt-template-gate.yml` (Windows lane is MinGW-w64 only; no macOS job)

**Evidence:** `SWEEP_AUDIT.md` itself lists these under "still not proven" (no macOS runner for the `macos` preset; MinGW only, no MSVC; packaging asserted on the building runner, not a clean consumer machine). Nothing has changed since. Java/Gradle/Android and macOS toolchains are unavailable in this sandbox, so this remains **not verifiable here** — reported as an owned, open gap rather than a regression.

**Why it matters:** the skill's value proposition is "copy this template and it builds on your platform"; an unproven preset is a promise the gate cannot keep, and the repo's own standard is that unproven promises get labelled.

**Fix:** one extra matrix entry (`macos-14` + `--preset macos`) and, cheaper, a doc note in the template README marking macOS/MSVC as unverified-until-run, matching the repo's honesty conventions.

---

### 7. Test-count documentation has gone stale again — the exact bug class fixed on 2026-12-25 recurred two days later

**Files:** `workbench/tools/magnet-excavator/README.md` (line 318: "152 tests — 102 for the CLI, 40 for the GUI backend and 10 for the security…"), `workbench/README.md` (line 60: "…and 152 tests")

**Evidence:** actual current count is **155** (`python3 -m unittest -q test_magnet_excavator test_magnet_excavator_gui test_magnet_security` → "Ran 155 tests"). The README's count was *fixed* to 152 in `4190c67` (2026-12-25, "…and fix stale counts"), then `80b3abe` (2026-12-27) added 3 tests without touching the docs. By contrast, foreign-dub README ("80 OK") and litellm README ("133 tests") both match reality today.

**Why it matters:** hand-maintained counts rotted once, were repaired, and rotted again within 48 hours — evidence the number should never be hand-maintained.

**Fix:** either (a) a small meta-test in the magnet suite that walks its three test modules and asserts the README's claimed counts equal the collected test counts (the repo already has this exact pattern: the linter meta-tests from repo-audit §2.1/2.2), or (b) replace the counts in the two READMEs with "run `python3 -m unittest …` and see".

---

### 8. kazusa adapter test hygiene: unclosed server sockets produce ResourceWarnings on every run; 19 tests skip

**Files:** `workbench/projects/kazusa/adapter/tests/` (socket cleanup), `workbench/projects/kazusa/adapter/server.py` (`serve()`/shutdown path)

**Evidence:** running `python3 -m unittest discover -s adapter/tests -q` → "OK (skipped=19)" but streams multiple `ResourceWarning: unclosed <socket.socket …>` lines from `unittest/case.py` cleanup. Tests pass (117), so this is noise + real leaked file descriptors in the test process, not a functional bug. The skips are environment-conditional (keys/network) and documented.

**Why it matters:** low. But leaked-socket warnings in a suite that is quoted as evidence make future genuine warnings harder to see, and the fix is a `addCleanup(server.server_close)` pattern.

**Fix:** close the HTTPServer in the test teardowns (`addCleanup`), or set `warnings.filterwarnings("error", category=ResourceWarning)` in a CI run to keep the suite honest.

---

### 9. skills-gate installs its Python test dependencies ad hoc at runtime, unpinned

**File:** `.github/workflows/skills-gate.yml` (two `pip install pyyaml` / `pip install pytest pyyaml` steps with `|| fallback --break-system-packages`)

**Evidence:** the gate's own comments document that these installs exist because skipped-without-PyYAML tests were once a silent hole (repo-audit §2.3/§2.5). But the installs are unpinned and best-effort (`||` fallback), so a registry outage or a future runner image without pip network access fails the gate in a way unrelated to the repo.

**Why it matters:** low-to-medium. The gate is the repo's source of truth; its supply chain should be as deliberate as the action SHAs it already pins.

**Fix:** commit a tiny `requirements-gate.txt` (`pytest==…`, `pyyaml==…`) next to the workflow and `pip install -r` it; keep the "fail if the equivalence proof was skipped" guard, which is good.

---

### 10. Repository weight: ~14 MB of demo GIFs/wallpapers tracked in git for a repo meant to be cloned and dropped into other projects

**Files:** `assets/demo.gif` (6.1 MB), `assets/demo-hypr-2.gif` (1.6 MB), `assets/demo-cava-2.gif`, `assets/demo-*.png`, `dotfiles/rofi/image.png` (2.3 MB), `dotfiles/hypr/wallpapers/bg_wallpaper.png` (1.3 MB)

**Evidence:** `git ls-files | xargs du -b | sort -rn` — top tracked blobs are all demo media; the heaviest non-media blob is the 1.0 MB generated `coding-agents.zip` (which is deliberate and covered by a regeneration test, per repo-audit §3).

**Why it matters:** low. But this is a skills drop-in repo that other repositories consume; every clone pays for vanity GIFs. No history rewrite is needed — this is a forward-looking policy item.

**Fix:** move new demo captures out of git (release artifacts / external storage), or adopt LFS for `assets/`; no need to touch existing history.

---

### 11. saucenao-android remains Robolectric-only (acknowledged, still open)

**Files:** `saucenao-android/` (7 Robolectric test files), `SWEEP_AUDIT.md` "not proven" list

**Evidence:** unchanged since the sweep; this sandbox has no Java/Gradle/Android toolchain, so the suite could not even be executed here (**not verifiable here**). Listed last because it is known, owned, and needs hardware the repo does not control.

**Fix:** unchanged from the sweep's own recommendation: one instrumented run on a device/emulator for the WebView, cookie and document-grant paths.

---

## What was verified green in this session (so the list above is the complete failure set)

| Suite (local run, this sandbox) | Result |
|---|---|
| `python3 -m unittest test_package_dropins` | 5/5 OK; drop-in ZIP verified (53 files) |
| `skills/validate_skills.py --root . --layout portable` | 80/80 PASS |
| `skills/validate_skills.py` (workbench layout) | 545 pass / **15 fail** (items 2–4) |
| `web-archive` tests | 27/27 OK |
| magnet-excavator (3 modules) | **155/155** OK |
| binance-intel | 60/60 OK |
| soundboard-porter | 66/66 OK |
| foreign-dub-foundation prototype | 80/80 OK |
| litellm-gateway | 133 run, 0 fail, 2 skipped (PyYAML oracle not installed locally; CI installs it) |
| kazusa adapter | 117 run, 0 fail, 19 skipped (+ ResourceWarnings, item 8) |
| kazusa overlay (vitest, `npm ci` from lockfile) | 54/54 passed, 8 files |
| gdrive-pdf-rescue (`npm ci` + `npm test`) | 33/33 passed |
| gdrive-pdf-rescue `build:release` | deterministic (3× byte-identical), but ≠ committed dist (item 5) |
| real-video-enhancer | 37/37 OK |
| project-scaffold + `scaffold.py audit` | 21/21 OK; audit 0 problems |
| `qt_lint.py --selftest`; `qt_lint.py` on templates | PASS; 0 findings |
| `compileall` over workbench + skills + root scripts | clean |
| notebook gate (kobold-cli.ipynb) | ok, no committed outputs |
| `dotfiles/hypr/scripts/asus-kbd/test_kbd_breathing.sh` | ok |
| CI (GitHub): kazusa-fork-gate, kazusa-gate, litellm-gateway-gate @ `36e2cc3` | success |

## Not verifiable here

- Branch-protection configuration for `dionysus` (API returns 403 from this sandbox) — the red-gate merge fact stands on `gh pr view 31`, the protection rule does not.
- macOS / MSVC Qt builds, Android device/emulator, Docker-based litellm deployment, kazusa `bootstrap.sh` (needs registry network), real-browser behaviour of web-archive / subtitle-studio (jsdom-level only), and the kazusa `fork/`-dependent checks (`verify-image.sh`, contract smoke) — all outside this sandbox's toolchain, consistent with the prior audits' own "not proven" lists.
- The skills-repo compiler suite (`pytest`-based) and the litellm PyYAML equivalence tests were skipped locally (interpreter deps not installed); CI covers both and last ran green on PR #29.

---

## Resolution — 2027-01-02 (same day)

Items 1–5 and 7 shipped on branch `arena/78a4a1d4-dionysus`, with the gate locally green afterwards:

1. **Gate (item 1):** root causes 2–4 fixed; `python3 skills/validate_skills.py` → **0 failures, exit 0** locally. Making `gate` a required/branch-protection check is an owner setting in GitHub, not a code change, and remains open.
2. **Validator (item 2):** `check_paths_in()` now judges backticked repo paths against the document's own directory as well (links already did), and lines tagged "(gitignored checkout)" are exempt. This cleared 4 of the 6 path failures in the item-2 table (`WORKLIST.md` `scripts/bootstrap.sh`, the router README's `../llm.py`, the story-overlay README's `../adapter/`, the litellm README's `tools/pin_digests.py`). On closer reading, the other two rows in that table were **not** validator bugs: `WORKLIST.md`'s and the embodiment doc's `../adapter/` were genuinely wrong relative paths for where those documents sit — fixed in the docs (`workbench/projects/kazusa/adapter/` and `../../adapter/` respectively).
3. **index.json (item 3):** all four PR #31 research docs registered, plus this report.
4. **kazusa docs (item 4):** `RUNBOOK.md`'s `pin_digests.py` shorthand spelled out as the full litellm-gateway path; the fork-only references in `INTEGRATION.md`/`RUNBOOK.md` now carry the new "(gitignored checkout)" tag, documented in the validator docstring and `skills/README.md`.
5. **gdrive dist (item 5):** both userscripts rebuilt from current `src/` (committed hashes now match a fresh `npm run build:release`); the release workflow gained a "committed deliverables match the source" step, so this staleness class now fails CI instead of shipping.
7. **magnet counts (item 7):** the README numbers were rotted (152 claimed, 155 actual at review time); they are now pinned by a meta-test in `test_magnet_excavator.py` that recomputes the per-module counts and fails on drift. The corrected figures are 156/103/40/13 — 156 because the meta-test itself adds one test to the 155 measured at review time.

Items 6 and 8–11 (unproven macOS/MSVC Qt presets, kazusa adapter socket warnings in tests, unpinned gate pip installs, demo-media weight, Android device lane) remain open — none of them is a failing check today.
