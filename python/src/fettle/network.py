"""Read-only local Subtensor binding and hyperparameter-aware planning."""

from __future__ import annotations

import hashlib
import importlib.metadata
import ipaddress
import json
import re
from decimal import Decimal, ROUND_DOWN, localcontext
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fettle.core.contracts import ContractError, NetworkIdentity, NetworkMode, ProjectManifest, canonical_json
from fettle.evaluation import plan_bounded_weights
from fettle.workspace import read_project_file, write_project_file

EXPECTED_BITTENSOR_VERSION = "11.3.11"
U16_MAX = 65535


def validate_local_endpoint(endpoint: str) -> str:
    if not isinstance(endpoint, str) or not endpoint:
        raise ContractError("a local WebSocket endpoint is required")
    try:
        parsed = urlsplit(endpoint)
        host = parsed.hostname
        port = parsed.port
        loopback = host == "localhost" or (host is not None and ipaddress.ip_address(host).is_loopback)
    except ValueError as exc:
        raise ContractError("endpoint must be a valid loopback WebSocket URL") from exc
    if (
        parsed.scheme not in {"ws", "wss"}
        or not loopback
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or (parsed.path not in {"", "/"})
        or (parsed.netloc.endswith(":") or (port is not None and not 0 < port <= 65535))
    ):
        raise ContractError("local binding accepts only loopback ws:// or wss:// endpoints without credentials or extra paths")
    return endpoint


def _client(endpoint: str) -> Any:
    validate_local_endpoint(endpoint)
    try:
        version = importlib.metadata.version("bittensor")
    except importlib.metadata.PackageNotFoundError as exc:
        raise ContractError("local Subtensor reads require the optional SDK: install with `pip install -e '.[bittensor]'`") from exc
    if version != EXPECTED_BITTENSOR_VERSION:
        raise ContractError(f"local Subtensor reads require bittensor=={EXPECTED_BITTENSOR_VERSION}; found {version}")
    try:
        import bittensor as bt

        return bt.subtensor(network=endpoint, fallback_endpoints=[])
    except Exception as exc:
        raise ContractError(f"could not connect to the local Subtensor endpoint ({type(exc).__name__})") from exc


def _field(value: Any, name: str) -> Any:
    if isinstance(value, dict):
        return value.get(name)
    return getattr(value, name, None)


def _project_manifest(root: Path) -> tuple[ProjectManifest, bytes, str]:
    raw, digest = read_project_file(root, "fettle.project.json")
    try:
        manifest = ProjectManifest.from_dict(json.loads(raw))
    except (json.JSONDecodeError, UnicodeError, TypeError) as exc:
        raise ContractError("project manifest could not be read for network verification") from exc
    return manifest, raw, digest


def _genesis_hash(endpoint: str) -> str:
    """Use the standard read-only Substrate RPC, independent of pruning state."""
    try:
        from websockets.sync.client import connect

        request = json.dumps({"id": 1, "jsonrpc": "2.0", "method": "chain_getBlockHash", "params": [0]})
        with connect(endpoint, open_timeout=5, close_timeout=2, max_size=65_536, proxy=None) as socket:
            socket.send(request)
            response = json.loads(socket.recv(timeout=5))
    except Exception as exc:
        raise ContractError(f"could not query the local genesis hash ({type(exc).__name__})") from exc
    if response.get("id") != 1 or response.get("error") is not None:
        raise ContractError("local Subtensor returned an invalid genesis-hash RPC response")
    genesis_hash = response.get("result")
    if not isinstance(genesis_hash, str) or not re.fullmatch(r"0x[0-9a-fA-F]{64}", genesis_hash):
        raise ContractError("local Subtensor returned an invalid genesis hash")
    return genesis_hash.lower()


def _facts(client: Any) -> dict[str, Any]:
    try:
        genesis_hash = _genesis_hash(client.endpoint)
        finalized_block = client.finalized_block
        finalized = client.block_info(finalized_block)
        finalized_hash = _field(finalized, "hash")
    except Exception as exc:
        raise ContractError(f"could not read finalized local chain identity ({type(exc).__name__})") from exc
    if not isinstance(finalized_hash, str) or not isinstance(finalized_block, int):
        raise ContractError("local chain returned incomplete block identity")
    return {
        "network": "local",
        "endpoint": client.endpoint,
        "genesis_hash": genesis_hash,
        "finalized_block": finalized_block,
        "finalized_hash": finalized_hash,
    }


def inspect_local_endpoint(endpoint: str) -> dict[str, Any]:
    client = _client(endpoint)
    try:
        facts = _facts(client)
        return {**facts, "sdk": f"bittensor=={EXPECTED_BITTENSOR_VERSION}", "chain_write": False}
    finally:
        client.close()


def bind_local_project(root: Path, endpoint: str) -> dict[str, Any]:
    endpoint = validate_local_endpoint(endpoint)
    root = root.expanduser().resolve(strict=True)
    manifest, original, digest = _project_manifest(root)
    if manifest.network.mode is not NetworkMode.LOCAL:
        raise ContractError("only a project explicitly configured for network mode 'local' can bind to this endpoint")
    current = manifest.network
    if current.endpoint not in (None, endpoint):
        raise ContractError("project is already bound to a different endpoint; refusing to replace its network identity")

    facts = inspect_local_endpoint(endpoint)
    if current.genesis_hash not in (None, facts["genesis_hash"]):
        raise ContractError("project genesis hash does not match the local endpoint; refusing to replace its network identity")
    if current.endpoint == endpoint and current.genesis_hash == facts["genesis_hash"]:
        return {**facts, "project_id": manifest.project_id, "already_bound": True, "manifest_updated": False}

    updated = type(manifest)(
        project_id=manifest.project_id,
        name=manifest.name,
        kind=manifest.kind,
        network=NetworkIdentity(NetworkMode.LOCAL, facts["genesis_hash"], endpoint),
        revision=manifest.revision,
        schema_version=manifest.schema_version,
        task_schema=manifest.task_schema,
        response_schema=manifest.response_schema,
        extensions=manifest.extensions,
    )
    document = json.dumps(updated.to_dict(), sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    saved = write_project_file(root, "fettle.project.json", document.encode("utf-8"), expected_digest=digest)
    return {
        **facts,
        "project_id": manifest.project_id,
        "already_bound": False,
        "manifest_updated": True,
        "manifest_digest": saved.digest,
        "network_write": False,
        "manifest_bytes_before": len(original),
    }


def _max_weight_fraction(raw: object) -> Decimal:
    if isinstance(raw, bool) or not isinstance(raw, int) or not 1 <= raw <= U16_MAX:
        raise ContractError("chain returned an invalid max_weights_limit u16")
    with localcontext() as context:
        context.prec = 60
        return (Decimal(raw) / Decimal(U16_MAX)).quantize(Decimal("0.000000000000000001"), rounding=ROUND_DOWN)


def plan_local_weights(root: Path, netuid: int, scores: object) -> dict[str, Any]:
    if isinstance(netuid, bool) or not isinstance(netuid, int) or not 0 <= netuid <= 65535:
        raise ContractError("netuid must be an integer from 0 to 65535")
    root = root.expanduser().resolve(strict=True)
    manifest, _, manifest_digest = _project_manifest(root)
    network = manifest.network
    if network.mode is not NetworkMode.LOCAL or network.endpoint is None or network.genesis_hash is None:
        raise ContractError("bind this local project to a loopback Subtensor first with `fettle network bind-local`")
    endpoint = validate_local_endpoint(network.endpoint)
    client = _client(endpoint)
    try:
        facts = _facts(client)
        if facts["genesis_hash"].lower() != network.genesis_hash.lower():
            raise ContractError("local endpoint genesis changed; refusing to reuse this project network identity")
        view = client.at(block=facts["finalized_block"])
        try:
            parameters = view.subnets.subnet_hyperparameters(netuid)
            neurons = view.neurons.neurons(netuid, lite=True)
            maximum = _field(parameters, "max_weights_limit")
            minimum = _field(parameters, "min_allowed_weights")
            active = _field(parameters, "subnet_is_active")
            if not isinstance(parameters, dict) or not parameters:
                raise ContractError(f"netuid {netuid} does not exist at finalized block {facts['finalized_block']}")
            if active is not True:
                raise ContractError(f"netuid {netuid} is not active at finalized block {facts['finalized_block']}")
            cap = _max_weight_fraction(maximum)
            if isinstance(minimum, bool) or not isinstance(minimum, int) or minimum < 1:
                raise ContractError("chain returned an invalid min_allowed_weights value")
            if not isinstance(scores, dict):
                raise ContractError("scores must be an object mapping active neuron UIDs to scores")
            active_uids = {int(_field(neuron, "uid")) for neuron in neurons if _field(neuron, "active") is True}
            canonical_uids = {
                uid for uid in scores
                if isinstance(uid, str) and uid.isascii() and uid.isdecimal() and str(int(uid)) == uid
            }
            if canonical_uids != set(scores):
                raise ContractError("scores must use canonical decimal UID keys")
            score_uids = {int(uid) for uid in canonical_uids}
            if not score_uids.issubset(active_uids):
                raise ContractError("every scored UID must be an active neuron on this finalized metagraph")
            positive = 0
            for value in scores.values():
                try:
                    number = Decimal(str(value))
                except Exception as exc:
                    raise ContractError("scores must be exact decimal strings or JSON numbers") from exc
                if number > 0:
                    positive += 1
            if positive < minimum:
                raise ContractError(f"the chain requires at least {minimum} positive weight entries; this plan has {positive}")
            plan = plan_bounded_weights(scores, max_weight=cap)
        except ContractError:
            raise
        except Exception as exc:
            raise ContractError(f"could not read subnet {netuid} at the finalized snapshot ({type(exc).__name__})") from exc
        plan["network_scope"] = "local"
        plan["endpoint"] = endpoint
        plan["genesis_hash"] = facts["genesis_hash"]
        plan["finalized_block"] = facts["finalized_block"]
        plan["finalized_hash"] = facts["finalized_hash"]
        plan["netuid"] = netuid
        plan["manifest_digest"] = manifest_digest
        plan["chain_parameters"] = {
            "max_weights_limit_u16": maximum,
            "max_weight_fraction": format(cap, ".18f"),
            "min_allowed_weights": minimum,
            "weights_rate_limit": _field(parameters, "weights_rate_limit"),
            "tempo": _field(parameters, "tempo"),
            "commit_reveal_weights_enabled": _field(parameters, "commit_reveal_weights_enabled"),
            "snapshot_block": facts["finalized_block"],
        }
        parameters_bytes = canonical_json(parameters)
        plan["chain_parameters_digest"] = "sha256:" + hashlib.sha256(parameters_bytes).hexdigest()
        plan["dispatch"] = "not-submitted"
        plan["network_write"] = False
        plan["wallet_accessed"] = False
        plan["gamma_used"] = False
        return plan
    finally:
        client.close()
