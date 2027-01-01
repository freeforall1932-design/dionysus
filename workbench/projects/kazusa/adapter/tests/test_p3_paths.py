"""P3 tests: unified token estimator (tools/multimodal) + Jan 1 pool refresh."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from adapter.config import AdapterConfig, Provider  # noqa: E402
from adapter.llm import (  # noqa: E402
    BudgetExceeded,
    ProviderAdapter,
    estimate_request_tokens,
    estimate_tokens,
)
from adapter.router import (  # noqa: E402
    Router,
    RouterConfig,
    ProviderSpec,
    ModelSpec,
    default_pool,
)

LOCAL = Provider(base_url="http://local:11434/v1", key="local-key", model="local-model")
TOOL = {"type": "function", "function": {"name": "ping", "parameters": {"type": "object"}}}


class TestUnifiedEstimator(unittest.TestCase):
    def test_ceil_formula_matches_ts(self):
        # Python previously used floor (len//4), TS used ceil. Unified on ceil.
        self.assertEqual(estimate_tokens(""), 0)
        self.assertEqual(estimate_tokens("abcd"), 1)
        self.assertEqual(estimate_tokens("abcde"), 2)
        self.assertEqual(estimate_tokens("a" * 9), 3)

    def test_request_estimate_includes_tools_and_multimodal(self):
        msgs = [{"role": "user", "content": [{"type": "text", "text": "hello"}]}]
        base = estimate_request_tokens(msgs)
        with_tools = estimate_request_tokens(msgs, [TOOL])
        self.assertGreater(with_tools, base)
        self.assertEqual(with_tools, base + estimate_tokens('[{"type": "function", '
                         '"function": {"name": "ping", "parameters": {"type": "object"}}}]'))

    def test_adapter_budget_gate_counts_tools(self):
        calls = []

        def transport(url, body, headers, timeout):
            calls.append(body)
            return 200, {}, {"choices": [{"message": {"content": "pong"}}]}

        adapter = ProviderAdapter(
            AdapterConfig(local=LOCAL, max_input_tokens=10),
            transport=transport, sleep=lambda _: None)
        msgs = [{"role": "user", "content": "abcd"}]  # 1 token
        with self.assertRaises(BudgetExceeded):
            adapter.complete(msgs, tools=[TOOL])  # + ~20 tokens of tool schema
        self.assertEqual(calls, [], "no request should be sent when over budget")

    def test_router_budget_gate_counts_tools(self):
        def transport(url, body, headers, timeout):
            return 200, {}, {"choices": [{"message": {"content": "pong"}}]}

        cfg = RouterConfig(
            providers=(ProviderSpec(name="p", base_url="http://x/v1", model="m"),),
            models=(ModelSpec("m"),),
            max_input_tokens=10,
        )
        router = Router(cfg, transport=transport, sleep=lambda _: None)
        with self.assertRaises(BudgetExceeded):
            router.complete([{"role": "user", "content": "abcd"}], tools=[TOOL])


class TestPoolRefresh(unittest.TestCase):
    def test_jan1_picks_present_with_reset_and_unverified_flags(self):
        pool = default_pool()
        by_name = {p.name: p for p in pool.providers}
        for name in ("dlnew-deepseek", "vaaya-deepseek", "orcarouter-deepseek",
                     "openference-deepseek", "unorouter-deepseek",
                     "unorouter-gemma", "megaseek-deepseek"):
            self.assertIn(name, by_name, f"missing Jan 1 pick {name}")
            self.assertTrue(by_name[name].unverified, f"{name} should be flagged unverified")
            self.assertTrue(by_name[name].reset, f"{name} should document its reset window")
        self.assertEqual(by_name["dlnew-deepseek"].weekly_tokens, 10_000_000)
        self.assertEqual(by_name["megaseek-deepseek"].reset, "daily")

    def test_new_pool_models_reachable_in_catalog(self):
        pool = default_pool()
        models = {m.name for m in pool.models}
        for p in pool.providers:
            self.assertIn(p.model, models, f"{p.name} model {p.model} not in catalog")
        self.assertEqual(pool.model_size("deepseek-v4.1-flash-1214"), "big")
        self.assertEqual(pool.model_size("gemma-4-31b-humanlike-chat:free"), "small")


if __name__ == "__main__":
    unittest.main()
