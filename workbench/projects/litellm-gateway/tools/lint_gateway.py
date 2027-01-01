"""Lint the LiteLLM gateway deploy bundle against the owner's constraints.

Every rule here comes from the source documents, not from taste:

* ``Oracle A1 LiteLLM + Redis + Postgres Configuration (v2).md`` — the pinned
  image, the split Redis, the Postgres requirement, the hard caps, the two
  virtual-key tiers.
* ``research/cloud-video-llm-gateway-handoff-2026-12-25/drop-in/constraints/CONSTRAINTS.md``
  — the hard constraints and the do-not-re-propose list, including the two
  accounts kept separate, the cloud-only video compute rule, the cross-provider
  fallback rule, and the never-a-floating-tag rule.

The linter is read-only and offline: it parses the three deploy files and
reports what would break before anything is deployed. It cannot reach a
network, a Docker daemon, an Oracle instance or a provider API, so it verifies
the *shape and the rules* of the deployment, never that it runs.

Usage::

    python3 tools/lint_gateway.py            # lint the bundled deploy files
    python3 tools/lint_gateway.py --deploy DIR
    python3 tools/lint_gateway.py --json

Exit status is 0 when nothing is wrong and 1 when at least one error is found.
Warnings never fail the run; they are the "check this before you deploy" list.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.gateway_yaml import load_file  # noqa: E402

DEFAULT_DEPLOY_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "deploy"
)

# Images that must never appear: floating tags and the tags named in the
# 21 Oct 2026 supply-chain incident.
FORBIDDEN_TAGS = ("latest", "main-latest", "main-stable", "main")
# Rules shared with the rotation builder live in one module so the linter and
# the builder cannot disagree about a tier, a retired slug or a key reference.
from tools import build_rotation  # noqa: E402
from tools.gateway_rules import (  # noqa: E402
    ENV_PREFIX,
    GEMINI_HOSTED_MIRRORS,
    KEY_ENV_RE,
    MIN_SAFE_LITELLM_VERSION,
    RETIRED_MODELS,
    SHARED_GEMINI_RPM,
    is_env_reference,
    looks_like_key_material,
    model_provider,
)

# The rotation plan and the config it generates, both optional in a bundle.
ROTATION_PLAN = "rotation_plan.json"
ROTATION_CONFIG = "litellm_config.rotation.yaml"


class Finding:
    """One linter result."""

    def __init__(self, level: str, code: str, message: str) -> None:
        self.level = level
        self.code = code
        self.message = message

    def as_dict(self) -> dict:
        return {"level": self.level, "code": self.code, "message": self.message}

    def __str__(self) -> str:
        return f"{self.level.upper():7s} {self.code}: {self.message}"


def lint(deploy_dir: str = DEFAULT_DEPLOY_DIR) -> list[Finding]:
    """Lint the bundle in *deploy_dir* and return every finding."""
    findings: list[Finding] = []
    compose_path = os.path.join(deploy_dir, "docker-compose.yml")
    config_path = os.path.join(deploy_dir, "litellm_config.yaml")
    env_path = os.path.join(deploy_dir, ".env.example")
    keys_path = os.path.join(deploy_dir, "virtual_keys.json")

    for path in (compose_path, config_path, env_path, keys_path):
        if not os.path.isfile(path):
            findings.append(Finding(
                "error", "bundle-missing",
                f"required deploy file is absent: {os.path.relpath(path, deploy_dir)}",
            ))
    if findings:
        return findings

    compose = load_file(compose_path)
    config = load_file(config_path)
    env = _parse_env(env_path)
    with open(keys_path, "r", encoding="utf-8") as fh:
        keys = json.load(fh).get("keys", [])

    findings += _check_images(compose)
    findings += _check_ports(compose)
    findings += _check_redis_split(compose)
    findings += _check_postgres(compose, config, env)
    findings += _check_memory(compose)
    findings += _check_model_slugs(config)
    findings += _check_fallbacks(config)
    findings += _check_rate_limits(config)
    findings += _check_virtual_keys(keys, config, env)
    findings += _check_placeholders(compose, env)
    findings += _check_secrets(env)
    findings += _check_key_references(config)
    findings += _check_env_references(config, env)
    findings += _check_rotation_mount(deploy_dir)
    findings += _check_rotation(deploy_dir, keys, env)
    return _dedupe(findings)


def _dedupe(findings: list[Finding]) -> list[Finding]:
    """Report each (level, code, message) once.

    The rotation config is a second deployable config, so the same fact (a
    virtual key with no budget, say) can be reached twice. Repeating it makes the
    output look like two problems where there is one.
    """
    seen: set[tuple[str, str, str]] = set()
    unique: list[Finding] = []
    for finding in findings:
        key = (finding.level, finding.code, finding.message)
        if key in seen:
            continue
        seen.add(key)
        unique.append(finding)
    return unique


# --------------------------------------------------------------------------
# image pinning
# --------------------------------------------------------------------------

def _version_tuple(text: str) -> tuple[int, ...] | None:
    """Parse a dotted version string into a comparable tuple, or None."""
    match = re.fullmatch(r"v?(\d+(?:\.\d+)*)", str(text or "").strip())
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def _check_images(compose: dict) -> list[Finding]:
    findings: list[Finding] = []
    services = compose.get("services") or {}
    for name, service in sorted(services.items()):
        image = (service or {}).get("image")
        if not image:
            findings.append(Finding("error", "image-missing",
                                    f"service {name!r} declares no image"))
            continue
        tag = image.rsplit(":", 1)[-1] if ":" in image else ""
        if tag.lower() in FORBIDDEN_TAGS:
            findings.append(Finding(
                "error", "image-floating-tag",
                f"service {name!r} uses the floating tag {image!r}; the owner's "
                "rule forbids :latest, :main-latest, :main-stable and :main",
            ))
        elif name == "litellm" and tag:
            # The pin must clear the advisory floor, not just be an exact tag.
            # GHSA-237m-2qxv-ww7c (semantic-cache cross-tenant responses) is
            # patched in 1.101.0; anything below it is a known-vulnerable pin.
            floor = _version_tuple(MIN_SAFE_LITELLM_VERSION)
            candidate = _version_tuple(tag)
            if candidate is not None and floor is not None and candidate < floor:
                findings.append(Finding(
                    "error", "image-below-safe-floor",
                    f"service {name!r} pins {image!r}, below the minimum safe "
                    f"LiteLLM version {MIN_SAFE_LITELLM_VERSION} (GHSA-237m-2qxv-ww7c "
                    "is patched there); bump the pin or extend the advisory audit",
                ))
        if tag and not re.fullmatch(r"v?\d+\.\d+\.\d+", tag) and name == "litellm":
            findings.append(Finding(
                "warning", "image-not-exact-pin",
                f"the litellm service pins {image!r}, which is not an exact "
                "version tag; verify the signature with cosign before pulling",
            ))
        if "@sha256:" not in image:
            findings.append(Finding(
                "warning", "image-not-digest-pinned",
                f"service {name!r} pins {image!r} by tag rather than by digest; "
                "a digest cannot be repointed",
            ))
    return findings


# --------------------------------------------------------------------------
# networking
# --------------------------------------------------------------------------

def _check_ports(compose: dict) -> list[Finding]:
    findings: list[Finding] = []
    services = compose.get("services") or {}
    for name, service in sorted(services.items()):
        for port in (service or {}).get("ports") or []:
            text = str(port)
            if not text.startswith("127.0.0.1:"):
                findings.append(Finding(
                    "error", "port-not-loopback",
                    f"service {name!r} publishes {text!r} on all interfaces; "
                    "the deployment binds every port to 127.0.0.1 so Docker "
                    "cannot bypass the firewall",
                ))
    return findings


# --------------------------------------------------------------------------
# the split Redis
# --------------------------------------------------------------------------

def _check_redis_split(compose: dict) -> list[Finding]:
    findings: list[Finding] = []
    services = compose.get("services") or {}
    cache = services.get("redis-cache") or {}
    state = services.get("redis-state") or {}
    if not cache or not state:
        findings.append(Finding(
            "error", "redis-not-split",
            "the deployment needs two Redis services (redis-cache and "
            "redis-state); memory pressure must never evict rate-limit state",
        ))
        return findings

    cache_policy = _redis_policy(cache)
    state_policy = _redis_policy(state)
    if cache_policy != "allkeys-lru":
        findings.append(Finding(
            "error", "redis-cache-policy",
            f"redis-cache must use the allkeys-lru eviction policy, found "
            f"{cache_policy!r}; it holds only regenerable prompt cache entries",
        ))
    if state_policy != "noeviction":
        findings.append(Finding(
            "error", "redis-state-policy",
            f"redis-state must use the noeviction policy, found {state_policy!r}; "
            "an eviction here silently drops active rate limits and cooldowns",
        ))
    if not _redis_flag(state, "--appendonly"):
        findings.append(Finding(
            "error", "redis-state-not-persistent",
            "redis-state must set --appendonly yes so rate-limit state survives "
            "a restart",
        ))
    return findings


def _redis_policy(service: dict) -> str:
    command = service.get("command") or []
    if isinstance(command, str):
        command = command.split()
    for index, item in enumerate(command):
        if item == "--maxmemory-policy" and index + 1 < len(command):
            return str(command[index + 1])
    return ""


def _redis_flag(service: dict, flag: str) -> bool:
    command = service.get("command") or []
    if isinstance(command, str):
        command = command.split()
    for index, item in enumerate(command):
        if item == flag and index + 1 < len(command):
            return str(command[index + 1]).lower() in ("yes", "true", "1")
    return False


# --------------------------------------------------------------------------
# Postgres
# --------------------------------------------------------------------------

def _check_postgres(compose: dict, config: dict, env: dict) -> list[Finding]:
    findings: list[Finding] = []
    services = compose.get("services") or {}
    if "postgres" not in services:
        findings.append(Finding(
            "error", "postgres-missing",
            "PostgreSQL is required: virtual keys, budgets and metadata are "
            "stored there, so /key/generate cannot work without it",
        ))
    general = (config.get("general_settings") or {})
    if not general.get("database_url"):
        findings.append(Finding(
            "error", "database-url-missing",
            "general_settings.database_url is not set; without it LiteLLM "
            "cannot persist virtual keys or budgets",
        ))
    if general.get("store_model_in_db") is not True:
        findings.append(Finding(
            "warning", "store-model-in-db-off",
            "general_settings.store_model_in_db is not true; the model list "
            "will not survive a restart",
        ))
    if "LITELLM_SALT_KEY" not in env:
        findings.append(Finding(
            "error", "salt-key-missing",
            "LITELLM_SALT_KEY is required to encrypt credentials stored in the "
            "database; losing it makes those credentials unreadable",
        ))
    return findings


# --------------------------------------------------------------------------
# memory budget
# --------------------------------------------------------------------------

def _check_memory(compose: dict) -> list[Finding]:
    """The A1 Flex target has 12 GB of RAM and the host OS needs most of it."""
    findings: list[Finding] = []
    services = compose.get("services") or {}
    total_mb = 0
    for name, service in sorted(services.items()):
        limit = (((service or {}).get("deploy") or {}).get("resources") or {})
        limit = (limit.get("limits") or {}).get("memory")
        total_mb += _to_mb(limit)
    # ~3.5 GB of container limits is the documented figure for a 12 GB host.
    if total_mb > 4096:
        findings.append(Finding(
            "error", "memory-over-budget",
            f"container memory limits total {total_mb} MB, above the ~3.5 GB "
            "budget that leaves ~8.5 GB for the OS and the backend on a 12 GB "
            "A1 Flex host",
        ))
    return findings


def _to_mb(value) -> int:
    if value is None:
        return 0
    text = str(value).strip().upper()
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([KMG]?B?)", text)
    if not match:
        return 0
    amount = float(match.group(1))
    unit = match.group(2)
    factor = {"": 1 / 1048576, "B": 1 / 1048576, "K": 1 / 1024,
              "KB": 1 / 1024, "M": 1, "MB": 1, "G": 1024, "GB": 1024}[unit]
    return int(round(amount * factor))


def _as_int(value) -> int:
    """Coerce a YAML scalar to int, treating anything unparseable as 0.

    The rotation config is hand-editable on a VM, so a value like ``rpm:
    forty-five`` must become a finding, not a ``ValueError`` that kills the
    linter. Callers that need to distinguish "absent" from "malformed" check
    the raw value first.
    """
    if isinstance(value, bool) or value is None:
        return 0
    if isinstance(value, int):
        return value
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return 0


# --------------------------------------------------------------------------
# models, fallbacks and rate limits
# --------------------------------------------------------------------------

def _model_map(config: dict) -> dict:
    out = {}
    for entry in config.get("model_list") or []:
        params = entry.get("litellm_params") or {}
        out[entry.get("model_name")] = str(params.get("model") or "")
    return out


def _check_model_slugs(config: dict) -> list[Finding]:
    findings: list[Finding] = []
    for alias, model in sorted(_model_map(config).items()):
        for retired in RETIRED_MODELS:
            if retired in model:
                findings.append(Finding(
                    "error", "model-retired",
                    f"model {alias!r} uses {model!r}; {retired} is deprecated "
                    "and must not be resurrected",
                ))
        if model.startswith("openai/"):
            findings.append(Finding(
                "info", "model-openai",
                f"model {alias!r} is on OpenAI ({model!r}); remember the "
                "fallback provider key is a separate, direct OpenAI key",
            ))
    return findings


def _fallback_pairs(router: dict) -> list[tuple[str, list]]:
    """Normalise router fallbacks into (source, targets) pairs.

    LiteLLM accepts either a mapping or a list of single-key mappings, and
    the deploy bundle uses the list form.
    """
    raw = router.get("fallbacks") or {}
    if isinstance(raw, dict):
        return [(str(k), list(v or [])) for k, v in raw.items()]
    pairs: list[tuple[str, list]] = []
    for entry in raw:
        if isinstance(entry, dict):
            for key, value in entry.items():
                pairs.append((str(key), list(value or [])))
    return pairs


def _check_fallbacks(config: dict) -> list[Finding]:
    findings: list[Finding] = []
    models = _model_map(config)
    router = config.get("router_settings") or {}
    checks = router.get("optional_pre_call_checks") or []
    if "enforce_model_rate_limits" not in checks:
        findings.append(Finding(
            "error", "rate-limits-not-enforced",
            "router_settings.optional_pre_call_checks must include "
            "enforce_model_rate_limits so per-model rpm caps are enforced",
        ))
    for source, targets in _fallback_pairs(router):
        for target in targets:
            if source not in models:
                findings.append(Finding(
                    "error", "fallback-source-unknown",
                    f"fallback source {source!r} is not a declared model_name",
                ))
            if target not in models:
                findings.append(Finding(
                    "error", "fallback-target-unknown",
                    f"fallback target {target!r} is not a declared model_name",
                ))
            source_model = models.get(source, "")
            target_model = models.get(target, "")
            if source_model and target_model:
                if source_model.split("/")[0] == target_model.split("/")[0]:
                    findings.append(Finding(
                        "error", "fallback-same-provider",
                        f"{source!r} ({source_model!r}) falls back to {target!r} "
                        f"({target_model!r}) on the same provider; the owner's "
                        "rule is to fall back to a different provider, never to "
                        "a duplicate account",
                    ))
                for mirror in GEMINI_HOSTED_MIRRORS:
                    if mirror in target_model:
                        findings.append(Finding(
                            "error", "fallback-mirror",
                            f"{target!r} uses {target_model!r}; a Google-hosted "
                            "OpenRouter mirror is not an independent provider",
                        ))
    return findings


def _check_rate_limits(config: dict) -> list[Finding]:
    findings: list[Finding] = []
    for entry in config.get("model_list") or []:
        alias = entry.get("model_name") or "?"
        params = entry.get("litellm_params") or {}
        if params.get("rpm") is None:
            findings.append(Finding(
                "warning", "model-rpm-unset",
                f"model {alias!r} declares no rpm limit; without one the "
                "shared provider tier is the only cap",
            ))
    return findings


# --------------------------------------------------------------------------
# virtual keys
# --------------------------------------------------------------------------

def _check_virtual_keys(keys: list, config: dict, env: dict) -> list[Finding]:
    findings: list[Finding] = []
    models = _model_map(config)
    gemini_keys = [k for k in keys
                   if any(models.get(m, "").startswith("gemini/")
                          for m in k.get("models") or [])]
    total_rpm = sum(_as_int(k.get("rpm_limit")) for k in gemini_keys)
    if total_rpm > SHARED_GEMINI_RPM:
        findings.append(Finding(
            "error", "virtual-key-rpm-over-tier",
            f"the Gemini-backed virtual keys request {total_rpm} RPM in total, "
            f"above the shared {SHARED_GEMINI_RPM} RPM tier of a single "
            "GEMINI_API_KEY project",
        ))
    for key in keys:
        alias = key.get("key_alias") or "?"
        if not key.get("models"):
            findings.append(Finding("error", "virtual-key-no-models",
                                    f"virtual key {alias!r} lists no models"))
        for model in key.get("models") or []:
            if model not in models:
                findings.append(Finding(
                    "error", "virtual-key-unknown-model",
                    f"virtual key {alias!r} references {model!r}, which is not a "
                    "declared model_name",
                ))
        if key.get("max_budget") is None:
            findings.append(Finding(
                "warning", "virtual-key-no-budget",
                f"virtual key {alias!r} has no max_budget; a runaway consumer "
                "could spend the prepaid balance",
            ))
        if not key.get("budget_duration"):
            findings.append(Finding(
                "warning", "virtual-key-no-budget-duration",
                f"virtual key {alias!r} has a budget with no duration, so it "
                "never resets",
            ))
    return findings


# --------------------------------------------------------------------------
# placeholders and secrets
# --------------------------------------------------------------------------

def _parse_env(path: str) -> dict:
    env: dict[str, str] = {}
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            env[key.strip()] = value.strip()
    return env


def _check_placeholders(compose: dict, env: dict) -> list[Finding]:
    """Every ${VAR} the compose file uses must be defined in the env file."""
    findings: list[Finding] = []
    text = json.dumps(compose)
    used = set(re.findall(r"\$\{([A-Z0-9_]+)\}", text))
    for name in sorted(used):
        if name not in env:
            findings.append(Finding(
                "error", "env-placeholder-undefined",
                f"docker-compose.yml references ${{{name}}} but .env.example "
                "does not define it",
            ))
    return findings


def _check_secrets(env: dict) -> list[Finding]:
    """The example env must not carry a real secret."""
    findings: list[Finding] = []
    sensitive = ("MASTER_KEY", "SALT_KEY", "PASSWORD", "API_KEY")
    for name, value in sorted(env.items()):
        if not any(token in name for token in sensitive):
            continue
        if value.startswith("CHANGE_ME") or value.startswith("your_"):
            continue
        if value and "CHANGE_ME" not in value and len(value) >= 16:
            findings.append(Finding(
                "error", "secret-in-example-env",
                f"{name} in .env.example looks like a real secret; the example "
                "file must carry placeholders only",
            ))
    return findings


# --------------------------------------------------------------------------
# credential references and provider rotation
# --------------------------------------------------------------------------

def _walk_strings(node):
    """Yield every string anywhere inside a parsed YAML/JSON structure."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _walk_strings(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_strings(item)


def _check_env_references(config: dict, env: dict) -> list[Finding]:
    """Every ``os.environ/NAME`` the configs use must be defined in the env.

    The linter already checks that a credential *looks* like an environment
    reference, but a name that is never defined in ``.env.example`` deploys a
    deployment whose credential is silently absent — the pool quietly shrinks
    and the runbook's manual grep step is the only thing that catches it.
    """
    findings: list[Finding] = []
    used: set[str] = set()
    for text in _walk_strings(config):
        if not text.startswith(ENV_PREFIX):
            continue
        name = text[len(ENV_PREFIX):]
        if KEY_ENV_RE.fullmatch(name):
            used.add(name)
    for name in sorted(used):
        if name not in env:
            findings.append(Finding(
                "error", "env-ref-undefined",
                f"the config references os.environ/{name} but .env.example does "
                "not define it; a deployment with an undefined credential name "
                "starts with that deployment unusable",
            ))
    return findings


def _check_key_references(config: dict) -> list[Finding]:
    """A model's credential must be an ``os.environ/NAME`` reference.

    A literal key in a committed config is a leak, and a leak in a file this
    repository checks in is a leak in every fork of it.
    """
    findings: list[Finding] = []
    for entry in config.get("model_list") or []:
        alias = entry.get("model_name") or "?"
        params = entry.get("litellm_params") or {}
        api_key = params.get("api_key")
        if api_key is None:
            continue
        if is_env_reference(str(api_key)):
            continue
        findings.append(Finding(
            "error", "key-literal",
            f"model {alias!r} carries api_key {str(api_key)[:6]!r}...; the config "
            "must reference credentials as os.environ/NAME, never contain them",
        ))
    return findings


def _check_rotation_mount(deploy_dir: str) -> list[Finding]:
    """Warn when a rotation plan exists but the compose mounts the old config.

    The rotation runbook switches the VM's compose mount to
    ``litellm_config.rotation.yaml`` by hand. A bundle that ships a rotation
    plan but leaves the mount on ``litellm_config.yaml`` deploys the weaker
    non-rotation config (no tpm on the fallback, ``num_retries: 2``) while
    looking like rotation is configured — the two artifacts disagree silently.
    """
    findings: list[Finding] = []
    plan_path = os.path.join(deploy_dir, ROTATION_PLAN)
    if not os.path.isfile(plan_path):
        return findings  # this bundle does not use provider rotation
    compose_path = os.path.join(deploy_dir, "docker-compose.yml")
    if not os.path.isfile(compose_path):
        return findings
    compose = load_file(compose_path)
    litellm = (compose.get("services") or {}).get("litellm") or {}
    for volume in litellm.get("volumes") or []:
        text = str(volume)
        if ROTATION_CONFIG in text:
            return findings  # the mount already points at the rotation config
        if "litellm_config.yaml" in text:
            findings.append(Finding(
                "warning", "rotation-mount-mismatch",
                f"{ROTATION_PLAN} exists but docker-compose.yml mounts "
                "litellm_config.yaml; the deployed proxy runs the non-rotation "
                "config. Point the mount at " + ROTATION_CONFIG + " (see "
                "docs/ROTATION.md step 4), or drop the rotation artifacts",
            ))
            return findings
    return findings


def _check_rotation(deploy_dir: str, keys: list, env: dict) -> list[Finding]:
    """Check the rotation plan and the config generated from it.

    Runs only when ``rotation_plan.json`` is present, so a bundle that does not
    use provider rotation is linted exactly as before. When it is present, the
    generated config is linted as a deployable config in its own right *and*
    against the plan, because a plan nobody rendered is a plan nobody deployed.
    """
    findings: list[Finding] = []
    plan_path = os.path.join(deploy_dir, ROTATION_PLAN)
    rot_path = os.path.join(deploy_dir, ROTATION_CONFIG)
    if not os.path.isfile(plan_path):
        return findings  # this bundle does not use provider rotation
    try:
        with open(plan_path, "r", encoding="utf-8") as handle:
            plan = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        findings.append(Finding("error", "rotation-plan-invalid",
                                f"{ROTATION_PLAN} does not parse: {exc}"))
        return findings
    if not isinstance(plan, dict) or not isinstance(plan.get("lanes"), list):
        findings.append(Finding("error", "rotation-plan-invalid",
                                f"{ROTATION_PLAN} has no lanes list"))
        return findings

    if not os.path.isfile(rot_path):
        findings.append(Finding(
            "error", "rotation-config-missing",
            f"{ROTATION_PLAN} exists but {ROTATION_CONFIG} does not; run "
            "`python3 tools/build_rotation.py`",
        ))
        return findings

    policy = plan.get("policy") or {}
    lanes = plan.get("lanes") or []

    # 1. the plan must render, and the committed file must be that render
    try:
        expected = build_rotation.render(plan)
    except build_rotation.PlanError as exc:
        for problem in exc.problems:
            findings.append(Finding("error", "rotation-plan-invalid", problem))
        expected = None
    if expected is not None:
        with open(rot_path, "r", encoding="utf-8") as handle:
            if handle.read() != expected:
                findings.append(Finding(
                    "error", "rotation-config-stale",
                    f"{ROTATION_CONFIG} is not what {ROTATION_PLAN} renders; run "
                    "`python3 tools/build_rotation.py` and review the diff",
                ))

    # 2. the generated config must satisfy the deployable-config rules itself
    rot_config = load_file(rot_path)
    findings += _check_model_slugs(rot_config)
    findings += _check_fallbacks(rot_config)
    findings += _check_rate_limits(rot_config)
    findings += _check_virtual_keys(keys, rot_config, env)
    findings += _check_key_references(rot_config)
    findings += _check_env_references(rot_config, env)

    # 3. plan-level rules and the quota guards that keep a request from
    #    becoming a provider error
    findings += _check_rotation_policy(policy, lanes, rot_config)
    findings += _check_rotation_guards(plan, rot_config)
    return findings


def _check_rotation_guards(plan: dict, rot_config: dict) -> list[Finding]:
    """The limits that turn an API error into a refusal or a retry.

    Every deployment must carry a token budget (an unbudgeted deployment is
    capped only by the provider, which answers 429 and costs the request), the
    declared load per key must fit the plan's ceiling, the retry count must be
    able to reach every key in a pool, and the two settings that prevent common
    provider errors must be on.
    """
    findings: list[Finding] = []
    entries = rot_config.get("model_list") or []
    router = rot_config.get("router_settings") or {}
    settings = rot_config.get("litellm_settings") or {}
    limits = plan.get("limits") or {}

    usage: dict[str, dict] = {}
    sizes: dict[str, int] = {}
    for entry in entries:
        alias = entry.get("model_name") or "?"
        params = entry.get("litellm_params") or {}
        sizes[alias] = sizes.get(alias, 0) + 1
        if params.get("tpm") is None:
            findings.append(Finding(
                "error", "rotation-tpm-unset",
                f"deployment {alias!r} declares no tpm; without a token budget the "
                "provider's 429 is the only limit",
            ))
        api_key = str(params.get("api_key") or "")
        name = api_key[len(ENV_PREFIX):] if api_key.startswith(ENV_PREFIX) else api_key
        bucket = usage.setdefault(name, {"provider": model_provider(params.get("model")),
                                         "rpm": 0, "tpm": 0})
        bucket["rpm"] += _as_int(params.get("rpm"))
        bucket["tpm"] += _as_int(params.get("tpm"))

    for name, bucket in sorted(usage.items()):
        ceiling = limits.get(bucket["provider"]) or {}
        for field, unit in (("rpm", "RPM"), ("tpm", "TPM")):
            declared = ceiling.get(field)
            if isinstance(declared, int) and bucket[field] > declared:
                findings.append(Finding(
                    "error", "rotation-key-limit-exceeded",
                    f"key {name} is asked for {bucket[field]} {unit} across its "
                    f"deployments, above the declared {bucket['provider']} ceiling of "
                    f"{declared} {unit}; the provider would answer 429",
                ))

    biggest = max(sizes.values()) if sizes else 0
    retries = router.get("num_retries")
    if isinstance(retries, int) and retries < biggest:
        findings.append(Finding(
            "warning", "rotation-retries-below-pool",
            f"num_retries is {retries} but the largest key pool is {biggest}; a "
            "rate-limited request cannot reach every key before falling back",
        ))

    if settings.get("drop_params") is not True:
        findings.append(Finding(
            "warning", "rotation-drop-params-off",
            "litellm_settings.drop_params is not true; a parameter one provider does "
            "not support becomes a 400 instead of being dropped",
        ))
    timeout = settings.get("request_timeout")
    if not isinstance(timeout, int) or timeout < 1:
        findings.append(Finding(
            "warning", "rotation-timeout-unset",
            "litellm_settings.request_timeout is unset; a stalled provider hangs the "
            "caller instead of failing fast",
        ))
    return findings


def _check_rotation_policy(policy: dict, lanes: list, rot_config: dict) -> list[Finding]:
    findings: list[Finding] = []

    if (int(policy.get("cooldown_time") or 0) < 1
            or int(policy.get("allowed_fails") or 0) < 1
            or int(policy.get("num_retries") or 0) < 1):
        findings.append(Finding(
            "warning", "rotation-cooldown-unset",
            "the policy needs cooldown_time, allowed_fails and num_retries of at "
            "least 1 each; without all three a failing key is not benched and its "
            "siblings are never tried",
        ))

    for lane in lanes:
        if not isinstance(lane, dict):
            continue
        name = lane.get("model_name") or "?"
        steps = [s for s in (lane.get("steps") or []) if isinstance(s, dict)]
        if len(steps) < 2:
            findings.append(Finding(
                "warning", "rotation-lane-single-step",
                f"lane {name!r} has {len(steps)} step(s); it has no second provider "
                "to rotate to when its only step is cooling down",
            ))
        for index, step in enumerate(steps, 1):
            keys = step.get("keys")
            if not isinstance(keys, list) or not keys:
                findings.append(Finding(
                    "error", "rotation-key-not-env",
                    f"lane {name!r} step {index} declares no keys; give it at least "
                    "one environment-variable name",
                ))
                continue
            for key in keys:
                if isinstance(key, str) and KEY_ENV_RE.fullmatch(key):
                    continue
                if isinstance(key, str) and looks_like_key_material(key):
                    findings.append(Finding(
                        "error", "rotation-key-not-env",
                        f"lane {name!r} step {index} carries what looks like key "
                        "material; a plan may only name environment variables",
                    ))
                else:
                    findings.append(Finding(
                        "error", "rotation-key-not-env",
                        f"lane {name!r} step {index} key {key!r} is not an "
                        "environment variable name",
                    ))

    sources = {source for source, _ in _fallback_pairs(rot_config.get("router_settings") or {})}
    for lane in lanes:
        if not isinstance(lane, dict):
            continue
        name = lane.get("model_name")
        steps = lane.get("steps") or []
        if name and len(steps) >= 2 and name not in sources:
            findings.append(Finding(
                "error", "rotation-lane-uncovered",
                f"lane {name!r} has {len(steps)} steps but no fallback entry; traffic "
                "on it would never reach the second provider",
            ))
    return findings


# --------------------------------------------------------------------------
# entry point
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--deploy", default=DEFAULT_DEPLOY_DIR,
                        help="directory holding the deploy bundle")
    parser.add_argument("--json", action="store_true",
                        help="emit findings as JSON")
    args = parser.parse_args(argv)

    findings = lint(args.deploy)
    if args.json:
        print(json.dumps([f.as_dict() for f in findings], indent=2))
    else:
        for finding in findings:
            print(finding)
        errors = sum(1 for f in findings if f.level == "error")
        warnings = sum(1 for f in findings if f.level == "warning")
        print(f"\n{errors} error(s), {warnings} warning(s)")
    return 1 if any(f.level == "error" for f in findings) else 0


if __name__ == "__main__":
    raise SystemExit(main())
