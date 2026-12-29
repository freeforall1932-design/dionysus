"""Tests for the workbench unit scaffolder.

The point of these tests is that the scaffold is judged by the real gate: the
fixture is a miniature workbench that satisfies the repository's own
``skills/validate_skills.py`` (copied in, never re-implemented), so a scaffold
that only *looks* registered fails here.
"""

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL_DIR = os.path.dirname(HERE)
WORKBENCH = os.path.dirname(os.path.dirname(TOOL_DIR))
REPO_ROOT = os.path.dirname(WORKBENCH)

sys.path.insert(0, TOOL_DIR)

import scaffold  # noqa: E402


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = scaffold.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def index_unit(uid, kind, entry, read_when):
    return {
        "id": uid,
        "kind": kind,
        "layer": kind,
        "stack": "test stack",
        "entry": entry,
        "read_when": read_when,
        "skip_when": "never in tests",
        "session_added": "2026-01-01",
        "last_verified": "2026-01-01",
    }


class MiniWorkbench(unittest.TestCase):
    """A workbench tree the real validate_skills.py accepts."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="scaffold-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.root = os.path.join(self.tmp, "workbench")
        self.build()

    # -- fixture ---------------------------------------------------------
    def build(self):
        skills = os.path.join(self.tmp, "skills")
        os.makedirs(os.path.join(skills, "demo"))
        os.makedirs(os.path.join(skills, "universal-agent-context"))
        shutil.copy(os.path.join(REPO_ROOT, "skills", "validate_skills.py"),
                    os.path.join(skills, "validate_skills.py"))
        write(os.path.join(skills, "README.md"),
              "# skills\n\ndemo and universal-agent-context\n")
        write(os.path.join(skills, "demo", "SKILL.md"),
              "---\nname: demo\ndescription: a demo skill for the scaffold fixture\n---\n\n"
              "Demo body.\n")
        write(os.path.join(skills, "universal-agent-context", "SKILL.md"),
              "---\nname: universal-agent-context\ndescription: process layer for the fixture\n---\n\n"
              "Body.\n")
        universal = os.path.join(skills, "universal-agent-context", "UNIVERSAL_AGENT_CONTEXT_v4.md")
        write(universal, "universal context for the fixture\n")
        digest = hashlib.sha256(read(universal).encode("utf-8")).hexdigest()
        write(os.path.join(skills, "universal-agent-context", "PROVENANCE.md"),
              f"# Provenance\n\nsha256 {digest}\n")

        # Mirror the real tree: workbench/skills is a symlink to ../skills, and
        # validate_skills.py sits beside it (root/skills/validate_skills.py).
        os.makedirs(self.root)
        os.symlink(os.path.join("..", "skills"), os.path.join(self.root, "skills"))

        os.makedirs(os.path.join(self.root, "projects", "old"))
        write(os.path.join(self.root, "projects", "old", "README.md"),
              "# old\n\nAn existing project, so ordering can be asserted.\n")
        write(os.path.join(self.root, "projects", "README.md"),
              "# projects/\n\n"
              "| Project | Repository | Status in Dionysus |\n|---|---|---|\n"
              "| old — an existing project | in-repo companion under `projects/old/` "
              "| Active here: `projects/old/README.md` |\n\n"
              "Cross-project historical sweep: none yet.\n")
        write(os.path.join(self.root, "README.md"),
              "# workbench\n\n"
              "| Unit | Open it when | Skip it when |\n|---|---|---|\n"
              "| `skills/demo` | a demo is involved | never |\n"
              "| `skills/universal-agent-context` | always | never |\n"
              "| `projects/old` | the old project | any other project |\n")
        payload = {
            "schema_version": 1,
            "generated_for": "workbench/",
            "rule": "fixture",
            "units": [
                index_unit("skills/demo", "skill", "skills/demo/SKILL.md", "a demo"),
                index_unit("skills/universal-agent-context", "skill",
                           "skills/universal-agent-context/SKILL.md", "always"),
                index_unit("projects/old", "project", "projects/old/README.md",
                           "the old project"),
            ],
        }
        write(os.path.join(self.root, "index.json"), scaffold.canonical_json(payload))
        write(os.path.join(self.root, "AGENTS.md"), "# loader\n\nRead skills first.\n")
        write(os.path.join(self.root, "CLAUDE.md"), "# loader\n\nRead skills first.\n")

    def new(self, slug, *extra, kind="project"):
        return run_cli("--root", self.root, "new", slug,
                       "--title", f"{slug} title",
                       "--stack", "Python 3 stdlib",
                       "--read-when", f"the task touches {slug}",
                       "--skip-when", "any other unit",
                       "--date", "2026-12-29",
                       "--kind", kind, *extra)

    def register(self, *argv):
        return run_cli("--root", self.root, *argv)


class TestNew(MiniWorkbench):
    def test_new_registers_the_unit_everywhere_and_passes_the_gate(self):
        code, out, err = self.new("alpha-thing")
        self.assertEqual(code, 0, err)
        self.assertIn("gate: validate_skills passed", out)

        unit_dir = os.path.join(self.root, "projects", "alpha-thing")
        self.assertTrue(os.path.isfile(os.path.join(unit_dir, "README.md")))
        self.assertTrue(os.path.isfile(os.path.join(unit_dir, "provision.json")))

        payload = json.loads(read(os.path.join(self.root, "index.json")))
        ids = [u["id"] for u in payload["units"]]
        self.assertIn("projects/alpha-thing", ids)
        unit = payload["units"][ids.index("projects/alpha-thing")]
        self.assertEqual(unit["entry"], "projects/alpha-thing/README.md")
        self.assertEqual(unit["kind"], "project")
        self.assertEqual(unit["session_added"], "2026-12-29")

        triage = read(os.path.join(self.root, "README.md"))
        self.assertIn("| `projects/alpha-thing` | the task touches alpha-thing |", triage)
        projects_table = read(os.path.join(self.root, "projects", "README.md"))
        self.assertIn("| alpha-thing — Python 3 stdlib. Provisioned 2026-12-29. |", projects_table)
        self.assertIn("Active here: `projects/alpha-thing/README.md` |", projects_table)
        # the row is the last table row, with the trailing paragraph still below it
        self.assertIn("Active here: `projects/alpha-thing/README.md` |\n\n"
                      "Cross-project historical sweep:", projects_table)

    def test_triage_row_lands_alphabetically_inside_its_group(self):
        self.assertEqual(self.new("alpha-thing")[0], 0)
        triage = read(os.path.join(self.root, "README.md"))
        rows = re.findall(r"^\| `(projects/[^`]+)`", triage, re.M)
        self.assertEqual(rows, ["projects/alpha-thing", "projects/old"])

    def test_tool_kind_does_not_touch_the_projects_table(self):
        before = read(os.path.join(self.root, "projects", "README.md"))
        code, _, err = self.new("beta-tool", kind="tool")
        self.assertEqual(code, 0, err)
        self.assertEqual(before, read(os.path.join(self.root, "projects", "README.md")))
        payload = json.loads(read(os.path.join(self.root, "index.json")))
        self.assertIn("tools/beta-tool", [u["id"] for u in payload["units"]])

    def test_existing_unit_is_refused_without_changing_anything(self):
        self.assertEqual(self.new("alpha-thing")[0], 0)
        before = read(os.path.join(self.root, "index.json"))
        code, _, err = self.new("alpha-thing")
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)
        self.assertEqual(before, read(os.path.join(self.root, "index.json")))

    def test_bad_slug_is_refused(self):
        for slug in ("Alpha", "alpha_thing", "alpha--thing", "a" * 41):
            with self.subTest(slug=slug):
                code, _, err = self.new(slug)
                self.assertEqual(code, 2)
                self.assertIn("slug", err)
                self.assertFalse(os.path.exists(os.path.join(self.root, "projects", slug)))

    def test_leading_hyphen_slug_is_refused_by_validation(self):
        with self.assertRaises(scaffold.ProvisionError):
            scaffold.validate_slug("-alpha")

    def test_pipe_in_metadata_is_refused(self):
        code, _, err = run_cli("--root", self.root, "new", "pipe-test",
                               "--title", "bad | cell",
                               "--stack", "Python", "--read-when", "x",
                               "--skip-when", "y")
        self.assertEqual(code, 2)
        self.assertIn("single table cell", err)
        self.assertFalse(os.path.exists(os.path.join(self.root, "projects", "pipe-test")))

    def test_dry_run_writes_nothing(self):
        index_before = read(os.path.join(self.root, "index.json"))
        readme_before = read(os.path.join(self.root, "README.md"))
        code, out, _ = self.new("alpha-thing", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("would create projects/alpha-thing/", out)
        self.assertEqual(index_before, read(os.path.join(self.root, "index.json")))
        self.assertEqual(readme_before, read(os.path.join(self.root, "README.md")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "projects", "alpha-thing")))

    def test_a_failing_gate_rolls_back_every_file(self):
        # An unregistered directory makes the real gate fail; the scaffold must
        # leave no trace of a half-registered unit.
        os.makedirs(os.path.join(self.root, "projects", "orphan"))
        write(os.path.join(self.root, "projects", "orphan", "README.md"), "# orphan\n")
        index_before = read(os.path.join(self.root, "index.json"))
        readme_before = read(os.path.join(self.root, "README.md"))
        projects_before = read(os.path.join(self.root, "projects", "README.md"))

        code, _, err = self.new("alpha-thing")
        self.assertEqual(code, 1)
        self.assertIn("gate failed; nothing was changed", err)
        self.assertEqual(index_before, read(os.path.join(self.root, "index.json")))
        self.assertEqual(readme_before, read(os.path.join(self.root, "README.md")))
        self.assertEqual(projects_before,
                         read(os.path.join(self.root, "projects", "README.md")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "projects", "alpha-thing")))

    def test_no_verify_skips_the_gate(self):
        os.makedirs(os.path.join(self.root, "projects", "orphan"))
        write(os.path.join(self.root, "projects", "orphan", "README.md"), "# orphan\n")
        code, out, err = self.new("alpha-thing", "--no-verify")
        self.assertEqual(code, 0, err)
        self.assertNotIn("gate:", out)


class TestProvision(MiniWorkbench):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.new("alpha-thing")[0], 0)
        self.unit = os.path.join(self.root, "projects", "alpha-thing")

    def payload(self):
        return json.loads(read(os.path.join(self.unit, "provision.json")))

    def test_checks_are_recorded_sorted_and_merged_by_name(self):
        code, _, err = self.register(
            "provision", "alpha-thing",
            "--check", "unit-tests=python3 -m unittest discover -s tests -q")
        self.assertEqual(code, 0, err)
        code, _, err = self.register(
            "provision", "alpha-thing",
            "--check", "audit-run=python3 ok.py",
            "--check", "unit-tests=python3 -m unittest discover -s tests -q")
        self.assertEqual(code, 0, err)
        checks = self.payload()["checks"]
        self.assertEqual([c["name"] for c in checks], ["audit-run", "unit-tests"])
        self.assertEqual(checks[1]["argv"],
                         ["python3", "-m", "unittest", "discover", "-s", "tests", "-q"])

    def test_sections_are_replaced_not_appended(self):
        code, _, err = self.register("provision", "alpha-thing",
                                     "--section", "Status", "--section", "Checks")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.payload()["required_sections"], ["Status", "Checks"])

    def test_shell_syntax_in_a_check_is_refused(self):
        for spec in ("bad=python3 x.py | tee log", "bad=python3 x.py; rm -rf /",
                     "bad=python3 x.py > out.txt", "no-equals-here", "Bad_Name=python3 x.py"):
            with self.subTest(spec=spec):
                code, _, err = self.register("provision", "alpha-thing", "--check", spec)
                self.assertEqual(code, 2, spec)
                self.assertTrue(err)

    def test_provisioning_a_missing_unit_is_refused(self):
        code, _, err = self.register("provision", "no-such-unit")
        self.assertEqual(code, 2)
        self.assertIn("does not exist", err)


class TestAudit(MiniWorkbench):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.new("alpha-thing")[0], 0)
        self.unit = os.path.join(self.root, "projects", "alpha-thing")

    def audit(self, *extra):
        return self.register("audit", *extra)

    def test_clean_tree_after_new(self):
        code, out, _ = self.audit()
        self.assertEqual(code, 0)
        self.assertIn("audit: 0 problem(s)", out)

    def test_removed_section_is_flagged(self):
        body = read(os.path.join(self.unit, "README.md"))
        write(os.path.join(self.unit, "README.md"), body.replace("## Status", "## State"))
        code, out, _ = self.audit()
        self.assertEqual(code, 1)
        self.assertIn("README lost the '## Status' section", out)

    def test_missing_check_target_is_flagged(self):
        self.register("provision", "alpha-thing", "--check", "smoke=python3 tools/nope.py")
        code, out, _ = self.audit("--run")
        self.assertEqual(code, 1)
        self.assertIn("runs missing file tools/nope.py", out)

    def test_unregistered_unit_is_flagged(self):
        os.makedirs(os.path.join(self.root, "tools", "ghost"))
        write(os.path.join(self.root, "tools", "ghost", "README.md"), "# ghost\n")
        code, out, _ = self.audit()
        self.assertEqual(code, 1)
        self.assertIn("tools/ghost: no index.json entry", out)
        self.assertIn("tools/ghost: not named in workbench/README.md", out)

    def test_run_executes_checks_and_reports_failure(self):
        write(os.path.join(self.unit, "ok.py"), "raise SystemExit(0)\n")
        self.register("provision", "alpha-thing", "--check", "smoke=python3 ok.py")
        code, out, _ = self.audit("--run")
        self.assertEqual(code, 0)
        self.assertIn("1 check(s) executed", out)

        write(os.path.join(self.unit, "ok.py"), "raise SystemExit(3)\n")
        code, out, err = self.audit("--run")
        self.assertEqual(code, 1)
        self.assertIn("check 'smoke' failed", out + err)


class TestRealWorkbench(unittest.TestCase):
    """The shipped tree must satisfy what this tool claims about it."""

    def test_real_workbench_audits_clean(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = scaffold.main(["--root", WORKBENCH, "audit"])
        self.assertEqual(code, 0, out.getvalue())

    def test_every_provision_json_is_canonical(self):
        for dirpath, _, filenames in os.walk(WORKBENCH):
            if "provision.json" not in filenames:
                continue
            path = os.path.join(dirpath, "provision.json")
            with self.subTest(path=os.path.relpath(path, WORKBENCH)):
                self.assertEqual(read(path), scaffold.canonical_json(json.loads(read(path))))


if __name__ == "__main__":
    unittest.main()
