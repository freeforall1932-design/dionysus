"""Loopback-only authentication and browser-origin regressions."""
from __future__ import annotations

import http.client
import json
import os
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import web  # noqa: E402


class WebAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = web.create_server("127.0.0.1", 0)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.httpd.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=5)

    def request(self, path="/api/state", headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("GET", path, headers=headers or {})
        response = connection.getresponse()
        body = response.read()
        connection.close()
        return response.status, body

    def test_bearer_token_is_required_when_enabled(self):
        self.httpd.require_auth = True
        self.httpd.api_token = "secret"
        try:
            status, _ = self.request()
            self.assertEqual(status, 401)
            status, body = self.request(headers={"Authorization": "Bearer secret"})
            self.assertEqual(status, 200)
            self.assertIn("version", json.loads(body))
        finally:
            self.httpd.require_auth = False
            self.httpd.api_token = ""

    def test_cross_origin_and_untrusted_host_are_refused(self):
        status, _ = self.request(headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        status, _ = self.request(headers={"Host": "evil.example"})
        self.assertEqual(status, 403)

    def test_non_loopback_factory_requires_token(self):
        with patch.dict(os.environ, {"FOREIGN_DUB_API_TOKEN": ""}):
            with self.assertRaises(ValueError):
                web.create_server("0.0.0.0", 0)

    def test_non_loopback_token_allows_api_access(self):
        with patch.dict(os.environ, {"FOREIGN_DUB_API_TOKEN": "secret"}):
            httpd = web.create_server("0.0.0.0", 0)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            connection = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
            connection.request("GET", "/api/state", headers={"Authorization": "Bearer secret"})
            response = connection.getresponse()
            body = response.read()
            connection.close()
            self.assertEqual(response.status, 200)
            self.assertIn("version", json.loads(body))
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
