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


class TestOwnerGates(unittest.TestCase):
    def test_demo_reports_every_gate_without_leaking_secrets(self):
        gates = owner_gates.build_gates(owner_gates.demo_ctx())
        self.assertEqual([g.id for g in gates], [f"G{i}" for i in range(9)])
        rendered = owner_gates.render(gates)
        self.assertNotIn("not-a-real-secret", rendered)
        self.assertIn("KAZUSA_DLNEW_DEEPSEEK_KEY", rendered)
        self.assertIn("key name(s) configured", rendered)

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

    def test_digest_detection(self):
        digest = "ghcr.io/berriai/litellm-database:v1.108.35@sha256:" + "a" * 64
        self.assertEqual(owner_gates.undigested([digest, "redis:7-alpine"]), ["redis:7-alpine"])
        ctx = Ctx(compose_images=[digest])
        gates = {g.id: g for g in owner_gates.build_gates(ctx)}
        self.assertEqual(gates["G3"].status, "PASS")

    def test_probe_never_runs_implicitly(self):
        ctx = Ctx(env={"KAZUSA_DLNEW_DEEPSEEK_KEY": "x"})
        gates = {g.id: g for g in owner_gates.build_gates(ctx, run_probe=False)}
        self.assertEqual(gates["G4"].status, "MANUAL")
        gates2 = {g.id: g for g in owner_gates.build_gates(ctx, run_probe=True)}
        self.assertEqual(gates2["G4"].status, "MANUAL")  # still pre-run
        ctx.probe_ran = True
        self.assertEqual({g.id: g for g in owner_gates.build_gates(ctx, run_probe=True)}["G4"].status, "PASS")
        ctx.probe_ran = False
        self.assertEqual({g.id: g for g in owner_gates.build_gates(ctx, run_probe=True)}["G4"].status, "FAIL")

    def test_upstream_pin_mismatch_blocks(self):
        ctx = Ctx(upstream_head="deadbeef", node_version="v24.16.0")
        gates = {g.id: g for g in owner_gates.build_gates(ctx)}
        self.assertEqual(gates["G2"].status, "BLOCKED")
        self.assertIn("MISMATCH", gates["G2"].detail)
        ctx.upstream_head = PIN
        self.assertEqual({g.id: g for g in owner_gates.build_gates(ctx)}["G2"].status, "PASS")

    def test_offline_suite_failure_is_reported(self):
        ctx = Ctx(local_checks_ok=False, gateway_checks_ok=False)
        gates = {g.id: g for g in owner_gates.build_gates(ctx)}
        self.assertEqual(gates["G0"].status, "FAIL")
        self.assertEqual(gates["G1"].status, "FAIL")


if __name__ == "__main__":
    unittest.main()
