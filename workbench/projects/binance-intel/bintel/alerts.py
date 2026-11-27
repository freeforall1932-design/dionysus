"""Monitoring + alerts (the 'market monitoring / subscription alerts' workflow).

A rule looks at one metric of one watchlist snapshot:

    {"symbol": "BTCUSDT", "metric": "derivatives.funding_rate_pct", "op": ">", "value": 0.05}

``metric`` is a dotted path into the snapshot's metrics (see `bintel crypto
BTCUSDT --json` for every available path). Rules fire on the transition from
false to true, so a condition that stays true does not spam you.
"""

from __future__ import annotations

import json
import operator
import os
import urllib.request
from datetime import datetime, timezone

OPS = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le,
       "==": operator.eq, "!=": operator.ne}


def lookup(metrics: dict, path: str):
    cur = metrics
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def evaluate(rule: dict, metrics: dict) -> tuple[bool, object]:
    val = lookup(metrics, rule["metric"])
    if val is None:
        return False, None
    op = OPS.get(rule.get("op", ">"))
    if op is None:
        raise ValueError(f"bad op in rule {rule}")
    try:
        return bool(op(val, rule["value"])), val
    except TypeError:
        return False, val


class AlertEngine:
    def __init__(self, rules: list[dict], notifiers=None):
        self.rules = rules
        self.state: dict[int, bool] = {}
        self.notifiers = notifiers if notifiers is not None else default_notifiers()

    def check(self, snapshots: dict[str, dict]) -> list[str]:
        """snapshots: symbol -> metrics. Returns messages fired this round."""
        fired = []
        for i, rule in enumerate(self.rules):
            metrics = snapshots.get(rule["symbol"].upper())
            if metrics is None:
                continue
            hit, val = evaluate(rule, metrics)
            if hit and not self.state.get(i):
                name = rule.get("name") or f"{rule['symbol']} {rule['metric']} {rule.get('op', '>')} {rule['value']}"
                msg = f"[bintel] {name} - now {val:.6g}" if isinstance(val, (int, float)) else f"[bintel] {name} - now {val}"
                fired.append(msg)
                for n in self.notifiers:
                    try:
                        n(msg)
                    except Exception as err:  # a broken notifier must not stop monitoring
                        print(f"notifier failed: {err}")
            self.state[i] = hit
        return fired


def _post_json(url: str, payload: dict) -> None:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=10).close()


def default_notifiers():
    out = [lambda m: print(f"{datetime.now(timezone.utc):%H:%M:%S} ALERT {m}", flush=True)]
    token, chat = os.environ.get("BINTEL_TELEGRAM_TOKEN"), os.environ.get("BINTEL_TELEGRAM_CHAT_ID")
    if token and chat:
        out.append(lambda m: _post_json(f"https://api.telegram.org/bot{token}/sendMessage", {"chat_id": chat, "text": m}))
    hook = os.environ.get("BINTEL_WEBHOOK_URL")  # Discord / Slack / ntfy-style JSON webhook
    if hook:
        out.append(lambda m: _post_json(hook, {"content": m, "text": m}))
    return out
