"""Tests for the multi-provider router with character-fit model selection.

Exercises, with a faked transport and no network:
- character → model-size derivation and model fit (the "plus workflow"):
  doesn't-need-thinking → small model (Gemma 4 31B); needs-thinking → big
  model (DeepSeek);
- the provider chain and its ordering by rate-limit headroom;
- failover on 429/503 (retry-aware) and on transport/HTTP failures;
- cool-provider deprioritisation after a 429;
- budget gating and no-provider-available errors.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from adapter.router import (  # noqa: E402
    BudgetExceeded,
    CharacterSpec,
    ModelSpec,
    NoProviderAvailable,
    ProviderSpec,
    Router,
    RouterConfig,
    RateLimited,
    default_pool,
    derive_thinking,
    pick_model,
    THINKING_BIG,
    THINKING_SMALL,
)

GEMMA = "gemma-4-31b-it"
DEEPSEEK_PRO = "deepseek-ai/DeepSeek-V4-Pro"


def ok(text="hello"):
    return 200, {}, {"choices": [{"message": {"content": text}}]}


def spec(name, model, rpm=10, rpd=100):
    return ProviderSpec(name=name, base_url=f"https://{name}.example/v1",
                        model=model, rpm=rpm, rpd=rpd)


def cfg(providers, models):
    return RouterConfig(providers=tuple(providers), models=tuple(models))


class FakeTransport:
    """Scripted transport: each call pops one response or raises."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def __call__(self, url, body, headers, timeout):
        self.calls.append({"url": url, "body": body, "headers": headers})
        if not self.script:
            raise AssertionError("transport called more times than scripted")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class SizeDerivation(unittest.TestCase):
    def test_no_thinking_traits_small(self):
        c = CharacterSpec("u", "straightforward, energetic, friendly, honest")
        self.assertEqual(derive_thinking(c), THINKING_SMALL)

    def test_thinking_traits_big(self):
        c = CharacterSpec("n", "a thinking nerd, analytical and strategic")
        self.assertEqual(derive_thinking(c), THINKING_BIG)

    def test_neutral_defaults_small(self):
        c = CharacterSpec("p", "a calm, steady person")
        self.assertEqual(derive_thinking(c), THINKING_SMALL)

    def test_explicit_override(self):
        c = CharacterSpec("u", "energetic", size=THINKING_BIG)
        self.assertEqual(derive_thinking(c), THINKING_BIG)


class ModelFit(unittest.TestCase):
    def setUp(self):
        self.config = cfg(
            providers=[
                spec("google", GEMMA, rpm=10, rpd=0),
                spec("heli", "google/gemma-4-31b-it:free", rpm=10, rpd=100),
                spec("groq", "qwen/qwen3.8-27b", rpm=30, rpd=1000),
                spec("modelscope", DEEPSEEK_PRO, rpm=10, rpd=2000),
                spec("nvidia", "moonshotai/kimi-k3.1-pro", rpm=40, rpd=0),
            ],
            models=[
                ModelSpec(GEMMA, THINKING_SMALL),
                ModelSpec("google/gemma-4-31b-it:free", THINKING_SMALL),
                ModelSpec("qwen/qwen3.8-27b", THINKING_SMALL),
                ModelSpec(DEEPSEEK_PRO, THINKING_BIG),
                ModelSpec("moonshotai/kimi-k3.1-pro", THINKING_BIG),
            ],
        )

    def test_no_thinking_picks_small(self):
        c = CharacterSpec("uzawa-reisa", "straightforward, energetic, friendly, honest")
        self.assertEqual(derive_thinking(c), THINKING_SMALL)
        model = pick_model(self.config, c)
        self.assertEqual(self.config.model_size(model), THINKING_SMALL)

    def test_thinking_picks_big(self):
        c = CharacterSpec("nerd", "a thinking nerd, analytical")
        self.assertEqual(derive_thinking(c), THINKING_BIG)
        self.assertEqual(pick_model(self.config, c), DEEPSEEK_PRO)

    def test_unknown_size_falls_back_to_other_size(self):
        # A size with no models falls back to the other size.
        config = cfg(
            providers=[spec("groq", "qwen/qwen3.8-27b")],
            models=[ModelSpec("qwen/qwen3.8-27b", THINKING_SMALL)],
        )
        c = CharacterSpec("n", "a thinking nerd")  # big tier, no big model
        self.assertEqual(pick_model(config, c), "qwen/qwen3.8-27b")


class ChainOrdering(unittest.TestCase):
    def test_high_headroom_first(self):
        pool = cfg(
            providers=[
                spec("low", GEMMA, rpm=1, rpd=10),
                spec("high", GEMMA, rpm=120, rpd=500),
                spec("mid", GEMMA, rpm=60, rpd=100),
            ],
            models=[ModelSpec(GEMMA, THINKING_SMALL)],
        )
        chain = [p.name for p in pool.providers_for_model(GEMMA)]
        self.assertEqual(chain, ["high", "mid", "low"])

    def test_compatible_fallbacks_include_same_size(self):
        pool = cfg(
            providers=[
                spec("a", GEMMA, rpm=30),
                spec("b", "qwen/qwen3.8-27b", rpm=20),  # same small size
                spec("c", DEEPSEEK_PRO, rpm=40),         # different size
            ],
            models=[
                ModelSpec(GEMMA, THINKING_SMALL),
                ModelSpec("qwen/qwen3.8-27b", THINKING_SMALL),
                ModelSpec(DEEPSEEK_PRO, THINKING_BIG),
            ],
        )
        names = {p.name for p in pool.compatible_fallbacks(GEMMA)}
        self.assertEqual(names, {"a", "b"})


class Routing(unittest.TestCase):
    def setUp(self):
        self.config = cfg(
            providers=[
                spec("primary", GEMMA, rpm=30, rpd=1000),
                spec("backup", GEMMA, rpm=20, rpd=500),
                spec("other", "qwen/qwen3.8-27b", rpm=10, rpd=100),
            ],
            models=[
                ModelSpec(GEMMA, THINKING_SMALL),
                ModelSpec("qwen/qwen3.8-27b", THINKING_SMALL),
            ],
        )

    def test_primary_success(self):
        t = FakeTransport([ok("hi")])
        r = Router(self.config, transport=t)
        resp = r.complete([{"role": "user", "content": "x"}], model=GEMMA)
        self.assertEqual(resp["choices"][0]["message"]["content"], "hi")
        self.assertIn("primary", t.calls[0]["url"])

    def test_falls_through_on_429(self):
        # Primary 429s enough to exhaust its retries (max_retries=2 → 3
        # attempts), then the backup answers.
        t = FakeTransport([
            (429, {}, {}),
            (429, {}, {}),
            (429, {}, {}),
            ok("from-backup"),
        ])
        r = Router(self.config, transport=t, sleep=lambda s: None)
        resp = r.complete([{"role": "user", "content": "x"}], model=GEMMA)
        self.assertEqual(resp["choices"][0]["message"]["content"], "from-backup")
        urls = [c["url"] for c in t.calls]
        self.assertTrue(any("primary" in u for u in urls))
        self.assertTrue(any("backup" in u for u in urls))

    def test_falls_through_on_transport_error(self):
        t = FakeTransport([
            ConnectionError("down"),
            ok("from-backup"),
        ])
        r = Router(self.config, transport=t, sleep=lambda s: None)
        resp = r.complete([{"role": "user", "content": "x"}], model=GEMMA)
        self.assertEqual(resp["choices"][0]["message"]["content"], "from-backup")

    def test_falls_through_to_compatible_model(self):
        # Both small-tier providers for GEMMA fail (each exhausting its
        # retries); the router should still reach a same-size model on another
        # provider.
        t = FakeTransport([
            (429, {}, {}), (429, {}, {}), (429, {}, {}),  # primary exhausted
            (429, {}, {}), (429, {}, {}), (429, {}, {}),  # backup exhausted
            ok("from-other"),
        ])
        r = Router(self.config, transport=t, sleep=lambda s: None)
        resp = r.complete([{"role": "user", "content": "x"}], model=GEMMA)
        self.assertEqual(resp["choices"][0]["message"]["content"], "from-other")

    def test_fallback_sends_providers_own_model(self):
        # A same-size fallback serves a DIFFERENT model (qwen 27b) than the
        # picked one (gemma 4 31b). The request sent to that provider must
        # carry the provider's own model, not the originally-picked gemma id
        # (which it would reject). Regression for the model-swap bug.
        config = cfg(
            providers=[
                spec("gemma-host", GEMMA, rpm=30, rpd=1000),
                spec("qwen-host", "qwen/qwen3.8-27b", rpm=20, rpd=500),
            ],
            models=[
                ModelSpec(GEMMA, THINKING_SMALL),
                ModelSpec("qwen/qwen3.8-27b", THINKING_SMALL),
            ],
        )
        t = FakeTransport([
            (429, {}, {}), (429, {}, {}), (429, {}, {}),  # gemma host exhausted
            ok("from-qwen"),
        ])
        r = Router(config, transport=t, sleep=lambda s: None)
        resp = r.complete([{"role": "user", "content": "x"}], model=GEMMA)
        self.assertEqual(resp["choices"][0]["message"]["content"], "from-qwen")
        # The qwen host must have received its own model, not gemma.
        qwen_call = [c for c in t.calls if "qwen-host" in c["url"]][0]
        self.assertEqual(qwen_call["body"]["model"], "qwen/qwen3.8-27b")

    def test_all_rate_limited_raises(self):
        t = FakeTransport([(429, {}, {}), (429, {}, {}), (429, {}, {})])
        r = Router(self.config, transport=t, sleep=lambda s: None)
        with self.assertRaises(RateLimited):
            r.complete([{"role": "user", "content": "x"}], model=GEMMA)

    def test_budget_gating(self):
        t = FakeTransport([])
        small = RouterConfig(
            providers=self.config.providers, models=self.config.models,
            max_input_tokens=1)
        r = Router(small, transport=t)
        with self.assertRaises(BudgetExceeded):
            r.complete([{"role": "user", "content": "a very long message"}])
        self.assertEqual(t.calls, [])  # nothing sent

    def test_character_fit_in_complete(self):
        c = CharacterSpec("uzawa", "straightforward, energetic, honest")
        t = FakeTransport([ok("embodied")])
        r = Router(self.config, transport=t)
        resp = r.complete([{"role": "user", "content": "hi"}], character=c)
        self.assertEqual(resp["choices"][0]["message"]["content"], "embodied")
        # The model sent should be a small-tier model.
        self.assertEqual(self.config.model_size(t.calls[0]["body"]["model"]),
                         THINKING_SMALL)

    def test_plan_reports_chain(self):
        c = CharacterSpec("uzawa", "straightforward, energetic, honest")
        r = Router(self.config)
        plan = r.plan(c)
        self.assertEqual(plan["size"], THINKING_SMALL)
        self.assertEqual(self.config.model_size(plan["model"]), THINKING_SMALL)
        self.assertIn("primary", plan["chain"])
        self.assertIn("backup", plan["chain"])


class CoolProvider(unittest.TestCase):
    def test_429_cools_and_deprioritises(self):
        config = cfg(
            providers=[
                spec("a", GEMMA, rpm=100, rpd=1000),
                spec("b", GEMMA, rpm=90, rpd=900),
            ],
            models=[ModelSpec(GEMMA, THINKING_SMALL)],
        )
        # First call: a 429s enough to exhaust its retries, then b answers.
        # a should now be cool.
        t1 = FakeTransport([
            (429, {}, {}), (429, {}, {}), (429, {}, {}),
            ok("ok"),
        ])
        r = Router(config, transport=t1, sleep=lambda s: None)
        r.complete([{"role": "user", "content": "x"}], model=GEMMA)
        self.assertIn("a", r._cool)
        # Next call: a is cool, so b should be tried first.
        t2 = FakeTransport([ok("from-b")])
        r2 = Router(config, transport=t2, sleep=lambda s: None)
        r2._cool = dict(r._cool)  # carry the cool set
        r2.complete([{"role": "user", "content": "x"}], model=GEMMA)
        self.assertIn("b", t2.calls[0]["url"])


class DefaultPool(unittest.TestCase):
    def test_pool_is_populated(self):
        pool = default_pool()
        self.assertTrue(len(pool.providers) >= 5)
        self.assertTrue(len(pool.models) >= 4)

    def test_uzawa_reisa_picks_small_gemma(self):
        pool = default_pool()
        c = CharacterSpec("uzawa-reisa",
                          "straightforward, energetic, friendly and honest")
        self.assertEqual(derive_thinking(c), THINKING_SMALL)
        model = pick_model(pool, c)
        self.assertEqual(pool.model_size(model), THINKING_SMALL)
        # Gemma 4 31B is the named small pick and must be a small-tier model.
        self.assertIn("gemma-4-31b", model.lower())

    def test_thinking_nerd_picks_big_deepseek(self):
        pool = default_pool()
        c = CharacterSpec("nerd", "a thinking nerd, analytical and strategic")
        self.assertEqual(derive_thinking(c), THINKING_BIG)
        model = pick_model(pool, c)
        self.assertEqual(pool.model_size(model), THINKING_BIG)
        self.assertIn("deepseek", model.lower())

    def test_every_pool_provider_is_refillable(self):
        pool = default_pool()
        for p in pool.providers:
            self.assertTrue(p.refillable, f"{p.name} is not refillable")


if __name__ == "__main__":
    unittest.main()
