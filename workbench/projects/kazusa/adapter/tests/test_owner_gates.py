"""Offline tests for the owner-machine checklist runner (no subprocesses, no secrets)."""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("owner_gates", ROOT / "scripts" / "owner_gates.py")
owner_gates = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(owner_gates)
Ctx = owner_gates.Ctx
PIN = owner_gates.PIN
FORK_PIN = owner_gates.FORK_PIN


class TestOwnerGates(unittest.TestCase):
    def test_demo_reports_every_gate_without_leaking_secrets(self):
        gates = owner_gates.build_gates(owner_gates.demo_ctx())
        self.assertEqual([g.id for g in gates], [f"G{i}" for i in range(6)])
        self.assertIn("fork/", owner_gates.render(gates))
        rendered = owner_gates.render(gates)
        self.assertNotIn("not-a-real-secret", rendered)
        self.assertIn("KAZUSA_DLNEW_DEEPSEEK_KEY", rendered)
        self.assertIn("key name(s) configured", rendered)
        self.assertNotIn("Oracle A1 LiteLLM deployment", rendered)

    def test_node_version_gate(self):
        for version, ok in (("v22.22.3", False), ("v24.15.9", False),
                            ("v24.16.0", True), ("26.1.0", True), ("v25.0.0", False), ("", False)):
            with self.subTest(version=version):
                self.assertEqual(owner_gates.node_supported(version), ok)

    def test_env_reads_only_key_names(self):
        env = {"KAZUSA_DLNEW_DEEPSEEK_KEY": "super-secret-value",
               "KAZUSA_ORCAROUTER_DEEPSEEK_KEY": "another-secret",
               "OPENCLAW_GATEWAY_TOKEN": "do-not-print", "PATH": "/bin"}
        names = owner_gates.key_names(env)
        self.assertEqual(names, ["KAZUSA_DLNEW_DEEPSEEK_KEY", "KAZUSA_ORCAROUTER_DEEPSEEK_KEY"])
        gates = owner_gates.build_gates(Ctx(env=env))
        self.assertNotIn("super-secret-value", owner_gates.render(gates))
        self.assertNotIn("do-not-print", owner_gates.render(gates))

    def test_probe_never_runs_implicitly(self):
        ctx = Ctx(env={"KAZUSA_DLNEW_DEEPSEEK_KEY": "x"})
        gates = {g.id: g for g in owner_gates.build_gates(ctx, run_probe=False)}
        self.assertEqual(gates["G2"].status, "MANUAL")
        self.assertEqual({g.id: g for g in owner_gates.build_gates(ctx, run_probe=True)}["G2"].status, "MANUAL")
        ctx.probe_ran = True
        self.assertEqual({g.id: g for g in owner_gates.build_gates(ctx, run_probe=True)}["G2"].status, "PASS")
        ctx.probe_ran = False
        self.assertEqual({g.id: g for g in owner_gates.build_gates(ctx, run_probe=True)}["G2"].status, "FAIL")

    def test_upstream_pin_is_informational_now(self):
        # The fork is the reference; a moved upstream submodule is only reported.
        ctx = Ctx(upstream_head="deadbeef", node_version="v24.16.0")
        gates = {g.id: g for g in owner_gates.build_gates(ctx)}
        self.assertEqual(gates["G1"].status, "PASS")
        self.assertIn("MISMATCH", gates["G1"].detail)
        ctx.upstream_head = PIN
        self.assertEqual({g.id: g for g in owner_gates.build_gates(ctx)}["G1"].status, "PASS")

    def test_fork_checkout_is_reported_and_mismatch_fails(self):
        # Missing fork checkout is fine (it is gitignored); a moved one is not.
        ctx = Ctx(upstream_head=PIN, fork_head="", node_version="v24.16.0")
        gates = {g.id: g for g in owner_gates.build_gates(ctx)}
        self.assertEqual(gates["G1"].status, "PASS")
        self.assertIn("not checked out", gates["G1"].detail)
        ctx.fork_head = FORK_PIN
        gates = {g.id: g for g in owner_gates.build_gates(ctx)}
        self.assertEqual(gates["G1"].status, "PASS")
        self.assertIn(FORK_PIN, gates["G1"].detail)
        ctx.fork_head = "deadbeef"
        gates = {g.id: g for g in owner_gates.build_gates(ctx)}
        self.assertEqual(gates["G1"].status, "FAIL")
        self.assertIn("MISMATCH", gates["G1"].detail)

    def test_public_viewer_gate_needs_cloudflared(self):
        self.assertEqual({g.id: g for g in owner_gates.build_gates(Ctx())}["G3"].status, "BLOCKED")
        ctx = Ctx(binaries={"cloudflared": "/usr/local/bin/cloudflared"})
        g = {g.id: g for g in owner_gates.build_gates(ctx)}["G3"]
        self.assertEqual(g.status, "MANUAL")
        self.assertIn("public_view_smoke.mjs", g.command)

    def test_offline_suite_failure_is_reported(self):
        gates = {g.id: g for g in owner_gates.build_gates(Ctx(local_checks_ok=False))}
        self.assertEqual(gates["G0"].status, "FAIL")


if __name__ == "__main__":
    unittest.main()
