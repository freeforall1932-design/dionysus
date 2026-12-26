# Repository audit — 2026-12-25

Branch: `arena/a563b423-dionysus`
Base: `01d0fd42da9db16115cec42a95bea0e22f8d9037` (the merge of PR #21)
Scope: every tracked file in `dionysus`, plus the two drop-in bundles' patches and
manifests, re-applied to their destination repositories.

This is the audit record for the review that asked whether PR #21 and PR #22
clashed or deleted each other's work, and then asked for the whole repository to
be scrutinised until everything was in the intended state.

## 1. Headline

**The merge did not clash and did not delete anything.** Everything from both
pull requests survives in the merged tree, and this session added two commits on
top without deleting a single file.

| Claim | Evidence |
|---|---|
| No file deleted since the merge base | `git diff --name-status 01d0fd4 HEAD` reports **0** `D` entries |
| PR #21's work intact | 55 changed paths; 51 byte-identical in the merge result, 4 correctly merged shared registries, 0 lost |
| PR #22's work intact | 110 changed paths; 106 byte-identical in the merge result, 4 correctly merged shared registries, 0 lost |
| The 96 files absent from PR #21's tree | exactly PR #22's 96 intentional indicator-engine deletions |
| `workbench/index.json` | 26 unique units, no duplicate ids, every unit from both PRs present |
| Shared registry tables | all four shared Markdown/README registry files carry rows from both PRs, no malformed rows |

Merge topology: PR #22 = `a740afa`; PR #21 head = `b345cfd`; conflict-resolution
merge = `25afa9f` (parents `b345cfd`, `a740afa`); final merge = `01d0fd4`
(parents `a740afa`, `25afa9f`).

## 2. Confirmed defects found and fixed

Six real defects. Four were in the material these PRs delivered; two were in the
surrounding repository.

### 2.1 Nineteen linter rules had no test proving they fire

An audit of every rule code the two linters emit, against the code strings their
test modules reference, found **11 of 30** gateway-linter rules and **8 of 22**
render-plan-linter rules uncovered. Several are rules the documentation
explicitly claims are enforced.

*Gateway:* `image-not-exact-pin`, `redis-not-split`, `postgres-missing`,
`store-model-in-db-off`, `virtual-key-no-models`,
`virtual-key-no-budget-duration`, `fallback-source-unknown`,
`fallback-target-unknown`, `image-missing`, `model-rpm-unset`, `model-openai`.

*Render plan:* `two-gpu-part-count`, `nvenc-preset-unverified`,
`scene-detect-threshold-negative`, `scene-detect-threshold-sensitive`,
`mp4-copy-subtitle-risk`, `interpolate-factor-unusual`, `model-download-url`,
`tensorrt-slow-first-compile`.

All nineteen now have mutation tests using the existing stdlib-only
string-replacement pattern. Coverage is **30/30** and **22/22**.

### 2.2 A rule added later could silently go untested again

Each project now carries a meta-test that walks its linter's source with `ast`,
collects every `Finding(level, "code", ...)` call, and fails if any code is not
exercised by the test module. Proven by injecting a probe rule into each
linter: both meta-tests failed and named the rule, then passed again on
restore.

### 2.3 CI silently skipped the PyYAML equivalence proof

The stdlib YAML reader (`tools/gateway_yaml.py`) is the deliverable; PyYAML is
only the oracle. CI never installed PyYAML, so the two equivalence tests skipped
without failing anything — the claim "proven equivalent to PyYAML" was never
actually exercised in CI.

The step now installs PyYAML as a test-only dependency and **fails loudly if
the equivalence proof is skipped rather than run**. The install falls back to
`--break-system-packages` so it works on PEP 668 hosts; the step was run
verbatim on such a host.

### 2.4 `qt_lint.py` still passed nonexistent input paths (audit SW-03.1, P1)

`python3 .../qt_lint.py /definitely/missing` exited **0** with "no findings".
`os.walk()` yields nothing for a missing directory, so a typo in a CI path was
indistinguishable from a clean lint — a false green in a guard script the
repository's own gate depends on.

`qt_lint.py` now exits **2** on a missing input path and on a scan that found
no lintable file. Exit 2 means "the tool could not do the job" and is never
"no findings"; 0 and 1 keep their meanings. The self-test grew four checks that
assert it: missing path → 2, empty scan → 2, clean file → 0, dirty file → 1. The
happy path is unchanged.

The skill copy, the drop-in variant and all six packs were regenerated together
with the zip and `MANIFEST.sha256`, as the audit's own fix required.

### 2.5 CI never ran the skills-repo compiler suite (audit SW-03.2)

The 35 tests are offline and take 0.2 s, and they are the gate that catches
"the committed packs no longer match `compile.py`". The new CI step runs the
suite, recompiles, and fails if a single tracked pack byte moves.

Verified in both directions: it passes on the committed tree, and it detects
drift when the *source* variant is perturbed and recompiled.

The step installs `pytest` **and** `pyyaml`, because `test_compile.py` imports
`yaml` at module level and the bundle's own `APPLY.md` says
`pip install pytest pyyaml`. The first version of the step installed only
pytest and passed only because the GitHub runner image happens to carry
PyYAML — the same class of ambient-dependency assumption that made the
LiteLLM equivalence proof skip silently. Reproduced in a clean virtualenv
without PyYAML: the old install fails at collection, the corrected one passes
35/35.

### 2.6 Stale test counts and byte sizes across the documentation

| Document | Claimed | Actual |
|---|---|---|
| `workbench/tools/magnet-excavator/README.md` | 142 tests | **152** (10 security tests added in `d68316c` were never counted) |
| `workbench/README.md` | 142 tests | **152** |
| `workbench/projects/foreign-dub-foundation/README.md` | 23 tests / 22 unit tests | **67** |
| `workbench/projects/foreign-dub-foundation/PLAN.md` | 11 tests | **67** |
| `workbench/projects/litellm-gateway/README.md` | 43 tests | **56** |
| `workbench/research/skills-repo-compat/README.md` | 36 passed; paste files 3,375 / 8,746 / 4,074 B | **35**; 3,747 / 9,809 / 4,446 B |
| `workbench/research/skills-repo-and-unified-2026-10-14.md` | 36 tests; 3,375 / 8,746 B | **35**; 3,747 / 9,809 B |
| `.../skills-repo-compat/drop-in/APPLY.md` | `qt_lint.py` sha256 `50194e4e…`; qt6 paste 9,453 B | `d9460d0f…`; 9,809 B |

The skills-repo README had **two rows describing the same bundle with different
numbers**, and the older row was the wrong one.

`workbench/projects/real-video-enhancer/MIGRATION.md` also described a four-file
landing shape where six files ship; it now describes the real six-file shape
and explains it against the house `HANDOFF.md` / `WORKLIST.md` / `WORKLOG.md`
convention.

The dated 2026-10-18 sweep audit keeps its original measurements — they are the
record of that session — and gained dated resolution notes for the two findings
that have since been fixed, so its open queue is no longer open-ended about
work that is already done.

### 2.7 `.pytest_cache/` was not ignored

Running the compiler suite left untracked junk inside the drop-in, which the
manifest would then have picked up. Now ignored; the caches are removed.

## 3. Audited and found clean

Checked and confirmed correct, with no change needed:

- **Source-to-deploy fidelity.** The LiteLLM `docker-compose.yml`,
  `litellm_config.yaml` and `.env.example` are byte-identical to the source
  document's blocks; both virtual-key payloads match the source.
- **RVE fact fidelity.** Every constant and threshold transcribed into
  `tools/runbook.py` is present in the source Markdown, including the
  `_weak.pth` / `_medium.pth` / `_strong.pth` Nomos shorthand.
- **Cross-references.** All 26 `workbench/index.json` entries resolve; every
  drop-in link resolves inside the drop-in or in the destination repository;
  all 29 local links in the indicator-engine resolve; all section references
  (`PLAN.md §§7–9`) resolve.
- **Generated-artifact reproducibility.** The skills-repo packs regenerate
  byte-identically; two consecutive `compile.py` runs match; the zip's 198
  entries match the unpacked pack files exactly; the RVE and LiteLLM patches
  apply cleanly to their destination bases with byte-identical results.
- **The indicator-engine rewrite** (PR #22): 8 files, all links and section
  references resolve, scope and non-goals stated explicitly.
- **Pre-existing tracked binaries.** `dotfiles/hypr/hypr.log` and
  `dotfiles/firefox/theme.zip` date from the initial commit; the
  198-entry `coding-agents.zip` is what `compile.py` generates and is covered
  by a regeneration test. None is an accidental artifact.
- **The security sweep's own claims** (`SWEEP_AUDIT.md`): web-archive 12/12,
  foreign-dub-foundation 67/67, magnet-excavator 152/152, Binance 59/59,
  Soundboard 66/66, gdrive-pdf-rescue 24/24 with `tsc --noEmit` clean — all
  reproduced. Its "build/build.mjs is absent" claim also holds.

## 4. Validation evidence

| Check | Result |
|---|---|
| `skills/validate_skills.py` (root) | **483 passed, 0 failed** |
| `skills/validate_skills.py --layout portable` | **74 passed, 0 failed** |
| `qt_lint.py --selftest` | **PASS (0 failures)** |
| `qt_lint.py` on its own templates | exit 0 |
| `python3 -m compileall workbench skills` | clean |
| LiteLLM gateway suite | **56/56** |
| RVE suite | **37/37** |
| skills-repo compiler suite | **35/35** |
| magnet-excavator | **152/152** |
| foreign-dub-foundation | **67/67** |
| soundboard-porter | **66/66** |
| binance-intel | **59/59** |
| web-archive | **12/12** |
| gdrive-pdf-rescue (`npm test`) | **24/24**, `tsc --noEmit` clean |
| root `test_package_dropins.py` | **5/5** |
| Gateway bundle lint | 0 errors, 5 warnings |
| Anime render plan | 0 errors, 0 warnings |
| TensorRT render plan | 0 errors, 1 expected warning |
| skills-repo manifest | **247/247** |
| RVE manifest | **6/6** |
| LiteLLM manifest | **5/5** |
| Packs reproducible from `compile.py` | yes, verified in both directions |
| CI runs on this branch | `51843908455`, `51844598721` (skills-gate), `51844598624` (subtitle-studio-web) — **all success** |

## 5. Remaining limitations

These are **not** fixed and are not claimed to be:

1. **ShellCheck, the Shotgun scripts and the AI Team Kit fixtures still do not
   run in the gate** (audit SW-03.2, still open). The compiler suite was the
   cheapest part of that finding and is now closed; the rest are named as
   follow-ups.
2. **The catalog gate still reports two failing link checks**
   (`../skillopt-integration/…`). These are identical on a pristine `HEAD`
   checkout and are the documented overlay caveat — the drop-in ships only
   `README.md` and `coding-agents/`, so those links resolve only once the
   bundle is overlaid onto a full skills-repo clone. Not a regression.
3. **No Android runtime or Robolectric run** — no Java/Gradle/Android SDK
   toolchain in this environment. The `saucenao-android` WebView, cookie, URI
   and document-grant behaviour still needs a device test.
4. **The gdrive-pdf-rescue build/release/smoke path is still unverified** —
   `build/build.mjs` and the shipped extension/build sources are genuinely
   absent. The unit tests and type-check pass; the build does not exist to run.
5. **Nothing was deployed or rendered.** No Oracle VM, no Docker daemon, no
   LiteLLM process, no provider call, no Colab or Kaggle session, no GPU, no
   FFmpeg binary, no model download, no `rve-backend.py` run. The RVE and
   gateway material is verified as *source-to-deploy fidelity*, not as a
   running system.
6. **No destination repository was modified or pushed.** Writes were limited to
   `dionysus`; the Odysseus issue #36 was opened but its branch could not be
   pushed (token scope).
7. **`qt_lint.py` exit 2 is a behaviour change** for any caller that relied on
   a missing path or an empty scan exiting 0. No such caller exists in this
   repository, and the CI step that lints the templates still exits 0.
8. **The dated audits keep their original numbers.** Where a measurement was
   taken in a past session it is left as that session recorded it, with a dated
   resolution note added where the finding has since been closed. Anyone
   reading them should read the notes, not only the 2026-10-18 measurements.
