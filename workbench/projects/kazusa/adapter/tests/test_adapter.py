"""Tests for the Kazusa provider adapter.

The transport is faked, so every path — local success, transport failure, 429
with Retry-After, budget gating, sticky fallback, credential isolation, and
idempotent retry — is exercised with no network and no real provider.
"""

import os
import sys
import unittest

# Make the kazusa project dir importable so `import adapter` works.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from adapter.config import AdapterConfig, Provider  # noqa: E402
from adapter.llm import (  # noqa: E402
    BudgetExceeded,
    NoProviderAvailable,
    ProviderAdapter,
    estimate_tokens,
)

LOCAL = Provider(base_url="http://local:11434/v1", key="local-key", model="local-model")
CLOUD = Provider(base_url="https://cloud.example/v1", key="cloud-key", model="cloud-model")


def ok(text="hello"):
    return 200, {}, {"choices": [{"message": {"content": text}}]}


class FakeTransport:
    """Scripted transport: each call pops one response or raises an exception."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def __call__(self, url, body, headers, timeout):
        self.calls.append({"url": url, "body": body, "headers": headers,
                           "timeout": timeout})
        if not self.script:
            return 500, {}, {"error": "no scripted response"}
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make_adapter(script, *, cloud=True, **cfg):
    config = AdapterConfig(local=LOCAL, cloud=CLOUD if cloud else None, **cfg)
    sleeps = []
    adapter = ProviderAdapter(
        config, transport=FakeTransport(script), sleep=sleeps.append)
    return adapter, sleeps


class TestLocalFirst(unittest.TestCase):
    def test_local_success_does_not_touch_cloud(self):
        adapter, _ = make_adapter([ok("local answer")])
        result = adapter.complete(messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(result["choices"][0]["message"]["content"], "local answer")
        # Only the local endpoint was called.
        self.assertEqual(len(adapter._transport.calls), 1)
        self.assertIn("local:11434", adapter._transport.calls[0]["url"])

    def test_transport_failure_falls_back_to_cloud(self):
        adapter, _ = make_adapter([ConnectionError("local down"), ok("cloud answer")])
        result = adapter.complete(
            messages=[{"role": "user", "content": "hi"}], session_id="s1")
        self.assertEqual(result["choices"][0]["message"]["content"], "cloud answer")
        self.assertEqual(len(adapter._transport.calls), 2)
        self.assertIn("cloud.example", adapter._transport.calls[1]["url"])
        # The session is now sticky to the cloud.
        self.assertIn("s1", adapter._sticky_cloud)

    def test_cloud_disabled_raises_on_local_failure(self):
        adapter, _ = make_adapter([ConnectionError("local down")], cloud=False)
        with self.assertRaises(NoProviderAvailable):
            adapter.complete(messages=[{"role": "user", "content": "hi"}])


class TestRetryAfter(unittest.TestCase):
    def test_429_with_retry_after_retries_local(self):
        adapter, sleeps = make_adapter([
            (429, {"Retry-After": "0"}, {"error": "rate limited"}),
            ok("after retry"),
        ])
        result = adapter.complete(messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(result["choices"][0]["message"]["content"], "after retry")
        self.assertEqual(len(adapter._transport.calls), 2)  # retried local, no cloud
        self.assertEqual(sleeps, [0.0])  # honored Retry-After

    def test_429_exhausts_retries_then_falls_back(self):
        adapter, sleeps = make_adapter([
            (429, {"Retry-After": "0"}, {}),
            (429, {"Retry-After": "0"}, {}),
            (429, {"Retry-After": "0"}, {}),
            ok("cloud answered"),
        ], max_retries=2)
        result = adapter.complete(
            messages=[{"role": "user", "content": "hi"}], session_id="s2")
        self.assertEqual(result["choices"][0]["message"]["content"], "cloud answered")
        # 2 retries on local + 1 cloud call.
        self.assertEqual(len(adapter._transport.calls), 4)
        self.assertIn("s2", adapter._sticky_cloud)

    def test_503_without_retry_after_uses_backoff(self):
        adapter, sleeps = make_adapter([
            (503, {}, {}),
            ok("recovered"),
        ])
        adapter.complete(messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(sleeps, [1.0])  # 2**0 backoff when no Retry-After


class TestBudgets(unittest.TestCase):
    def test_input_budget_exceeded_rejects_before_any_call(self):
        adapter, _ = make_adapter([ok()], max_input_tokens=16)
        big = "x" * 4000  # ~1000 estimated tokens
        with self.assertRaises(BudgetExceeded):
            adapter.complete(messages=[{"role": "user", "content": big}])
        # No provider was contacted.
        self.assertEqual(adapter._transport.calls, [])

    def test_output_token_budget_caps_max_tokens(self):
        adapter, _ = make_adapter([ok()], max_output_tokens=64)
        adapter.complete(
            messages=[{"role": "user", "content": "hi"}], max_tokens=9999)
        sent_body = adapter._transport.calls[0]["body"]
        self.assertEqual(sent_body["max_tokens"], 64)

    def test_output_token_budget_passes_through_smaller_request(self):
        adapter, _ = make_adapter([ok()], max_output_tokens=64)
        adapter.complete(
            messages=[{"role": "user", "content": "hi"}], max_tokens=8)
        self.assertEqual(adapter._transport.calls[0]["body"]["max_tokens"], 8)


class TestStickyRouting(unittest.TestCase):
    def test_sticky_session_prefers_cloud_on_next_call(self):
        adapter, _ = make_adapter([
            ConnectionError("local down"), ok("cloud 1"),
            ok("cloud 2"),
        ])
        adapter.complete(messages=[{"role": "user", "content": "a"}], session_id="s")
        # Second call for the same sticky session should go straight to cloud.
        adapter.complete(messages=[{"role": "user", "content": "b"}], session_id="s")
        second = adapter._transport.calls[-1]
        self.assertIn("cloud.example", second["url"])

    def test_prefer_cloud_tries_cloud_first(self):
        adapter, _ = make_adapter([ok("cloud first")])
        adapter.complete(
            messages=[{"role": "user", "content": "hi"}], prefer_cloud=True)
        self.assertIn("cloud.example", adapter._transport.calls[0]["url"])


class TestCredentialIsolation(unittest.TestCase):
    def test_local_key_never_sent_to_cloud_and_vice_versa(self):
        adapter, _ = make_adapter([ConnectionError("down"), ok("cloud")])
        adapter.complete(messages=[{"role": "user", "content": "hi"}], session_id="s")
        local_call = adapter._transport.calls[0]
        cloud_call = adapter._transport.calls[1]
        self.assertEqual(local_call["headers"]["Authorization"], "Bearer local-key")
        self.assertEqual(cloud_call["headers"]["Authorization"], "Bearer cloud-key")


class TestIdempotentRetry(unittest.TestCase):
    def test_retry_sends_the_identical_full_body_no_partial_replay(self):
        # A non-streaming retry must resend the whole request, never a partial
        # payload (which would duplicate a tool call / world mutation).
        sent = []

        def transport(url, body, headers, timeout):
            sent.append(body)
            if len(sent) == 1:
                return 429, {"Retry-After": "0"}, {}
            return ok("done")

        adapter = ProviderAdapter(
            AdapterConfig(local=LOCAL, cloud=CLOUD, max_retries=1),
            transport=transport, sleep=lambda _: None)
        messages = [{"role": "user", "content": "hi"}]
        adapter.complete(messages=messages)
        # Both attempts carried the same complete body — no partial replay.
        self.assertEqual(len(sent), 2)
        self.assertEqual(sent[0], sent[1])
        self.assertEqual(sent[0]["messages"], messages)


class TestTokenEstimate(unittest.TestCase):
    def test_estimate_is_nonzero_and_scales(self):
        self.assertGreater(estimate_tokens("a" * 40), 0)
        self.assertGreater(estimate_tokens("a" * 400), estimate_tokens("a" * 40))


if __name__ == "__main__":
    unittest.main()
