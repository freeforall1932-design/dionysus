"""Tiny stdlib HTTP client for the endpoint registry.

* no third-party dependencies (urllib only)
* per-host pacing + retry with backoff on 418/429/5xx/network errors
* unwraps the ``{"code":"000000","data":...}`` envelope of bapi endpoints
* optionally saves every raw response to disk (RawStore) before processing
* the transport is injectable, so tests run fully offline
"""

from __future__ import annotations

import hashlib
import json
import os
import string
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from . import endpoints as ep

# transport(method, url, headers, body) -> (status, body_bytes, response_headers)
Transport = Callable[[str, str, dict, "bytes | None"], "tuple[int, bytes, dict]"]


class BintelError(Exception):
    pass


class HttpError(BintelError):
    def __init__(self, status: int, url: str, body: str):
        super().__init__(f"HTTP {status} for {url}: {body[:300]}")
        self.status, self.url, self.body = status, url, body


class ApiError(BintelError):
    def __init__(self, code: str, message: str, url: str):
        super().__init__(f"API code {code} for {url}: {message}")
        self.code, self.url = code, url


def urllib_transport(timeout: float = 15.0) -> Transport:
    def _send(method: str, url: str, headers: dict, body: bytes | None):
        req = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read(), dict(resp.headers)
        except urllib.error.HTTPError as err:
            return err.code, err.read() or b"", dict(err.headers or {})
    return _send


class RawStore:
    """Writes every raw payload without replacing an earlier snapshot.

    The timestamp includes microseconds and the final ``open('x')`` also handles
    two writers with the same clock value or separate processes.
    """

    def __init__(self, root: str | os.PathLike):
        self.root = Path(root)

    def save(self, name: str, url: str, params: dict, payload) -> Path:
        now = datetime.now(timezone.utc)
        digest = hashlib.sha1(json.dumps(params, sort_keys=True, default=str).encode()).hexdigest()[:8]
        folder = self.root / "raw" / now.strftime("%Y-%m-%d")
        folder.mkdir(parents=True, exist_ok=True)
        base = folder / f"{now.strftime('%H%M%S_%f')}_{name.replace('.', '-')}_{digest}.json"
        doc = {"endpoint": name, "url": url, "params": params, "fetched_at": now.isoformat(), "payload": payload}
        path = base
        suffix = 1
        while True:
            try:
                with path.open("x", encoding="utf-8") as fh:
                    json.dump(doc, fh, indent=1, default=str)
                return path
            except FileExistsError:
                suffix += 1
                path = folder / f"{base.stem}_{suffix}{base.suffix}"


def _qs_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (list, tuple)):
        # Binance expects symbols=["BTCUSDT","ETHUSDT"] (compact JSON array)
        return json.dumps(list(v), separators=(",", ":"))
    return str(v)


class Client:
    def __init__(self, transport: Transport | None = None, *, store: RawStore | None = None,
                 api_key: str | None = None, retries: int = 2, backoff: float = 1.0,
                 min_interval: float = 0.15, sleep: Callable[[float], None] = time.sleep,
                 cache_dir: str | os.PathLike | None = None,
                 host_down_cooldown: float = 60.0, clock: Callable[[], float] = time.monotonic):
        self.transport = transport or urllib_transport()
        self.store = store
        self.api_key = api_key if api_key is not None else os.environ.get("BINANCE_API_KEY")
        self.retries, self.backoff, self.min_interval = retries, backoff, min_interval
        self._sleep = sleep
        self._last_call: dict[str, float] = {}
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self._clock = clock
        self.host_down_cooldown = max(0.0, float(host_down_cooldown))
        # host key -> (retry-after monotonic timestamp, last network error).
        # This is a temporary circuit breaker, not a permanent host disable.
        self._host_down: dict[str, tuple[float, str]] = {}
        self.calls: list[str] = []  # names of endpoints called (handy for tests / debugging)

    # ------------------------------------------------------------------ build
    def build(self, name: str, params: dict | None = None) -> tuple[ep.Endpoint, str, dict, bytes | None, dict]:
        e = ep.get(name)
        p = {**e.defaults, **{k: v for k, v in (params or {}).items() if v is not None}}
        if name == "token.kline":  # unified interface -> upstream names
            if "chainId" in p:
                cid = str(p.pop("chainId"))
                if cid not in ep.CHAIN_ID_TO_PLATFORM:
                    raise BintelError(f"token.kline: unsupported chainId {cid!r}")
                p.setdefault("platform", ep.CHAIN_ID_TO_PLATFORM[cid])
            if "contractAddress" in p:
                p.setdefault("address", p.pop("contractAddress"))
        if name == "token.audit":
            if "chainId" in p and "binanceChainId" not in p:
                p["binanceChainId"] = str(p.pop("chainId"))
            p.setdefault("requestId", str(uuid.uuid4()))
        if "cik" in p:  # SEC wants 10-digit zero-padded CIKs
            p["cik"] = str(p["cik"]).strip().upper().removeprefix("CIK").zfill(10)
        missing = [k for k in e.required if k not in p]
        if missing:
            raise BintelError(f"{name}: missing required parameter(s): {', '.join(missing)}")
        path_keys = [f for _, f, _, _ in string.Formatter().parse(e.path) if f]
        path = e.path.format(**{k: urllib.parse.quote(str(p[k]), safe="") for k in path_keys})
        query = {k: v for k, v in p.items() if k not in path_keys}
        headers = {"Accept": "application/json", "User-Agent": "bintel/0.1", **e.headers}
        if e.host.startswith("sec"):
            headers["User-Agent"] = os.environ.get("BINTEL_SEC_USER_AGENT") or "bintel/0.1 research tool (set BINTEL_SEC_USER_AGENT)"
        if e.auth == "apikey":
            if not self.api_key:
                raise BintelError(f"{name} needs BINANCE_API_KEY (a read-only key is enough; no secret/signature used)")
            headers["X-MBX-APIKEY"] = self.api_key
        url = ep.host_url(e.host) + path
        body = None
        if e.method == "GET":
            if query:
                url += "?" + urllib.parse.urlencode({k: _qs_value(v) for k, v in query.items()})
        else:
            headers["Content-Type"] = "application/json"
            body = json.dumps(query).encode()
        return e, url, headers, body, p

    # ------------------------------------------------------------------- call
    def _cache_path(self, e: ep.Endpoint, url: str) -> Path | None:
        if not (self.cache_dir and e.cache_ttl):
            return None
        return self.cache_dir / f"{e.name.replace('.', '-')}_{hashlib.sha1(url.encode()).hexdigest()[:12]}.json"

    def call(self, name: str, **params):
        e, url, headers, body, p = self.build(name, params)
        cpath = self._cache_path(e, url)
        if cpath and cpath.exists() and time.time() - cpath.stat().st_mtime < e.cache_ttl:
            self.calls.append(name + " (cache)")
            return json.loads(cpath.read_text(encoding="utf-8"))
        host = e.host
        down = self._host_down.get(host)
        if down is not None:
            retry_at, reason = down
            remaining = retry_at - self._clock()
            if remaining > 0:
                raise BintelError(
                    f"skipped {name}: host {ep.host_url(host)} unreachable earlier "
                    f"({reason}; retry in {remaining:.1f}s)"
                )
            # Cooldown expired: allow one real request as a recovery probe.
            del self._host_down[host]
        attempt = 0
        while True:
            wait = self.min_interval - (self._clock() - self._last_call.get(host, 0.0))
            if wait > 0:
                self._sleep(wait)
            self._last_call[host] = self._clock()
            try:
                status, raw, resp_headers = self.transport(e.method, url, headers, body)
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as err:
                if attempt >= self.retries:
                    self._host_down[host] = (self._clock() + self.host_down_cooldown, str(err)[:120])
                    raise BintelError(f"network error for {url}: {err}") from err
                attempt += 1
                self._sleep(self.backoff * attempt)
                continue
            # Any HTTP response proves that the host is reachable, even when the
            # response itself is an HTTP error or a retryable 503.
            self._host_down.pop(host, None)
            if status in (418, 429) or status >= 500:
                if attempt >= self.retries:
                    raise HttpError(status, url, raw.decode("utf-8", "replace"))
                attempt += 1
                retry_after = (resp_headers or {}).get("Retry-After")
                self._sleep(float(retry_after) if retry_after and str(retry_after).isdigit() else self.backoff * 2 ** attempt)
                continue
            text = raw.decode("utf-8", "replace")
            if status >= 400:
                raise HttpError(status, url, text)
            break
        try:
            payload = json.loads(text) if text else None
        except json.JSONDecodeError as err:
            raise BintelError(f"non-JSON response from {url}: {text[:200]}") from err
        self.calls.append(name)
        if self.store is not None:
            self.store.save(name, url, p, payload)
        if cpath:
            cpath.parent.mkdir(parents=True, exist_ok=True)
            cpath.write_text(json.dumps(payload), encoding="utf-8")
        if e.envelope == "bapi" and isinstance(payload, dict) and "code" in payload:
            code = str(payload.get("code"))
            if code not in ("000000", "0", "200"):
                raise ApiError(code, str(payload.get("message") or payload.get("msg")), url)
            return payload.get("data")
        return payload

    def try_call(self, name: str, errors: dict, **params):
        """Like call(), but records the failure under errors[name] and returns None."""
        try:
            return self.call(name, **params)
        except BintelError as err:
            errors[name] = str(err)
            return None
