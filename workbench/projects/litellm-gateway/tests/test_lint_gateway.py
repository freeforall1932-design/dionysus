"""Tests for the gateway constraint linter.

Two things are proved here:

1. The bundled deploy files pass every hard rule the owner stated.
2. Each rule actually fires when the rule is broken. A linter that never
   fails is not a linter, so every check has a negative test that mutates a
   copy of the real bundle and asserts the expected code is reported.
"""

import json
import pathlib
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import lint_gateway  # noqa: E402
from tools.gateway_yaml import load_file  # noqa: E402

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINTER_FILE = os.path.join(PROJECT_DIR, "tools", "lint_gateway.py")
DEPLOY_DIR = os.path.join(PROJECT_DIR, "deploy")


def codes(findings):
    return {f.code for f in findings}


class BundleFixture(unittest.TestCase):
    """Gives each test a mutable copy of the real deploy bundle."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gateway-lint-")
        self.deploy = os.path.join(self.tmp, "deploy")
        shutil.copytree(DEPLOY_DIR, self.deploy)
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def lint(self):
        return lint_gateway.lint(self.deploy)

    def read_yaml(self, name):
        with open(os.path.join(self.deploy, name), "r", encoding="utf-8") as fh:
            return fh.read()

    def write_yaml(self, name, text):
        with open(os.path.join(self.deploy, name), "w", encoding="utf-8") as fh:
            fh.write(text)

    def write_json(self, name, payload):
        with open(os.path.join(self.deploy, name), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)


class TestRealBundlePasses(BundleFixture):
    """The shipped bundle must satisfy every hard rule."""

    def test_no_errors(self):
        errors = [f for f in self.lint() if f.level == "error"]
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_expected_services(self):
        compose = load_file(os.path.join(self.deploy, "docker-compose.yml"))
        self.assertEqual(sorted(compose["services"]),
                         ["litellm", "postgres", "redis-cache", "redis-state"])

    def test_image_is_pinned_to_a_version(self):
        compose = load_file(os.path.join(self.deploy, "docker-compose.yml"))
        image = compose["services"]["litellm"]["image"]
        self.assertEqual(image, "ghcr.io/berriai/litellm-database:v1.108.35")

    def test_virtual_key_rpms_sum_to_the_shared_tier(self):
        with open(os.path.join(self.deploy, "virtual_keys.json"), encoding="utf-8") as fh:
            keys = json.load(fh)["keys"]
        total = sum(k["rpm_limit"] for k in keys)
        self.assertEqual(total, lint_gateway.SHARED_GEMINI_RPM)

    def test_compose_digest_warning_is_advisory_only(self):
        """Tag-pinning is a warning, because the owner's rule is about tags."""
        findings = self.lint()
        self.assertIn("image-not-digest-pinned", codes(findings))
        self.assertNotIn("image-not-digest-pinned",
                         {f.code for f in findings if f.level == "error"})


class TestImageRules(BundleFixture):
    def test_floating_tag_is_an_error(self):
        text = self.read_yaml("docker-compose.yml")
        text = text.replace("ghcr.io/berriai/litellm-database:v1.108.35",
                            "ghcr.io/berriai/litellm-database:main-latest")
        self.write_yaml("docker-compose.yml", text)
        self.assertIn("image-floating-tag", codes(self.lint()))

    def test_latest_tag_is_an_error(self):
        text = self.read_yaml("docker-compose.yml")
        text = text.replace("postgres:16-alpine", "postgres:latest")
        self.write_yaml("docker-compose.yml", text)
        self.assertIn("image-floating-tag", codes(self.lint()))


class TestNetworkRules(BundleFixture):
    def test_non_loopback_port_is_an_error(self):
        text = self.read_yaml("docker-compose.yml")
        text = text.replace('"127.0.0.1:4000:4000"', '"4000:4000"')
        self.write_yaml("docker-compose.yml", text)
        self.assertIn("port-not-loopback", codes(self.lint()))


class TestRedisSplitRules(BundleFixture):
    def test_state_redis_with_eviction_is_an_error(self):
        text = self.read_yaml("docker-compose.yml")
        text = text.replace('"--maxmemory-policy"\n      - "noeviction"',
                            '"--maxmemory-policy"\n      - "allkeys-lru"')
        self.write_yaml("docker-compose.yml", text)
        self.assertIn("redis-state-policy", codes(self.lint()))

    def test_cache_redis_without_lru_is_an_error(self):
        text = self.read_yaml("docker-compose.yml")
        text = text.replace('"--maxmemory-policy"\n      - "allkeys-lru"',
                            '"--maxmemory-policy"\n      - "noeviction"')
        self.write_yaml("docker-compose.yml", text)
        self.assertIn("redis-cache-policy", codes(self.lint()))

    def test_missing_appendonly_is_an_error(self):
        text = self.read_yaml("docker-compose.yml")
        text = text.replace('"--appendonly"\n      - "yes"', '"--appendonly"\n      - "no"')
        self.write_yaml("docker-compose.yml", text)
        self.assertIn("redis-state-not-persistent", codes(self.lint()))


class TestPostgresRules(BundleFixture):
    def test_missing_database_url_is_an_error(self):
        text = self.read_yaml("litellm_config.yaml")
        text = text.replace("  database_url: os.environ/DATABASE_URL\n", "")
        self.write_yaml("litellm_config.yaml", text)
        self.assertIn("database-url-missing", codes(self.lint()))

    def test_missing_salt_key_is_an_error(self):
        path = os.path.join(self.deploy, ".env.example")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        text = "\n".join(l for l in text.splitlines()
                         if not l.startswith("LITELLM_SALT_KEY"))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        self.assertIn("salt-key-missing", codes(self.lint()))


class TestModelRules(BundleFixture):
    def test_retired_gemini_slug_is_an_error(self):
        text = self.read_yaml("litellm_config.yaml")
        text = text.replace("gemini/gemini-3.5-flash-lite",
                            "gemini/gemini-2.5-flash")
        self.write_yaml("litellm_config.yaml", text)
        self.assertIn("model-retired", codes(self.lint()))

    def test_same_provider_fallback_is_an_error(self):
        text = self.read_yaml("litellm_config.yaml")
        text = text.replace("model: openai/gpt-4.1-mini",
                            "model: gemini/gemini-3.5-flash-lite")
        self.write_yaml("litellm_config.yaml", text)
        self.assertIn("fallback-same-provider", codes(self.lint()))

    def test_openrouter_mirror_fallback_is_an_error(self):
        text = self.read_yaml("litellm_config.yaml")
        text = text.replace("model: openai/gpt-4.1-mini",
                            "model: openrouter/google/gemini-3.5-flash-lite")
        self.write_yaml("litellm_config.yaml", text)
        self.assertIn("fallback-mirror", codes(self.lint()))

    def test_missing_rate_limit_check_is_an_error(self):
        text = self.read_yaml("litellm_config.yaml")
        text = text.replace("  - enforce_model_rate_limits\n", "")
        self.write_yaml("litellm_config.yaml", text)
        self.assertIn("rate-limits-not-enforced", codes(self.lint()))


class TestVirtualKeyRules(BundleFixture):
    def test_rpms_over_the_shared_tier_are_an_error(self):
        with open(os.path.join(self.deploy, "virtual_keys.json"), encoding="utf-8") as fh:
            payload = json.load(fh)
        payload["keys"][0]["rpm_limit"] = 55
        self.write_json("virtual_keys.json", payload)
        self.assertIn("virtual-key-rpm-over-tier", codes(self.lint()))

    def test_unknown_model_reference_is_an_error(self):
        with open(os.path.join(self.deploy, "virtual_keys.json"), encoding="utf-8") as fh:
            payload = json.load(fh)
        payload["keys"][0]["models"].append("no-such-model")
        self.write_json("virtual_keys.json", payload)
        self.assertIn("virtual-key-unknown-model", codes(self.lint()))

    def test_missing_budget_is_a_warning(self):
        with open(os.path.join(self.deploy, "virtual_keys.json"), encoding="utf-8") as fh:
            payload = json.load(fh)
        payload["keys"][0].pop("max_budget")
        self.write_json("virtual_keys.json", payload)
        found = [f for f in self.lint() if f.code == "virtual-key-no-budget"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].level, "warning")


class TestEnvRules(BundleFixture):
    def test_undefined_placeholder_is_an_error(self):
        text = self.read_yaml("docker-compose.yml")
        text = text.replace("${POSTGRES_DB}", "${POSTGRES_DATABASE}")
        self.write_yaml("docker-compose.yml", text)
        self.assertIn("env-placeholder-undefined", codes(self.lint()))

    def test_a_key_reference_missing_from_the_env_example_is_an_error(self):
        """os.environ/NAME with no matching entry in .env.example fails lint."""
        text = self.read_yaml("litellm_config.yaml")
        text = text.replace("os.environ/OPENAI_API_KEY",
                            "os.environ/OPENAI_API_KEY_MISSING")
        self.write_yaml("litellm_config.yaml", text)
        self.assertIn("env-ref-undefined", codes(self.lint()))

    def test_real_secret_in_the_example_env_is_an_error(self):
        path = os.path.join(self.deploy, ".env.example")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        text = text.replace("CHANGE_ME_POSTGRES_SECRET", "9f8a7b6c5d4e3f2a1b0c9d8e7f6a5b4c")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        self.assertIn("secret-in-example-env", codes(self.lint()))


class TestMemoryRules(BundleFixture):
    def test_exceeding_the_host_budget_is_an_error(self):
        text = self.read_yaml("docker-compose.yml")
        text = text.replace("memory: 2G", "memory: 8G")
        self.write_yaml("docker-compose.yml", text)
        self.assertIn("memory-over-budget", codes(self.lint()))

    def test_memory_parser_units(self):
        self.assertEqual(lint_gateway._to_mb("1G"), 1024)
        self.assertEqual(lint_gateway._to_mb("320M"), 320)
        self.assertEqual(lint_gateway._to_mb("256M"), 256)
        self.assertEqual(lint_gateway._to_mb(None), 0)


class TestRemainingRuleCoverage(BundleFixture):
    """Every remaining rule code must be provably reachable.

    Each of these rules had no mutation test, so a regression in any of them
    would have gone unnoticed while the suite still reported green.
    """

    # -- images ----------------------------------------------------------
    def test_service_without_an_image_is_an_error(self):
        text = self.read_yaml("docker-compose.yml")
        text = text.replace("    image: postgres:16-alpine\n", "")
        self.write_yaml("docker-compose.yml", text)
        self.assertIn("image-missing", codes(self.lint()))

    def test_non_exact_version_tag_on_the_litellm_image_is_flagged(self):
        text = self.read_yaml("docker-compose.yml")
        text = text.replace(
            "ghcr.io/berriai/litellm-database:v1.108.35",
            "ghcr.io/berriai/litellm-database:v1.108",
        )
        self.write_yaml("docker-compose.yml", text)
        self.assertIn("image-not-exact-pin", codes(self.lint()))

    def test_a_pin_below_the_advisory_floor_is_an_error(self):
        """GHSA-237m-2qxv-ww7c is patched in 1.101.0; older pins are errors."""
        text = self.read_yaml("docker-compose.yml")
        text = text.replace(
            "ghcr.io/berriai/litellm-database:v1.108.35",
            "ghcr.io/berriai/litellm-database:v1.100.4",
        )
        self.write_yaml("docker-compose.yml", text)
        self.assertIn("image-below-safe-floor", codes(self.lint()))

    def test_a_pin_at_the_floor_passes(self):
        text = self.read_yaml("docker-compose.yml")
        text = text.replace(
            "ghcr.io/berriai/litellm-database:v1.108.35",
            "ghcr.io/berriai/litellm-database:v1.101.0",
        )
        self.write_yaml("docker-compose.yml", text)
        self.assertNotIn("image-below-safe-floor", codes(self.lint()))

    # -- topology --------------------------------------------------------
    def test_missing_postgres_service_is_an_error(self):
        text = self.read_yaml("docker-compose.yml")
        start = text.index("\n  postgres:\n")
        end = text.index("\n  redis-cache:\n")
        text = text[:start + 1] + text[end + 1:]
        self.write_yaml("docker-compose.yml", text)
        self.assertIn("postgres-missing", codes(self.lint()))

    def test_merging_the_two_redis_services_is_an_error(self):
        text = self.read_yaml("docker-compose.yml")
        start = text.index("\n  redis-state:\n")
        end = text.index("\n  litellm:\n")
        text = text[:start + 1] + text[end + 1:]
        self.write_yaml("docker-compose.yml", text)
        self.assertIn("redis-not-split", codes(self.lint()))

    # -- persistence -----------------------------------------------------
    def test_turning_off_store_model_in_db_is_flagged(self):
        text = self.read_yaml("litellm_config.yaml")
        text = text.replace("  store_model_in_db: true", "  store_model_in_db: false")
        self.write_yaml("litellm_config.yaml", text)
        self.assertIn("store-model-in-db-off", codes(self.lint()))

    # -- virtual keys ----------------------------------------------------
    def test_a_virtual_key_with_no_models_is_an_error(self):
        payload = json.loads(self.read_yaml("virtual_keys.json"))
        payload["keys"][0]["models"] = []
        self.write_json("virtual_keys.json", payload)
        self.assertIn("virtual-key-no-models", codes(self.lint()))

    def test_a_budget_without_a_duration_is_flagged(self):
        payload = json.loads(self.read_yaml("virtual_keys.json"))
        payload["keys"][0].pop("budget_duration", None)
        self.write_json("virtual_keys.json", payload)
        self.assertIn("virtual-key-no-budget-duration", codes(self.lint()))

    # -- fallbacks -------------------------------------------------------
    def test_a_fallback_from_an_unknown_model_is_an_error(self):
        text = self.read_yaml("litellm_config.yaml")
        text = text.replace('    - cs-primary: ["fallback-model"]',
                            '    - ghost-model: ["fallback-model"]')
        self.write_yaml("litellm_config.yaml", text)
        self.assertIn("fallback-source-unknown", codes(self.lint()))

    def test_a_fallback_to_an_unknown_model_is_an_error(self):
        text = self.read_yaml("litellm_config.yaml")
        text = text.replace('    - cs-primary: ["fallback-model"]',
                            '    - cs-primary: ["ghost-fallback"]')
        self.write_yaml("litellm_config.yaml", text)
        self.assertIn("fallback-target-unknown", codes(self.lint()))

    # -- per-model limits ------------------------------------------------
    def test_a_model_without_an_rpm_limit_is_flagged(self):
        text = self.read_yaml("litellm_config.yaml")
        text = text.replace("      rpm: 60\n", "")
        self.write_yaml("litellm_config.yaml", text)
        self.assertIn("model-rpm-unset", codes(self.lint()))

    # -- informational ----------------------------------------------------
    def test_an_openai_model_is_reported_as_information(self):
        """The shipped fallback is a direct OpenAI key; the linter must say so."""
        levels = {f.code: f.level for f in self.lint()}
        self.assertEqual(levels.get("model-openai"), "info")


class TestMissingBundle(BundleFixture):
    def test_missing_file_is_an_error(self):
        os.remove(os.path.join(self.deploy, "litellm_config.yaml"))
        self.assertIn("bundle-missing", codes(self.lint()))


class TestEntryPoint(unittest.TestCase):
    def test_json_output_is_parseable(self):
        import io
        import contextlib
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            lint_gateway.main(["--deploy", DEPLOY_DIR, "--json"])
        payload = json.loads(buffer.getvalue())
        self.assertIsInstance(payload, list)
        self.assertTrue(all({"level", "code", "message"} <= set(p) for p in payload))

    def test_exit_status_is_zero_on_a_clean_bundle(self):
        import contextlib
        import io
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            status = lint_gateway.main(["--deploy", DEPLOY_DIR, "--json"])
        self.assertEqual(status, 0)

    def test_exit_status_is_one_when_a_rule_is_broken(self):
        import contextlib
        import io
        tmp = tempfile.mkdtemp(prefix="gateway-lint-exit-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        deploy = os.path.join(tmp, "deploy")
        shutil.copytree(DEPLOY_DIR, deploy)
        path = os.path.join(deploy, "docker-compose.yml")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        text = text.replace("ghcr.io/berriai/litellm-database:v1.108.35",
                            "ghcr.io/berriai/litellm-database:latest")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            status = lint_gateway.main(["--deploy", deploy, "--json"])
        self.assertEqual(status, 1)



class TestRotationRules(BundleFixture):
    """The provider-rotation plan and the config generated from it.

    Each test breaks one rule in a copy of the real bundle and asserts the rule's
    code appears, so no rotation rule can ship untested.
    """

    def plan_path(self):
        return os.path.join(self.deploy, "rotation_plan.json")

    def rot_path(self, name="litellm_config.rotation.yaml"):
        return os.path.join(self.deploy, name)

    def read_plan(self):
        with open(self.plan_path(), encoding="utf-8") as fh:
            return json.load(fh)

    def write_plan(self, payload, regenerate=True):
        with open(self.plan_path(), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
        if not regenerate:
            return
        from tools import build_rotation
        with open(self.rot_path(), "w", encoding="utf-8") as fh:
            fh.write(build_rotation.render(payload))

    def test_shipped_rotation_bundle_has_no_errors(self):
        found = self.lint()
        self.assertEqual([f for f in found if f.level == "error"], [])
        self.assertNotIn("rotation-config-stale", codes(found))

    def test_drift_from_the_plan_is_an_error(self):
        with open(self.rot_path(), "a", encoding="utf-8") as fh:
            fh.write("# hand edit\n")
        self.assertIn("rotation-config-stale", codes(self.lint()))

    def test_missing_rotation_config_is_an_error(self):
        os.remove(self.rot_path())
        self.assertIn("rotation-config-missing", codes(self.lint()))

    def test_unparsable_plan_is_an_error(self):
        with open(self.plan_path(), "w", encoding="utf-8") as fh:
            fh.write("{not json")
        self.assertIn("rotation-plan-invalid", codes(self.lint()))

    def test_plan_without_lanes_is_an_error(self):
        with open(self.plan_path(), "w", encoding="utf-8") as fh:
            json.dump({"schema_version": 1}, fh)
        self.assertIn("rotation-plan-invalid", codes(self.lint()))

    def test_a_literal_credential_in_the_rotation_config_is_an_error(self):
        text = self.read_yaml("litellm_config.rotation.yaml")
        self.write_yaml("litellm_config.rotation.yaml",
                        text.replace("os.environ/GEMINI_API_KEY",
                                     "AIzaSyDUMMYKEYMATERIAL1234"))
        self.assertIn("key-literal", codes(self.lint()))

    def test_key_material_in_a_step_is_an_error(self):
        payload = self.read_plan()
        payload["lanes"][0]["steps"][0]["keys"] = ["sk-" + "a" * 40]
        self.write_plan(payload, regenerate=False)
        self.assertIn("rotation-key-not-env", codes(self.lint()))

    def test_a_step_with_no_keys_is_an_error(self):
        payload = self.read_plan()
        payload["lanes"][0]["steps"][0]["keys"] = []
        self.write_plan(payload, regenerate=False)
        self.assertIn("rotation-key-not-env", codes(self.lint()))

    def test_a_key_pool_is_normal_and_not_flagged(self):
        # Two keys under one model name is the rotation mechanism itself.
        found = self.lint()
        self.assertEqual([f for f in found if f.level == "error"], [])
        config = load_file(os.path.join(self.deploy, "litellm_config.rotation.yaml"))
        primary = [e for e in config["model_list"] if e["model_name"] == "cs-primary"]
        self.assertEqual(len(primary), 2)

    def test_a_single_step_lane_is_a_warning(self):
        payload = self.read_plan()
        payload["lanes"][1]["steps"] = payload["lanes"][1]["steps"][:1]
        self.write_plan(payload)
        found = {f.code: f.level for f in self.lint()}
        self.assertEqual(found.get("rotation-lane-single-step"), "warning")

    def test_a_lane_without_a_fallback_is_an_error(self):
        text = self.read_yaml("litellm_config.rotation.yaml")
        self.write_yaml("litellm_config.rotation.yaml",
                        text.replace('    - npc-sim: ["fallback-model"]\n', ""))
        self.assertIn("rotation-lane-uncovered", codes(self.lint()))

    def test_missing_cooldown_policy_is_a_warning(self):
        payload = self.read_plan()
        payload["policy"]["cooldown_time"] = 0
        self.write_plan(payload, regenerate=False)
        found = {f.code: f.level for f in self.lint()}
        self.assertEqual(found.get("rotation-cooldown-unset"), "warning")

    def test_without_a_plan_no_rotation_rule_fires(self):
        os.remove(self.plan_path())
        os.remove(self.rot_path())
        found = codes(self.lint())
        self.assertFalse([c for c in found if c.startswith("rotation-")])

    def test_a_deployment_without_tpm_is_an_error(self):
        text = self.read_yaml("litellm_config.rotation.yaml")
        self.write_yaml("litellm_config.rotation.yaml",
                        text.replace("      tpm: 200000\n", "", 1))
        self.assertIn("rotation-tpm-unset", codes(self.lint()))

    def test_a_key_over_its_declared_ceiling_is_an_error(self):
        payload = self.read_plan()
        payload["limits"]["gemini"]["rpm"] = 50
        self.write_plan(payload, regenerate=False)
        self.assertIn("rotation-key-limit-exceeded", codes(self.lint()))

    def test_retries_below_the_pool_are_a_warning(self):
        text = self.read_yaml("litellm_config.rotation.yaml")
        self.write_yaml("litellm_config.rotation.yaml",
                        text.replace("  num_retries: 3\n", "  num_retries: 1\n"))
        found = {f.code: f.level for f in self.lint()}
        self.assertEqual(found.get("rotation-retries-below-pool"), "warning")

    def test_drop_params_off_is_a_warning(self):
        text = self.read_yaml("litellm_config.rotation.yaml")
        self.write_yaml("litellm_config.rotation.yaml",
                        text.replace("  drop_params: true\n", "  drop_params: false\n"))
        found = {f.code: f.level for f in self.lint()}
        self.assertEqual(found.get("rotation-drop-params-off"), "warning")

    def test_a_missing_request_timeout_is_a_warning(self):
        text = self.read_yaml("litellm_config.rotation.yaml")
        self.write_yaml("litellm_config.rotation.yaml",
                        text.replace("  request_timeout: 30\n", ""))
        found = {f.code: f.level for f in self.lint()}
        self.assertEqual(found.get("rotation-timeout-unset"), "warning")

    def test_the_rotation_config_is_linted_as_a_deployable_config(self):
        # A retired slug in the generated config is an error even though the
        # plan was not the source of it.
        text = self.read_yaml("litellm_config.rotation.yaml")
        self.write_yaml("litellm_config.rotation.yaml",
                        text.replace("gemini/gemini-3.5-flash-lite",
                                     "gemini/gemini-2.5-flash"))
        self.assertIn("model-retired", codes(self.lint()))

    def test_virtual_keys_are_checked_against_the_rotation_config(self):
        with open(os.path.join(self.deploy, "virtual_keys.json"), encoding="utf-8") as fh:
            payload = json.load(fh)
        payload["keys"][0]["rpm_limit"] = 55
        self.write_json("virtual_keys.json", payload)
        self.assertIn("virtual-key-rpm-over-tier", codes(self.lint()))

    def test_a_malformed_rpm_reports_a_finding_instead_of_crashing(self):
        """A hand-edited non-integer rpm must be a finding, not a ValueError."""
        text = self.read_yaml("litellm_config.rotation.yaml")
        self.write_yaml("litellm_config.rotation.yaml",
                        text.replace("      rpm: 45\n", "      rpm: forty-five\n", 1))
        # Before the fix this raised ValueError: invalid literal for int(); the
        # linter must return findings (the drift rule catches the tampered
        # config) rather than crash the whole run.
        self.assertIn("rotation-config-stale", codes(self.lint()))

    def test_a_rotation_plan_without_a_rotation_mount_is_a_warning(self):
        """A shipped plan whose compose mounts the non-rotation config warns."""
        text = self.read_yaml("docker-compose.yml")
        # The bundle mounts the rotation config; point the mount back at the
        # non-rotation config while the rotation plan still ships, and the
        # mismatch must warn.
        text = text.replace("./litellm_config.rotation.yaml:/app/config.yaml:ro",
                            "./litellm_config.yaml:/app/config.yaml:ro")
        self.write_yaml("docker-compose.yml", text)
        found = {f.code: f.level for f in self.lint()}
        self.assertEqual(found.get("rotation-mount-mismatch"), "warning")

    def test_the_shipped_bundle_mounts_the_rotation_config(self):
        """After the fix, the shipped compose must mount the rotation config."""
        compose = load_file(os.path.join(self.deploy, "docker-compose.yml"))
        mounts = [str(v) for v in compose["services"]["litellm"]["volumes"]]
        self.assertTrue(any("litellm_config.rotation.yaml" in m for m in mounts),
                        f"expected rotation config mount, got {mounts}")


if __name__ == "__main__":
    unittest.main()


class TestEveryRuleIsTested(unittest.TestCase):
    """No rule may exist without a test that proves it fires.

    A linter rule that nothing exercises is a rule that can silently break.
    This walks the linter's source for every ``Finding(level, "code", ...)``
    call and asserts each code is exercised somewhere in this test module.
    """

    def _rule_codes(self):
        import ast
        source = pathlib.Path(LINTER_FILE).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=LINTER_FILE)
        codes = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = getattr(func, "id", None) or getattr(func, "attr", None)
            if name != "Finding":
                continue
            if len(node.args) < 2:
                continue
            arg = node.args[1]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                codes.add(arg.value)
        return codes

    def test_each_rule_code_is_exercised_by_some_test(self):
        test_source = pathlib.Path(__file__).read_text(encoding="utf-8")
        codes = self._rule_codes()
        self.assertTrue(codes, "no rule codes found - the linter's calling convention changed")
        uncovered = sorted(c for c in codes if c not in test_source)
        self.assertEqual(
            uncovered, [],
            "these linter rules have no test: %s. Add a mutation test for each." % (uncovered,),
        )
