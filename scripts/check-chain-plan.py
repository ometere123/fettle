#!/usr/bin/env python3
"""Verify local manifest binding and unsigned planning against live Subtensor."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fettle.workspace import initialize_project


ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "ws://127.0.0.1:9944"
NETUID = 2
INPUT = '{"scores":{"1":"1"}}'


def _cli(project: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    environment = {
        "HOME": os.environ.get("HOME", "/tmp"),
        "PATH": os.pathsep.join((str(Path(sys.executable).parent), "/usr/local/bin", "/usr/bin", "/bin")),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUNBUFFERED": "1",
        "PYTHONPATH": os.pathsep.join((str(ROOT / "python" / "src"), os.environ.get("PYTHONPATH", ""))),
    }
    return subprocess.run(
        [sys.executable, "-m", "fettle.cli", *arguments, "--project", str(project), "--json"],
        cwd=project,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="fettle-chain-plan-") as temporary:
        project = Path(temporary) / "chain_plan"
        initialize_project(
            project,
            project_id="chain_plan",
            name="Chain Plan Probe",
            kind="component",
            network_mode="local",
        )
        bound = _cli(project, "network", "bind-local", "--endpoint", ENDPOINT)
        if bound.returncode != 0:
            raise RuntimeError(f"local binding failed: {bound.stderr.strip()}")
        binding: dict[str, Any] = json.loads(bound.stdout)
        rebound = _cli(project, "network", "bind-local", "--endpoint", ENDPOINT)
        if rebound.returncode != 0:
            raise RuntimeError(f"idempotent local binding failed: {rebound.stderr.strip()}")
        rebound_result = json.loads(rebound.stdout)
        if not rebound_result["already_bound"] or rebound_result["manifest_updated"]:
            raise RuntimeError("same-genesis rebinding was not idempotent")
        plan_result = _cli(
            project,
            "weights",
            "chain-plan",
            "--netuid",
            str(NETUID),
            "--input",
            INPUT,
        )
        if plan_result.returncode != 0:
            raise RuntimeError(f"local chain plan failed: {plan_result.stderr.strip()}")
        plan = json.loads(plan_result.stdout)
        if binding["genesis_hash"] != plan["genesis_hash"]:
            raise RuntimeError("manifest binding and chain plan read different genesis hashes")
        if plan["network_scope"] != "local" or plan["dispatch"] != "not-submitted" or plan["network_write"]:
            raise RuntimeError("chain plan did not remain explicitly read-only")
        if plan["wallet_accessed"] or plan["gamma_used"] or plan["sum"] != "1.000000000000000000":
            raise RuntimeError("chain plan wallet/payment/normalization contract differed")
        if plan["chain_parameters"]["max_weights_limit_u16"] != 65535:
            raise RuntimeError("local Subtensor returned an unexpected max-weight limit")
        unknown_uid = _cli(
            project,
            "weights",
            "chain-plan",
            "--netuid",
            str(NETUID),
            "--input",
            '{"scores":{"999":"1"}}',
        )
        if unknown_uid.returncode != 2 or "active neuron" not in unknown_uid.stderr:
            raise RuntimeError("the local plan did not reject a UID absent from its active metagraph")
        manifest_path = project / "fettle.project.json"
        manifest_document = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest_document["network"]["genesis_hash"] = "0x" + "0" * 64
        manifest_path.write_text(json.dumps(manifest_document), encoding="utf-8")
        wrong_genesis = _cli(
            project,
            "weights",
            "chain-plan",
            "--netuid",
            str(NETUID),
            "--input",
            INPUT,
        )
        if wrong_genesis.returncode != 2 or "genesis changed" not in wrong_genesis.stderr:
            raise RuntimeError(f"the local plan did not reject a mismatched project genesis: rc={wrong_genesis.returncode} stderr={wrong_genesis.stderr.strip()}")
        result = {
            "status": "passed",
            "project_revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "sdk": "bittensor==11.3.11",
            "endpoint": ENDPOINT,
            "netuid": NETUID,
            "genesis_hash": plan["genesis_hash"],
            "manifest_binding_block": binding["finalized_block"],
            "plan_block": plan["finalized_block"],
            "plan_block_hash": plan["finalized_hash"],
            "max_weights_limit_u16": plan["chain_parameters"]["max_weights_limit_u16"],
            "min_allowed_weights": plan["chain_parameters"]["min_allowed_weights"],
            "weights_rate_limit": plan["chain_parameters"]["weights_rate_limit"],
            "uids": [row["uid"] for row in plan["weights"]],
            "weights": [row["weight"] for row in plan["weights"]],
            "dispatch": plan["dispatch"],
            "chain_write": False,
            "wallet_accessed": False,
            "gamma_used": False,
            "project_manifest_temporary": True,
            "same_genesis_rebinding_idempotent": True,
            "unknown_uid_rejected": True,
            "mismatched_genesis_rejected": True,
        }
    path = ROOT / "evidence" / "integration" / "local-chain-weight-plan.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
