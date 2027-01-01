"""Minimal OpenAI-compatible HTTP server for the Kazusa provider adapter.

Kazusa's custom-provider layer stores an OpenAI-compatible address + key and
calls ``/v1/models`` and ``/v1/chat/completions`` directly
(``apps/kazusa/plugins/kazusa/src/providers/custom.ts``). Point a custom
provider's address at this server and Kazusa sees a normal OpenAI-compatible
endpoint; the server forwards to the local provider, with the owned cloud
fallback, and returns OpenAI-shaped responses.

    python3 -m workbench.projects.kazusa.adapter.server --port 8787

Binds to loopback by default. It is a thin façade over ``ProviderAdapter`` and
makes no decisions beyond routing the request body through.
"""

from __future__ import annotations

import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import AdapterConfig
from .llm import AdapterError, BudgetExceeded, ProviderAdapter

# Reject bodies larger than this (5 MB) so a single request cannot exhaust
# memory. Kazusa prompts are bounded by the input token budget anyway.
MAX_BODY_BYTES = 5_000_000


class _Handler(BaseHTTPRequestHandler):
    # The adapter is injected onto the class by ``serve``.
    adapter: ProviderAdapter
    # Optional bearer token; when set, every request must present it.
    # Read from KAZUSA_ADAPTER_TOKEN at serve() time. Empty/None = no auth
    # (loopback-only use). Never bind 0.0.0.0 without a token: the server
    # forwards with your cloud key.
    auth_token: str | None = None

    # -- routing -----------------------------------------------------------

    def _authorized(self) -> bool:
        token = getattr(self, "auth_token", None)
        if not token:
            return True
        auth = self.headers.get("Authorization", "")
        return auth == f"Bearer {token}"

    def do_GET(self):  # noqa: N802
        if not self._authorized():
            self._send(401, {"error": {"message": "unauthorized", "type": "auth_error"}})
            return
        path = self.path.rstrip("/") or "/"
        if path in ("/v1/models", "/models"):
            self._send(200, {"object": "list", "data": self._list_models()})
        else:
            self._send(404, {"error": {"message": "not found", "type": "not_found"}})

    def do_POST(self):  # noqa: N802
        if not self._authorized():
            self._send(401, {"error": {"message": "unauthorized", "type": "auth_error"}})
            return
        path = self.path.rstrip("/") or "/"
        if path not in ("/v1/chat/completions", "/chat/completions"):
            self._send(404, {"error": {"message": "not found", "type": "not_found"}})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send(400, {"error": {"message": "invalid Content-Length", "type": "bad_request"}})
            return
        if length < 0 or length > MAX_BODY_BYTES:
            self._send(413, {"error": {"message": "request too large", "type": "bad_request"}})
            return
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            self._send(400, {"error": {"message": "invalid JSON", "type": "bad_request"}})
            return
        if not isinstance(body, dict):
            self._send(400, {"error": {"message": "body must be a JSON object", "type": "bad_request"}})
            return
        messages = body.get("messages", [])
        if not isinstance(messages, list) or any(not isinstance(m, dict) for m in messages):
            self._send(400, {"error": {"message": "messages must be a list of objects", "type": "bad_request"}})
            return

        session_id = self.headers.get("X-Kazusa-Session")
        try:
            result = self.adapter.complete(
                messages=messages,
                model=body.get("model"),
                session_id=session_id,
                tools=body.get("tools"),
                temperature=body.get("temperature"),
                max_tokens=body.get("max_tokens"),
                thinking=body.get("thinking"),
            )
            self._send(200, result)
        except BudgetExceeded as exc:
            self._send(400, {"error": {"message": str(exc), "type": "budget_exceeded"}})
        except AdapterError as exc:
            self._send(502, {"error": {"message": str(exc), "type": "adapter_error"}})

    # -- helpers -----------------------------------------------------------

    def _list_models(self):
        cfg = self.adapter.config
        models = [{"id": cfg.local.model, "object": "model"}]
        if cfg.cloud:
            models.append({"id": cfg.cloud.model, "object": "model"})
        return models

    def _send(self, status: int, payload: dict):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):  # silence default stderr logging
        pass


def serve(config: AdapterConfig, host: str = "127.0.0.1", port: int = 8787,
          adapter: ProviderAdapter | None = None,
          auth_token: str | None = None):
    """Build the HTTP server (does not block; call ``serve_forever`` on it).

    ``auth_token`` defaults to ``KAZUSA_ADAPTER_TOKEN`` from the environment.
    When set, every request must send ``Authorization: Bearer <token>``.
    """
    adapter = adapter or ProviderAdapter(config)
    token = auth_token if auth_token is not None else os.environ.get("KAZUSA_ADAPTER_TOKEN") or None
    handler = type("KazusaAdapterHandler", (_Handler,), {"adapter": adapter, "auth_token": token})
    return ThreadingHTTPServer((host, port), handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kazusa provider adapter server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args(argv)
    config = AdapterConfig.from_env()
    if args.host not in ("127.0.0.1", "localhost", "::1") and not os.environ.get("KAZUSA_ADAPTER_TOKEN"):
        print("WARNING: binding to a non-loopback host without KAZUSA_ADAPTER_TOKEN; "
              "anyone who can reach this port can use your provider keys.")
    httpd = serve(config, args.host, args.port)
    print(f"kazusa provider adapter on http://{args.host}:{args.port}/v1")
    print(f"  local: {config.local.base_url} ({config.local.model})")
    if config.cloud:
        print(f"  cloud fallback: {config.cloud.base_url} ({config.cloud.model})")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
