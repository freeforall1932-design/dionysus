"""Offline tests for digest pinning — injected resolver, real lint_gateway check."""

import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
SPEC = importlib.util.spec_from_file_location("pin_digests", TOOLS / "pin_digests.py")
pin = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pin)

DEPLOY = TOOLS.parent / "deploy"
D1 = "sha256:" + "a" * 64
D2 = "sha256:" + "b" * 64


class TestPinDigests(unittest.TestCase):
    def test_real_compose_has_four_tag_only_images(self):
        text = (DEPLOY / "docker-compose.yml").read_text()
        loose = pin.unpinned(pin.parse_images(text))
        self.assertEqual(len(loose), 4)
        self.assertIn("ghcr.io/berriai/litellm-database:v1.108.35", loose)
        self.assertEqual(pin.main(["--check", "--json"]), 1)

    def test_plan_rewrites_and_is_idempotent(self):
        text = (DEPLOY / "docker-compose.yml").read_text()
        seen = []
        def resolver(image):
            seen.append(image)
            return D1
        new_text, changes = pin.plan(text, resolver, lambda _: None)
        self.assertEqual(len(changes), 4)
        self.assertEqual(len(seen), 4)
        self.assertEqual(pin.unpinned(pin.parse_images(new_text)), [])
        again, changes2 = pin.plan(new_text, resolver, lambda _: None)
        self.assertEqual(again, new_text)
        self.assertEqual(changes2, [])

    def test_pinned_compose_makes_lint_warnings_zero(self):
        """End-to-end: rewrite a temporary deploy copy, then run the real linter."""
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "deploy"
            shutil.copytree(DEPLOY, dest)
            text = (dest / "docker-compose.yml").read_text()
            new_text, _ = pin.plan(text, lambda _: D2, lambda _: None)
            (dest / "docker-compose.yml").write_text(new_text)
            r = subprocess.run([sys.executable, str(TOOLS / "lint_gateway.py"),
                                "--deploy", str(dest), "--json"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            import json
            findings = json.loads(r.stdout)
            warnings = findings if isinstance(findings, list) else findings.get("findings", findings.get("warnings", []))
            self.assertEqual([w for w in warnings if "image-not-digest-pinned" in str(w)], [])

    def test_resolver_failure_never_writes_partial_file(self):
        text = (DEPLOY / "docker-compose.yml").read_text()
        def bad(image):
            if "ghcr.io" in image:
                raise RuntimeError("registry unreachable")
            return D1
        with self.assertRaisesRegex(RuntimeError, "registry unreachable"):
            pin.plan(text, bad, lambda _: None)

    def test_cosign_failure_blocks_ghcr_rewrite(self):
        text = (DEPLOY / "docker-compose.yml").read_text()
        def verifier(image):
            if image.startswith("ghcr.io/"):
                raise RuntimeError("cosign verify failed")
        with self.assertRaisesRegex(RuntimeError, "cosign verify failed"):
            pin.plan(text, lambda _: D1, verifier)

    def test_verifier_receives_the_immutable_digest_reference(self):
        """A moving tag must not be verified instead of the resolved image."""
        text = "services:\n  app:\n    image: ghcr.io/example/app:v1  # test\n"
        verified = []
        new_text, changes = pin.plan(text, lambda _: D1, verified.append)
        expected = f"ghcr.io/example/app:v1@{D1}"
        self.assertEqual(verified, [expected])
        self.assertIn(f"image: {expected}  # test", new_text)
        self.assertEqual(changes[0]["pinned"], expected)

    def test_invalid_digest_refused(self):
        text = (DEPLOY / "docker-compose.yml").read_text()
        with self.assertRaisesRegex(RuntimeError, "invalid digest"):
            pin.plan(text, lambda _: "not-a-digest", lambda _: None)


if __name__ == "__main__":
    unittest.main()
