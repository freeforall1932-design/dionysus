"""Build the LiteLLM router config from a declarative rotation plan.

The plan is the source of truth for two kinds of rotation, and they use the same
mechanism:

* **Key rotation** — a step may carry a pool of credentials for one provider.
  Each key becomes its own deployment under the step's model name, so LiteLLM
  retries across the pool and benches a rate-limited key for ``cooldown_time``
  before trying it again.
* **Provider rotation** — a lane lists providers in the order traffic should try
  them; the fallback chain moves to the next provider when the current one is
  out of the pool.

Shape of a plan::

    {
      "schema_version": 1,
      "policy": {routing_strategy, num_retries, retry_after, allowed_fails,
                 cooldown_time, terminal_alias},
      "lanes": [
        {"model_name": "cs-primary", "rpm": 45,
         "steps": [
           {"provider": "gemini", "model": "gemini/...", "keys": ["GEMINI_API_KEY"]},
           {"provider": "openai", "model": "openai/...", "keys": ["OPENAI_API_KEY"],
            "shared": true}
         ]}
      ]
    }

Every credential is an environment-variable *name*. A literal that looks like key
material is refused, so a plan cannot carry a secret into Git.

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

def _check_keys(label: str, keys) -> list[str]:
    """A step's credential references: non-empty, unique, environment names."""
    problems: list[str] = []
    if not isinstance(keys, list) or not keys:
        return [f"{label}.keys must be a non-empty list of environment-variable names"]
    seen: set[str] = set()
    for key in keys:
        if not isinstance(key, str) or not gateway_rules.KEY_ENV_RE.fullmatch(key):
            if isinstance(key, str) and gateway_rules.looks_like_key_material(key):
                problems.append(f"{label}.keys contains what looks like key material; "
                                "a plan may only name environment variables")
            else:
                problems.append(f"{label}.keys entry {key!r} is not an environment "
                                "variable name (e.g. GEMINI_API_KEY)")
            continue
        if key in seen:
            problems.append(f"{label}.keys lists {key!r} twice")
        seen.add(key)
    return problems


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
        problems.append("policy.num_retries must be at least 1, or a cooling key "
                        "is never retried on its siblings")
    if isinstance(policy.get("allowed_fails"), int) and policy["allowed_fails"] < 1:
        problems.append("policy.allowed_fails must be at least 1, or a failing "
                        "deployment is never benched")
    if isinstance(policy.get("cooldown_time"), int) and policy["cooldown_time"] < 1:
        problems.append("policy.cooldown_time must be at least 1 second")
    if isinstance(policy.get("retry_after"), int) and policy["retry_after"] < 0:
        problems.append("policy.retry_after must not be negative")
    alias = policy.get("terminal_alias")
    if alias is not None and (not isinstance(alias, str) or not ALIAS_RE.fullmatch(alias)):
        problems.append("policy.terminal_alias must be a kebab-case model name")

    lanes = plan.get("lanes")
    if not isinstance(lanes, list) or not lanes:
        return problems + ["lanes must be a non-empty list"]

    seen_lanes: set[str] = set()
    shared_steps: list[dict] = []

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

        for step_index, step in enumerate(steps):
            step_label = f"{label} step {step_index + 1}"
            if not isinstance(step, dict):
                problems.append(f"{step_label} must be an object")
                continue
            provider = step.get("provider")
            model = step.get("model")
            if not isinstance(provider, str) or not provider:
                problems.append(f"{step_label} needs a provider")
                continue
            if not isinstance(model, str) or "/" not in model:
                problems.append(f"{step_label} needs a model string like "
                                f"{provider}/<model>")
            elif gateway_rules.model_provider(model) != provider:
                problems.append(
                    f"{step_label} says provider {provider!r} but the model "
                    f"{model!r} belongs to {gateway_rules.model_provider(model)!r}")
            elif any(retired in model for retired in gateway_rules.RETIRED_MODELS):
                problems.append(f"{step_label} uses the retired model {model!r}")
            problems.extend(_check_keys(step_label, step.get("keys")))
            step_rpm = step.get("rpm", rpm)
            if not isinstance(step_rpm, int) or isinstance(step_rpm, bool) or step_rpm < 0:
                problems.append(f"{step_label}.rpm must be a non-negative integer")
            if step.get("shared"):
                if step_index != len(steps) - 1:
                    problems.append(f"{step_label} is marked shared but is not the last "
                                    "step; a shared terminal must end the lane")
                shared_steps.append({"label": step_label, "provider": provider,
                                     "model": model, "keys": step.get("keys") or []})

    if shared_steps:
        if not isinstance(alias, str):
            problems.append("a shared terminal step needs policy.terminal_alias")
        first = shared_steps[0]
        for other in shared_steps[1:]:
            if (other["provider"], other["model"]) != (first["provider"], first["model"]):
                problems.append(
                    f"shared terminal steps disagree: {first['label']} and "
                    f"{other['label']} must name the same provider and model, or "
                    "they cannot share one deployment group")
    return problems


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------

def _alias(name: str, index: int) -> str:
    return name if index == 0 else f"{name}-rot-{index + 1}"


def build_entries(plan: dict) -> list[dict]:
    """Deployments in render order: per lane and step, one per key, then shared.

    Every deployment of a step shares the step's ``model_name``: that is what
    makes LiteLLM treat the keys as one group it can retry across.
    """
    policy = plan["policy"]
    shared_alias = policy.get("terminal_alias")
    entries: list[dict] = []
    shared: dict[str, dict] = {}

    for lane in plan["lanes"]:
        name = lane["model_name"]
        for index, step in enumerate(lane["steps"]):
            rpm = step.get("rpm", lane["rpm"])
            keys = list(step.get("keys") or [])
            if step.get("shared"):
                existing = shared.get(shared_alias)
                if existing is None:
                    shared[shared_alias] = {
                        "model_name": shared_alias,
                        "model": step["model"],
                        "provider": step["provider"],
                        "keys": keys,
                        "rpm": rpm,
                        "lane": "shared",
                        "step": 0,
                        "shared": True,
                    }
                else:
                    for key in keys:
                        if key not in existing["keys"]:
                            existing["keys"].append(key)
                    existing["rpm"] = max(existing["rpm"], rpm)
                continue
            for key in keys:
                entries.append({
                    "model_name": _alias(name, index),
                    "model": step["model"],
                    "provider": step["provider"],
                    "key_env": key,
                    "rpm": rpm,
                    "lane": name,
                    "step": index + 1,
                    "shared": False,
                })

    for alias, group in shared.items():
        del alias
        for key in group["keys"]:
            entries.append({
                "model_name": group["model_name"],
                "model": group["model"],
                "provider": group["provider"],
                "key_env": key,
                "rpm": group["rpm"],
                "lane": "shared",
                "step": 0,
                "shared": True,
            })
    return entries


def build_fallbacks(plan: dict) -> list[tuple[str, str]]:
    policy = plan["policy"]
    pairs: list[tuple[str, str]] = []
    for lane in plan["lanes"]:
        name = lane["model_name"]
        aliases = []
        for index, step in enumerate(lane["steps"]):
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
# Rotation happens in two places: several deployments under one model name share
# a step's key pool (LiteLLM retries across them and cools a failing key down),
# and the fallback chain moves a lane to its next provider. See docs/ROTATION.md.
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
        out.append(f"      rotation_key: {entry['key_env']}")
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
