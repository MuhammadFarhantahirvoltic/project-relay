"""Run from the project root with python -m unittest discover -s tests."""
import io
import json
import tempfile
import unittest
import urllib.error
from http.client import IncompleteRead
from pathlib import Path
from unittest.mock import patch

from examples.harness_adapter import Relay, RelayError


class AdapterTests(unittest.TestCase):
    def setUp(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "identity.json"
            path.write_text(json.dumps({
                "protocolVersion": "1.0", "token": "fixture",
                "project": "\u0141\u00c1",
            }, ensure_ascii=False), encoding="utf-8-sig")
            self.relay = Relay(str(path))

    def test_utf8_identity_and_response(self):
        with patch.object(self.relay._http, "open", return_value=io.BytesIO(b'{"ok":true}')):
            self.assertEqual(self.relay.call("relay_status", {}), {"ok": True})

    def test_transport_failures_are_not_retried(self):
        for failure in (urllib.error.URLError("offline"), TimeoutError(),
                        ConnectionResetError(), IncompleteRead(b"partial")):
            with self.subTest(failure=failure), patch.object(
                self.relay._http, "open", side_effect=failure
            ) as request:
                with self.assertRaisesRegex(RelayError, "Check"):
                    self.relay.call("relay_send", {})
                request.assert_called_once()

    def test_invalid_response(self):
        with patch.object(self.relay._http, "open", return_value=io.BytesIO(b"{")):
            with self.assertRaisesRegex(RelayError, "JSON"):
                self.relay.tool_definitions()

    def test_http_errors(self):
        for body, expected in [(b'{"error":{"code":"BUSY","message":"wait"}}', "BUSY: wait"),
                               (b"not json", "Relay HTTP error 503")]:
            stream = io.BytesIO(body)
            failure = urllib.error.HTTPError("http://localhost", 503, "", {}, stream)
            with patch.object(self.relay._http, "open", side_effect=failure):
                with self.assertRaisesRegex(RelayError, expected):
                    self.relay.call("relay_status", {})
                self.assertTrue(stream.closed)

    def test_bad_arguments_remain_caller_errors(self):
        with self.assertRaises(ValueError):
            self.relay.call("relay_status", "[1]")
