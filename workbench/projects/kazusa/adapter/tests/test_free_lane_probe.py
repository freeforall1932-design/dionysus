"""Offline tests for scripts/free_lane_probe.py (no network, no keys)."""

import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # workbench/projects/kazusa
sys.path.insert(0, str(ROOT))
from adapter.router import ProviderSpec, default_pool  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "free_lane_probe", ROOT / "scripts" / "free_lane_probe.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class TestFreeLaneProbe(unittest.TestCase):
    def test_env_var_for_is_deterministic(self):
        self.assertEqual(probe.env_var_for("dlnew-deepseek"), "KAZUSA_DLNEW_DEEPSEEK_KEY")
        self.assertEqual(probe.env_var_for("vaaya-deepseek"), "KAZUSA_VAAYA_DEEPSEEK_KEY")

    def test_mask_key_never_returns_the_full_secret(self):
        self.assertEqual(probe.mask_key("sk-secret-1234"), "…1234")
        self.assertIsNone(probe.mask_key("abc"))
        self.assertIsNone(probe.mask_key(None))

    def test_probe_happy_path_records_catalog_and_limits(self):
        calls = []

        def transport(method, url, body, headers, timeout):
            calls.append((method, url, body, headers))
            if method == "GET":
                return 200, {}, {"data": [{"id": "deepseek-v4.1-flash"}]}
            return 200, {"x-ratelimit-limit-requests": "20",
                         "x-ratelimit-remaining-requests": "19"}, {
                "choices": [{"message": {"content": "pong"}}]}

        p = ProviderSpec(name="x", base_url="https://x.example/v1", model="deepseek-v4.1-flash")
        r = probe.probe_provider(p, "sk-super-secret-9999", transport)
        self.assertTrue(r["ok"])
        self.assertTrue(r["catalog_ok"])
        self.assertEqual(r["status"], 200)
        self.assertEqual(r["key_masked"], "…9999")
        self.assertEqual(r["observed_limits"]["x-ratelimit-limit-requests"], "20")
        self.assertEqual(calls[0][0], "GET")
        self.assertEqual(calls[1][0], "POST")
        self.assertEqual(calls[1][3]["Authorization"], "Bearer sk-super-secret-9999")
        self.assertNotIn("sk-super-secret-9999", json.dumps(r))

    def test_probe_429_records_retry_after_and_fails(self):
        def transport(method, url, body, headers, timeout):
            if method == "GET":
                return 200, {}, {"data": [{"id": "m"}]}
            return 429, {"retry-after": "60"}, {"error": "rate limited"}

        p = ProviderSpec(name="x", base_url="https://x.example/v1", model="m")
        r = probe.probe_provider(p, None, transport)
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], 429)
        self.assertEqual(r["observed_limits"]["retry-after"], "60")

    def test_probe_skips_cloudflare_placeholder(self):
        p = [p for p in default_pool().providers if "{account_id}" in p.base_url][0]
        r = probe.probe_provider(p, "key", lambda *a: self.fail("should not call transport"))
        self.assertFalse(r["ok"])
        self.assertIn("{account_id}", r["reason"])

    def test_demo_cli_is_offline_and_never_leaks_the_demo_key(self):
        import io
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = probe.main(["--demo", "--only-unverified"])
        self.assertEqual(code, 0)
        out = buf.getvalue()
        self.assertIn("lanes passed", out)
        self.assertNotIn("demo-key", out)
        self.assertIn("…-key", out)


if __name__ == "__main__":
    unittest.main()
