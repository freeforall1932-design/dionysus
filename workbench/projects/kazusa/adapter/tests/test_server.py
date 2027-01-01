"""HTTP-layer tests for the Kazusa provider adapter server.

Starts the server on an ephemeral port with a fake-transport adapter and
exercises the two OpenAI-compatible routes Kazusa's custom-provider layer
calls: ``/v1/models`` and ``/v1/chat/completions``.
"""

import http.client
import json
import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from adapter.config import AdapterConfig, Provider  # noqa: E402
from adapter.llm import ProviderAdapter  # noqa: E402
from adapter.server import serve  # noqa: E402

LOCAL = Provider(base_url="http://local:11434/v1", key="local-key", model="local-model")
CLOUD = Provider(base_url="https://cloud.example/v1", key="cloud-key", model="cloud-model")


def ok(text="served"):
    return 200, {}, {"choices": [{"message": {"content": text}}]}


class FakeTransport:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def __call__(self, url, body, headers, timeout):
        self.calls.append(url)
        item = self.script.pop(0) if self.script else ok()
        if isinstance(item, Exception):
            raise item
        return item


class TestServer(unittest.TestCase):
    def _serve(self, script):
        config = AdapterConfig(local=LOCAL, cloud=CLOUD)
        adapter = ProviderAdapter(config, transport=FakeTransport(script),
                                  sleep=lambda _: None)
        httpd = serve(config, host="127.0.0.1", port=0, adapter=adapter)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.shutdown)
        return port

    def _post(self, port, path, payload, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("POST", path, body=json.dumps(payload),
                         headers=headers or {"Content-Type": "application/json"})
            resp = conn.getresponse()
            return resp.status, json.loads(resp.read() or b"{}")
        finally:
            conn.close()

    def _get(self, port, path):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            return resp.status, json.loads(resp.read() or b"{}")
        finally:
            conn.close()

    def test_models_route_lists_local_and_cloud(self):
        port = self._serve([])
        status, body = self._get(port, "/v1/models")
        self.assertEqual(status, 200)
        ids = {m["id"] for m in body["data"]}
        self.assertEqual(ids, {"local-model", "cloud-model"})

    def test_chat_completions_route_forwards_to_local(self):
        port = self._serve([ok("hello from adapter")])
        status, body = self._post(
            port, "/v1/chat/completions",
            {"model": "local-model", "messages": [{"role": "user", "content": "hi"}]})
        self.assertEqual(status, 200)
        self.assertEqual(body["choices"][0]["message"]["content"],
                         "hello from adapter")

    def test_budget_exceeded_returns_400(self):
        port = self._serve([])
        big = "x" * 40000  # ~10000 estimated tokens, over the 8192 default
        status, body = self._post(
            port, "/v1/chat/completions",
            {"messages": [{"role": "user", "content": big}]})
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["type"], "budget_exceeded")

    def test_no_provider_returns_502(self):
        port = self._serve([ConnectionError("local down"),
                            ConnectionError("cloud down")])
        status, body = self._post(
            port, "/v1/chat/completions",
            {"messages": [{"role": "user", "content": "hi"}]})
        self.assertEqual(status, 502)
        self.assertEqual(body["error"]["type"], "adapter_error")

    def test_unknown_path_returns_404(self):
        port = self._serve([])
        status, _ = self._get(port, "/v1/nope")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
