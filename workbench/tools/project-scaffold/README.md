# tools/project-scaffold — provision a workbench unit, then keep it honest

**Status (2026-12-29): audited, tested offline. No unit has been provisioned by
this tool yet beyond the `provision.json` it wrote for `litellm-gateway`.**

A unit in this workbench is not a directory. `skills/validate_skills.py` requires
an `index.json` entry with `read_when`/`skip_when`, a triage-table row in
`workbench/README.md` that names it, an entry file that exists, and — for a
project — a row in `workbench/projects/README.md`. A half-registered folder fails
the gate or, worse, silently disappears from the triage table an agent reads
first. This tool writes all of it in one transaction, runs the real gate, and
restores every touched file if the gate fails.

It also records what a provisioned unit promised: a `provision.json` names the
README sections the unit must keep and the checks that prove it works. `audit`
re-checks those declarations later, so "provisioned" still means something after
the session that created it ended.

## What this is

`scaffold.py` — three subcommands, standard library only, no network:

| Command | What it does |
|---|---|
| `new <slug>` | Creates `<projects\|tools>/<slug>/README.md` and `provision.json`, appends the `index.json` unit, inserts the triage row, inserts the `projects/README.md` row, then runs `validate_skills.py`; on failure it rolls back |
| `provision <slug>` | Records the section contract and checks for an existing unit (merges by check name) |
| `audit [--run]` | Every unit is in `index.json`, named in the README, and its entry file exists; every provisioned unit still has its declared headings and its check targets; `--run` executes the checks |

## Open this when

- Creating a new `workbench/projects/<name>` or `workbench/tools/<name>` unit
- Wondering why the skills gate rejects a newly added folder
- Recording the checks that make a delivered project "verified" instead of "written"

## Skip when

- Any task that is not about adding or auditing a workbench unit
- Editing an existing project's content (this tool never rewrites a README body;
  `provision` only touches `provision.json`)

## Usage

```sh
cd workbench/tools/project-scaffold

# Provision a project (dry run first if you like)
python3 scaffold.py new trading-alerts --dry-run \
    --title "Rule-based alerting over the Binance snapshots" \
    --stack "Python 3 stdlib" \
    --read-when "the task touches trading-alerts" \
    --skip-when "any other project"

python3 scaffold.py new trading-alerts \
    --title "Rule-based alerting over the Binance snapshots" \
    --stack "Python 3 stdlib" \
    --read-when "the task touches trading-alerts" \
    --skip-when "any other project"

# Record what proves it works; audit executes these with --run
python3 scaffold.py provision trading-alerts \
    --check "unit-tests=python3 -m unittest discover -s tests -q"

python3 scaffold.py audit          # structure + declarations
python3 scaffold.py audit --run    # and execute every recorded check
```

Exit status: `0` clean, `1` a verification or audit failure, `2` a usage problem
(bad slug, unit already exists, unusable tree). A usage problem never leaves a
half-written tree behind.

## What `new` guarantees

1. **One transaction.** All file contents are computed before anything is
   written; on any failure the original `index.json`, `workbench/README.md` and
   `projects/README.md` bytes are restored and the new directory is removed.
2. **The real gate is the judge.** After writing, it runs
   `skills/validate_skills.py --root workbench` — the same check CI runs. A
   scaffold that the gate rejects is a scaffold that did not happen.
3. **No reformatting.** `index.json` is round-tripped through
   `json.dumps(indent=2)`; if the file is not already in that canonical form the
   tool refuses to run rather than reflow unrelated entries.
4. **Grouped rows.** The triage row lands alphabetically inside its own group
   (`projects/`, `tools/`), not at the end of the table.
5. **Refusals.** Non-kebab slugs, pipes or newlines in metadata (which would
   break the markdown table), existing directories, and shell syntax in a check
   command are all rejected before a write.

## The `provision.json` contract

```json
{
  "schema_version": 1,
  "provisioned_by": "workbench/tools/project-scaffold/scaffold.py",
  "provisioned_on": "2026-12-29",
  "template": "plain",
  "kind": "project",
  "required_sections": ["What this is", "Open this when", "Skip when", "Status", "Checks", "Not verifiable here"],
  "checks": [
    {"name": "unit-tests", "argv": ["python3", "-m", "unittest", "discover", "-s", "tests", "-q"]}
  ]
}
```

- `required_sections` are matched as `## <name>` headings; deleting one fails `audit`.
- `checks` are argv lists, never shell strings, so a recorded check cannot grow a
  pipeline or a redirect. An interpreter's target file must exist before the
  check is allowed to run.
- The file is the only marker that a unit was provisioned; units without it get
  structure checks only.

## Audit scope

`audit` covers every directory under `projects/` and `tools/`: registered, named,
entry file present, then the per-unit declarations. It does not judge whether a
project's content is true — that is what each project's own tests and its
"Not verifiable here" section are for.

The real tree is audited by CI (`.github/workflows/skills-gate.yml`), so a
removed heading or a deleted check target is a red build, not a lost habit.

## Tests

```sh
cd workbench/tools/project-scaffold
python3 -m unittest discover -s tests -q
```

The suite builds a miniature workbench that satisfies the real
`skills/validate_skills.py` (copied in, not re-implemented), then proves:
registration in all three places, alphabetical insertion, rollback when the gate
fails, dry-run writing nothing, refusal paths, provision/check merging, and audit
catching a removed heading, a missing check target and an unregistered unit. One
test audits the real repository, so this file's claims about the shipped tree are
checked on every run.

## Not verifiable here

- **No new unit was left behind.** The end-to-end tests provision into temporary
  copies of a miniature tree, so the tool's write path is exercised but no
  permanent unit exists to point at.
- **Markdown rendering is not checked.** Rows are asserted as text in the table;
  no renderer is run, so an exotic table cell could still look odd on GitHub.
- **Concurrency is not handled.** Two `new` runs against the same tree at the same
  time can lose one update; the tool is for a single agent session, not a service.
- **`audit --run` executes what the file says.** A recorded check is trusted to be
  the project's real command; nothing proves the check is *sufficient* for the
  project's claims.
