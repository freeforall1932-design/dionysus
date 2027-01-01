#!/usr/bin/env python3
"""Free-lane bootstrap probe for Kazusa's default_pool().

Implements rule 1 of Odysseus `docs/FREE_TIER_LLM_POOL.md` and Kazusa
`RUNBOOK.md` §5: never trust a directory-sourced free lane until you have
probed it with a real key. For each provider:

  1. GET  <base_url>/models                    -> confirm the model slug exists
  2. POST <base_url>/chat/completions (1 token) -> record status, latency, and
     observed rate-limit / reset headers

No secrets are ever printed or written: only a boolean `key_present` and the
masked key suffix. Keys are read from `KAZUSA_<PROVIDER_SLUG>_KEY` (e.g.
`KAZUSA_DLNEW_DEEPSEEK_KEY`); the two Cloudflare `{account_id}` entries are
skipped unless `--account-id` is given.

Offline self-test (no network, no keys):
    python3 scripts/free_lane_probe.py --demo

Owner-machine live run (after exporting keys):
    python3 scripts/free_lane_probe.py --only-unverified --out pool-probe.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # workbench/projects/kazusa
sys.path.insert(0, str(ROOT))
from adapter.router import ProviderSpec, default_pool  # noqa: E402

# Transport: (method, url, body, headers, timeout) -> (status, headers, body)
Transport = "callable[[str, str, dict | None, dict, float], tuple[int, dict, dict]]"

INTERESTING_HEADERS = (
    "retry-after", "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests",
    "x-ratelimit-reset-requests", "x-ratelimit-limit-tokens",
    "x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens",
    "x-ratelimit-reset", "resets_at", "resets_in_seconds",
    "anthropic-ratelimit-unified-reset",
)
INTERESTING_BODY = ("resets_at", "resets_in_seconds", "retry_after", "reset")
REDACT = re.compile(r"(sk-[A-Za-z0-9_\-]{6,}|Bearer\s+\S+)", re.IGNORECASE)


def env_var_for(slug: str) -> str:
    """Deterministic env var name for one provider slot."""
    return "KAZUSA_" + re.sub(r"[^A-Z0-9]+", "_", slug.upper()).strip("_") + "_KEY"


def mask_key(key: str | None) -> str | None:
    return f"…{key[-4:]}" if key and len(key) > 4 else None


def _safe_body(body: dict) -> str:
    text = REDACT.sub("[REDACTED]", json.dumps(body, ensure_ascii=False))
    return text[:300]


def default_transport(method: str, url: str, body: dict | None,
                      headers: dict, timeout: float) -> tuple[int, dict, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode(errors="replace")
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            parsed = json.loads(raw) if raw.startswith("{") else {}
            return resp.status, hdrs, parsed
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode(errors="replace")
        hdrs = {k.lower(): v for k, v in exc.headers.items()}
        parsed = json.loads(raw) if raw.startswith("{") else {}
        return exc.code, hdrs, parsed
    except urllib.error.URLError as exc:
        return 0, {}, {"error": str(exc.reason)}


def probe_provider(spec: ProviderSpec, key: str | None,
                   transport: Transport = default_transport,
                   timeout: float = 15.0) -> dict:
    """Probe one provider; returns a JSON-serializable observation record."""
    base = spec.base_url.rstrip("/")
    auth = {"Authorization": f"Bearer {key}"} if key else {}
    if "{account_id}" in base:
        return {
            "provider": spec.name, "model": spec.model, "key_env": env_var_for(spec.name),
            "key_present": bool(key), "key_masked": mask_key(key),
            "catalog_ok": False, "status": None, "latency_ms": None,
            "observed_limits": {}, "ok": False,
            "reason": "unsubstituted {account_id} placeholder; pass --account-id",
        }

    record: dict = {
        "provider": spec.name, "model": spec.model,
        "key_env": env_var_for(spec.name),
        "key_present": bool(key), "key_masked": mask_key(key),
        "catalog_ok": False, "status": None, "latency_ms": None,
        "observed_limits": {}, "ok": False, "reason": "",
    }

    # Step 1: confirm the slug exists in /models (never assume a catalog entry is free).
    try:
        cat_status, _cat_headers, cat_body = transport(
            "GET", base + "/models", None, auth, timeout)
        ids = [m.get("id") for m in (cat_body.get("data") or [])
               if isinstance(m, dict)]
        record["catalog_ok"] = cat_status == 200 and spec.model in ids
        if cat_status == 200 and not record["catalog_ok"]:
            record["catalog_note"] = f"model not in /models ({len(ids)} listed)"
    except Exception as exc:  # noqa: BLE001
        record["catalog_note"] = f"{type(exc).__name__}: {exc}"[:160]

    # Step 2: one cheap completion; capture observed limits without exposing secrets.
    payload = {
        "model": spec.model,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 1,
    }
    started = time.monotonic()
    try:
        status, headers, body = transport(
            "POST", base + "/chat/completions", payload, auth, timeout)
        record["status"] = status
        record["latency_ms"] = round((time.monotonic() - started) * 1000)
        record["observed_limits"] = {
            k: v for k, v in headers.items() if k in INTERESTING_HEADERS
        }
        for k in INTERESTING_BODY:
            if k in body:
                record["observed_limits"][f"body.{k}"] = body[k]
        if 200 <= status < 300 and body.get("choices"):
            record["ok"] = True
            record["reason"] = "ok"
        else:
            record["reason"] = f"HTTP {status}: {_safe_body(body)}"
    except Exception as exc:  # noqa: BLE001
        record["latency_ms"] = round((time.monotonic() - started) * 1000)
        record["reason"] = f"{type(exc).__name__}: {exc}"[:160]
    return record


def demo_transport(method: str, url: str, body: dict | None,
                   headers: dict, timeout: float) -> tuple[int, dict, dict]:
    """Deterministic offline transport for --demo and unit tests."""
    if method == "GET" and url.endswith("/models"):
        return 200, {}, {"data": [{"id": "deepseek-v4.1-flash"}]}
    if "ratelimit" in url:
        return 429, {"retry-after": "60", "x-ratelimit-remaining-requests": "0"}, {
            "error": "rate limited"}
    if "unauth" in url:
        return 401, {}, {"error": "invalid key"}
    return 200, {"x-ratelimit-limit-requests": "20",
                 "x-ratelimit-reset-requests": "60s"}, {
        "choices": [{"message": {"content": "pong"}}]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only-unverified", action="store_true",
                        help="probe only ProviderSpec entries flagged unverified")
    parser.add_argument("--provider", help="probe a single provider by name")
    parser.add_argument("--account-id", help="substitute {account_id} in Cloudflare URLs")
    parser.add_argument("--out", help="write JSON observations to this path")
    parser.add_argument("--demo", action="store_true",
                        help="offline self-test with a fake transport (no keys, no network)")
    args = parser.parse_args(argv)

    providers = list(default_pool().providers)
    if args.only_unverified:
        providers = [p for p in providers if p.unverified]
    if args.provider:
        providers = [p for p in providers if p.name == args.provider]
        if not providers:
            print(f"unknown provider: {args.provider}", file=sys.stderr)
            return 2

    records = []
    for spec in providers:
        actual = ProviderSpec(
            **{**spec.__dict__, "base_url": spec.base_url.replace(
                "{account_id}", args.account_id or "{account_id}")})
        key = "demo-key" if args.demo else os.environ.get(env_var_for(spec.name))
        transport = demo_transport if args.demo else default_transport
        records.append(probe_provider(actual, key, transport))

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(records, indent=2) + "\n")

    for r in records:
        flag = "OK " if r["ok"] else "FAIL"
        print(f"[{flag}] {r['provider']:26s} {r['model']:45s} "
              f"catalog={r['catalog_ok']} status={r['status']} "
              f"latency={r['latency_ms']}ms key={r['key_masked'] or '-'}")
        if r["observed_limits"]:
            print(f"      observed limits: {r['observed_limits']}")
        if r["reason"] and r["reason"] != "ok":
            print(f"      reason: {r['reason']}")

    ok = sum(1 for r in records if r["ok"])
    print(f"\n{ok}/{len(records)} lanes passed. "
          "Probe results are starting points, not entitlements; persist to "
          "lane config before trusting observed limits.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
