"""Human-approved, local-only weight submission through Bittensor SDK v11."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path
import time
from typing import Any

from fettle.core.contracts import ContractError
from fettle.network import EXPECTED_BITTENSOR_VERSION, _client, _facts, plan_local_weights

APPROVAL_TTL_SECONDS = 300


def _approval_digest(review: dict[str, Any]) -> str:
    try:
        encoded = json.dumps(
            review,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ContractError("weight review cannot be encoded deterministically") from exc
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def _wallet_label(value: str, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", value):
        raise ContractError(f"{field} must be a wallet name of 1–64 letters, numbers, '.', '_' or '-'")
    return value


def _approval_expiry(
    confirm_digest: str | None,
    confirm_expires_at: int | None,
    *,
    now: int | None = None,
) -> int:
    current = int(time.time()) if now is None else now
    if confirm_digest is None:
        if confirm_expires_at is not None:
            raise ContractError("--confirm-expires-at can only accompany --confirm-digest")
        return current + APPROVAL_TTL_SECONDS
    if isinstance(confirm_expires_at, bool) or not isinstance(confirm_expires_at, int):
        raise ContractError("--confirm-digest requires the approval expiry epoch printed by the review step")
    if confirm_expires_at <= current:
        raise ContractError("weight approval has expired; request a fresh review")
    if confirm_expires_at > current + APPROVAL_TTL_SECONDS:
        raise ContractError("weight approval expiry is beyond the five-minute review window")
    return confirm_expires_at


def _weight_rows(chain_plan: dict[str, Any]) -> tuple[list[int], list[float]]:
    selected = [row for row in chain_plan["weights"] if Decimal(row["weight"]) > 0]
    if not selected:
        raise ContractError("a chain weight intent requires at least one positive weight")
    return (
        [int(row["uid"]) for row in selected],
        [float(Decimal(row["weight"])) for row in selected],
    )


def _current_readback(client: Any, netuid: int, signer_address: str) -> dict[str, Any]:
    finalized_block = client.finalized_block
    view = client.at(block=finalized_block)
    rows = view.weights.weights(netuid)
    pending = view.weights.timelocked_weight_commits(netuid)
    parameters = view.subnets.subnet_hyperparameters(netuid)
    neurons = view.neurons.neurons(netuid, lite=True)
    signer_uid = next(
        (int(neuron.uid) for neuron in neurons if str(neuron.hotkey) == signer_address),
        None,
    )
    pending_summary: dict[str, list[dict[str, Any]]] = {}
    for epoch, entries in pending.items():
        summarized = []
        for item in entries:
            reveals_at = item.get("reveals_at")
            if hasattr(reveals_at, "isoformat"):
                reveals_at = reveals_at.isoformat()
            summarized.append({
                "hotkey": str(item.get("hotkey")),
                "commit_block": int(item.get("commit_block", 0)),
                "reveal_round": int(item.get("reveal_round", 0)),
                "reveals_at": str(reveals_at) if reveals_at is not None else None,
            })
        pending_summary[str(epoch)] = summarized
    signer_pending = [
        item
        for entries in pending_summary.values()
        for item in entries
        if item["hotkey"] == signer_address
    ]
    return {
        "finalized_block": finalized_block,
        "weights": rows,
        "signer_weights": rows.get(signer_uid, {}) if signer_uid is not None else {},
        "pending_commits": pending_summary,
        "signer_uid": signer_uid,
        "validator_permit": bool(neurons[signer_uid].validator_permit) if signer_uid is not None else False,
        "signer_pending_commits": signer_pending,
        "commit_reveal_weights_enabled": bool(parameters.get("commit_reveal_weights_enabled")),
    }


def _matches_plan(readback: dict[str, Any], uids: list[int], weights: list[float]) -> bool:
    rows = readback["signer_weights"]
    if set(rows) != set(uids):
        return False
    return all(abs(float(rows[uid]) - weight) <= 1e-9 for uid, weight in zip(uids, weights, strict=True))


def apply_local_weights(
    root: Path,
    *,
    netuid: int,
    scores: object,
    wallet_name: str,
    hotkey_name: str,
    wallet_path: Path,
    confirm_digest: str | None = None,
    confirm_expires_at: int | None = None,
) -> dict[str, Any]:
    """Show an SDK-reviewed local weight plan or submit it after digest approval.

    The first call never signs or writes. A second call must repeat the same
    inputs and supply the displayed digest. Execution is pinned to the
    project's loopback endpoint, has a zero-TAO fee policy, does not retry, and
    waits for finality before reconciling applied or pending weight state.
    """
    wallet_name = _wallet_label(wallet_name, "wallet name")
    hotkey_name = _wallet_label(hotkey_name, "hotkey name")
    if confirm_digest is not None and not re.fullmatch(r"sha256:[0-9a-f]{64}", confirm_digest):
        raise ContractError("approval digest must be sha256 followed by 64 lowercase hexadecimal characters")
    expires_at = _approval_expiry(confirm_digest, confirm_expires_at)
    # A loopback endpoint may be a proxy to a public network. Until ownership
    # and replay protection are bound to the signer path, never dispatch.
    if confirm_digest is not None:
        raise ContractError("local weight dispatch is temporarily blocked pending owned-chain and one-time approval verification")

    chain_plan = plan_local_weights(root, netuid, scores)
    if chain_plan["chain_parameters"].get("commit_reveal_weights_enabled") is not False:
        raise ContractError("apply-local supports direct weights only; subnet commit/reveal is not confirmed disabled")
    endpoint = chain_plan["endpoint"]
    client = _client(endpoint)
    try:
        facts = _facts(client)
        if facts["genesis_hash"].lower() != chain_plan["genesis_hash"].lower():
            raise ContractError("local endpoint genesis changed while preparing the weight intent")

        try:
            import bittensor as bt

            sdk_version = bt.__version__
        except Exception as exc:
            raise ContractError("the pinned Bittensor SDK could not be loaded") from exc
        if sdk_version != EXPECTED_BITTENSOR_VERSION:
            raise ContractError(
                f"weight submission requires bittensor=={EXPECTED_BITTENSOR_VERSION}; found {sdk_version}"
            )

        uids, weights = _weight_rows(chain_plan)
        intent = bt.SetWeights(netuid=netuid, uids=uids, weights=weights)
        policy = bt.Policy(max_fee_tao="0", allowed_netuids=[netuid])
        wallet = bt.wallet(name=wallet_name, hotkey=hotkey_name, path=str(wallet_path.expanduser()))
        sdk_plan = client.plan(intent, wallet, policy=policy, shielded=False)
        sdk_plan_json = sdk_plan.to_dict()
        if not sdk_plan.ok:
            return {
                "status": "blocked",
                "network_scope": "local",
                "endpoint": endpoint,
                "genesis_hash": chain_plan["genesis_hash"],
                "netuid": netuid,
                "sdk_plan": sdk_plan_json,
                "dispatch": "not-submitted",
                "chain_write": False,
                "wallet_accessed": True,
                "private_key_accessed": False,
                "gamma_used": False,
            }
        if sdk_plan.fee is None or sdk_plan.fee.tao != 0:
            raise ContractError("local weight submission requires an SDK fee quote of exactly 0 TAO")
        if sdk_plan_json["spend_unbounded"] or sdk_plan.spend is not None:
            raise ContractError("local weight submission cannot include a TAO spend")

        review = {
            "schema": "fettle-local-weight-review-v1",
            "network_scope": "local",
            "endpoint": endpoint,
            "genesis_hash": chain_plan["genesis_hash"],
            "project_manifest_digest": chain_plan["manifest_digest"],
            "netuid": netuid,
            "chain_parameters_digest": chain_plan["chain_parameters_digest"],
            "weights": chain_plan["weights"],
            "wallet_name": wallet_name,
            "hotkey_name": hotkey_name,
            "sdk_plan": sdk_plan_json,
            "max_fee_tao": "0",
            "approval_expires_at_epoch": expires_at,
        }
        approval_digest = _approval_digest(review)
        preview = {
            "status": "approval-required",
            "network_scope": "local",
            "endpoint": endpoint,
            "genesis_hash": chain_plan["genesis_hash"],
            "netuid": netuid,
            "chain_plan_block": chain_plan["finalized_block"],
            "chain_plan_hash": chain_plan["finalized_hash"],
            "chain_parameters_digest": chain_plan["chain_parameters_digest"],
            "project_manifest_digest": chain_plan["manifest_digest"],
            "weights": chain_plan["weights"],
            "sdk_plan": sdk_plan_json,
            "approval_digest": approval_digest,
            "approval_expires_at_epoch": expires_at,
            "approval_required": True,
            "dispatch": "not-submitted",
            "chain_write": False,
            "wallet_accessed": True,
            "private_key_accessed": False,
            "gamma_used": False,
        }
        if confirm_digest is None:
            return preview
        if confirm_digest != approval_digest:
            return {
                **preview,
                "status": "approval-mismatch",
                "approval_required": True,
                "error": "the supplied approval digest does not match the current chain and SDK plan",
            }
        if int(time.time()) >= expires_at:
            return {
                **preview,
                "status": "approval-expired",
                "approval_required": False,
                "error": "weight approval expired before dispatch; request a fresh review",
            }

        # Recheck chain identity immediately before the policy-gated signer path.
        facts = _facts(client)
        if facts["genesis_hash"].lower() != chain_plan["genesis_hash"].lower():
            raise ContractError("local endpoint genesis changed after approval; no transaction was submitted")
        try:
            result = client.execute(
                intent,
                wallet,
                policy=policy,
                retries=0,
                wait_for_finalization=True,
                shielded=False,
            )
        except KeyboardInterrupt:
            return {
                **preview,
                "status": "submission-outcome-unknown",
                "approval_required": False,
                "dispatch": "outcome-unknown",
                "chain_write": "possible",
                "wallet_accessed": True,
                "private_key_accessed": True,
                "error_type": "KeyboardInterrupt",
                "error": "execution was interrupted; read finalized weights and pending commits before any retry",
                "retry": "do not retry until finalized weights and pending commits are read",
            }
        except Exception as exc:
            return {
                **preview,
                "status": "submission-outcome-unknown",
                "approval_required": False,
                "dispatch": "outcome-unknown",
                "chain_write": "possible",
                "wallet_accessed": True,
                "private_key_accessed": True,
                "error_type": type(exc).__name__,
                "error": (
                    f"SDK execution raised {type(exc).__name__}; the transaction outcome is unknown. "
                    "Read finalized weights and pending commits before any retry."
                ),
                "retry": "do not retry until finalized weights and pending commits are read",
            }
        if not result.success:
            return {
                **preview,
                "status": "dispatch-rejected",
                "approval_required": False,
                "dispatch": "rejected",
                "chain_write": False,
                "wallet_accessed": True,
                "private_key_accessed": True,
                "extrinsic": result.to_dict(),
            }

        signer_address = str(sdk_plan.signer_address)
        try:
            after = _current_readback(client, netuid, signer_address)
        except Exception as exc:
            return {
                **preview,
                "status": "submitted-unreconciled",
                "approval_required": False,
                "dispatch": "submitted",
                "chain_write": True,
                "wallet_accessed": True,
                "private_key_accessed": True,
                "extrinsic": result.to_dict(),
                "readback_error": type(exc).__name__,
            }

        applied = _matches_plan(after, uids, weights)
        pending = bool(after["signer_pending_commits"])
        if pending:
            status = "submitted-pending"
        elif applied:
            status = "verified-localnet"
        else:
            status = "submitted-unreconciled"
        return {
            **preview,
            "status": status,
            "approval_required": False,
            "dispatch": "submitted",
            "chain_write": True,
            "wallet_accessed": True,
            "private_key_accessed": True,
            "gamma_used": False,
            "extrinsic": result.to_dict(),
            "readback": after,
            "applied_weights_match_plan": applied,
        }
    finally:
        client.close()
