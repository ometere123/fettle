#!/usr/bin/env python3
"""Read-only verification of a recorded local Fettle weight operation."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

from fettle.core.contracts import ContractError
from fettle.network import _client, _genesis_hash


DEFAULT_EVIDENCE = Path(__file__).resolve().parents[1] / "evidence/integration/fettle-local-weight-approval.json"


def verify(path: Path) -> dict[str, Any]:
    try:
        evidence = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ContractError(f"could not read evidence JSON: {type(exc).__name__}") from exc
    if evidence.get("schema") != "fettle-local-weight-approval-evidence-v1":
        raise ContractError("unsupported evidence schema")
    if evidence.get("network_scope") != "local":
        raise ContractError("this verifier accepts local-network evidence only")
    endpoint = evidence.get("endpoint")
    netuid = evidence.get("netuid")
    if not isinstance(endpoint, str) or isinstance(netuid, bool) or not isinstance(netuid, int):
        raise ContractError("evidence has invalid endpoint or netuid")
    receipt = evidence.get("dispatch", {}).get("receipt", {})
    extrinsic_id = receipt.get("extrinsic_id")
    try:
        receipt_block = int(extrinsic_id.split("-", 1)[0])
        signer_uid = int(evidence["finality"]["signer_uid"])
        signer_hotkey = evidence["review"]["signer_hotkey"]
        expected = {
            int(row["uid"]): float(Decimal(row["weight"]))
            for row in evidence["review"]["weights"]
            if Decimal(row["weight"]) > 0
        }
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ContractError("evidence lacks a valid receipt, signer, or expected weight plan") from exc
    if not receipt.get("success") or receipt.get("fee_tao") != 0 or evidence["dispatch"].get("gamma_used") is not False:
        raise ContractError("evidence does not describe a successful zero-fee, no-Gamma receipt")

    client = _client(endpoint)
    try:
        genesis = _genesis_hash(endpoint)
        if genesis.lower() != str(evidence["genesis_hash"]).lower():
            raise ContractError("the endpoint genesis does not match the evidence")
        finalized_block = client.finalized_block
        receipt_info = client.block_info(receipt_block)
        receipt_hash = getattr(receipt_info, "hash", None)
        if finalized_block < receipt_block or receipt_hash != receipt.get("block_hash"):
            raise ContractError("the recorded receipt block is not finalized or its hash does not match")
        receipt_view = client.at(block=receipt_block)
        receipt_weights = receipt_view.weights.weights(netuid)
        pending = receipt_view.weights.timelocked_weight_commits(netuid)
        actual = receipt_weights.get(signer_uid, {})
        weights_match = set(actual) == set(expected) and all(
            abs(float(actual[uid]) - value) <= 1e-9 for uid, value in expected.items()
        )
        signer_pending = [
            item
            for entries in pending.values()
            for item in entries
            if str(item.get("hotkey")) == signer_hotkey
        ]
        return {
            "status": "verified" if weights_match and not signer_pending else "mismatch",
            "network_scope": "local",
            "genesis_hash": genesis,
            "netuid": netuid,
            "receipt_block": receipt_block,
            "receipt_block_hash": receipt_hash,
            "finalized_block": finalized_block,
            "signer_uid": signer_uid,
            "signer_hotkey": signer_hotkey,
            "applied_weights": actual,
            "pending_commits": signer_pending,
            "weights_match": weights_match,
            "chain_write": False,
        }
    finally:
        client.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE)
    args = parser.parse_args()
    try:
        result = verify(args.evidence)
    except ContractError as exc:
        print(json.dumps({"status": "blocked", "error": str(exc), "chain_write": False}, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "verified" else 1


if __name__ == "__main__":
    sys.exit(main())
