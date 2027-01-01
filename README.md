# Dionysus — skills testing ground

The owner designates this repository as a **skills testing ground**. Keep reusable
skills available at the repository root even after promoting snapshots to
skills-repo. The original Hyprland configuration remains in assets and dotfiles;
other experiments remain under workbench.

## Portable skills drop-in

| Root folder | Destination | Start here |
|---|---|---|
| `skills/` | skills-repo root, or a consuming project checkout root | [Skills catalog](skills/README.md), [installation](skills/INSTALL.md), [defect log](skills/SKILL_DEFECT_LOG.md) |

The earlier three portable project drop-in folders (`gifscythe/`,
`shotgun-king-anew/`, and `Odysseus API model team kit/`) have been migrated to
their respective repositories and removed from this repository.

Generate a verified, reproducible `dropins/skills.zip` archive with a SHA-256
manifest:

```sh
python3 package_dropins.py
```

The archive is generated, not committed. Recreate it at the revision you intend
to distribute, and review diffs before extracting into an existing repository.

Root AGENTS.md and CLAUDE.md tell repository-reading agents how to load these
skills; a harness that does not read them needs an explicit first-message
instruction. No claim is made that arbitrary folders are auto-discovered.

## In-repo projects

`workbench/projects/` holds the active companions; the newest is
`workbench/projects/soundboard-porter/` — feasibility decisions plus shipped
extraction and pad tools for using one server's soundboard sounds in another
server without Nitro (capture or hand-drop the sounds, then play a local
library into a virtual cable with push-to-talk mic ducking);
see `workbench/projects/soundboard-porter/README.md`.
`workbench/projects/gdrive-pdf-rescue/` is one TypeScript engine that rescues
view-only Google Drive/Docs/Classroom PDFs, shipped as a desktop userscript, a
1DM (Android) userscript, a console snippet, a bookmarklet and a Chromium
extension, with tests and a measured comparison against the eight collected
scripts it merges. See `workbench/projects/gdrive-pdf-rescue/README.md`.

## Kazusa project and migration handoff

`workbench/projects/kazusa/` is the Kazusa project folder. Its `upstream/`
submodule points to `https://github.com/f1yingbanana/kazusa.git`, pinned to
`158ef70454b8beaa323fa1bcc02884b465de5d8a`; initialize it with
`bash workbench/projects/kazusa/scripts/bootstrap.sh` (or
`git submodule update --init --recursive`). P0–P3 shipped a standalone Python
adapter + TS overlay prototype, CI, and an owner runbook; see
`workbench/projects/kazusa/README.md`, `RUNBOOK.md` (including the shareable
public live-view link), and `workbench/research/post-p3-findings-and-tasks-2027-01-01.md`.
No live provider call, koboldcpp run, or Oracle deployment has been performed.

The former local redraw project and its workflow were removed because the source
was migrated to `freeforall1932-design/koboldcpp` and the redraw endpoint to
`freeforall1932-design/nh-dw-2.0`. The dated Kazusa audits, including the redraw
migration evidence and remaining verification limits, are in
`workbench/research/`.

## Qt 6 / CMake template (in `skills/qt6-cmake-cpp/templates/`)

A self-contained, cross-platform Qt 6 skeleton: a Qt-free `app_core` library
(argv builder, settings, engine discovery, the CLI exit-code contract), a
Widgets GUI that drives a command-line engine through `QProcess`, a CLI port
of the same contract, real-process fixture engines, and an offscreen GUI
harness that drives the real window by `objectName`.

The engine is always invoked with a structured argv (never a shell string);
output is written to a pending path and promoted only after exit code 0 **and**
output verification, so the previous good output survives a failure, a crash, a
cancel and a timeout. Cancel and timeout are latches: one run reports exactly
one outcome.

| Where | What |
|---|---|
| [`skills/qt6-cmake-cpp/SKILL.md`](skills/qt6-cmake-cpp/SKILL.md) | The skill: reference index, quick patterns, review checklist |
| [`skills/qt6-cmake-cpp/templates/`](skills/qt6-cmake-cpp/templates/) | The drop-in tree (`CMakeLists.txt`, `src/`, `tests/`, `scripts/`) |
| [`.github/workflows/qt-template-gate.yml`](.github/workflows/qt-template-gate.yml) | Compiles and tests the template on Ubuntu with system Qt 6 **and on Windows with MinGW-w64** |

## Source of truth and policy

- Root `skills/` is the live reusable catalog here. Test fixes here; promote a
  reviewed, revision-labelled snapshot to skills-repo for distribution.
- Authoritative project status, handoffs, and decisions live in each project's
  own repository (`freeforall1932-design/gifscythe`,
  `freeforall1932-design/shotgun-king-anew`,
  `freeforall1932-design/odysseus-fork-but-api-dev`).
- `workbench/skills` is a compatibility symlink to root `skills/`, not a second
  copy.
- Research drop-in bundles under `workbench/research/` are dated integration
  artifacts, not an alternative authoring catalog.
- Keep application builds independent of downloading skills. Do not silently
  replace existing project instructions, universal-guide copies, or decisions.

## Checks

```sh
python3 skills/validate_skills.py --quiet
python3 skills/validate_skills.py --root . --layout portable --quiet
python3 -m unittest -v test_package_dropins
python3 package_dropins.py
python3 workbench/tools/project-scaffold/scaffold.py audit
```

The last command re-checks what every provisioned unit promised: an
`index.json` entry, a triage row, the README sections it declared, and the
checks recorded in its `provision.json` (`audit --run` executes them). New units
are created with `scaffold.py new`, which writes all of that in one transaction
and restores every file if the gate fails.

The first command checks workbench compatibility; portable mode checks an
independent skills installation. Packaging verifies every archived byte after
extraction, rejects symlinks inside payloads, and validates the extracted skills
without access to workbench. None of these commands run a live game or certify
Qt template compilation. See MIGRATION_SESSION.md for earlier migration history.

The Qt template has its own checks, and they are the ones that say something
about the template:

```sh
# Qt-free half: the core library, the fixture engines, the unit suite.
cmake -S skills/qt6-cmake-cpp/templates -B /tmp/qt-build \
      -DCMAKE_BUILD_TYPE=Release -DBUILD_GUI=OFF -DWARNINGS_AS_ERRORS=ON
cmake --build /tmp/qt-build --parallel
ctest --test-dir /tmp/qt-build --output-on-failure

# The packaging guard must be able to fail.
bash skills/qt6-cmake-cpp/templates/scripts/test_packaging.sh

# The Qt anti-pattern scanner (exit 2 means it could not do the job).
python3 skills/qt6-cmake-cpp/scripts/qt_lint.py skills/qt6-cmake-cpp/templates --fail-on warning
python3 skills/qt6-cmake-cpp/scripts/qt_lint.py --selftest
```

The GUI half needs Qt 6 and is built by
[`.github/workflows/qt-template-gate.yml`](.github/workflows/qt-template-gate.yml):
the offscreen harness, the CLI exit-code contract, the packaging round trip, an
ASan/UBSan lane and the lint. That workflow is the only proof the Widgets
target compiles — a green local `--BUILD_GUI=OFF` run is not.

Both lanes are green: **Linux** (Qt 6 from apt, warnings as errors) and
**Windows** (Qt 6.8.3 via `aqt`, MinGW-w64). Each runs the offscreen harness
(9 blocks, 58 checks), the CLI exit-code contract, the fail-closed packaging
guard with its negative tests, the packaging round trip with an independent
manifest assertion, and the lint. What that does **not** prove: the macOS
lane (no macOS runner is configured), MSVC (only MinGW-w64 is exercised), a
real desktop session (every GUI run uses `QT_QPA_PLATFORM=offscreen`), and a
clean consumer machine (the package is asserted on the runner that built it).

The current application security/regression sweep, its verified test results,
and its remaining browser/Android/build/CI limitations are recorded in
[SWEEP_AUDIT.md](SWEEP_AUDIT.md).
