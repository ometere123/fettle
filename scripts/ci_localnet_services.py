"""Same-chain signed miner task and native service integration for disposable CI.

Called from ci-localnet-bootstrap while its temporary wallets and chain are alive.
All processes bind loopback; the sole chain mutation is an owner SetService.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

import bittensor as bt
from fettle.core.contracts import canonical_json
from fettle.evaluation import evaluate_exact_json
from fettle.network import _genesis_hash
from fettle.network import bind_local_project
from fettle.relay.discovery import inspect_local_service
from fettle.workspace import initialize_project

ROOT = Path(__file__).resolve().parents[1]
GENESIS = "0xd8e07f1f2e7d154389b305d62cce0021491fbc2235614a6c81d282d6418ffa77"
ENDPOINT = "ws://127.0.0.1:9944"
ALICE = "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY"
SERVICE_URL = "http://127.0.0.1:8765/services.json"


def _fetch(url: str, *, body: bytes | None = None, headers: dict[str, str] | None = None) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, headers=headers or {}, method="POST" if body is not None else "GET")
    # Disable proxy environment variables for loopback requests.
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=3) as response:
        payload = response.read(65_537)
        if len(payload) > 65_536:
            raise RuntimeError("local service response exceeded limit")
        return response.status, payload


@contextmanager
def _process(command: list[str], health_url: str) -> Iterator[subprocess.Popen[Any]]:
    # No environment credentials are passed to the child. Preserve Python's
    # actual import paths so locally installed SDKs remain available.
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": tempfile.gettempdir(),
           "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1",
           "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    if os.environ.get("LD_LIBRARY_PATH"):
        env["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH"]
    process = subprocess.Popen(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError("local service process exited before readiness")
            try:
                status, raw = _fetch(health_url)
                if status == 200 and json.loads(raw).get("status") == "ready":
                    break
            except (OSError, ValueError):
                time.sleep(0.1)
        else:
            raise RuntimeError("local service process readiness timed out")
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _validate_context(client: Any, owner: Any, miner: Any, validator: Any, netuid: int) -> tuple[dict[str, int], int]:
    if os.environ.get("FETTLE_CI_DISPOSABLE_CHAIN") != "yes" or bt.__version__ != "11.3.11":
        raise RuntimeError("disposable CI designation and SDK pin required")
    if client.endpoint != ENDPOINT or _genesis_hash(ENDPOINT) != GENESIS:
        raise RuntimeError("unexpected localnet endpoint or genesis")
    if str(owner.coldkeypub.ss58_address) != ALICE:
        raise RuntimeError("subnet owner must use the public disposable Alice development account")
    wallet_path = Path(str(owner.path))
    if wallet_path.is_symlink() or wallet_path.resolve().parent != Path(tempfile.gettempdir()).resolve() or not wallet_path.name.startswith("fettle-ci-wallets-"):
        raise RuntimeError("wallets must be in the bootstrap temporary directory")
    if any(Path(str(wallet.path)).resolve() != wallet_path.resolve() for wallet in (miner, validator)):
        raise RuntimeError("participant wallets must share the bootstrap temporary directory")
    if isinstance(netuid, bool) or not isinstance(netuid, int) or netuid < 1:
        raise RuntimeError("invalid netuid")
    addresses = [str(wallet.hotkey.ss58_address) for wallet in (owner, miner, validator)]
    if len(set(addresses)) != 3:
        raise RuntimeError("owner, miner and validator hotkeys must be distinct")
    finalized = client.finalized_block
    neurons = client.at(block=finalized).neurons.neurons(netuid, lite=True)
    found = {str(n.hotkey): int(n.uid) for n in neurons}
    if not all(address in found for address in addresses):
        raise RuntimeError("all participant hotkeys must be registered on the same finalized subnet")
    return {"owner": found[addresses[0]], "miner": found[addresses[1]], "validator": found[addresses[2]]}, finalized


def run_services(client: Any, owner: Any, miner: Any, validator: Any, netuid: int,
                 stage: Callable[..., None]) -> dict[str, Any]:
    """Run signed miner task and owner-native service call on the existing localnet."""
    uids, finalized = _validate_context(client, owner, miner, validator, netuid)
    miner_hotkey = str(miner.hotkey.ss58_address)
    validator_hotkey = str(validator.hotkey.ss58_address)
    owner_hotkey = str(owner.hotkey.ss58_address)
    port = _free_port()
    starter_cmd = [sys.executable, "-m", "fettle.cli", "starter", "serve", "transform",
                   "--owner-hotkey", miner_hotkey, "--trusted-caller", f"{validator_hotkey}=sr25519",
                   "--allow-caller", validator_hotkey, "--bind", "127.0.0.1", "--port", str(port)]
    task = {"text": "Fettle same-chain task"}
    body = canonical_json(task)
    headers = bt.http_auth.sign(validator, method="POST", path="/v1/run", body=body, receiver_ss58=miner_hotkey)
    headers["Content-Type"] = "application/json"
    with _process(starter_cmd, f"http://127.0.0.1:{port}/health") as process:
        status, raw = _fetch(f"http://127.0.0.1:{port}/v1/run", body=body, headers=headers)
        result = json.loads(raw)
        evaluation = evaluate_exact_json({"text": "FETTLE SAME-CHAIN TASK"}, result.get("output"))
        if status != 200 or result.get("caller_hotkey") != validator_hotkey or result.get("server_process_id") != process.pid or evaluation["score"] != "1":
            raise RuntimeError("signed miner task or evaluation failed")
        stage("signed-miner-task", status="passed", netuid=netuid, finalized_block=finalized,
              miner_uid=uids["miner"], miner_hotkey=miner_hotkey, validator_uid=uids["validator"],
              validator_hotkey=validator_hotkey, server_process_id=process.pid, client_process_id=os.getpid(),
              signature_scheme="btauth/1", http_status=status, evaluation=evaluation,
              request_sha256="sha256:" + hashlib.sha256(body).hexdigest(),
              response_sha256="sha256:" + hashlib.sha256(raw).hexdigest(), discovery="loopback-direct-not-axon")

    # This server serves a fixed 8765 in its OpenAPI URLs. Refuse an occupied
    # port instead of connecting to an unrelated process.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 8765))
    service_cmd = [sys.executable, str(ROOT / "scripts/local-service.py"), "--netuid", str(netuid),
                   "--owner-hotkey", owner_hotkey, "--trusted-caller", f"{validator_hotkey}=sr25519",
                   "--allow-caller", validator_hotkey, "--bind", "127.0.0.1", "--port", "8765"]
    with _process(service_cmd, "http://127.0.0.1:8765/health") as process:
        document_status, document_raw = _fetch(SERVICE_URL)
        spec_status, spec_raw = _fetch("http://127.0.0.1:8765/openapi.json")
        document = json.loads(document_raw)
        if document_status != 200 or spec_status != 200 or {"netuid": netuid, "hotkey": owner_hotkey} not in document.get("publishers", []):
            raise RuntimeError("native service document publisher mismatch")
        intent = bt.SetService(netuid=netuid, url=SERVICE_URL, hotkey_ss58=owner_hotkey)
        policy = bt.Policy(max_fee_tao="0.01", allowed_netuids=[netuid])
        plan = client.plan(intent, owner, policy=policy, shielded=False)
        if not plan.ok or plan.fee is None or plan.fee.tao > 0.01:
            raise RuntimeError("native service publication plan blocked")
        receipt = client.execute(intent, owner, policy=policy, retries=0, wait_for_finalization=True, shielded=False).to_dict()
        if not receipt.get("success"):
            raise RuntimeError("native service publication rejected")
        block = int(receipt["extrinsic_id"].split("-", 1)[0])
        finalized = client.finalized_block
        if finalized < block or client.block_info(block).hash != receipt["block_hash"]:
            raise RuntimeError("native service publication finality mismatch")
        services = client.at(block=finalized).subnets.services(netuid)
        entry = services.get(owner_hotkey)
        if not isinstance(entry, dict) or entry.get("owner") is not True or entry.get("url") != SERVICE_URL:
            raise RuntimeError("native service publication absent at finality")
        stage("native-service-publication", status="passed", netuid=netuid, publisher_hotkey=owner_hotkey,
              publisher_uid=uids["owner"], url=SERVICE_URL, receipt=receipt, finalized_block=finalized,
              document_sha256="sha256:" + hashlib.sha256(document_raw).hexdigest(),
              openapi_sha256="sha256:" + hashlib.sha256(spec_raw).hexdigest(), gamma_used=False)
        # Verify the product-facing Relay inspector against the same finalized
        # chain record and the running service. This is an independent read;
        # the project manifest is temporary and no wallet is accessed.
        with tempfile.TemporaryDirectory(prefix="fettle-relay-discovery-") as project_dir:
            project = Path(project_dir) / "project"
            initialize_project(project, project_id="ci_relay_discovery", name="CI Relay discovery")
            bind_local_project(project, ENDPOINT)
            inspected = inspect_local_service(project, netuid, owner_hotkey)
            if (inspected["genesis_hash"] != GENESIS or inspected["owner"] is not True
                    or inspected["document_sha256"] != "sha256:" + hashlib.sha256(document_raw).hexdigest()
                    or len(inspected["openapi"]) != 1
                    or inspected["openapi"][0]["sha256"] != "sha256:" + hashlib.sha256(spec_raw).hexdigest()
                    or inspected["operation_tested"] is not False
                    or inspected["wallet_accessed"] is not False or inspected["chain_write"] is not False):
                raise RuntimeError("Relay native-service inspection did not match chain/document provenance")
            stage("relay-native-inspection", status="passed", netuid=netuid, publisher_hotkey=owner_hotkey,
                  finalized_block=inspected["finalized_block"], finalized_hash=inspected["finalized_hash"],
                  document_sha256=inspected["document_sha256"], openapi_sha256=inspected["openapi"][0]["sha256"],
                  document_provenance=inspected["document_provenance"], operation_tested=False,
                  wallet_accessed=False, chain_write=False)
        executable = shutil.which("btcli")
        if executable is None:
            raise RuntimeError("official btcli executable unavailable")
        command = [executable, "--network", "local", "--fallback-endpoints", "none", "--wallet-path", str(validator.path),
                   "--wallet", str(validator.name), "--wallet-hotkey", str(validator.hotkey_str), "--json",
                   "service", "call", "--netuid", str(netuid), "transform-text",
                   "--inputs", json.dumps({"text": "Fettle native service"})]
        # The official CLI resolves the service record from this same local chain;
        # --document is intentionally absent. Keep output away from public logs.
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=45, check=False, env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                                "HOME": tempfile.gettempdir(), "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)})
        if result.returncode != 0 or len(result.stdout) > 65_536:
            raise RuntimeError("official native-service client failed")
        response = json.loads(result.stdout)
        if (response.get("status") != 200 or response.get("signed") != validator_hotkey
            or response.get("body", {}).get("text") != "FETTLE NATIVE SERVICE"
            or response.get("body", {}).get("caller_hotkey") != validator_hotkey
            or response.get("body", {}).get("server_process_id") != process.pid):
            raise RuntimeError("official native-service client response mismatch")
        stage("native-service-call", status="passed", netuid=netuid, publisher_hotkey=owner_hotkey,
              signer_hotkey=validator_hotkey, client="btcli service call", discovery="chain",
              http_status=200, server_process_id=process.pid, gamma_used=False,
              response_sha256="sha256:" + hashlib.sha256(result.stdout).hexdigest())
    return {"status": "passed", "netuid": netuid, "genesis_hash": GENESIS, "uids": uids,
            "miner_task_evaluation": evaluation, "native_service_block": block,
            "limitations": ["miner endpoint was called on loopback and was not discovered via a routable on-chain axon",
                            "Gamma payment was not used or verified", "validator permit, weights and full lifecycle require separate stages"]}
