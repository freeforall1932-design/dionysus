"""Tests for the rotation builder.

Three claims are proved here:

1. The committed ``deploy/litellm_config.rotation.yaml`` is exactly what the
   committed plan renders, byte for byte (CI runs the same check).
2. The rendered config is a *deployable* config: every credential is an
   environment reference, the Gemini lanes fit the shared tier, the fallback
   chain reaches a different provider, and the virtual keys still resolve.
3. The plan validator refuses what cannot deploy - a provider that disagrees
   with its model string, a retired slug, literal key material, a step with no
   keys, a shared terminal whose lanes disagree - and, above all, a plan whose
   declared load on one key would trip the provider's rate or token limit.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_DIR)

from tools import build_rotation, gateway_rules  # noqa: E402
from tools.gateway_yaml import load_file  # noqa: E402

DEPLOY_DIR = os.path.join(PROJECT_DIR, "deploy")
PLAN_PATH = os.path.join(DEPLOY_DIR, "rotation_plan.json")
ROT_PATH = os.path.join(DEPLOY_DIR, "litellm_config.rotation.yaml")
BUILDER = os.path.join(PROJECT_DIR, "tools", "build_rotation.py")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def load_plan():
    with open(PLAN_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def relay(*argv):
    return subprocess.run([sys.executable, BUILDER, *argv],
                          capture_output=True, text=True)


class TestShippedPlan(unittest.TestCase):
    def test_committed_config_is_the_render_of_the_committed_plan(self):
        self.assertEqual(read(ROT_PATH), build_rotation.render(load_plan()))

    def test_render_is_deterministic(self):
        plan = load_plan()
        self.assertEqual(build_rotation.render(plan), build_rotation.render(plan))

    def test_the_shipped_plan_has_no_problems(self):
        self.assertEqual(build_rotation.plan_problems(load_plan()), [])

    def test_a_key_pool_becomes_one_deployment_per_key(self):
        plan = load_plan()
        entries = build_rotation.build_entries(plan)
        primary = [e for e in entries if e["model_name"] == "cs-primary"]
        self.assertEqual(sorted(e["key_env"] for e in primary),
                         ["GEMINI_API_KEY", "GEMINI_API_KEY_2"])
        self.assertEqual({e["lane"] for e in primary}, {"cs-primary"})

    def test_every_deployment_carries_a_distinct_credential_within_its_group(self):
        plan = load_plan()
        groups = {}
        for entry in build_rotation.build_entries(plan):
            groups.setdefault(entry["model_name"], []).append(entry["key_env"])
        for name, keys in groups.items():
            self.assertEqual(len(keys), len(set(keys)), f"{name}: {keys}")

    def test_every_deployment_carries_rpm_and_tpm_from_the_plan(self):
        plan = load_plan()
        entries = build_rotation.build_entries(plan)
        expected = {lane["model_name"]: (lane["rpm"], lane["tpm"]) for lane in plan["lanes"]}
        for entry in entries:
            if entry["shared"]:
                self.assertEqual((entry["rpm"], entry["tpm"]),
                                 max(expected.values(), key=lambda pair: pair[1]))
            else:
                self.assertEqual((entry["rpm"], entry["tpm"]), expected[entry["lane"]])

    def test_declared_load_per_key_fits_its_ceiling(self):
        plan = load_plan()
        usage = build_rotation._key_usage(plan)
        for key, bucket in usage.items():
            ceiling = plan["limits"][bucket["provider"]]
            self.assertLessEqual(bucket["rpm"], ceiling["rpm"], key)
            self.assertLessEqual(bucket["tpm"], ceiling["tpm"], key)
        # The two Gemini lanes share the first key exactly up to the ceiling.
        self.assertEqual(usage["GEMINI_API_KEY"]["rpm"], plan["limits"]["gemini"]["rpm"])
        self.assertEqual(usage["GEMINI_API_KEY"]["tpm"], plan["limits"]["gemini"]["tpm"])

    def test_generated_config_sets_the_error_guards(self):
        config = load_file(ROT_PATH)
        self.assertTrue(config["litellm_settings"]["drop_params"])
        self.assertEqual(config["litellm_settings"]["request_timeout"],
                         load_plan()["policy"]["request_timeout"])
        self.assertIn("enforce_model_rate_limits",
                      config["router_settings"]["optional_pre_call_checks"])

    def test_the_shared_terminal_unions_the_key_pools_of_its_lanes(self):
        plan = load_plan()
        keys = {e["key_env"] for e in build_rotation.build_entries(plan)
                if e["model_name"] == "fallback-model"}
        self.assertEqual(keys, {"OPENAI_API_KEY"})

    def test_one_shared_terminal_carries_the_largest_lane_share(self):
        entries = build_rotation.build_entries(load_plan())
        terminals = [e for e in entries if e["shared"]]
        self.assertEqual(len(terminals), 1)
        self.assertEqual(terminals[0]["model_name"], "fallback-model")
        self.assertEqual(terminals[0]["rpm"], max(lane["rpm"] for lane in load_plan()["lanes"]))

    def test_every_lane_with_two_steps_has_a_fallback(self):
        plan = load_plan()
        fallbacks = dict(build_rotation.build_fallbacks(plan))
        for lane in plan["lanes"]:
            self.assertIn(lane["model_name"], fallbacks)
            self.assertNotEqual(fallbacks[lane["model_name"]], lane["model_name"])

    def test_hops_always_change_provider(self):
        plan = load_plan()
        entries = {e["model_name"]: e for e in build_rotation.build_entries(plan)}
        for source, target in build_rotation.build_fallbacks(plan):
            self.assertNotEqual(entries[source]["provider"], entries[target]["provider"],
                                f"{source} -> {target} stays on one provider")

    def test_no_credential_material_in_the_generated_file(self):
        text = read(ROT_PATH)
        for token in re.findall(r"api_key:\s*(\S+)", text):
            self.assertTrue(gateway_rules.is_env_reference(token),
                            f"{token!r} is not an os.environ/ reference")
        self.assertIsNone(re.search(r"sk-[A-Za-z0-9]{16,}", text))

    def test_generated_file_parses_with_the_stdlib_reader(self):
        config = load_file(ROT_PATH)
        self.assertIn("model_list", config)
        self.assertTrue(config["general_settings"]["store_model_in_db"])

    def test_virtual_key_models_all_exist_in_the_rotation_config(self):
        config = load_file(ROT_PATH)
        declared = {entry["model_name"] for entry in config["model_list"]}
        with open(os.path.join(DEPLOY_DIR, "virtual_keys.json"), encoding="utf-8") as handle:
            keys = json.load(handle)["keys"]
        for key in keys:
            for model in key["models"]:
                self.assertIn(model, declared)


class TestPlanValidation(unittest.TestCase):
    def setUp(self):
        self.plan = load_plan()

    def problems(self):
        return build_rotation.plan_problems(self.plan)

    def assertProblem(self, needle):
        problems = self.problems()
        self.assertTrue(any(needle in p for p in problems),
                        f"no problem mentions {needle!r}: {problems}")

    def test_schema_version_is_pinned(self):
        self.plan["schema_version"] = 2
        self.assertProblem("schema_version")

    def test_empty_lanes_are_refused(self):
        self.plan["lanes"] = []
        self.assertProblem("lanes")

    def test_policy_numbers_must_be_sane(self):
        self.plan["policy"]["num_retries"] = 0
        self.assertProblem("num_retries")
        self.plan = load_plan()
        self.plan["policy"]["allowed_fails"] = 0
        self.assertProblem("allowed_fails")
        self.plan = load_plan()
        self.plan["policy"]["cooldown_time"] = 0
        self.assertProblem("cooldown_time")

    def test_unknown_routing_strategy_is_refused(self):
        self.plan["policy"]["routing_strategy"] = "nowhere"
        self.assertProblem("routing_strategy")

    def test_provider_must_match_the_model_string(self):
        self.plan["lanes"][0]["steps"][0]["provider"] = "openai"
        self.assertProblem("belongs to")

    def test_retired_model_is_refused(self):
        self.plan["lanes"][0]["steps"][0]["model"] = "gemini/gemini-2.5-flash"
        self.assertProblem("retired")

    def test_literal_key_material_is_refused(self):
        self.plan["lanes"][0]["steps"][0]["keys"] = ["sk-" + "a" * 40]
        self.assertProblem("key material")

    def test_non_env_key_reference_is_refused(self):
        self.plan["lanes"][0]["steps"][0]["keys"] = ["not a var"]
        self.assertProblem("environment variable name")

    def test_a_step_without_keys_is_refused(self):
        self.plan["lanes"][0]["steps"][0]["keys"] = []
        self.assertProblem("non-empty list")

    def test_a_key_listed_twice_in_one_step_is_refused(self):
        self.plan["lanes"][0]["steps"][0]["keys"] = ["GEMINI_API_KEY", "GEMINI_API_KEY"]
        self.assertProblem("twice")

    def test_a_second_provider_with_its_own_key_is_fine(self):
        self.plan["limits"]["groq"] = {"rpm": 30, "tpm": 100000}
        self.plan["lanes"][0]["steps"].insert(1, {
            "provider": "groq", "model": "groq/llama-3.3-70b",
            "keys": ["GROQ_API_KEY"], "rpm": 30, "tpm": 100000,
        })
        self.assertEqual(self.problems(), [])

    def test_a_provider_without_a_ceiling_is_refused(self):
        del self.plan["limits"]["openai"]
        self.assertProblem("no ceiling for provider")

    def test_a_lane_without_tpm_is_refused(self):
        del self.plan["lanes"][0]["tpm"]
        self.assertProblem("positive integer tpm")

    def test_a_key_over_its_rpm_ceiling_is_refused(self):
        self.plan["limits"]["gemini"]["rpm"] = 50
        self.assertProblem("above the declared")

    def test_a_key_over_its_tpm_ceiling_is_refused(self):
        self.plan["limits"]["gemini"]["tpm"] = 240000
        self.assertProblem("TPM")

    def test_a_retry_count_below_the_pool_is_refused(self):
        self.plan["policy"]["num_retries"] = 1
        self.assertProblem("largest key pool")

    def test_a_zero_timeout_is_refused(self):
        self.plan["policy"]["request_timeout"] = 0
        self.assertProblem("request_timeout")

    def test_shared_step_must_end_its_lane(self):
        self.plan["lanes"][0]["steps"].insert(0, {
            "provider": "openai", "model": "openai/gpt-4.1-mini",
            "key_env": "OPENAI_API_KEY", "shared": True,
        })
        self.assertProblem("not the last")

    def test_shared_steps_must_agree(self):
        self.plan["lanes"][1]["steps"][1]["model"] = "openai/gpt-4.1"
        self.assertProblem("disagree")

    def test_shared_steps_may_carry_different_key_pools(self):
        self.plan["lanes"][1]["steps"][1]["keys"] = ["OPENAI_API_KEY_2"]
        self.assertEqual(self.problems(), [])

    def test_lane_needs_a_positive_rpm(self):
        self.plan["lanes"][0]["rpm"] = 0
        self.assertProblem("positive integer rpm")

    def test_duplicate_lane_names_are_refused(self):
        self.plan["lanes"][1]["model_name"] = self.plan["lanes"][0]["model_name"]
        self.assertProblem("declared twice")

    def test_bad_lane_name_is_refused(self):
        self.plan["lanes"][0]["model_name"] = "CS Primary"
        self.assertProblem("kebab-case")

    def test_render_raises_with_every_problem(self):
        self.plan["policy"]["cooldown_time"] = 0
        self.plan["lanes"][0]["rpm"] = -1
        with self.assertRaises(build_rotation.PlanError) as caught:
            build_rotation.render(self.plan)
        self.assertGreaterEqual(len(caught.exception.problems), 2)


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="rotation-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.plan = os.path.join(self.tmp, "plan.json")
        self.out = os.path.join(self.tmp, "config.yaml")
        shutil.copy(PLAN_PATH, self.plan)

    def test_write_then_check_is_clean(self):
        self.assertEqual(relay("--plan", self.plan, "--out", self.out).returncode, 0)
        result = relay("--plan", self.plan, "--out", self.out, "--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(read(self.out), build_rotation.render(load_plan()))

    def test_check_reports_drift(self):
        relay("--plan", self.plan, "--out", self.out)
        with open(self.out, "a", encoding="utf-8") as handle:
            handle.write("# someone edited the generated file\n")
        result = relay("--plan", self.plan, "--out", self.out, "--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("drift", result.stderr)

    def test_check_reports_a_missing_file(self):
        result = relay("--plan", self.plan, "--out", self.out, "--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("does not exist", result.stderr)

    def test_missing_plan_is_exit_2(self):
        result = relay("--plan", os.path.join(self.tmp, "nope.json"), "--out", self.out)
        self.assertEqual(result.returncode, 2)

    def test_rejected_plan_is_exit_1_and_lists_every_problem(self):
        with open(self.plan, encoding="utf-8") as handle:
            payload = json.load(handle)
        payload["policy"]["cooldown_time"] = 0
        payload["lanes"][0]["rpm"] = 0
        with open(self.plan, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        result = relay("--plan", self.plan, "--out", self.out)
        self.assertEqual(result.returncode, 1)
        self.assertIn("cooldown_time", result.stderr)
        self.assertIn("rpm", result.stderr)
        self.assertFalse(os.path.exists(self.out))

    def test_print_writes_nothing(self):
        result = relay("--plan", self.plan, "--out", self.out, "--print")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("model_list:", result.stdout)
        self.assertFalse(os.path.exists(self.out))


if __name__ == "__main__":
    unittest.main()
