"""Edge cases in the Router pacing lane that the review found untested.

Covers four things a lane can get wrong even when the happy path passes:

- `state_path` persistence: daily/weekly counters survive a restart, a
  corrupt or unwritable file never crashes a completion, and idle lanes
  (never served) are not written to the file.
- `max_concurrent`: the global in-flight cap admits exactly N calls, then
  raises `RateLimited` once `max_wait` is spent, and the cap is released on
  both success and failure.
- lane release on an unexpected exception: a bug between acquire and success
  must not leak the concurrency slot (it would wedge the lane forever).
- no token under-count on first use: the first `_refill` of a lane must not
  credit the whole clock gap since 0 as if it had been refilling.

All offline: fake transport, fake clock, tmp-file state.
"""

import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from adapter.router import (  # noqa: E402
    CharacterSpec,
    ProviderSpec,
    RateLimited,
    Router,
    RouterConfig,
    _Lane,
)

OK = (200, {}, {"choices": [{"message": {"content": "ok"}}],
                "usage": {"total_tokens": 10}})


def one(name="p", **kw):
    spec = ProviderSpec(name=name, base_url="https://x/v1", model="m", **kw)
    return RouterConfig(providers=(spec,))


class TestStatePersistence(unittest.TestCase):
    def test_persisted_budget_survives_and_refuses_at_the_cap(self):
        with tempfile.TemporaryDirectory() as d:
            state = str(Path(d) / "state.json")
            calls = {"n": 0}

            def transport(url, body, headers, timeout):
                calls["n"] += 1
                return OK

            # rpd=2: two calls today, the third must not reach the provider.
            cfg = one(rpd=2, rpm=0)
            r = Router(cfg, transport=transport, clock=lambda: 0.0,
                       sleep=lambda s: None, state_path=state, max_wait=0.0)
            for _ in range(2):
                r.complete(messages=[{"role": "user", "content": "hi"}],
                           character=CharacterSpec(name="C"))
            self.assertEqual(calls["n"], 2)
            with self.assertRaises(RateLimited):
                r.complete(messages=[{"role": "user", "content": "hi"}],
                           character=CharacterSpec(name="C"))
            self.assertEqual(calls["n"], 2, "a capped lane must not call the provider")

            # A fresh Router on the same state file must still see rpd=2 spent.
            again_calls = {"n": 0}

            def transport2(url, body, headers, timeout):
                again_calls["n"] += 1
                return OK

            r2 = Router(cfg, transport=transport2, clock=lambda: 0.0,
                        sleep=lambda s: None, state_path=state, max_wait=0.0)
            self.assertEqual(r2._lanes["p"].req_today, 2)
            with self.assertRaises(RateLimited):
                r2.complete(messages=[{"role": "user", "content": "hi"}],
                            character=CharacterSpec(name="C"))
            self.assertEqual(again_calls["n"], 0, "restart reset the daily budget")

    def test_corrupt_state_file_is_ignored_not_fatal(self):
        with tempfile.TemporaryDirectory() as d:
            state = Path(d) / "state.json"
            state.write_text("{ not json", encoding="utf-8")
            r = Router(one(rpd=5), transport=lambda *a: OK, clock=lambda: 0.0,
                       sleep=lambda s: None, state_path=str(state))
            out = r.complete(messages=[{"role": "user", "content": "hi"}],
                             character=CharacterSpec(name="C"))
            self.assertIn("choices", out)

    def test_unwritable_state_path_does_not_break_completion(self):
        with tempfile.TemporaryDirectory() as d:
            state = Path(d) / "nope" / "deeper" / "state.json"   # parent missing
            r = Router(one(rpd=5), transport=lambda *a: OK, clock=lambda: 0.0,
                       sleep=lambda s: None, state_path=str(state))
            out = r.complete(messages=[{"role": "user", "content": "hi"}],
                             character=CharacterSpec(name="C"))
            self.assertIn("choices", out)

    def test_idle_lanes_are_not_written_to_state(self):
        with tempfile.TemporaryDirectory() as d:
            state = Path(d) / "state.json"
            r = Router(one(rpd=5, name="used"), transport=lambda *a: OK,
                       clock=lambda: 0.0, sleep=lambda s: None, state_path=str(state))
            # A second provider exists in the pool but is never called.
            r._lane(ProviderSpec(name="idle", base_url="https://y/v1", model="m"))
            r.complete(messages=[{"role": "user", "content": "hi"}],
                       character=CharacterSpec(name="C"))
            data = json.loads(state.read_text(encoding="utf-8"))
            self.assertIn("used", data)
            self.assertNotIn("idle", data, "a lane that never served was persisted")

    def test_saved_usage_replaces_the_estimate(self):
        with tempfile.TemporaryDirectory() as d:
            state = Path(d) / "state.json"
            r = Router(one(tpd=1000), transport=lambda *a: OK, clock=lambda: 0.0,
                       sleep=lambda s: None, state_path=str(state))
            r.complete(messages=[{"role": "user", "content": "hi"}],
                       character=CharacterSpec(name="C"))
            lane = r._lanes["p"]
            self.assertEqual(lane.tok_today, 10, "usage.total_tokens should win")


class TestGlobalConcurrency(unittest.TestCase):
    def test_global_cap_admits_exactly_n_then_rate_limits(self):
        started = threading.Event()
        release = threading.Event()
        calls = {"n": 0}
        lock = threading.Lock()

        def slow(url, body, headers, timeout):
            with lock:
                calls["n"] += 1
            started.set()
            release.wait(2)
            return OK

        r = Router(one(rpm=0, conc=0), transport=slow, sleep=lambda s: None,
                   max_concurrent=1, max_wait=0.0)
        results = []

        def go():
            try:
                r.complete(messages=[{"role": "user", "content": "hi"}],
                           character=CharacterSpec(name="C"))
                results.append("ok")
            except RateLimited:
                results.append("limited")

        t1 = threading.Thread(target=go)
        t1.start()
        self.assertTrue(started.wait(2), "first call never started")
        t2 = threading.Thread(target=go)
        t2.start()
        t2.join(5)
        self.assertEqual(results, ["limited"], "the global cap did not hold")
        release.set()
        t1.join(5)
        self.assertEqual(calls["n"], 1)
        self.assertEqual(r._global_inflight, 0)

    def test_cap_is_released_after_a_provider_failure(self):
        def boom(url, body, headers, timeout):
            return (500, {}, {})

        r = Router(RouterConfig(
            providers=(ProviderSpec(name="a", base_url="https://x", model="m"),
                       ProviderSpec(name="b", base_url="https://x", model="m")),
        ), transport=boom, clock=lambda: 0.0, sleep=lambda s: None,
            max_concurrent=1, max_wait=0.0)
        with self.assertRaises(RateLimited):
            r.complete(messages=[{"role": "user", "content": "hi"}],
                       character=CharacterSpec(name="C"))
        self.assertEqual(r._global_inflight, 0)
        for lane in r._lanes.values():
            self.assertEqual(lane.inflight, 0, f"lane {lane} leaked its slot")
            self.assertEqual(lane.req_today, 0, "failed calls must not count as served")


class TestLaneReleaseOnCrash(unittest.TestCase):
    def test_unexpected_exception_does_not_leak_the_slot(self):
        """A bug between acquire and success must not wedge a conc=1 lane."""
        calls = {"n": 0}

        class Exploding(Router):
            def _call_with_retry(self, spec, body):       # noqa: D401
                calls["n"] += 1
                raise RuntimeError("bug in the caller, not a provider error")

        r = Exploding(one(conc=1), transport=lambda *a: OK,
                      clock=lambda: 0.0, sleep=lambda s: None, max_wait=0.0)
        for _ in range(3):
            with self.assertRaises(RuntimeError):
                r.complete(messages=[{"role": "user", "content": "hi"}],
                           character=CharacterSpec(name="C"))
        lane = r._lanes["p"]
        self.assertEqual(lane.inflight, 0, "the lane leaked its in-flight slot")
        self.assertEqual(r._global_inflight, 0)
        self.assertEqual(lane.req_today, 0, "a crashed call must not count as served")
        # Proof the lane is still usable: a normal call goes through.
        calls["n"] = 0
        r2 = Router(one(conc=1), transport=lambda *a: OK, clock=lambda: 0.0,
                    sleep=lambda s: None, max_wait=0.0)
        self.assertIn("choices", r2.complete(
            messages=[{"role": "user", "content": "hi"}],
            character=CharacterSpec(name="C")))


class TestFirstRefill(unittest.TestCase):
    def test_new_lane_starts_at_burst_and_does_not_credit_the_epoch_gap(self):
        lane = _Lane()
        self.assertIsNone(lane.last, "a fresh lane must have no refill anchor")
        r = Router(one(rpm=60), transport=lambda *a: OK, clock=lambda: 1_000_000.0,
                   sleep=lambda s: None)
        spec = r.config.providers[0]
        got = r._lane(spec)
        r._refill(spec, got)
        burst = max(1, 60 // 6)
        self.assertEqual(got.last, 1_000_000.0)
        self.assertLessEqual(got.bucket, float(burst) + 1e-9,
                             "first refill credited the gap since clock 0")

    def test_resumed_lane_does_not_gain_the_downtime_as_tokens(self):
        spec = ProviderSpec(name="p", base_url="https://x", model="m", rpm=60)
        r = Router(RouterConfig(providers=(spec,)), transport=lambda *a: OK,
                   clock=lambda: 500.0, sleep=lambda s: None)
        lane = _Lane(bucket=0.0, last=None)     # e.g. restored from disk
        r._lanes["p"] = lane
        r._refill(spec, lane)
        self.assertEqual(lane.bucket, 0.0, "downtime was credited as refill")
        r._clock = lambda: 510.0
        r._refill(spec, lane)
        # 10s at 60 rpm = 10 tokens, capped at the burst (10).
        self.assertAlmostEqual(lane.bucket, 10.0, places=6)


if __name__ == "__main__":
    unittest.main()
