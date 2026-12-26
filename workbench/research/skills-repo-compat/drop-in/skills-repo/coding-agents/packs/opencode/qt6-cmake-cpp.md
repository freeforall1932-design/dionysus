# Qt 6 · CMake · C++ (layer 2 workload skill)

Read the process layer first — `../universal-agent-context/SKILL.md`, installed
beside this skill — this skill assumes it.
Everything below is *what this stack needs*; nothing below is a project fact.
When a project's register says a finding here is accepted (for example a
bounded blocking wait that was measured and dispositioned), the register wins
and the lint baseline records it (v4 §13.4).

## Reference index — open only what the task needs

| Topic | File | Read when |
|---|---|---|
| Build: modern Qt6 CMake, presets, Linux/Windows/macOS, sanitizers, warnings, resources, version single-source | `references/cmake.md` | touching any `CMakeLists.txt`, presets, or CI build steps |
| Architecture: ownership, lifetimes, signal/slot rules, startup/shutdown, error reporting, logging categories | `references/architecture.md` | new modules, refactors, crash classes |
| GUI over a CLI engine: QProcess lifecycle, cancel, timeouts, exit codes, stale output, atomic promotion, settings snapshot | `references/subprocess-engine.md` | the app shells an executable (converter, encoder, packer…) |
| Testing: offscreen QPA, house-style harness vs QTest, objectName contract, dialog auto-close, fixtures, CI wiring | `references/testing.md` | adding or changing tests; any UI change (the harness contract) |
| UI redesign of an existing Qt Widgets app: method, state inventory, mockups, theming/palette, high-DPI, results tables, screenshot capture | `references/ui-redesign.md` | the task says redesign, new layout, dark mode, "looks like X" |
| Crash/hang diagnosis on Linux and Windows: sanitizers, cores, minidump concept, QPointer, thread guards, readable crash record | `references/crash-diagnosis.md` | a crash, a freeze, a use-after-free, "works on my machine" |
| Packaging and deployment: plugins that must ship, windeployqt/linuxdeploy/macdeployqt, LGPL notices, portable zips, clean-machine smoke | `references/packaging.md` | releases, artifacts, "missing platform plugin" |
| Platform notes: Wayland/X11, MinGW vs MSVC, console subsystem, DPI, paths/Unicode, Defender, fonts | `references/platform-notes.md` | a platform-specific symptom |

## Drop-in templates (`templates/`)

Written fresh for this skill (the reference repository that inspired the
pattern carries no license, so none of its files were copied).

**Verification status (2026-12-26):** the whole tree is now compiled and
tested by `.github/workflows/qt-template-gate.yml` in this repository, on
**two lanes** — Linux (Qt 6 from apt, warnings as errors) and **Windows**
(Qt 6.8.3 via `aqt`, MinGW-w64). Both are green. Each runs the Qt-free core
suite, the offscreen GUI harness (nine blocks: argv, startup failure,
non-zero exit, crash, success, streaming, cancel, timeout, plus the
defaults — 58 checks), the CLI exit-code contract, the packaging guard and
its negative tests, the packaging round trip with an independent manifest
assertion, and `qt_lint.py`; the Linux lane adds an ASan/UBSan lane. The
Qt-free half (`app_core`, the fixture engines) also builds and passes
locally with warnings-as-errors. What is **not** proven here: a real
desktop session (every GUI run is offscreen), a clean consumer machine, the
**macOS** lane (no macOS runner is configured), and **MSVC** (only
MinGW-w64 is exercised).

| File | Purpose |
|---|---|
| `templates/CMakeLists.txt` | Cross-platform skeleton: Qt-free `app_core` static lib, `qt_add_executable(… WIN32 MACOSX_BUNDLE)`, the `app-cli` port, an offscreen test target with `QT_QPA_PLATFORM`, optional ASan/UBSan, warnings |
| `templates/VERSION` + `templates/cmake/version.h.in` | The single version source the skeleton reads (`MAJOR.MINOR.PATCH`) and the header it generates **into the build tree only** (`app::version::string`) |
| `templates/CMakePresets.json` | `linux-gcc`, `linux-debug`, `linux-clang-asan`, `linux-ci`, `windows-mingw`, `windows-msvc`, `macos` configure presets + build/test presets; Qt location via `CMAKE_PREFIX_PATH` from an env var, never a literal path |
| `templates/src/core/Command.{h,cpp}` | The argv builder. `EngineOptions` + `buildEngineCommand()` is the **only** place the argv is assembled, so the GUI and the CLI cannot drift apart |
| `templates/src/core/CliOptions.{h,cpp}` | The CLI's argument parsing and the documented exit-code contract (0 ok · 1 engine failed · 2 usage · 3 engine missing · 4 timeout) |
| `templates/src/core/EngineDiscovery.{h,cpp}` | The engine lookup: override → next to the app → PATH, with the winning source reported |
| `templates/src/core/Settings.{h,cpp}` | The persisted settings, parsed with per-line warnings and validated |
| `templates/src/ui/MainWindow.{h,cpp}` | The GUI shell: streaming stdout/stderr, a watchdog that terminates→kills→reaps, cancel and timeout as **latches** (one run reports exactly one outcome), and staging→verify→promote for the output |
| `templates/src/cli/main_cli.cpp` | The CLI port of the same contract. Qt Core only, for the process runner |
| `templates/src/logging.h` | Per-module `QLoggingCategory` declarations, a one-line structured message handler, a bounded ring buffer for crash records |
| `templates/src/thread_guard.h` | `ASSERT_THREAD(obj)` — thread-affinity assertion that logs class/method/threads before `Q_ASSERT_X` |
| `templates/tests/test_core.cpp` | The Qt-free unit suite. Linking only `app_core` is the proof that the core really is Qt-free |
| `templates/tests/test_gui_offscreen.cpp` | The house-style offscreen harness: CHECK counter, non-zero exit, modal-dialog auto-closer, objectName lookup helper, fixture directory from env |
| `templates/tests/fake_engine_*.cpp` | Real-process fixtures the harness launches: `ok` (writes the output), `fail` (exits 2, leaves an **empty** output), `crash` (aborts), `slow` (streams, never finishes) |
| `templates/scripts/package_portable.sh` | Fail-closed packaging: fresh staging, manifest-driven copy, `BUILD_INFO.txt`, archive plus internal `SHA256SUMS.txt` |
| `templates/scripts/assert_manifest.sh` | The **second, independent** check: unpack the archive and assert every manifest entry is present, non-empty and matches the package's own checksums |
| `templates/scripts/test_packaging.sh` | The negative tests: the guard must be able to fail (missing file, empty file, hole in the archive, empty manifest, tampered package) |
| `templates/package-manifest.txt` | The required-file list the packager enforces |
| `templates/github-workflow-qt.yml` | Linux (apt `qt6-base-dev`) + Windows (aqt, MinGW) jobs that build, run unit + offscreen tests, package, assert the package manifest, and smoke the package in a fresh job |

## Mechanical check (`scripts/qt_lint.py`)

Standard-library Python. Scans C++ and CMake for the anti-patterns the
references explain, with an ID per rule, a `--baseline` so an existing project
can accept dispositioned findings and fail only on new ones, `--json`, and a
`--selftest` that proves every rule fires on a bad fixture and stays silent on
a clean one.

```bash
python3 skills/qt6-cmake-cpp/scripts/qt_lint.py <dir-or-files>            # report, exit 1 on warning+
python3 skills/qt6-cmake-cpp/scripts/qt_lint.py src --write-baseline qt_lint.baseline.json
python3 skills/qt6-cmake-cpp/scripts/qt_lint.py src --baseline qt_lint.baseline.json
python3 skills/qt6-cmake-cpp/scripts/qt_lint.py --selftest
```

Exit codes: `0` clean (or nothing above `--fail-on`), `1` a finding at or
above `--fail-on`, `2` the tool could not do the job — an input path that does
not exist, or a scan that found no lintable file. Exit `2` exists so a typo in
a CI path or a directory with nothing lintable in it cannot read as a clean
result; it is an error, never "no findings".

It is a grep with a parser for `connect(` arguments, not a compiler: it finds
*candidates*, the human reads the site. A rule's finding is never a status flip
on its own (v4 §6).

## Quick patterns (the eleven things to get right on this stack)

1. **Build entry:** `cmake_minimum_required(VERSION 3.21)` (Qt 6 CMake API floor;
   older minimums work for simple trees but presets v6 and `qt_standard_project_setup`
   want 3.21+), `find_package(Qt6 REQUIRED COMPONENTS …)`,
   `qt_standard_project_setup()`, `qt_add_executable(app WIN32 MACOSX_BUNDLE …)`,
   `target_link_libraries(app PRIVATE Qt6::Widgets)`. Never `add_executable` +
   manual AUTOMOC for a Qt target when the Qt API is available.
2. **One version source.** Read it in CMake with `file(READ)`, generate a header
   **into the build tree only**; configure must never write into the source tree.
3. **Connections:** pointer-to-member only; every lambda gets a context object
   (4-argument form) or a `QPointer` guard; `Qt::UniqueConnection` in re-init paths;
   explicit `Qt::QueuedConnection` across threads.
4. **Ownership:** parent-child for widgets; `QPointer<T>` for any `QObject*`
   member you do not own; `std::unique_ptr` for non-QObject state; no raw
   `new` without a parent or an owner.
5. **Never block the GUI thread for the *duration* of work.** Bounded waits at
   start/cancel may be acceptable when *measured* and recorded; unbounded
   `waitForFinished()`, nested `QEventLoop::exec()`, `processEvents()` loops are
   defects until proven otherwise.
6. **Engine subprocesses:** build argv as a list (never a shell string), connect
   `finished` *and* `errorOccurred`, drain stdout/stderr continuously, write to
   a temp path and promote atomically only after exit 0 **and** output
   verification; cancel = kill + reap + keep the previous good output.
   **One run reports exactly one outcome**: cancel and timeout are *latches*
   set before the child is killed, so the child's own `finished` handler only
   cleans up and never reports a second time or promotes a partial file.
7. **One exit-code contract, every port.** The GUI and the CLI map their
   outcomes onto the same numbers (0 ok · 1 engine failed · 2 usage ·
   3 engine missing · 4 timeout), and the mapping lives in the Qt-free core
   so a test can assert both ports agree.
8. **Tests run headless:** `QT_QPA_PLATFORM=offscreen` on the test property or
   in the harness; widgets are found by `objectName` — treat object names as a
   public test API and keep them across redesigns.
9. **Deployment is part of the build:** the `platforms/` plugin, `imageformats/`
   the app actually loads, `styles/` if used, LGPL notices for Qt, the engine
   binary; verify the staged package in a fresh job, not only the build tree.
10. **Diagnosability by default:** logging categories per module, one-line log
   format, a thread-affinity assert in thread-sensitive methods, sanitizer
   preset in CI, a crash record a reader can grep.
11. **Linux is Wayland and X11; Windows is MinGW *and* MSVC.** Do not assume one.
    `long` is 4 bytes on Windows; paths are UTF-16 there; the console subsystem
    opens a window unless `WIN32` is set.

## Review checklist (paste into a PR review)

- [ ] `qt_lint.py` clean or every finding baselined with a reason in the project register
- [ ] every new `connect` has a context object or `QPointer` guard; no string-based `SIGNAL/SLOT`
- [ ] no new unbounded wait / nested event loop on the GUI thread
- [ ] QProcess sites: argv list, both `finished` and `errorOccurred`, continuous draining, timeout, cancel path, output verified before success
- [ ] file writes that replace user data use `QSaveFile` or temp+rename
- [ ] object names of widgets the harness touches unchanged (or the harness updated in the same change)
- [ ] offscreen harness and unit suites run locally where Qt exists; otherwise CI run ID quoted
- [ ] packaging manifest still asserts every required plugin/notice/binary
- [ ] no hard-coded machine path or Qt location in CMake, presets, scripts, or docs

---

## Files of the `qt6-cmake-cpp` skill — not inlined

Relative paths above resolve inside `.opencode/skills/qt6-cmake-cpp/` (install the skill directory from `packs/<agent>/skills/qt6-cmake-cpp/` there; nothing below is reproduced in this file).

- `.opencode/skills/qt6-cmake-cpp/references/architecture.md`
- `.opencode/skills/qt6-cmake-cpp/references/cmake.md`
- `.opencode/skills/qt6-cmake-cpp/references/crash-diagnosis.md`
- `.opencode/skills/qt6-cmake-cpp/references/packaging.md`
- `.opencode/skills/qt6-cmake-cpp/references/platform-notes.md`
- `.opencode/skills/qt6-cmake-cpp/references/subprocess-engine.md`
- `.opencode/skills/qt6-cmake-cpp/references/testing.md`
- `.opencode/skills/qt6-cmake-cpp/references/ui-redesign.md`
- `.opencode/skills/qt6-cmake-cpp/scripts/qt_lint.py`
- `.opencode/skills/qt6-cmake-cpp/templates/CMakeLists.txt`
- `.opencode/skills/qt6-cmake-cpp/templates/CMakePresets.json`
- `.opencode/skills/qt6-cmake-cpp/templates/VERSION`
- `.opencode/skills/qt6-cmake-cpp/templates/cmake/version.h.in`
- `.opencode/skills/qt6-cmake-cpp/templates/github-workflow-qt.yml`
- `.opencode/skills/qt6-cmake-cpp/templates/package-manifest.txt`
- `.opencode/skills/qt6-cmake-cpp/templates/scripts/assert_manifest.sh`
- `.opencode/skills/qt6-cmake-cpp/templates/scripts/package_portable.sh`
- `.opencode/skills/qt6-cmake-cpp/templates/scripts/test_packaging.sh`
- `.opencode/skills/qt6-cmake-cpp/templates/src/cli/main_cli.cpp`
- `.opencode/skills/qt6-cmake-cpp/templates/src/core/CliOptions.cpp`
- `.opencode/skills/qt6-cmake-cpp/templates/src/core/CliOptions.h`
- `.opencode/skills/qt6-cmake-cpp/templates/src/core/Command.cpp`
- `.opencode/skills/qt6-cmake-cpp/templates/src/core/Command.h`
- `.opencode/skills/qt6-cmake-cpp/templates/src/core/EngineDiscovery.cpp`
- `.opencode/skills/qt6-cmake-cpp/templates/src/core/EngineDiscovery.h`
- `.opencode/skills/qt6-cmake-cpp/templates/src/core/EngineOutcome.cpp`
- `.opencode/skills/qt6-cmake-cpp/templates/src/core/EngineOutcome.h`
- `.opencode/skills/qt6-cmake-cpp/templates/src/core/Settings.cpp`
- `.opencode/skills/qt6-cmake-cpp/templates/src/core/Settings.h`
- `.opencode/skills/qt6-cmake-cpp/templates/src/logging.h`
- `.opencode/skills/qt6-cmake-cpp/templates/src/main.cpp`
- `.opencode/skills/qt6-cmake-cpp/templates/src/thread_guard.h`
- `.opencode/skills/qt6-cmake-cpp/templates/src/ui/MainWindow.cpp`
- `.opencode/skills/qt6-cmake-cpp/templates/src/ui/MainWindow.h`
- `.opencode/skills/qt6-cmake-cpp/templates/tests/fake_engine_crash.cpp`
- `.opencode/skills/qt6-cmake-cpp/templates/tests/fake_engine_fail.cpp`
- `.opencode/skills/qt6-cmake-cpp/templates/tests/fake_engine_ok.cpp`
- `.opencode/skills/qt6-cmake-cpp/templates/tests/fake_engine_slow.cpp`
- `.opencode/skills/qt6-cmake-cpp/templates/tests/test_core.cpp`
- `.opencode/skills/qt6-cmake-cpp/templates/tests/test_gui_offscreen.cpp`
