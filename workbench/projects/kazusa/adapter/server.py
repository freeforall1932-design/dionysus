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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import AdapterConfig
from .llm import AdapterError, BudgetExceeded, ProviderAdapter


class _Handler(BaseHTTPRequestHandler):
    # The adapter is injected onto the class by ``serve``.
    adapter: ProviderAdapter

    # -- routing -----------------------------------------------------------

    def do_GET(self):  # noqa: N802
        path = self.path.rstrip("/") or "/"
        if path in ("/v1/models", "/models"):
            self._send(200, {"object": "list", "data": self._list_models()})
        else:
            self._send(404, {"error": {"message": "not found", "type": "not_found"}})

    def do_POST(self):  # noqa: N802
        path = self.path.rstrip("/") or "/"
        if path not in ("/v1/chat/completions", "/chat/completions"):
            self._send(404, {"error": {"message": "not found", "type": "not_found"}})
            return
        length = int(self.headers.get("Content-Length", "0"))
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            self._send(400, {"error": {"message": "invalid JSON", "type": "bad_request"}})
            return

        session_id = self.headers.get("X-Kazusa-Session")
        try:
            result = self.adapter.complete(
                messages=body.get("messages", []),
                model=body.get("model"),
                session_id=session_id,
                tools=body.get("tools"),
                temperature=body.get("temperature"),
                max_tokens=body.get("max_tokens"),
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
          adapter: ProviderAdapter | None = None):
    """Build the HTTP server (does not block; call ``serve_forever`` on it)."""
    adapter = adapter or ProviderAdapter(config)
    handler = type("KazusaAdapterHandler", (_Handler,), {"adapter": adapter})
    return ThreadingHTTPServer((host, port), handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kazusa provider adapter server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args(argv)
    config = AdapterConfig.from_env()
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
