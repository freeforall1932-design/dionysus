"""P2 missing-path tests: Cloudflare placeholder, concurrency limits.

Covers the paths the P0/P1 rounds left untested: the literal
``{account_id}`` placeholder in the default pool (documented known state),
per-lane concurrency enforcement under ``complete_many``, and concurrent
``complete()`` access from many threads. All offline with faked transports.
"""

import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from adapter.router import Router, RouterConfig, ProviderSpec, ModelSpec, default_pool  # noqa: E402


def ok(text="hello"):
    return 200, {}, {"choices": [{"message": {"content": text}}]}


class TestCloudflarePlaceholder(unittest.TestCase):
    def test_cloudflare_urls_carry_account_id_placeholder(self):
        # Known state: the two Cloudflare pool entries contain a literal
        # {account_id} that must be substituted with a real account ID
        # before use. This test pins that state so it can't silently change.
        cfg = default_pool()
        cloudflare = [p for p in cfg.providers if "cloudflare" in p.name]
        self.assertEqual(len(cloudflare), 2)
        for p in cloudflare:
            self.assertIn("{account_id}", p.base_url,
                          f"{p.name} URL lost its placeholder: {p.base_url}")

    def test_non_cloudflare_urls_have_no_placeholder(self):
        cfg = default_pool()
        for p in cfg.providers:
            if "cloudflare" not in p.name:
                self.assertNotIn("{", p.base_url, f"{p.name} has unexpected placeholder")


class TestConcurrencyLimits(unittest.TestCase):
    def _cfg(self, **spec_kwargs):
        spec = ProviderSpec(name="p", base_url="http://x/v1", model="m", **spec_kwargs)
        return RouterConfig(providers=(spec,), models=(ModelSpec("m"),))

    def test_complete_many_respects_per_lane_conc(self):
        # Track max observed in-flight calls; it must never exceed conc.
        lock = threading.Lock()
        inflight = 0
        max_inflight = 0

        def transport(url, body, headers, timeout):
            nonlocal inflight, max_inflight
            with lock:
                inflight += 1
                max_inflight = max(max_inflight, inflight)
            try:
                return ok("hi")
            finally:
                with lock:
                    inflight -= 1

        router = Router(self._cfg(conc=3), transport=transport, sleep=lambda _: None)
        jobs = [{"messages": [{"role": "user", "content": f"m{i}"}]} for i in range(12)]
        results = router.complete_many(jobs, max_workers=8)
        self.assertEqual(len(results), 12)
        for r in results:
            self.assertEqual(r["choices"][0]["message"]["content"], "hi")
        self.assertLessEqual(max_inflight, 3,
                             f"per-lane conc violated: saw {max_inflight} in flight")

    def test_concurrent_complete_is_thread_safe(self):
        # Many threads hammering complete() must not corrupt lane counters:
        # after all finish, in-flight returns to 0 and every call succeeds.
        def transport(url, body, headers, timeout):
            return ok("hi")

        router = Router(self._cfg(conc=4), transport=transport, sleep=lambda _: None)
        errors = []

        def worker():
            try:
                for _ in range(5):
                    router.complete(messages=[{"role": "user", "content": "hi"}])
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(errors, [])
        with router._lock:
            self.assertEqual(router._global_inflight, 0)
            lane = router._lanes["p"]
            self.assertEqual(lane.inflight, 0)
            self.assertEqual(lane.req_today, 40)


if __name__ == "__main__":
    unittest.main()
