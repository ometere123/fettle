from __future__ import annotations

import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fettle.core.contracts import ContractError
from fettle.relay.consumer import generate_local_consumer

try:
    import bittensor as bt
except ImportError:
    bt = None


class ConsumerGenerationTests(unittest.TestCase):
    def test_typescript_response_limit_stops_oversized_response(self) -> None:
        node = shutil.which("node")
        if node is None:
            self.skipTest("Node is unavailable")
        version = subprocess.run([node, "--version"], capture_output=True, text=True, check=True)
        if int(version.stdout.lstrip("v").split(".", 1)[0]) < 23:
            self.skipTest("TypeScript execution requires Node 23 or newer")

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"x" * 65537)

            def log_message(self, *_args: object) -> None:
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as temp:
                directory = Path(temp) / "consumer"
                generate_local_consumer(directory)
                script = '''
import {run} from './client.ts';
try { await run(process.env.FETTLE_TEST_ENDPOINT, 'receiver', {}, async () => ({})); process.exit(1); }
catch (error) { if (!String(error).includes('response exceeds 65536 bytes')) throw error; }
'''
                env = {**os.environ, "FETTLE_TEST_ENDPOINT": f"http://127.0.0.1:{server.server_port}"}
                result = subprocess.run([node, "--experimental-strip-types", "--input-type=module", "-e", script],
                                        cwd=directory, env=env, capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()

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
            for endpoint in ("https://example.org:443", "http://127.0.0.1:8765/path", "http://user@127.0.0.1:8765", "http://localhost:8765"):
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
                node_path = shutil.which("node")
                node_major = 0
                if node_path:
                    version = subprocess.run([node_path, "--version"], capture_output=True, text=True, check=True)
                    node_major = int(version.stdout.lstrip("v").split(".", 1)[0])
                with self.subTest(runtime="typescript-node"):
                    if node_major < 23:
                        self.skipTest("TypeScript execution requires Node 23 or newer")
                    body = b'{"text":"typescript works"}'
                    headers = bt.http_auth.sign(caller, method="POST", path="/v1/run", body=body,
                                                receiver_ss58=owner.ss58_address)
                    script = '''
import {run} from './client.ts';
const headers = JSON.parse(process.env.FETTLE_TEST_HEADERS);
const result = await run(process.env.FETTLE_TEST_ENDPOINT, process.env.FETTLE_TEST_RECEIVER,
                         {text: 'typescript works'}, async () => headers);
process.stdout.write(JSON.stringify(result));
'''
                    env = {**os.environ, "FETTLE_TEST_HEADERS": json.dumps(headers),
                           "FETTLE_TEST_ENDPOINT": endpoint, "FETTLE_TEST_RECEIVER": owner.ss58_address}
                    node = subprocess.run(["node", "--experimental-strip-types", "--input-type=module", "-e", script],
                                          cwd=directory, env=env, capture_output=True, text=True, timeout=10)
                    self.assertEqual(node.returncode, 0, node.stderr)
                    ts_response = json.loads(node.stdout)
                    self.assertEqual(ts_response["output"]["text"], "TYPESCRIPT WORKS")
                    self.assertEqual(ts_response["server_process_id"], proc.pid)
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
