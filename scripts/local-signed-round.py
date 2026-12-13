#!/usr/bin/env python3
"""Run a signed, local-only CPU task between separate processes.

The validator signs with a disposable localnet hotkey. This script never accepts
a remote endpoint or public network, and it does not sign chain transactions.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

import bittensor as bt

from fettle.core.contracts import NetworkIdentity, NetworkMode, canonical_json
from fettle.trace.events import TraceEvent


ROOT = Path(__file__).resolve().parents[1]
WALLET_PATH = ROOT / ".runtime" / "wallets"
BASE_URL = "http://127.0.0.1:8765"
RPC_URL = "http://127.0.0.1:9944"
SERVICE_PATH = "/v1/transform"
NETUID = 2


def get_json(url: str, *, timeout: float = 3.0) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def post_json(body: bytes, headers: dict[str, str], *, timeout: float) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(
        BASE_URL + SERVICE_PATH,
        data=body,
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def rpc(method: str, params: list[Any] | None = None) -> Any:
    payload = json.dumps({"jsonrpc": "2.0", "method": method, "params": params or [], "id": 1}).encode()
    request = urllib.request.Request(RPC_URL, payload, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=3) as response:
        result = json.loads(response.read())
    if "error" in result:
        raise RuntimeError(f"localnet RPC error for {method}: {result['error']}")
    return result["result"]


def wallet(name: str, hotkey: str) -> bt.Wallet:
    if not WALLET_PATH.is_dir():
        raise RuntimeError("disposable localnet wallets are missing; provision them with the local setup")
    return bt.wallet(name=name, hotkey=hotkey, path=str(WALLET_PATH))


def call_signed(signer: bt.Wallet, receiver: str, body: bytes, *, timeout: float) -> tuple[int, dict[str, Any], dict[str, str]]:
    headers = bt.http_auth.sign(
        signer, method="POST", path=SERVICE_PATH, body=body, receiver_ss58=receiver,
    )
    status, response = post_json(body, headers, timeout=timeout)
    return status, response, headers


def trace_event(
    *, run_id: str, sequence: int, event_type: str, network: NetworkIdentity,
    revision: str, trace_id: str, payload: bytes, correlation: dict[str, str], status: str = "observed",
) -> dict[str, Any]:
    return TraceEvent.from_payload(
        event_id=f"evt_{sequence}_{uuid.uuid4().hex[:8]}", run_id=run_id, sequence=sequence,
        event_type=event_type, network=network, project_revision=revision, trace_id=trace_id,
        observed_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        source="scripts/local-signed-round.py", payload=payload, correlation=correlation, status=status,
    ).to_dict()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text", default="Fettle localnet task")
    parser.add_argument("--timeout", type=float, default=5.0)
    args = parser.parse_args(argv)
    if not 1.0 <= args.timeout <= 30.0:
        parser.error("--timeout must be between 1 and 30 seconds")

    health_status, health = get_json(BASE_URL + "/health")
    if health_status != 200 or health.get("network") != "local":
        raise RuntimeError("the local transform service is not healthy")
    service_status, service_document = get_json(BASE_URL + "/services.json")
    if service_status != 200:
        raise RuntimeError("the local service document could not be read")
    owner_rows = [p for p in service_document.get("publishers", []) if p.get("netuid") == NETUID]
    if len(owner_rows) != 1:
        raise RuntimeError("local service document must identify exactly one netuid-2 publisher")
    owner_hotkey = owner_rows[0]["hotkey"]

    validator = wallet("local-validator", "validator")
    miner = wallet("local-miner", "miner")
    trusted_but_disallowed = wallet("localnet-alice", "owner")
    validator_hotkey = validator.hotkey.ss58_address
    miner_hotkey = miner.hotkey.ss58_address
    genesis_hash = rpc("chain_getBlockHash", [0])
    network = NetworkIdentity(NetworkMode.LOCAL, genesis_hash, RPC_URL.replace("http://", "ws://"))
    current_revision = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip()

    task = {"text": args.text}
    request_body = canonical_json(task)
    started = time.monotonic()
    status, response, signed_headers = call_signed(validator, owner_hotkey, request_body, timeout=args.timeout)
    elapsed_ms = round((time.monotonic() - started) * 1000, 3)
    expected = args.text.upper()
    valid = status == 200 and response.get("text") == expected and response.get("caller_hotkey") == validator_hotkey
    server_pid = response.get("server_process_id", health.get("process_id")) if status == 200 else health.get("process_id")
    process_boundary = isinstance(server_pid, int) and server_pid != os.getpid()

    def expect(name: str, actual: tuple[int, dict[str, Any]], expected_status: int) -> dict[str, Any]:
        actual_status, _ = actual
        return {"case": name, "expected_status": expected_status, "actual_status": actual_status, "passed": actual_status == expected_status}

    replay = expect("replayed signed request", post_json(request_body, signed_headers, timeout=args.timeout), 401)
    tamper_headers = bt.http_auth.sign(
        validator, method="POST", path=SERVICE_PATH, body=request_body, receiver_ss58=owner_hotkey,
    )
    tampered_payload = expect("payload changed after signing", post_json(request_body + b" ", tamper_headers, timeout=args.timeout), 401)
    invalid_source_headers = bt.http_auth.sign(
        validator, method="POST", path=SERVICE_PATH, body=request_body, receiver_ss58=owner_hotkey,
    )
    signature = invalid_source_headers["X-Bittensor-Signature"]
    flipped = signature[:-1] + ("0" if signature[-1] != "0" else "1")
    invalid_headers = {**invalid_source_headers, "X-Bittensor-Signature": flipped}
    invalid_signature = expect("invalid signature", post_json(request_body, invalid_headers, timeout=args.timeout), 401)
    # The service may itself be published by the miner hotkey. Select an
    # actually different receiver rather than assuming the miner is not owner.
    wrong_receiver = next(
        hotkey for hotkey in (validator_hotkey, miner_hotkey)
        if hotkey != owner_hotkey
    )
    wrong_receiver_headers = bt.http_auth.sign(
        validator, method="POST", path=SERVICE_PATH, body=request_body, receiver_ss58=wrong_receiver,
    )
    wrong_receiver = expect("wrong receiver", post_json(request_body, wrong_receiver_headers, timeout=args.timeout), 401)
    unauthorized_headers = bt.http_auth.sign(
        trusted_but_disallowed, method="POST", path=SERVICE_PATH, body=request_body, receiver_ss58=owner_hotkey,
    )
    unauthorized = expect(
        "trusted but disallowed hotkey",
        post_json(request_body, unauthorized_headers, timeout=args.timeout), 403,
    )
    malformed_body = canonical_json({"text": 5})
    malformed_headers = bt.http_auth.sign(
        validator, method="POST", path=SERVICE_PATH, body=malformed_body, receiver_ss58=owner_hotkey,
    )
    malformed = expect("signed malformed request", post_json(malformed_body, malformed_headers, timeout=args.timeout), 400)

    run_id = "run_" + uuid.uuid4().hex
    trace_id = "trace_" + uuid.uuid4().hex
    correlation = {"netuid": str(NETUID), "validator_hotkey": validator_hotkey, "server_process_id": str(server_pid)}
    evaluation = {
        "policy": "uppercase_exact_match_v1",
        "expected": expected,
        "actual": response.get("text"),
        "score": "1.000" if valid else "0.000",
        "passed": valid,
    }
    evaluation_bytes = canonical_json(evaluation)
    events = [
        trace_event(run_id=run_id, sequence=1, event_type="http.request.sent", network=network, revision=current_revision, trace_id=trace_id, payload=request_body, correlation=correlation),
        trace_event(run_id=run_id, sequence=2, event_type="http.response.received", network=network, revision=current_revision, trace_id=trace_id, payload=canonical_json(response), correlation=correlation),
        trace_event(run_id=run_id, sequence=3, event_type="evaluation.completed", network=network, revision=current_revision, trace_id=trace_id, payload=evaluation_bytes, correlation=correlation, status="derived"),
    ]
    trace_ndjson = "".join(json.dumps(event, sort_keys=True, separators=(",", ":")) + "\n" for event in events).encode()
    cases = [replay, tampered_payload, invalid_signature, wrong_receiver, unauthorized, malformed]
    result = {
        "status": "passed" if valid and process_boundary and all(case["passed"] for case in cases) else "failed",
        "network": {"mode": "local", "genesis_hash": genesis_hash, "rpc": RPC_URL},
        "netuid": NETUID,
        "project_revision": current_revision,
        "task": task,
        "response": response,
        "evaluation": evaluation,
        "processes": {"validator_pid": os.getpid(), "service_pid": server_pid, "separate_processes": process_boundary},
        "duration_ms": elapsed_ms,
        "signed_http": {"scheme": "btauth/1", "signature_header_redacted": True, "caller_hotkey": validator_hotkey, "receiver_hotkey": owner_hotkey},
        "negative_cases": cases,
        "trace_events": events,
        "trace_ndjson": trace_ndjson.decode("utf-8"),
        "trace_ndjson_sha256": "sha256:" + hashlib.sha256(trace_ndjson).hexdigest(),
        "observed_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
