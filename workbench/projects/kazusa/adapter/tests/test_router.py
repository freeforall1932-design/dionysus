"""Tests for the multi-provider router with character-fit model selection.

Exercises, with a faked transport and no network:
- character → thinking-tier derivation and model fit (the "plus workflow");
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
    THINKING_FLASH,
    THINKING_REASONING,
    THINKING_STANDARD,
)

FLASH_MODEL = "deepseek-ai/DeepSeek-V4.1-Flash"
REASON_MODEL = "moonshotai/kimi-k3.1-pro"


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


class ThinkingDerivation(unittest.TestCase):
    def test_flash_traits(self):
        c = CharacterSpec("u", "straightforward, energetic, friendly, honest")
        self.assertEqual(derive_thinking(c), THINKING_FLASH)

    def test_thinking_traits(self):
        c = CharacterSpec("n", "a thinking nerd, analytical and strategic")
        self.assertEqual(derive_thinking(c), THINKING_REASONING)

    def test_neutral_is_standard(self):
        c = CharacterSpec("p", "a calm, steady person")
        self.assertEqual(derive_thinking(c), THINKING_STANDARD)

    def test_explicit_override(self):
        c = CharacterSpec("u", "energetic", thinking=THINKING_REASONING)
        self.assertEqual(derive_thinking(c), THINKING_REASONING)


class ModelFit(unittest.TestCase):
    def setUp(self):
        self.config = cfg(
            providers=[
                spec("groq", "openai/gpt-oss-120b", rpm=30, rpd=1000),
                spec("modelscope", FLASH_MODEL, rpm=10, rpd=2000),
                spec("axforge", "deepseek-v4.1-flash", rpm=120, rpd=0),
                spec("nvidia", REASON_MODEL, rpm=40, rpd=0),
            ],
            models=[
                ModelSpec("deepseek-ai/DeepSeek-V4.1-Flash", THINKING_FLASH),
                ModelSpec("deepseek-v4.1-flash", THINKING_FLASH),
                ModelSpec("openai/gpt-oss-120b", THINKING_FLASH),
                ModelSpec("moonshotai/kimi-k3.1-pro", THINKING_REASONING),
            ],
        )

    def test_uzawa_picks_flash(self):
        c = CharacterSpec("uzawa-reisa", "straightforward, energetic, friendly, honest")
        self.assertEqual(derive_thinking(c), THINKING_FLASH)
        # pick_model returns a flash-tier model.
        self.assertIn(pick_model(self.config, c),
                      {"deepseek-ai/DeepSeek-V4.1-Flash",
                       "deepseek-v4.1-flash", "openai/gpt-oss-120b"})

    def test_nerd_picks_reasoning(self):
        c = CharacterSpec("nerd", "a thinking nerd, analytical")
        self.assertEqual(pick_model(self.config, c), REASON_MODEL)

    def test_unknown_tier_falls_back_to_standard(self):
        # A tier with no models falls back to standard-tier models.
        config = cfg(
            providers=[spec("groq", "openai/gpt-oss-120b")],
            models=[ModelSpec("openai/gpt-oss-120b", THINKING_STANDARD)],
        )
        c = CharacterSpec("u", "energetic")  # flash tier, no flash model
        self.assertEqual(pick_model(config, c), "openai/gpt-oss-120b")


class ChainOrdering(unittest.TestCase):
    def test_high_headroom_first(self):
        pool = cfg(
            providers=[
                spec("low", FLASH_MODEL, rpm=1, rpd=10),
                spec("high", FLASH_MODEL, rpm=120, rpd=500),
                spec("mid", FLASH_MODEL, rpm=60, rpd=100),
            ],
            models=[ModelSpec(FLASH_MODEL, THINKING_FLASH)],
        )
        chain = [p.name for p in pool.providers_for_model(FLASH_MODEL)]
        self.assertEqual(chain, ["high", "mid", "low"])

    def test_compatible_fallbacks_include_same_tier(self):
        pool = cfg(
            providers=[
                spec("a", FLASH_MODEL, rpm=30),
                spec("b", "deepseek-v4.1-flash", rpm=20),  # same flash tier
                spec("c", REASON_MODEL, rpm=40),           # different tier
            ],
            models=[
                ModelSpec(FLASH_MODEL, THINKING_FLASH),
                ModelSpec("deepseek-v4.1-flash", THINKING_FLASH),
                ModelSpec(REASON_MODEL, THINKING_REASONING),
            ],
        )
        names = {p.name for p in pool.compatible_fallbacks(FLASH_MODEL)}
        self.assertEqual(names, {"a", "b"})


class Routing(unittest.TestCase):
    def setUp(self):
        self.config = cfg(
            providers=[
                spec("primary", FLASH_MODEL, rpm=30, rpd=1000),
                spec("backup", FLASH_MODEL, rpm=20, rpd=500),
                spec("other", "deepseek-v4.1-flash", rpm=10, rpd=100),
            ],
            models=[
                ModelSpec(FLASH_MODEL, THINKING_FLASH),
                ModelSpec("deepseek-v4.1-flash", THINKING_FLASH),
            ],
        )

    def test_primary_success(self):
        t = FakeTransport([ok("hi")])
        r = Router(self.config, transport=t)
        resp = r.complete([{"role": "user", "content": "x"}],
                          model=FLASH_MODEL)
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
        resp = r.complete([{"role": "user", "content": "x"}],
                          model=FLASH_MODEL)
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
        resp = r.complete([{"role": "user", "content": "x"}],
                          model=FLASH_MODEL)
        self.assertEqual(resp["choices"][0]["message"]["content"], "from-backup")

    def test_falls_through_to_compatible_model(self):
        # Both flash-tier providers for FLASH_MODEL fail (each exhausting its
        # retries); the router should still reach a same-tier model on another
        # provider.
        t = FakeTransport([
            (429, {}, {}), (429, {}, {}), (429, {}, {}),  # primary exhausted
            (429, {}, {}), (429, {}, {}), (429, {}, {}),  # backup exhausted
            ok("from-other"),
        ])
        r = Router(self.config, transport=t, sleep=lambda s: None)
        resp = r.complete([{"role": "user", "content": "x"}],
                          model=FLASH_MODEL)
        self.assertEqual(resp["choices"][0]["message"]["content"], "from-other")

    def test_all_rate_limited_raises(self):
        t = FakeTransport([(429, {}, {}), (429, {}, {}), (429, {}, {})])
        r = Router(self.config, transport=t, sleep=lambda s: None)
        with self.assertRaises(RateLimited):
            r.complete([{"role": "user", "content": "x"}], model=FLASH_MODEL)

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
        # The model sent should be a flash-tier model.
        self.assertIn(t.calls[0]["body"]["model"],
                      {FLASH_MODEL, "deepseek-v4.1-flash"})

    def test_plan_reports_chain(self):
        c = CharacterSpec("uzawa", "straightforward, energetic, honest")
        r = Router(self.config)
        plan = r.plan(c)
        self.assertEqual(plan["thinking"], THINKING_FLASH)
        self.assertIn(FLASH_MODEL, plan["model"])
        self.assertIn("primary", plan["chain"])
        self.assertIn("backup", plan["chain"])


class CoolProvider(unittest.TestCase):
    def test_429_cools_and_deprioritises(self):
        config = cfg(
            providers=[
                spec("a", FLASH_MODEL, rpm=100, rpd=1000),
                spec("b", FLASH_MODEL, rpm=90, rpd=900),
            ],
            models=[ModelSpec(FLASH_MODEL, THINKING_FLASH)],
        )
        # First call: a 429s enough to exhaust its retries, then b answers.
        # a should now be cool.
        t1 = FakeTransport([
            (429, {}, {}), (429, {}, {}), (429, {}, {}),
            ok("ok"),
        ])
        r = Router(config, transport=t1, sleep=lambda s: None)
        r.complete([{"role": "user", "content": "x"}], model=FLASH_MODEL)
        self.assertIn("a", r._cool)
        # Next call: a is cool, so b should be tried first.
        t2 = FakeTransport([ok("from-b")])
        r2 = Router(config, transport=t2, sleep=lambda s: None)
        r2._cool = dict(r._cool)  # carry the cool set
        r2.complete([{"role": "user", "content": "x"}], model=FLASH_MODEL)
        self.assertIn("b", t2.calls[0]["url"])


class DefaultPool(unittest.TestCase):
    def test_pool_is_populated(self):
        pool = default_pool()
        self.assertTrue(len(pool.providers) >= 5)
        self.assertTrue(len(pool.models) >= 4)

    def test_uzawa_reisa_picks_deepseek_flash(self):
        pool = default_pool()
        c = CharacterSpec("uzawa-reisa",
                          "straightforward, energetic, friendly and honest")
        self.assertEqual(derive_thinking(c), THINKING_FLASH)
        # The named preference (DeepSeek Flash) should be a flash-tier model.
        model = pick_model(pool, c)
        self.assertEqual(pool.model_tier(model), THINKING_FLASH)
        self.assertIn("deepseek", model.lower())

    def test_every_pool_provider_is_refillable(self):
        pool = default_pool()
        for p in pool.providers:
            self.assertTrue(p.refillable, f"{p.name} is not refillable")


if __name__ == "__main__":
    unittest.main()
