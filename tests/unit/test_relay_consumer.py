from __future__ import annotations

import importlib.util
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from fettle.core.contracts import ContractError
from fettle.relay.consumer import generate_local_consumer

try:
    import bittensor as bt
except ImportError:
    bt = None


class ConsumerGenerationTests(unittest.TestCase):
    def test_generation_is_repeatable_and_never_overwrites(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = generate_local_consumer(root / "first")
            second = generate_local_consumer(root / "second")
            self.assertEqual(first["files"], second["files"])
            self.assertFalse(first["credentials_created"])
            self.assertFalse(first["native_discovery"])
            self.assertEqual({p.name for p in (root / "first").iterdir()},
                             {"client.py", "client.ts", "app.py", "requirements.txt", "README.md"})
            with self.assertRaisesRegex(ContractError, "already exists"):
                generate_local_consumer(root / "first")

    def test_generated_client_rejects_nonlocal_endpoints_before_signing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            generate_local_consumer(Path(temp) / "consumer")
            spec = importlib.util.spec_from_file_location("generated_client", Path(temp) / "consumer/client.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            for endpoint in ("https://example.org:443", "http://127.0.0.1:8765/path", "http://user@127.0.0.1:8765"):
                with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                    module._base_url(endpoint)

    @unittest.skipUnless(bt is not None, "requires optional pinned Bittensor SDK")
    def test_generated_python_client_calls_signed_starter_process(self) -> None:
        owner = bt.sp_core.Keypair.create_from_seed(os.urandom(32), crypto_type=1)
        caller = bt.sp_core.Keypair.create_from_seed(os.urandom(32), crypto_type=1)
        other = bt.sp_core.Keypair.create_from_seed(os.urandom(32), crypto_type=1)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "consumer"
            generate_local_consumer(directory)
            spec = importlib.util.spec_from_file_location("generated_client_integration", directory / "client.py")
            client = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(client)
            proc = subprocess.Popen([sys.executable, "-m", "fettle.cli", "starter", "serve", "transform",
                "--owner-hotkey", owner.ss58_address, "--trusted-caller", f"{caller.ss58_address}=sr25519",
                "--allow-caller", caller.ss58_address, "--port", str(port)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                endpoint = f"http://127.0.0.1:{port}"
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        self.fail("starter process exited before becoming ready")
                    try:
                        with urllib.request.urlopen(endpoint + "/health", timeout=1) as response:
                            if json.load(response)["status"] == "ready":
                                break
                    except OSError:
                        time.sleep(0.05)
                else:
                    self.fail("starter process did not become ready")
                response = client.run(endpoint, owner.ss58_address, caller, {"text": "relay works"})
                self.assertEqual(response["output"]["text"], "RELAY WORKS")
                self.assertEqual(response["server_process_id"], proc.pid)
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    client.run(endpoint, owner.ss58_address, other, {"text": "denied"})
                self.assertEqual(denied.exception.code, 401)
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
