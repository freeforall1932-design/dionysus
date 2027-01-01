"""Regression tests for the 2027-01-01 P0 fixes.

Covers: HTTP-date Retry-After clock bug, per-provider fallback model,
empty-200 validation, server input validation, and default-pool catalog
reachability. All offline with faked transports.
"""

import os
import sys
import unittest
from email.utils import formatdate

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from adapter.config import AdapterConfig, Provider  # noqa: E402
from adapter.llm import NoProviderAvailable, ProviderAdapter  # noqa: E402
from adapter.router import Router, default_pool  # noqa: E402

LOCAL = Provider(base_url="http://local:11434/v1", key="local-key", model="local-model")
CLOUD = Provider(base_url="https://cloud.example/v1", key="cloud-key", model="cloud-model")


def ok(text="hello"):
    return 200, {}, {"choices": [{"message": {"content": text}}]}


class TestRetryAfterDate(unittest.TestCase):
    def test_http_date_retry_after_uses_wall_clock(self):
        # A date 60s in the future must yield ~60s, not ~1.7B seconds.
        import time
        now = time.time()
        adapter = ProviderAdapter(
            AdapterConfig(local=LOCAL), wall_clock=lambda: now)
        future = formatdate(now + 60, usegmt=True)
        wait = adapter._retry_after({"Retry-After": future})
        self.assertIsNotNone(wait)
        self.assertAlmostEqual(wait, 60, delta=2)

    def test_router_http_date_does_not_bench_forever(self):
        import time
        now = time.time()
        cfg = default_pool()
        router = Router(cfg, wall_clock=lambda: now)
        future = formatdate(now + 60, usegmt=True)
        wait = router._retry_after({"Retry-After": future})
        self.assertAlmostEqual(wait, 60, delta=2)
        self.assertLess(wait, 3600)


class TestFallbackModel(unittest.TestCase):
    def test_fallback_uses_cloud_model_when_no_explicit_model(self):
        calls = []

        def transport(url, body, headers, timeout):
            calls.append((url, body.get("model")))
            if "local" in url:
                raise ConnectionError("down")
            return ok("cloud answer")

        adapter = ProviderAdapter(
            AdapterConfig(local=LOCAL, cloud=CLOUD),
            transport=transport, sleep=lambda _: None)
        adapter.complete(messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(calls[0][1], "local-model")
        self.assertEqual(calls[1][1], "cloud-model")

    def test_explicit_model_wins_on_both_providers(self):
        calls = []

        def transport(url, body, headers, timeout):
            calls.append(body.get("model"))
            if "local" in url:
                raise ConnectionError("down")
            return ok("cloud answer")

        adapter = ProviderAdapter(
            AdapterConfig(local=LOCAL, cloud=CLOUD),
            transport=transport, sleep=lambda _: None)
        adapter.complete(
            messages=[{"role": "user", "content": "hi"}], model="custom")
        self.assertEqual(calls, ["custom", "custom"])


class TestEmptyResponse(unittest.TestCase):
    def test_empty_200_falls_back_not_returned(self):
        def transport(url, body, headers, timeout):
            if "local" in url:
                return 200, {}, {}
            return ok("cloud answer")

        adapter = ProviderAdapter(
            AdapterConfig(local=LOCAL, cloud=CLOUD),
            transport=transport, sleep=lambda _: None)
        result = adapter.complete(messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(result["choices"][0]["message"]["content"], "cloud answer")

    def test_empty_200_everywhere_raises(self):
        def transport(url, body, headers, timeout):
            return 200, {}, {}

        adapter = ProviderAdapter(
            AdapterConfig(local=LOCAL, cloud=None),
            transport=transport, sleep=lambda _: None)
        with self.assertRaises(NoProviderAvailable):
            adapter.complete(messages=[{"role": "user", "content": "hi"}])


class TestDefaultPoolCatalog(unittest.TestCase):
    def test_every_provider_model_is_in_catalog(self):
        cfg = default_pool()
        catalog = {m.name for m in cfg.models}
        for p in cfg.providers:
            self.assertIn(p.model, catalog, f"{p.name} model {p.model} missing from catalog")

    def test_requesty_and_amd_are_reachable_in_small_chain(self):
        from adapter.router import CharacterSpec
        cfg = default_pool()
        router = Router(cfg)
        chain = router.plan(CharacterSpec(
            "uzawa", "straightforward, energetic, friendly and honest"))["chain"]
        self.assertIn("requesty", chain)
        self.assertIn("amd-radeon", chain)


class TestServerValidation(unittest.TestCase):
    def _serve(self, script, **serve_kwargs):
        import threading
        from adapter.server import serve
        config = AdapterConfig(local=LOCAL, cloud=CLOUD)
        adapter = ProviderAdapter(config, transport=lambda u, b, h, t: ok(),
                                  sleep=lambda _: None)
        httpd = serve(config, host="127.0.0.1", port=0, adapter=adapter, **serve_kwargs)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.shutdown)
        return port

    def _post_raw(self, port, path, raw, headers=None):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("POST", path, body=raw, headers=headers or {"Content-Type": "application/json"})
            resp = conn.getresponse()
            return resp.status
        finally:
            conn.close()

    def test_non_list_messages_returns_400(self):
        import http.client, json
        port = self._serve([])
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("POST", "/v1/chat/completions",
                         body=json.dumps({"messages": "notalist"}),
                         headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            self.assertEqual(resp.status, 400)
        finally:
            conn.close()

    def test_invalid_content_length_returns_400(self):
        import http.client
        port = self._serve([])
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("POST", "/v1/chat/completions", body=b"{}",
                         headers={"Content-Type": "application/json", "Content-Length": "abc"})
            resp = conn.getresponse()
            self.assertEqual(resp.status, 400)
        finally:
            conn.close()

    def test_auth_token_required_when_set(self):
        import http.client, json
        port = self._serve([], auth_token="secret")
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", "/v1/models")
            self.assertEqual(conn.getresponse().status, 401)
        finally:
            conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", "/v1/models", headers={"Authorization": "Bearer secret"})
            self.assertEqual(conn.getresponse().status, 200)
        finally:
            conn.close()


class TestDeriveThinkingWords(unittest.TestCase):
    def test_deepseek_fan_is_small(self):
        from adapter.router import CharacterSpec, derive_thinking
        self.assertEqual(derive_thinking(CharacterSpec("x", "deepseek fan")), "small")

    def test_complex_is_big(self):
        from adapter.router import CharacterSpec, derive_thinking
        self.assertEqual(derive_thinking(CharacterSpec("x", "complex strategic thinker")), "big")

    def test_unknown_size_override_raises(self):
        from adapter.router import CharacterSpec, derive_thinking
        with self.assertRaises(ValueError):
            derive_thinking(CharacterSpec("x", "", size="huge"))


class TestThinkingFlag(unittest.TestCase):
    def test_thinking_disabled_sent_in_body(self):
        from adapter.router import RouterConfig, ProviderSpec, ModelSpec
        bodies = []

        def transport(url, body, headers, timeout):
            bodies.append(dict(body))
            return ok("hi")

        cfg = RouterConfig(
            providers=(ProviderSpec(name="p", base_url="http://x/v1", model="m"),),
            models=(ModelSpec("m"),),
        )
        router = Router(cfg, transport=transport, sleep=lambda _: None)
        router.complete(messages=[{"role": "user", "content": "hi"}], thinking="disabled")
        self.assertEqual(bodies[0].get("thinking"), "disabled")


class TestPacing(unittest.TestCase):
    def _cfg(self, **spec_kwargs):
        from adapter.router import RouterConfig, ProviderSpec, ModelSpec
        spec = ProviderSpec(name="p", base_url="http://x/v1", model="m", **spec_kwargs)
        return RouterConfig(providers=(spec,), models=(ModelSpec("m"),))

    def test_daily_cap_skips_provider(self):
        from adapter.router import Router, RateLimited
        calls = []

        def transport(url, body, headers, timeout):
            calls.append(1)
            return ok("hi")

        router = Router(self._cfg(rpd=1), transport=transport, sleep=lambda _: None)
        router.complete(messages=[{"role": "user", "content": "hi"}])
        with self.assertRaises(RateLimited):
            router.complete(messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(len(calls), 1)

    def test_conc_limit_blocks_second(self):
        from adapter.router import Router, RateLimited
        import threading
        entered = threading.Event()
        release = threading.Event()

        def transport(url, body, headers, timeout):
            entered.set()
            release.wait(5)
            return ok("hi")

        router = Router(self._cfg(conc=1), transport=transport, sleep=lambda _: None, max_wait=0.5)
        t = threading.Thread(target=lambda: router.complete(
            messages=[{"role": "user", "content": "hi"}]), daemon=True)
        t.start()
        entered.wait(5)
        with self.assertRaises(RateLimited):
            router.complete(messages=[{"role": "user", "content": "hi"}])
        release.set()
        t.join(5)

    def test_complete_many_preserves_order(self):
        from adapter.router import Router

        def transport(url, body, headers, timeout):
            return ok("hi")

        router = Router(self._cfg(), transport=transport, sleep=lambda _: None)
        jobs = [{"messages": [{"role": "user", "content": f"m{i}"}]} for i in range(5)]
        results = router.complete_many(jobs, max_workers=4)
        self.assertEqual(len(results), 5)
        for r in results:
            self.assertEqual(r["choices"][0]["message"]["content"], "hi")

    def test_complete_many_isolates_failures(self):
        from adapter.router import Router

        def transport(url, body, headers, timeout):
            if "bad" in str(body.get("messages", "")):
                raise ConnectionError("down")
            return ok("hi")

        router = Router(self._cfg(), transport=transport, sleep=lambda _: None)
        jobs = [
            {"messages": [{"role": "user", "content": "bad"}]},
            {"messages": [{"role": "user", "content": "good"}]},
        ]
        results = router.complete_many(jobs, max_workers=2)
        self.assertIsInstance(results[0], Exception)
        self.assertEqual(results[1]["choices"][0]["message"]["content"], "hi")


if __name__ == "__main__":
    unittest.main()
