#!/usr/bin/env python3
"""Provision and audit workbench units (projects and tools).

A new unit in this repository is not just a directory: ``skills/validate_skills.py``
requires an ``index.json`` entry with read/skip guidance, the triage-table row in
``workbench/README.md`` that names it, an entry file that exists, and (for a
project) a row in ``workbench/projects/README.md``. Doing that by hand is how
units end up half-registered. This tool writes all of it in one transaction and
then runs the real gate; if the gate fails, every file it touched is restored.

It also records what a provisioned unit promised: a ``provision.json`` lists the
README sections the unit must keep and the checks that prove it works.
``audit`` re-checks those declarations, so "provisioned" keeps meaning something
after the session that created it ends.

Subcommands::

    new <slug>       create a unit: directory, README, registrations, provision.json
    provision <slug> record sections + checks for an existing unit
    audit            every unit is registered and every declaration still holds

Examples::

    python3 scaffold.py new my-project --title "One line" \\
        --stack "Python 3 stdlib" \\
        --read-when "the task touches my-project" \\
        --skip-when "any other project"

    python3 scaffold.py provision litellm-gateway \\
        --section "Open this when" --section "Not verifiable here" \\
        --check "rotation-bundle-reproducible=python3 tools/build_rotation.py --check"

    python3 scaffold.py audit --run

Stdlib only, no network. Exit status: 0 success, 1 audit/verification failure,
2 usage error (bad slug, existing unit, unusable tree).
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
MAX_SLUG_LEN = 40
MAX_CELL_LEN = 400

INDEX_KEY_ORDER = ("id", "kind", "layer", "stack", "entry", "read_when",
                   "skip_when", "session_added", "last_verified")

TRIAGE_HEADER = "| Unit | Open it when | Skip it when |"
PROJECTS_HEADER = "| Project | Repository | Status in Dionysus |"

# The section contract a freshly provisioned README starts with.
DEFAULT_SECTIONS = ("What this is", "Open this when", "Skip when", "Status",
                    "Checks", "Not verifiable here")

# Interpreters a check's argv may start with; the target is the next token.
INTERPRETERS = ("python", "python3", "bash", "sh")

KIND_DIRS = {"project": "projects", "tool": "tools"}
KIND_LAYERS = {"project": "project", "tool": "standalone"}

README_TEMPLATE = """# @@SLUG@@ — @@TITLE@@

> **Status (@@DATE@@):** provisioned, nothing built or run yet. Replace this
> line with what is actually built, what was actually executed, and what was
> not. A scaffold is a promise about structure, never about behaviour.

## What this is

@@STACK@@

## Open this when

@@READ_WHEN@@

## Skip when

@@SKIP_WHEN@@

## Status

| Area | State | Evidence |
|---|---|---|
| Structure | Provisioned @@DATE@@ | This README and `@@PROVISION@@` |
| Code | Not started | — |

## Checks

@@CHECKS@@

## Not verifiable here

- Nothing has been executed yet: this unit was created by the scaffold on
  @@DATE@@. Replace this section with the honest limits of whatever gets built.
"""

CHECKS_PLACEHOLDER = (
    "No checks recorded yet. When the code exists, record the commands that\n"
    "actually prove it works:\n"
    "\n"
    "```sh\n"
    "python3 workbench/tools/project-scaffold/scaffold.py provision @@SLUG@@ \\\n"
    "    --check \"unit-tests=python3 -m unittest discover -s tests -q\"\n"
    "```\n"
    "\n"
    "`scaffold.py audit --run` then executes every recorded check, and CI runs\n"
    "`audit` so a check that stops being runnable is a red build."
)

PROVISION_SCHEMA = 1


class ProvisionError(Exception):
    """A problem the caller must fix; the tree is left untouched."""


# ---------------------------------------------------------------------------
# tree helpers
# ---------------------------------------------------------------------------

def default_root() -> str:
    """The workbench directory this script lives under."""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.dirname(os.path.dirname(here))


def check_tree(root: str) -> None:
    for name in ("index.json", "README.md"):
        path = os.path.join(root, name)
        if not os.path.isfile(path):
            raise ProvisionError(f"{root!r} is not a workbench tree: {name} is missing")
    if not os.path.isdir(os.path.join(root, "projects")):
        raise ProvisionError(f"{root!r} is not a workbench tree: projects/ is missing")


def read_text(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write_text(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def canonical_json(payload) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------------------
# metadata validation
# ---------------------------------------------------------------------------

def validate_slug(slug: str) -> str:
    if not SLUG_RE.fullmatch(slug or ""):
        raise ProvisionError(
            f"slug {slug!r} is not kebab-case (lowercase letters, digits, single hyphens)")
    if len(slug) > MAX_SLUG_LEN:
        raise ProvisionError(f"slug {slug!r} is longer than {MAX_SLUG_LEN} characters")
    return slug


def validate_cell(label: str, value: str) -> str:
    """Markdown table cells: no pipes, no newlines, no runaway length."""
    text = (value or "").strip()
    if not text:
        raise ProvisionError(f"{label} must not be empty")
    if "|" in text or "\n" in text or "\r" in text:
        raise ProvisionError(f"{label} must be a single table cell (no '|' or newlines)")
    if len(text) > MAX_CELL_LEN:
        raise ProvisionError(f"{label} is longer than {MAX_CELL_LEN} characters")
    return text


# ---------------------------------------------------------------------------
# registration: index.json, workbench/README.md, projects/README.md
# ---------------------------------------------------------------------------

def load_index(root: str) -> tuple[str, dict]:
    path = os.path.join(root, "index.json")
    raw = read_text(path)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProvisionError(f"index.json does not parse: {exc}") from exc
    if canonical_json(data) != raw:
        raise ProvisionError(
            "index.json is not in canonical 2-space JSON form; normalise it before "
            "provisioning so this tool cannot reflow unrelated entries")
    if not isinstance(data.get("units"), list):
        raise ProvisionError("index.json has no 'units' list")
    return raw, data


def add_index_unit(data: dict, unit: dict) -> dict:
    """Append the unit, refusing duplicates and reordering nothing."""
    ids = [u.get("id") for u in data["units"]]
    if unit["id"] in ids:
        raise ProvisionError(f"index.json already has an entry for {unit['id']!r}")
    missing = [k for k in INDEX_KEY_ORDER if not str(unit.get(k, "")).strip()]
    if missing:
        raise ProvisionError(f"unit is missing required index fields: {', '.join(missing)}")
    ordered = {key: unit[key] for key in INDEX_KEY_ORDER}
    ordered.update({k: v for k, v in unit.items() if k not in ordered})
    data["units"].append(ordered)
    return data


def _table_block(lines: list[str], header: str) -> tuple[int, int]:
    """Return (first_row, end) line indices for the table under *header*."""
    try:
        start = lines.index(header)
    except ValueError:
        raise ProvisionError(f"required table header not found: {header!r}") from None
    index = start + 1
    while index < len(lines) and lines[index].lstrip().startswith("|"):
        index += 1
    # index now points at the first line after the table; rows are start+2..index-1
    return start + 2, index


def insert_triage_row(text: str, uid: str, row: str) -> str:
    """Insert *row* in the triage table, alphabetical inside its own group."""
    lines = text.split("\n")
    first, end = _table_block(lines, TRIAGE_HEADER)
    group = uid.split("/", 1)[0] + "/"

    def unit_of(line: str) -> str:
        match = re.match(r"\|\s*`([^`]+)`", line)
        return match.group(1) if match else ""

    same_group = [i for i in range(first, end) if unit_of(lines[i]).startswith(group)]
    if not same_group:
        insert_at = end
    else:
        insert_at = end
        for i in same_group:
            if unit_of(lines[i]) > uid:
                insert_at = i
                break
    lines.insert(insert_at, row)
    return "\n".join(lines)


def insert_projects_row(text: str, row: str) -> str:
    """Append the row to the projects/ table, before the trailing paragraph."""
    lines = text.split("\n")
    _, end = _table_block(lines, PROJECTS_HEADER)
    lines.insert(end, row)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# README + provision.json
# ---------------------------------------------------------------------------

def render_readme(slug: str, title: str, stack: str, read_when: str, skip_when: str,
                  date: str, kind: str) -> str:
    provision_path = f"{KIND_DIRS[kind]}/{slug}/provision.json"
    checks = CHECKS_PLACEHOLDER.replace("@@SLUG@@", slug)
    return (README_TEMPLATE
            .replace("@@SLUG@@", slug)
            .replace("@@TITLE@@", title)
            .replace("@@STACK@@", stack)
            .replace("@@READ_WHEN@@", read_when)
            .replace("@@SKIP_WHEN@@", skip_when)
            .replace("@@PROVISION@@", provision_path)
            .replace("@@DATE@@", date)
            .replace("@@CHECKS@@", checks))


def provision_payload(kind: str, sections, checks, date: str, template: str = "plain") -> dict:
    return {
        "schema_version": PROVISION_SCHEMA,
        "provisioned_by": "workbench/tools/project-scaffold/scaffold.py",
        "provisioned_on": date,
        "template": template,
        "kind": kind,
        "required_sections": list(sections),
        "checks": list(checks),
    }


def parse_check(spec: str) -> dict:
    """``name=command`` -> {"name": ..., "argv": [...]}; no shell, no pipes."""
    if "=" not in spec:
        raise ProvisionError(f"check {spec!r} must be NAME=COMMAND")
    name, _, command = spec.partition("=")
    name = name.strip()
    if not SLUG_RE.fullmatch(name):
        raise ProvisionError(f"check name {name!r} must be kebab-case")
    argv = shlex.split(command)
    if not argv:
        raise ProvisionError(f"check {name!r} has an empty command")
    for token in argv:
        if any(char in token for char in "|&;><`\n"):
            raise ProvisionError(
                f"check {name!r} contains shell syntax ({token!r}); checks run as "
                "argv lists, so use a script instead of a pipeline")
    return {"name": name, "argv": argv}


def check_target(argv: list[str]) -> str | None:
    """The file a check runs, so audit can prove it exists.

    ``python3 -m unittest ...`` has no file to check (the module is found at run
    time), so an option right after the interpreter means "no target".
    """
    if not argv:
        return None
    if os.path.basename(argv[0]) in INTERPRETERS:
        if len(argv) < 2 or argv[1].startswith("-"):
            return None
        return argv[1]
    return argv[0]


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------

def cmd_new(args) -> int:
    root = os.path.abspath(args.root or default_root())
    check_tree(root)
    slug = validate_slug(args.slug)
    dirname = KIND_DIRS[args.kind]
    unit_dir = os.path.join(root, dirname, slug)
    if os.path.exists(unit_dir):
        raise ProvisionError(
            f"{dirname}/{slug} already exists; use 'provision' to add declarations to it")

    title = validate_cell("--title", args.title)
    stack = validate_cell("--stack", args.stack)
    read_when = validate_cell("--read-when", args.read_when)
    skip_when = validate_cell("--skip-when", args.skip_when)
    date = args.date or datetime.date.today().isoformat()

    raw_index, data = load_index(root)
    unit = {
        "id": f"{dirname}/{slug}",
        "kind": args.kind,
        "layer": KIND_LAYERS[args.kind],
        "stack": stack,
        "entry": f"{dirname}/{slug}/README.md",
        "read_when": read_when,
        "skip_when": skip_when,
        "session_added": date,
        "last_verified": date,
    }
    add_index_unit(data, unit)
    new_index = canonical_json(data)

    readme_path = os.path.join(root, "README.md")
    triage_row = f"| `{unit['id']}` | {read_when} | {skip_when} |"
    new_readme = insert_triage_row(read_text(readme_path), unit["id"], triage_row)

    new_projects_readme = None
    projects_readme_path = os.path.join(root, "projects", "README.md")
    if args.kind == "project":
        row = (f"| {slug} — {stack}. Provisioned {date}. "
               f"| in-repo companion under `projects/{slug}/` "
               f"| Active here: `projects/{slug}/README.md` |")
        new_projects_readme = insert_projects_row(read_text(projects_readme_path), row)

    body = render_readme(slug, title, stack, read_when, skip_when, date, args.kind)
    payload = provision_payload(args.kind, DEFAULT_SECTIONS, [], date, args.preset)

    writes = [
        (readme_path, new_readme),
        (os.path.join(root, "index.json"), new_index),
        (os.path.join(unit_dir, "README.md"), body),
        (os.path.join(unit_dir, "provision.json"), canonical_json(payload)),
    ]
    if new_projects_readme is not None:
        writes.append((projects_readme_path, new_projects_readme))

    if args.dry_run:
        print(f"would create {dirname}/{slug}/")
        for path, _ in writes:
            print(f"  write {os.path.relpath(path, root)}")
        return 0

    originals = {path: read_text(path) for path, _ in writes if os.path.exists(path)}
    try:
        for path, text in writes:
            write_text(path, text)
        if not args.no_verify:
            ok, output = run_gate(root)
            if not ok:
                restore(originals)
                remove_unit(unit_dir)
                print("gate failed; nothing was changed:", file=sys.stderr)
                print(output, file=sys.stderr)
                return 1
    except OSError:
        restore(originals)
        remove_unit(unit_dir)
        raise

    print(f"created {unit['id']}")
    for path, _ in writes:
        print(f"  wrote {os.path.relpath(path, root)}")
    if not args.no_verify:
        print("gate: validate_skills passed")
    print(f"next: fill in {dirname}/{slug}/README.md, then "
          f"`scaffold.py provision {slug} --check \"name=...\"`")
    return 0


def cmd_provision(args) -> int:
    root = os.path.abspath(args.root or default_root())
    check_tree(root)
    slug = validate_slug(args.slug)
    dirname = KIND_DIRS[args.kind]
    unit_dir = os.path.join(root, dirname, slug)
    if not os.path.isdir(unit_dir):
        raise ProvisionError(f"{dirname}/{slug} does not exist; use 'new' to create it")
    readme = os.path.join(unit_dir, "README.md")
    if not os.path.isfile(readme):
        raise ProvisionError(f"{dirname}/{slug}/README.md is missing")

    path = os.path.join(unit_dir, "provision.json")
    payload = None
    if os.path.isfile(path):
        try:
            payload = json.loads(read_text(path))
        except json.JSONDecodeError as exc:
            raise ProvisionError(f"{dirname}/{slug}/provision.json does not parse: {exc}") from exc
    else:
        payload = provision_payload(args.kind, args.section or DEFAULT_SECTIONS, [],
                                    args.date or datetime.date.today().isoformat())

    if args.section:
        payload["required_sections"] = list(dict.fromkeys(args.section))
    checks = {c["name"]: c for c in payload.get("checks") or []}
    for spec in args.check or []:
        check = parse_check(spec)
        checks[check["name"]] = check
    payload["checks"] = [checks[name] for name in sorted(checks)]

    body = canonical_json(payload)
    if args.dry_run:
        print(body, end="")
        return 0
    write_text(path, body)
    print(f"recorded {len(payload['required_sections'])} section(s) and "
          f"{len(payload['checks'])} check(s) in {os.path.relpath(path, root)}")
    return 0


def cmd_audit(args) -> int:
    root = os.path.abspath(args.root or default_root())
    check_tree(root)
    problems: list[str] = []
    _, data = load_index(root)
    by_id = {u.get("id"): u for u in data["units"]}
    readme = read_text(os.path.join(root, "README.md"))
    ran = 0

    for kind, dirname in KIND_DIRS.items():
        base = os.path.join(root, dirname)
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            unit_dir = os.path.join(base, name)
            if not os.path.isdir(unit_dir) or name.startswith((".", "_")):
                continue
            uid = f"{dirname}/{name}"
            entry = by_id.get(uid)
            if entry is None:
                problems.append(f"{uid}: no index.json entry")
            else:
                entry_path = os.path.join(root, entry.get("entry", ""))
                if not os.path.isfile(entry_path):
                    problems.append(f"{uid}: index entry file does not exist "
                                    f"({entry.get('entry')})")
            if f"`{uid}`" not in readme:
                problems.append(f"{uid}: not named in workbench/README.md triage table")

            provision_path = os.path.join(unit_dir, "provision.json")
            if not os.path.isfile(provision_path):
                continue
            try:
                payload = json.loads(read_text(provision_path))
            except json.JSONDecodeError as exc:
                problems.append(f"{uid}: provision.json does not parse ({exc})")
                continue
            if payload.get("schema_version") != PROVISION_SCHEMA:
                problems.append(f"{uid}: provision.json schema_version is not "
                                f"{PROVISION_SCHEMA}")
            body = read_text(os.path.join(unit_dir, "README.md"))
            for section in payload.get("required_sections") or []:
                if not re.search(r"^##\s+" + re.escape(section) + r"\s*$", body, re.M):
                    problems.append(f"{uid}: README lost the '## {section}' section")
            for check in payload.get("checks") or []:
                argv = check.get("argv") or []
                target = check_target(argv)
                if target and not os.path.exists(os.path.join(unit_dir, target)):
                    problems.append(f"{uid}: check {check.get('name')!r} runs missing "
                                    f"file {target}")
                    continue
                if not args.run:
                    continue
                ran += 1
                if not run_check(unit_dir, check):
                    problems.append(f"{uid}: check {check.get('name')!r} failed")

    for problem in problems:
        print("FAIL " + problem)
    suffix = f", {ran} check(s) executed" if args.run else ""
    print(f"audit: {len(problems)} problem(s){suffix} -> "
          + ("PASS" if not problems else "FAIL"))
    return 0 if not problems else 1


# ---------------------------------------------------------------------------
# execution helpers
# ---------------------------------------------------------------------------

def run_check(unit_dir: str, check: dict) -> bool:
    argv = list(check.get("argv") or [])
    if argv and os.path.basename(argv[0]) in INTERPRETERS:
        argv[0] = sys.executable if argv[0].startswith("python") else argv[0]
    result = subprocess.run(argv, cwd=unit_dir, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"---- {check.get('name')} ({result.returncode}) ----")
        print((result.stdout or "").strip())
        print((result.stderr or "").strip(), file=sys.stderr)
    return result.returncode == 0


def gate_script(root: str) -> str | None:
    candidate = os.path.join(os.path.dirname(root), "skills", "validate_skills.py")
    return candidate if os.path.isfile(candidate) else None


def run_gate(root: str) -> tuple[bool, str]:
    script = gate_script(root)
    if script is None:
        return True, "validate_skills.py not found; skipped"
    result = subprocess.run([sys.executable, script, "--root", root, "--quiet"],
                            capture_output=True, text=True)
    return result.returncode == 0, (result.stdout + result.stderr).strip()


def restore(originals: dict) -> None:
    for path, text in originals.items():
        write_text(path, text)


def remove_unit(unit_dir: str) -> None:
    if not os.path.isdir(unit_dir):
        return
    for name in os.listdir(unit_dir):
        path = os.path.join(unit_dir, name)
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            os.remove(path)
    os.rmdir(unit_dir)


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Provision and audit workbench units (projects and tools).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Subcommands::")[0].strip())
    parser.add_argument("--root", default=None,
                        help="workbench directory (default: the tree holding this script)")
    sub = parser.add_subparsers(dest="command", required=True)

    new = sub.add_parser("new", help="create a unit and register it everywhere")
    new.add_argument("slug")
    new.add_argument("--kind", choices=sorted(KIND_DIRS), default="project")
    new.add_argument("--title", required=True, help="one line after the em dash")
    new.add_argument("--stack", required=True, help="what it is built on (index `stack`)")
    new.add_argument("--read-when", required=True, dest="read_when")
    new.add_argument("--skip-when", required=True, dest="skip_when")
    new.add_argument("--preset", default="plain", help="recorded template name")
    new.add_argument("--date", default=None, help="YYYY-MM-DD (default: today)")
    new.add_argument("--dry-run", action="store_true", dest="dry_run")
    new.add_argument("--no-verify", action="store_true", dest="no_verify",
                     help="skip the validate_skills run after writing")
    new.set_defaults(func=cmd_new)

    provision = sub.add_parser("provision", help="record a unit's section/check contract")
    provision.add_argument("slug")
    provision.add_argument("--kind", choices=sorted(KIND_DIRS), default="project")
    provision.add_argument("--section", action="append",
                           help="README heading the unit must keep (repeatable)")
    provision.add_argument("--check", action="append",
                           help="NAME=COMMAND (repeatable); runs under `audit --run`")
    provision.add_argument("--date", default=None)
    provision.add_argument("--dry-run", action="store_true", dest="dry_run")
    provision.set_defaults(func=cmd_provision)

    audit = sub.add_parser("audit", help="check registrations and declarations")
    audit.add_argument("--run", action="store_true",
                       help="also execute every recorded check")
    audit.set_defaults(func=cmd_audit)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    for attr in ("check", "section"):
        if not hasattr(args, attr):
            setattr(args, attr, None)
    try:
        return args.func(args)
    except ProvisionError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
