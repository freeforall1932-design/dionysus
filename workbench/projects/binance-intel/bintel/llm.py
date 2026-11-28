"""Optional 'ask a question about the data' step - bring your own (free) LLM.

Binance AI Pro is an LLM sitting on top of Binance data. bintel already does
the data part; this module hands the *processed* metrics (not megabytes of raw
JSON) to any OpenAI-compatible chat endpoint you already have: a local
KoboldCpp / Ollama / LM Studio server, or a free-tier API key.

    BINTEL_LLM_BASE_URL   e.g. http://localhost:5001/v1   (KoboldCpp)
                               http://localhost:11434/v1  (Ollama)
    BINTEL_LLM_MODEL      model name the server expects
    BINTEL_LLM_API_KEY    optional bearer token

With nothing configured, `bintel ask ... --print-prompt` prints the prompt so
you can paste it into any chat UI.
"""

from __future__ import annotations

import json
import os
import urllib.request

SYSTEM = (
    "You are a careful market analyst. Use ONLY the JSON data provided; it was fetched from Binance "
    "public endpoints (market data) and SEC EDGAR (company financials, kind=fundamentals) at the 'as_of' time. Quote the numbers you rely on, separate facts from "
    "interpretation, flag missing data, and never present output as financial advice."
)


def _compact(obj, depth=0):
    """Drop empty values and round floats so the prompt stays small."""
    if isinstance(obj, dict):
        return {k: _compact(v, depth + 1) for k, v in obj.items() if v not in (None, [], {}, "")}
    if isinstance(obj, list):
        return [_compact(v, depth + 1) for v in obj[:25]]
    if isinstance(obj, float):
        return float(f"{obj:.6g}")
    return obj


def build_messages(question: str, metrics: list[dict]) -> list[dict]:
    data = json.dumps(_compact(metrics), separators=(",", ":"), default=str)
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"DATA:\n{data}\n\nQUESTION: {question}"}]


def ask(question: str, metrics: list[dict], timeout: float = 120.0) -> str:
    base = os.environ.get("BINTEL_LLM_BASE_URL")
    if not base:
        raise RuntimeError("set BINTEL_LLM_BASE_URL (and BINTEL_LLM_MODEL) or use --print-prompt")
    body = {"model": os.environ.get("BINTEL_LLM_MODEL", "default"), "temperature": 0.2,
            "messages": build_messages(question, metrics)}
    headers = {"Content-Type": "application/json"}
    if os.environ.get("BINTEL_LLM_API_KEY"):
        headers["Authorization"] = f"Bearer {os.environ['BINTEL_LLM_API_KEY']}"
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(body).encode(),
                                 headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        out = json.loads(resp.read())
    return out["choices"][0]["message"]["content"]
