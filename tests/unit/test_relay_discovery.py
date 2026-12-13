from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fettle.core.contracts import ContractError, NetworkIdentity, NetworkMode
from fettle.relay.discovery import _numeric_loopback_url, inspect_local_service, list_local_services


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/")
            self.end_headers()
            return
        if self.path == "/large":
            raw = b"x" * 65_537
        elif self.path == "/duplicate":
            raw = b'{"publishers":[],"publishers":[]}'
        elif self.path == "/overflow":
            raw = b'{"value":1e9999}'
        elif self.path == "/invalid-publisher":
            raw = json.dumps({"publishers": [{"netuid": 3, "hotkey": "5publisher"}], "services": []}).encode()
        elif self.path == "/external-spec":
            raw = json.dumps({"publishers": [{"netuid": 2, "hotkey": "5publisher"}],
                              "services": [{"type": "openapi", "endpoint": "http://169.254.169.254/meta"}]}).encode()
        elif self.path == "/spec":
            raw = json.dumps({"openapi": "3.1.0", "paths": {"/task": {"post": {"operationId": "task"}}}}).encode()
        else:
            raw = json.dumps({"publishers": [{"netuid": 2, "hotkey": "5publisher"}], "services": [
                {"type": "openapi", "endpoint": f"http://127.0.0.1:{self.server.server_port}/spec"}
            ]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.genesis = "0x" + "a" * 64
        self.manifest = SimpleNamespace(network=NetworkIdentity(NetworkMode.LOCAL, self.genesis, "ws://127.0.0.1:9944"))
        self.facts = {"endpoint": "ws://127.0.0.1:9944", "genesis_hash": self.genesis,
                      "finalized_block": 123, "finalized_hash": "0x" + "b" * 64}

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def discover(self, url, inspect=True, facts=None):
        class Client:
            closed = False
            def at(self, *, block):
                assert block == 123
                return SimpleNamespace(subnets=SimpleNamespace(services=lambda netuid: {
                    "5publisher": {"url": url, "owner": True}
                }))
            def close(self):
                self.closed = True
        client = Client()
        with patch("fettle.relay.discovery._project_manifest", return_value=(self.manifest, b"{}", "sha256:manifest")), \
             patch("fettle.relay.discovery._client", return_value=client), \
             patch("fettle.relay.discovery._facts", return_value=facts or self.facts):
            try:
                return inspect_local_service(Path("."), 2, "5publisher") if inspect else list_local_services(Path("."), 2)
            finally:
                self.assertTrue(client.closed)

    def test_chain_record_binds_document_and_schema_with_provenance(self):
        result = self.discover(self.url + "/document")
        self.assertEqual(result["finalized_block"], 123)
        self.assertEqual(result["publisher_hotkey"], "5publisher")
        self.assertEqual(result["openapi"][0]["document"]["paths"]["/task"]["post"]["operationId"], "task")
        self.assertRegex(result["document_sha256"], r"^sha256:[0-9a-f]{64}$")
        self.assertEqual(result["document_provenance"], "fetched-untrusted-publisher-claim")
        self.assertFalse(result["operation_tested"])
        self.assertFalse(result["chain_write"])

    def test_external_and_credential_urls_are_blocked_without_echo(self):
        for url in ("http://localhost:80/document", "http://169.254.169.254/latest/meta-data", "http://user:secret@127.0.0.1:1/doc", "file:///tmp/x", "http://127.0.0.1:80/x?secret=a", "http://127.0.0.1:80/x#", "http://[::1%25lo]:80/doc"):
            with self.subTest(url=url):
                with self.assertRaises(ContractError):
                    _numeric_loopback_url(url)
                record = self.discover(url, inspect=False)["services"][0]
                self.assertIsNone(record["document_url"])
                self.assertEqual(record["document_fetch_status"], "blocked-unsupported-url")

    def test_redirect_oversize_duplicate_and_publisher_mismatch_fail_closed(self):
        for path in ("/redirect", "/large", "/duplicate", "/overflow", "/invalid-publisher", "/external-spec"):
            with self.subTest(path=path), self.assertRaises(ContractError):
                self.discover(self.url + path)

    def test_genesis_mismatch_blocks_before_catalog_access(self):
        with self.assertRaisesRegex(ContractError, "genesis changed"):
            self.discover(self.url + "/document", facts={**self.facts, "genesis_hash": "0x" + "c" * 64})


if __name__ == "__main__":
    unittest.main()
