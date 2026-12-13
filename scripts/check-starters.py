#!/usr/bin/env python3
"""Verify three signed CPU starter processes with the official SDK v11 client."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import sysconfig
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import bittensor as bt

from fettle.core.contracts import canonical_json
from fettle.evaluation import evaluate_exact_json, plan_bounded_weights
from fettle.starters import STARTERS


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_PATH = ROOT / "evidence" / "integration" / "three-cpu-starters.json"


def _request(url: str, *, body: bytes | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(url, data=body, headers=headers or {}, method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _signed_headers(signer: Any, receiver: str, body: bytes, *, nonce_ns: int | None = None) -> dict[str, str]:
    signing_options: dict[str, Any] = {
        "method": "POST", "path": "/v1/run", "body": body, "receiver_ss58": receiver,
    }
    if nonce_ns is not None:
        signing_options["nonce_ns"] = nonce_ns
    return {
        "Content-Type": "application/json",
        **bt.http_auth.sign(signer, **signing_options),
    }


def _run_one(name: str, owner: Any, caller: Any, disallowed: Any, sample: dict[str, Any], expected_output: dict[str, Any]) -> dict[str, Any]:
    port = _port()
    command = [
        sys.executable,
        "-m", "fettle.cli", "starter", "serve", name,
        "--owner-hotkey", owner.ss58_address,
        "--trusted-caller", f"{caller.ss58_address}=sr25519",
        "--trusted-caller", f"{disallowed.ss58_address}=sr25519",
        "--allow-caller", caller.ss58_address,
        "--bind", "127.0.0.1", "--port", str(port),
    ]
    with tempfile.TemporaryDirectory(prefix="fettle-starter-home-") as temporary_home:
        environment = {
            "HOME": temporary_home,
            "PATH": os.pathsep.join((str(Path(sys.executable).parent), "/usr/local/bin", "/usr/bin", "/bin")),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
        }
        base_prefix = Path(sys.base_prefix).resolve(strict=True)
        library_candidates = [Path(sysconfig.get_config_var("LIBDIR"))] if sysconfig.get_config_var("LIBDIR") else []
        library_candidates.append(base_prefix / "lib")
        library_dirs: list[str] = []
        for candidate in library_candidates:
            if not candidate.is_dir():
                continue
            try:
                library_dir = str(candidate.resolve(strict=True).relative_to(base_prefix))
            except (OSError, ValueError):
                continue
            resolved_dir = str(base_prefix / library_dir)
            if resolved_dir not in library_dirs:
                library_dirs.append(resolved_dir)
        if library_dirs:
            environment["LD_LIBRARY_PATH"] = os.pathsep.join(library_dirs)
        process = subprocess.Popen(
            command,
            cwd=temporary_home,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        logs = ""
        try:
            health: tuple[int, dict[str, Any]] | None = None
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    logs = process.stdout.read() if process.stdout else ""
                    raise RuntimeError(f"{name} starter exited before readiness: {logs[-1200:]}")
                try:
                    health = _request(f"http://127.0.0.1:{port}/health")
                    if health[0] == 200:
                        break
                except (OSError, TimeoutError, urllib.error.URLError):
                    time.sleep(0.05)
            if health is None or health[0] != 200 or health[1].get("starter") != name:
                logs = process.stdout.read() if process.stdout else ""
                raise RuntimeError(f"{name} starter did not become ready: {logs[-1200:]}")
            body = canonical_json(sample)
            headers = _signed_headers(caller, owner.ss58_address, body)
            status, response = _request(f"http://127.0.0.1:{port}/v1/run", body=body, headers=headers)
            if status != 200 or response.get("output") != expected_output:
                raise RuntimeError(f"{name} signed result did not match: status={status}, response={response}")
            evaluation = evaluate_exact_json(expected_output, response["output"])
            if evaluation["score"] != "1":
                raise RuntimeError(f"{name} response did not receive a passing exact-match score")
            weight_plan = plan_bounded_weights({"1": evaluation["score"]}, max_weight="1")
            service_pid = response.get("server_process_id")
            if not isinstance(service_pid, int) or service_pid != process.pid:
                raise RuntimeError(f"{name} result did not prove the separate server process")

            unauthenticated = _request(
                f"http://127.0.0.1:{port}/v1/run",
                body=body,
                headers={"Content-Type": "application/json"},
            )[0]
            replay = _request(f"http://127.0.0.1:{port}/v1/run", body=body, headers=headers)[0]
            tampered_headers = _signed_headers(caller, owner.ss58_address, body)
            tampered = _request(
                f"http://127.0.0.1:{port}/v1/run",
                body=body + b" ",
                headers=tampered_headers,
            )[0]
            bad_headers = _signed_headers(caller, owner.ss58_address, body)
            signature = bad_headers["X-Bittensor-Signature"]
            bad_headers["X-Bittensor-Signature"] = signature[:-1] + ("0" if signature[-1] != "0" else "1")
            invalid_signature = _request(f"http://127.0.0.1:{port}/v1/run", body=body, headers=bad_headers)[0]
            wrong_receiver_headers = _signed_headers(caller, disallowed.ss58_address, body)
            wrong_receiver = _request(f"http://127.0.0.1:{port}/v1/run", body=body, headers=wrong_receiver_headers)[0]
            disallowed_headers = _signed_headers(disallowed, owner.ss58_address, body)
            disallowed_status = _request(f"http://127.0.0.1:{port}/v1/run", body=body, headers=disallowed_headers)[0]
            malformed = b'{"text":5}'
            malformed_headers = _signed_headers(caller, owner.ss58_address, malformed)
            malformed_status = _request(f"http://127.0.0.1:{port}/v1/run", body=malformed, headers=malformed_headers)[0]
            invalid_utf8 = b'{"text":"\xff"}'
            invalid_utf8_headers = _signed_headers(caller, owner.ss58_address, invalid_utf8)
            invalid_utf8_status = _request(f"http://127.0.0.1:{port}/v1/run", body=invalid_utf8, headers=invalid_utf8_headers)[0]
            unknown_field = canonical_json({**sample, "network": "mainnet"})
            unknown_field_headers = _signed_headers(caller, owner.ss58_address, unknown_field)
            unknown_field_status = _request(f"http://127.0.0.1:{port}/v1/run", body=unknown_field, headers=unknown_field_headers)[0]
            stale_headers = _signed_headers(caller, owner.ss58_address, body, nonce_ns=time.time_ns() - 60_000_000_000)
            stale_timestamp = _request(f"http://127.0.0.1:{port}/v1/run", body=body, headers=stale_headers)[0]
            cases = {
                "unauthenticated": unauthenticated,
                "replay": replay,
                "payload_mutation": tampered,
                "invalid_signature": invalid_signature,
                "wrong_receiver": wrong_receiver,
                "trusted_but_disallowed_sender": disallowed_status,
                "signed_malformed_body": malformed_status,
                "invalid_utf8_body": invalid_utf8_status,
                "unknown_input_field": unknown_field_status,
                "stale_timestamp": stale_timestamp,
            }
            expected_status = {
                "unauthenticated": 401,
                "replay": 401,
                "payload_mutation": 401,
                "invalid_signature": 401,
                "wrong_receiver": 401,
                "trusted_but_disallowed_sender": 403,
                "signed_malformed_body": 400,
                "invalid_utf8_body": 400,
                "unknown_input_field": 400,
                "stale_timestamp": 401,
            }
            if cases != expected_status:
                raise RuntimeError(f"{name} negative cases differed: {cases}")
            return {
                "starter": name,
                "valid_request_status": status,
                "output": response["output"],
                "evaluation": evaluation,
                "unsigned_weight_plan": weight_plan,
                "client_pid": os.getpid(),
                "service_pid": service_pid,
                "separate_processes": service_pid != os.getpid(),
                "negative_cases": {
                    case: {"actual_status": actual, "expected_status": expected_status[case], "passed": actual == expected_status[case]}
                    for case, actual in cases.items()
                },
            }
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    remaining, _ = process.communicate(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    remaining, _ = process.communicate()
                logs = remaining
            if process.stdout:
                process.stdout.close()


def main() -> int:
    crypto_type = bt.http_auth.parse_crypto_type("sr25519")
    owner = bt.sp_core.Keypair.create_from_seed(os.urandom(32), crypto_type=crypto_type)
    caller = bt.sp_core.Keypair.create_from_seed(os.urandom(32), crypto_type=crypto_type)
    disallowed = bt.sp_core.Keypair.create_from_seed(os.urandom(32), crypto_type=crypto_type)
    samples = {
        "transform": ({"text": "Fettle CPU"}, {"text": "FETTLE CPU"}),
        "retrieve": (
            {"query": "subnet validator", "documents": [
                {"id": "b", "text": "validator subnet weights"},
                {"id": "a", "text": "subnet validator"},
                {"id": "c", "text": "wallet balance"},
            ]},
            {"query": "subnet validator", "matches": [
                {"id": "a", "score": 2, "text": "subnet validator"},
                {"id": "b", "score": 2, "text": "validator subnet weights"},
            ], "scoring": "query-token-overlap-v1"},
        ),
        "classify": (
            {"text": "Subnet validator is down"},
            {"label": "incident", "matched_terms": ["down"], "policy": "fettle-rule-classifier-v1"},
        ),
    }
    results = [_run_one(name, owner, caller, disallowed, *samples[name]) for name in STARTERS]
    result = {
        "status": "passed" if all(row["separate_processes"] and all(case["passed"] for case in row["negative_cases"].values()) for row in results) else "failed",
        "verification": "real loopback HTTP between separate service and SDK client processes",
        "sdk": "bittensor==11.3.11",
        "signature_scheme": "btauth/1 sr25519",
        "network_operations": 0,
        "gamma_used": False,
        "private_key_material_saved": False,
        "project_revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "starters": results,
    }
    EVIDENCE_PATH.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
