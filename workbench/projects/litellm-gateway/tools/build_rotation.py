"""Build the LiteLLM router config from a declarative rotation plan.

The owner's guardrails (research 2026-12-24, binding) forbid pooling keys or
clustering accounts to multiply one project's quota. What *is* allowed — and
what this builder implements — is **provider rotation**: one key per provider,
several providers per lane, and a router that benches a cooling-down provider and
continues on the next one.

The plan is the source of truth:

* ``lanes`` — one lane per public model name (``cs-primary``, ``npc-sim``…).
  Each lane lists its providers in the order traffic should try them.
* ``policy`` — the router settings that make rotation happen
  (``num_retries``, ``allowed_fails``, ``cooldown_time``, ``retry_after``,
  ``routing_strategy``) and the shared terminal alias.
* Every ``key_env`` is an environment-variable *name*. A literal that looks like
  key material is refused, so a plan cannot carry a secret into Git.

The generated file is committed and drift-checked: ``--check`` fails when the
committed YAML is not exactly what the current plan renders. CI runs that, so the
deployable config can never quietly disagree with its plan.

Usage::

    python3 tools/build_rotation.py            # write deploy/litellm_config.rotation.yaml
    python3 tools/build_rotation.py --check    # fail if the file has drifted
    python3 tools/build_rotation.py --print    # render to stdout

Exit status: 0 success, 1 plan errors or drift, 2 a missing/unreadable input.
Stdlib only, offline.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import gateway_rules  # noqa: E402

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DEPLOY_DIR = os.path.join(PROJECT_DIR, "deploy")
DEFAULT_PLAN = os.path.join(DEFAULT_DEPLOY_DIR, "rotation_plan.json")
DEFAULT_OUT = os.path.join(DEFAULT_DEPLOY_DIR, "litellm_config.rotation.yaml")

SCHEMA_VERSION = 1
LANE_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
ALIAS_RE = LANE_RE
ROUTING_STRATEGIES = ("simple-shuffle", "usage-based-routing-v2", "least-busy")
REQUIRED_POLICY = {
    "routing_strategy": str,
    "num_retries": int,
    "retry_after": int,
    "allowed_fails": int,
    "cooldown_time": int,
}


class PlanError(ValueError):
    """The plan cannot produce a config; the message lists every problem."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


# ---------------------------------------------------------------------------
# validation
# ---------------------------------------------------------------------------

def plan_problems(plan) -> list[str]:
    """Every reason *plan* cannot be rendered. Empty means it is valid."""
    problems: list[str] = []
    if not isinstance(plan, dict):
        return ["plan must be a JSON object"]
    if plan.get("schema_version") != SCHEMA_VERSION:
        problems.append(f"schema_version must be {SCHEMA_VERSION}")

    policy = plan.get("policy")
    if not isinstance(policy, dict):
        return problems + ["policy must be an object"]
    for field, kind in REQUIRED_POLICY.items():
        value = policy.get(field)
        if not isinstance(value, kind) or isinstance(value, bool):
            problems.append(f"policy.{field} must be an integer")
    strategy = policy.get("routing_strategy")
    if isinstance(strategy, str) and strategy not in ROUTING_STRATEGIES:
        problems.append(
            f"policy.routing_strategy {strategy!r} is not one of "
            f"{', '.join(ROUTING_STRATEGIES)}")
    if isinstance(policy.get("num_retries"), int) and policy["num_retries"] < 1:
        problems.append("policy.num_retries must be at least 1, or a cooling provider "
                        "is never retried elsewhere")
    if isinstance(policy.get("allowed_fails"), int) and policy["allowed_fails"] < 1:
        problems.append("policy.allowed_fails must be at least 1, or a provider is "
                        "never benched")
    if isinstance(policy.get("cooldown_time"), int) and policy["cooldown_time"] < 1:
        problems.append("policy.cooldown_time must be at least 1 second")
    if isinstance(policy.get("retry_after"), int) and policy["retry_after"] < 0:
        problems.append("policy.retry_after must not be negative")
    allow_pool = policy.get("allow_same_provider_pool", False)
    if not isinstance(allow_pool, bool):
        problems.append("policy.allow_same_provider_pool must be true or false")
    alias = policy.get("terminal_alias")
    if alias is not None and (not isinstance(alias, str) or not ALIAS_RE.fullmatch(alias)):
        problems.append("policy.terminal_alias must be a kebab-case model name")

    lanes = plan.get("lanes")
    if not isinstance(lanes, list) or not lanes:
        return problems + ["lanes must be a non-empty list"]

    seen_lanes: set[str] = set()
    key_envs: dict[str, str] = {}       # provider -> key_env
    shared_steps: list[dict] = []       # every step marked shared
    gemini_rpm = 0

    for index, lane in enumerate(lanes):
        label = f"lanes[{index}]"
        if not isinstance(lane, dict):
            problems.append(f"{label} must be an object")
            continue
        name = lane.get("model_name")
        if not isinstance(name, str) or not LANE_RE.fullmatch(name):
            problems.append(f"{label}.model_name must be kebab-case")
            continue
        label = f"lane {name!r}"
        if name in seen_lanes:
            problems.append(f"{label} is declared twice")
        seen_lanes.add(name)
        rpm = lane.get("rpm")
        if not isinstance(rpm, int) or isinstance(rpm, bool) or rpm <= 0:
            problems.append(f"{label} needs a positive integer rpm")
            rpm = 0
        steps = lane.get("steps")
        if not isinstance(steps, list) or not steps:
            problems.append(f"{label} needs at least one step")
            continue

        providers: list[str] = []
        for step_index, step in enumerate(steps):
            step_label = f"{label} step {step_index + 1}"
            if not isinstance(step, dict):
                problems.append(f"{step_label} must be an object")
                continue
            provider = step.get("provider")
            model = step.get("model")
            key_env = step.get("key_env")
            if not isinstance(provider, str) or not provider:
                problems.append(f"{step_label} needs a provider")
                continue
            providers.append(provider)
            if not isinstance(model, str) or "/" not in model:
                problems.append(f"{step_label} needs a model string like "
                                f"{provider}/<model>")
            elif gateway_rules.model_provider(model) != provider:
                problems.append(
                    f"{step_label} says provider {provider!r} but the model "
                    f"{model!r} belongs to {gateway_rules.model_provider(model)!r}")
            elif any(retired in model for retired in gateway_rules.RETIRED_MODELS):
                problems.append(f"{step_label} uses the retired model {model!r}")
            if not isinstance(key_env, str) or not gateway_rules.KEY_ENV_RE.fullmatch(key_env):
                if isinstance(key_env, str) and gateway_rules.looks_like_key_material(key_env):
                    problems.append(f"{step_label}.key_env looks like key material; a "
                                    "plan may only name an environment variable")
                else:
                    problems.append(f"{step_label}.key_env must be an environment "
                                    "variable name (e.g. GEMINI_API_KEY)")
                continue
            previous = key_envs.get(provider)
            if previous is None:
                key_envs[provider] = key_env
            elif previous != key_env and not allow_pool:
                problems.append(
                    f"{label} uses a second {provider!r} key ({key_env}) alongside "
                    f"{previous}; pooling two keys of one provider multiplies a single "
                    "project's quota, which the owner's guardrails forbid. Rotate "
                    "across providers instead, or set policy.allow_same_provider_pool "
                    "with the owner's written approval")
            step_rpm = step.get("rpm", rpm)
            if not isinstance(step_rpm, int) or isinstance(step_rpm, bool) or step_rpm < 0:
                problems.append(f"{step_label}.rpm must be a non-negative integer")
                step_rpm = 0
            if provider == "gemini":
                gemini_rpm += step_rpm
            if step.get("shared"):
                if step_index != len(steps) - 1:
                    problems.append(f"{step_label} is marked shared but is not the last "
                                    "step; a shared terminal must end the lane")
                shared_steps.append({"label": step_label, "provider": provider,
                                     "model": model, "key_env": key_env})

        if not allow_pool:
            duplicates = {p for p in providers if providers.count(p) > 1}
            if duplicates:
                problems.append(
                    f"{label} uses the provider(s) {', '.join(sorted(duplicates))} more "
                    "than once; that is a same-provider key pool, not provider rotation")

    if gemini_rpm > gateway_rules.SHARED_GEMINI_RPM:
        problems.append(
            f"the Gemini lanes ask for {gemini_rpm} RPM in total, above the shared "
            f"{gateway_rules.SHARED_GEMINI_RPM} RPM tier of one project")

    if shared_steps:
        if not isinstance(alias, str):
            problems.append("a shared terminal step needs policy.terminal_alias")
        first = shared_steps[0]
        for other in shared_steps[1:]:
            if (other["provider"], other["model"], other["key_env"]) != (
                    first["provider"], first["model"], first["key_env"]):
                problems.append(
                    f"shared terminal steps disagree: {first['label']} and "
                    f"{other['label']} must name the same provider/model/key_env, or "
                    "they cannot share one deployment")
    return problems


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------

def _alias(name: str, index: int) -> str:
    return name if index == 0 else f"{name}-rot-{index + 1}"


def build_entries(plan: dict) -> list[dict]:
    """Deployment entries in render order: per lane, then the shared terminal."""
    policy = plan["policy"]
    shared_alias = policy.get("terminal_alias")
    entries: list[dict] = []
    shared: list[dict] = []

    for lane in plan["lanes"]:
        name = lane["model_name"]
        steps = lane["steps"]
        for index, step in enumerate(steps):
            rpm = step.get("rpm", lane["rpm"])
            if step.get("shared"):
                shared.append({
                    "model_name": shared_alias,
                    "model": step["model"],
                    "key_env": step["key_env"],
                    "provider": step["provider"],
                    "rpm": rpm,
                    "lane": "shared",
                    "step": 0,
                    "shared": True,
                })
                continue
            entries.append({
                "model_name": _alias(name, index),
                "model": step["model"],
                "key_env": step["key_env"],
                "provider": step["provider"],
                "rpm": rpm,
                "lane": name,
                "step": index + 1,
                "shared": False,
            })

    merged: dict[str, dict] = {}
    for entry in shared:
        existing = merged.get(entry["model_name"])
        if existing is None:
            merged[entry["model_name"]] = entry
        else:
            # One deployment serves every lane: its rpm is the largest lane share,
            # so the terminal provider is never subscribed by the sum of lanes.
            existing["rpm"] = max(existing["rpm"], entry["rpm"])
    entries.extend(merged.values())
    return entries


def build_fallbacks(plan: dict) -> list[tuple[str, str]]:
    policy = plan["policy"]
    pairs: list[tuple[str, str]] = []
    for lane in plan["lanes"]:
        name = lane["model_name"]
        steps = lane["steps"]
        aliases = []
        for index, step in enumerate(steps):
            aliases.append(policy["terminal_alias"] if step.get("shared")
                           else _alias(name, index))
        for index in range(len(aliases) - 1):
            pairs.append((aliases[index], aliases[index + 1]))
    seen: set[tuple[str, str]] = set()
    unique: list[tuple[str, str]] = []
    for pair in pairs:
        if pair not in seen:
            seen.add(pair)
            unique.append(pair)
    return unique


HEADER = """\
# GENERATED FILE - do not edit by hand.
# Source: deploy/rotation_plan.json
# Regenerate: python3 tools/build_rotation.py
# Check drift: python3 tools/build_rotation.py --check   (CI runs this)
#
# Provider rotation only: one key per provider/project. Pooling two keys of the
# same provider to multiply one project's quota is blocked by the owner's
# guardrails - see docs/ROTATION.md.
"""


def render(plan: dict) -> str:
    """The exact bytes of the deployable rotation config."""
    problems = plan_problems(plan)
    if problems:
        raise PlanError(problems)

    policy = plan["policy"]
    entries = build_entries(plan)
    fallbacks = build_fallbacks(plan)
    out = [HEADER, "model_list:"]
    for entry in entries:
        out.append(f"  - model_name: {entry['model_name']}")
        out.append("    litellm_params:")
        out.append(f"      model: {entry['model']}")
        out.append(f"      api_key: {gateway_rules.ENV_PREFIX}{entry['key_env']}")
        out.append(f"      rpm: {entry['rpm']}")
        out.append("    model_info:")
        out.append(f"      rotation_lane: {entry['lane']}")
        out.append(f"      rotation_step: {entry['step']}")
        out.append(f"      rotation_provider: {entry['provider']}")
        out.append("")

    out.append("router_settings:")
    out.append(f"  routing_strategy: {policy['routing_strategy']}")
    out.append("  optional_pre_call_checks:")
    out.append("    - enforce_model_rate_limits")
    out.append(f"  num_retries: {policy['num_retries']}")
    out.append(f"  retry_after: {policy['retry_after']}")
    out.append(f"  allowed_fails: {policy['allowed_fails']}")
    out.append(f"  cooldown_time: {policy['cooldown_time']}")
    out.append("  redis_host: redis-state")
    out.append("  redis_port: 6379")
    out.append(f"  redis_password: {gateway_rules.ENV_PREFIX}REDIS_STATE_PASSWORD")
    out.append("  fallbacks:")
    for source, target in fallbacks:
        out.append(f'    - {source}: ["{target}"]')
    out.append("")

    out.append("litellm_settings:")
    out.append("  cache: true")
    out.append("  cache_params:")
    out.append("    type: redis")
    out.append("    host: redis-cache")
    out.append("    port: 6379")
    out.append(f"    password: {gateway_rules.ENV_PREFIX}REDIS_CACHE_PASSWORD")
    out.append("    ttl: 300")
    out.append("  request_timeout: 30")
    out.append("")

    out.append("general_settings:")
    out.append(f"  master_key: {gateway_rules.ENV_PREFIX}LITELLM_MASTER_KEY")
    out.append(f"  database_url: {gateway_rules.ENV_PREFIX}DATABASE_URL")
    out.append("  store_model_in_db: true")
    out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------

def load_plan(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--plan", default=DEFAULT_PLAN)
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--check", action="store_true",
                        help="fail when the rendered config differs from --out")
    parser.add_argument("--print", dest="to_stdout", action="store_true",
                        help="render to stdout instead of writing")
    args = parser.parse_args(argv)

    try:
        plan = load_plan(args.plan)
    except FileNotFoundError:
        print(f"error: no plan at {args.plan}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"error: {args.plan} does not parse: {exc}", file=sys.stderr)
        return 2

    try:
        text = render(plan)
    except PlanError as exc:
        print("plan rejected:", file=sys.stderr)
        for problem in exc.problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    if args.to_stdout:
        print(text, end="")
        return 0

    if args.check:
        try:
            with open(args.out, encoding="utf-8") as handle:
                current = handle.read()
        except FileNotFoundError:
            print(f"drift: {args.out} does not exist; run without --check",
                  file=sys.stderr)
            return 1
        if current != text:
            print(f"drift: {args.out} is not what the plan renders; "
                  "run `python3 tools/build_rotation.py`", file=sys.stderr)
            return 1
        print(f"rotation config matches its plan: {os.path.relpath(args.out)}")
        return 0

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    print(f"wrote {os.path.relpath(args.out)} "
          f"({len(plan['lanes'])} lane(s), {len(build_entries(plan))} deployment(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
