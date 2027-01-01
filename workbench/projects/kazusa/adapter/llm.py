"""Thin OpenAI-compatible provider adapter for Kazusa.

A local-first client with an explicitly-owned cloud fallback. It sits between
Kazusa's custom-provider layer (which stores an OpenAI-compatible address +
key and calls ``/v1/chat/completions``) and the actual model endpoints, adding
the three things the Kazusa plan asks for and the upstream harness lacks:

1. **Explicit timeouts and output/input token budgets.**
2. **Retry-After-aware retries on 429/503**, with fallback to the owned cloud.
3. **Idempotent retries**: a request is completed on one provider, or retried /
   fell back as a whole — a partially generated tool call is never replayed on
   another credential, because that would duplicate a world mutation.

It is **non-streaming by design**: the full response is returned only after a
provider completes, so there is never a partial payload to replay. That is what
makes the idempotency guarantee hold. Streaming is a deliberate non-goal here;
adding it would re-open the partial-replay problem the plan explicitly forbids.

No credential pooling, account clustering, VPN/IP hopping, or quota/detection
evasion: one local provider and one owned cloud fallback, used only when local
is unavailable or a policy chooses the cloud.

The transport is injectable so the fallback, retry, and budget paths are tested
hermetically with no network.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

from .config import AdapterConfig, Provider


class AdapterError(Exception):
    """A request could not be satisfied (no provider, budget, etc.)."""


class BudgetExceeded(AdapterError):
    """The prompt exceeds the configured input token budget."""


class NoProviderAvailable(AdapterError):
    """No provider could serve the request."""


# A transport performs one POST and returns (status, headers, body). It raises
# only on transport-level failure (timeout, refused, DNS); HTTP error statuses
# are returned so the adapter can inspect them and decide to retry or fall back.
Transport = "callable[[str, dict, dict, float], tuple[int, dict, dict]]"


def _safe_json(raw: bytes | str) -> dict:
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return {}


def default_transport(url: str, body: dict, headers: dict, timeout: float):
    """POST a JSON body with urllib; return (status, headers, body).

    HTTP error statuses (4xx/5xx) are returned, not raised, so the adapter can
    read Retry-After and decide. Transport failures (timeout, refused, DNS)
    raise, which the adapter treats as a failure to retry / fall back from.
    """
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), _safe_json(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), _safe_json(exc.read())
    except urllib.error.URLError as exc:
        raise ConnectionError(f"{url}: {exc.reason}") from exc


def estimate_tokens(text: str) -> int:
    """Shared token estimate: ceil(len(text) / 4), min 1 for non-empty text.

    Matches `estimateTokens` in overlay/src/context/budget.ts. Dependency-free;
    the provider enforces the true count.
    """
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def estimate_request_tokens(messages: list[dict], tools: list | None = None) -> int:
    """Estimate the whole prompt: message content + multimodal parts + tools.

    Keep in sync with `estimateMessagesTokens` in overlay/src/context/budget.ts.
    """
    total = 0
    for m in messages:
        content = m.get("content", "")
        text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
        total += estimate_tokens(text)
    if tools:
        total += estimate_tokens(json.dumps(tools, ensure_ascii=False))
    return total


@dataclass
class _Fallback(Exception):
    """Internal: this provider failed; try the next one."""

    reason: str


class ProviderAdapter:
    """Local-first completions with a sticky, owned cloud fallback."""

    def __init__(
        self,
        config: AdapterConfig,
        transport=None,
        clock=time.monotonic,
        sleep=time.sleep,
        wall_clock=time.time,
    ):
        self.config = config
        self._transport = transport or default_transport
        self._clock = clock
        self._sleep = sleep
        # Wall clock for HTTP-date Retry-After math (epoch seconds). The
        # monotonic `clock` must NOT be used there: epoch - monotonic is
        # ~1.7B seconds, which benches a provider effectively forever.
        self._wall_clock = wall_clock
        # Sessions that have already fallen back to the cloud stay on it.
        self._sticky_cloud: set[str] = set()
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ public

    def complete(
        self,
        messages: list[dict],
        model: str | None = None,
        session_id: str | None = None,
        tools: list | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        prefer_cloud: bool = False,
        thinking: str | None = None,
    ) -> dict:
        """Return an OpenAI-shaped chat-completion response dict.

        Tries the local provider first (or the cloud when a session is sticky or
        ``prefer_cloud`` is set), retrying 429/503 per Retry-After, and falls
        back to the owned cloud when local is unavailable. Raises
        ``BudgetExceeded`` before any call if the prompt is over budget, and
        ``NoProviderAvailable`` if no provider can serve the request.
        """
        cfg = self.config
        self._check_input_budget(messages, tools)

        out_cap = min(max_tokens or cfg.max_output_tokens, cfg.max_output_tokens)
        body: dict = {
            "messages": messages,
            "max_tokens": out_cap,
        }
        if temperature is not None:
            body["temperature"] = temperature
        if tools:
            body["tools"] = tools
        if thinking is not None:
            # DeepSeek thinks by default and rejects a 2nd tool turn unless
            # reasoning is replayed (Kazusa runtime doesn't). Send
            # `thinking: disabled` until reasoning store/replay exists.
            body["thinking"] = thinking

        last_reason = "no provider configured"
        for provider, is_cloud in self._order(session_id, prefer_cloud):
            if provider is None:
                continue
            # Each provider serves its own model: an explicit caller model
            # wins, otherwise use this provider's model (not always the
            # local one, which the cloud endpoint would reject).
            body["model"] = model or provider.model
            try:
                result = self._call_with_retry(provider, body)
            except _Fallback as exc:
                last_reason = exc.reason
                continue
            if is_cloud and session_id:
                # Sticky: once a session has served on the cloud, keep it there.
                with self._lock:
                    self._sticky_cloud.add(session_id)
            return result

        raise NoProviderAvailable(last_reason)

    # ------------------------------------------------------------------- budget

    def _check_input_budget(self, messages: list[dict], tools: list | None = None) -> None:
        if not isinstance(messages, list) or any(not isinstance(m, dict) for m in messages):
            raise AdapterError("messages must be a list of message dicts")
        total = estimate_request_tokens(messages, tools)
        if total > self.config.max_input_tokens:
            raise BudgetExceeded(
                f"prompt estimates {total} tokens, over the "
                f"{self.config.max_input_tokens}-token input budget")

    # ------------------------------------------------------------------- routing

    def _order(self, session_id: str | None, prefer_cloud: bool) -> list[tuple]:
        """Providers to try, most-preferred first."""
        cfg = self.config
        cloud = cfg.cloud if (cfg.cloud and cfg.cloud_fallback_enabled) else None
        with self._lock:
            sticky = session_id is not None and session_id in self._sticky_cloud
        if (cloud is not None and (prefer_cloud or sticky)):
            return [(cloud, True), (cfg.local, False)]
        return [(cfg.local, False), (cloud, True)]

    # -------------------------------------------------------------------- call

    def _call_with_retry(self, provider: Provider, body: dict) -> dict:
        cfg = self.config
        url = provider.base_url.rstrip("/") + "/chat/completions"
        headers = {"Content-Type": "application/json"}
        if provider.key:
            headers["Authorization"] = f"Bearer {provider.key}"

        attempts = cfg.max_retries + 1
        last_status = None
        for attempt in range(attempts):
            try:
                status, resp_headers, resp = self._transport(
                    url, body, headers, cfg.request_timeout)
            except Exception as exc:
                # Transport-level failure (timeout/refused/DNS): the provider is
                # unreachable. Fall back now rather than retrying the same one.
                raise _Fallback(f"{provider.base_url}: {exc}")

            last_status = status
            if 200 <= status < 300:
                # A 200 with no choices (empty/invalid body) is not a
                # success: fall back instead of returning {} to the caller.
                if not isinstance(resp, dict) or not resp.get("choices"):
                    raise _Fallback(
                        f"{provider.base_url}: empty response (no choices)")
                return resp

            if status in (429, 503) and attempt < attempts - 1:
                wait = self._retry_after(resp_headers)
                if wait is None:
                    wait = self._backoff(attempt)
                self._sleep(min(wait, cfg.max_retry_after))
                continue

            # Other 4xx/5xx: do not retry this provider; fall back.
            raise _Fallback(f"{provider.base_url}: HTTP {status}")

        raise _Fallback(
            f"{provider.base_url}: HTTP {last_status} after {attempts} attempts")

    def _retry_after(self, headers: dict) -> float | None:
        """Parse a Retry-After header (seconds or HTTP-date) to seconds."""
        raw = headers.get("Retry-After") or headers.get("retry-after")
        if not raw:
            return None
        text = str(raw).strip()
        try:
            return max(0.0, float(text))
        except ValueError:
            pass
        try:
            when = parsedate_to_datetime(text)
            if when is not None:
                return max(0.0, when.timestamp() - self._wall_clock())
        except (TypeError, ValueError):
            pass
        return None

    def _backoff(self, attempt: int) -> float:
        return float(2 ** attempt)
