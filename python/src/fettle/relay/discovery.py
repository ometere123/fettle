"""Read native service listings and inspect local documents without signing.

This deliberately supports only a project's genesis-bound local chain and
numeric loopback HTTP documents. It never resolves a hostname, follows a
redirect, accesses a wallet or claims a listed service was tested.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import math
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from fettle.core.contracts import ContractError, NetworkMode
from fettle.network import _client, _facts, _project_manifest, validate_local_endpoint

MAX_DOCUMENT_BYTES = 65_536
MAX_LISTINGS = 512
MAX_SCHEMAS = 8


def _numeric_loopback_url(value: object) -> str:
    if not isinstance(value, str) or not value or len(value) > 2048 or not value.isascii():
        raise ContractError("service URL must be a bounded ASCII loopback HTTP URL")
    if any(ord(char) <= 32 or ord(char) == 127 for char in value) or any(char in value for char in "\\?#"):
        raise ContractError("service URL contains invalid characters")
    try:
        parts = urlsplit(value)
        host = parts.hostname
        port = parts.port
        if not host or "%" in host:
            raise ValueError("empty or scoped address")
        ip = ipaddress.ip_address(host)
    except ValueError as exc:
        raise ContractError("service URL must use a numeric loopback address") from exc
    if (parts.scheme != "http" or not ip.is_loopback or not port or parts.username is not None
            or parts.password is not None or parts.query or parts.fragment or not parts.path.startswith("/")
            or parts.netloc.endswith(":")):
        raise ContractError("service URL must use numeric loopback HTTP with a port and path, without credentials or query")
    return value


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("service JSON has duplicate object keys")
        result[key] = value
    return result


def _fetch_json(url: str) -> tuple[dict[str, Any], str]:
    url = _numeric_loopback_url(url)
    request = Request(url, headers={"Accept": "application/json"}, method="GET")
    try:
        with build_opener(ProxyHandler({}), _NoRedirect()).open(request, timeout=5) as response:
            if response.status != 200:
                raise ContractError("service document returned a non-200 response")
            raw = response.read(MAX_DOCUMENT_BYTES + 1)
    except (HTTPError, URLError, OSError, TimeoutError) as exc:
        raise ContractError(f"service document fetch failed ({type(exc).__name__}); redirects are not followed") from exc
    if len(raw) > MAX_DOCUMENT_BYTES:
        raise ContractError("service document exceeds the 65536-byte limit")
    try:
        def reject_constant(value: str) -> None:
            raise ContractError(f"invalid JSON constant: {value}")
        def finite_float(value: str) -> float:
            number = float(value)
            if not math.isfinite(number):
                raise ContractError("service JSON contains a non-finite number")
            return number
        result = json.loads(raw, object_pairs_hook=_unique_json_object, parse_constant=reject_constant,
                            parse_float=finite_float)
    except (UnicodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise ContractError("service document is not valid bounded JSON") from exc
    if not isinstance(result, dict):
        raise ContractError("service document must be a JSON object")
    return result, "sha256:" + hashlib.sha256(raw).hexdigest()


def list_local_services(root: Path, netuid: int) -> dict[str, Any]:
    """Read the official SDK service catalog at a single finalized local block."""
    if isinstance(netuid, bool) or not isinstance(netuid, int) or not 0 <= netuid <= 65535:
        raise ContractError("netuid must be an integer from 0 to 65535")
    root = root.expanduser().resolve(strict=True)
    manifest, _, manifest_digest = _project_manifest(root)
    network = manifest.network
    if network.mode is not NetworkMode.LOCAL or not network.endpoint or not network.genesis_hash:
        raise ContractError("bind this local project to a loopback Subtensor first with `fettle network bind-local`")
    endpoint = validate_local_endpoint(network.endpoint)
    client = _client(endpoint)
    try:
        facts = _facts(client)
        if facts["genesis_hash"].lower() != network.genesis_hash.lower():
            raise ContractError("local endpoint genesis changed; refusing service discovery")
        try:
            records = client.at(block=facts["finalized_block"]).subnets.services(netuid)
        except Exception as exc:
            raise ContractError(f"could not read local subnet services ({type(exc).__name__})") from exc
        if not isinstance(records, dict) or len(records) > MAX_LISTINGS:
            raise ContractError("chain returned an invalid or excessive service catalog")
        if any(not isinstance(hotkey, str) or not hotkey.isascii() or not hotkey.isalnum()
               or not 1 <= len(hotkey) <= 128 for hotkey in records):
            raise ContractError("chain returned an invalid service publisher")
        services = []
        for hotkey, record in sorted(records.items()):
            if not isinstance(hotkey, str) or not hotkey or not isinstance(record, dict):
                raise ContractError("chain returned an invalid service record")
            owner = record.get("owner")
            if not isinstance(owner, bool):
                raise ContractError("chain returned an invalid owner flag")
            try:
                url = _numeric_loopback_url(record.get("url"))
                fetch_status = "available-for-local-inspection"
            except ContractError:
                # Do not echo unsafe URLs, which may contain credentials.
                url = None
                fetch_status = "blocked-unsupported-url"
            services.append({"publisher_hotkey": hotkey, "owner": owner, "document_url": url,
                             "document_fetch_status": fetch_status, "operation_tested": False})
        return {"schema": "fettle-native-service-catalog-v1", "network_scope": "local",
                "endpoint": endpoint, "genesis_hash": facts["genesis_hash"], "netuid": netuid,
                "finalized_block": facts["finalized_block"], "finalized_hash": facts["finalized_hash"],
                "manifest_digest": manifest_digest, "services": services,
                "source": "official-sdk-subnets.services", "wallet_accessed": False, "chain_write": False}
    finally:
        client.close()


def inspect_local_service(root: Path, netuid: int, publisher_hotkey: str) -> dict[str, Any]:
    """Fetch a chain-listed local document and OpenAPI specs with strict bounds."""
    if (not isinstance(publisher_hotkey, str) or not publisher_hotkey.isascii()
            or not publisher_hotkey.isalnum() or not 1 <= len(publisher_hotkey) <= 128):
        raise ContractError("publisher hotkey is required")
    catalog = list_local_services(root, netuid)
    matches = [entry for entry in catalog["services"] if entry["publisher_hotkey"] == publisher_hotkey]
    if len(matches) != 1:
        raise ContractError("publisher has no unique service listing at the finalized block")
    listing = matches[0]
    if listing["document_url"] is None:
        raise ContractError("listed service URL is unsupported; inspection accepts numeric loopback HTTP only")
    document, document_digest = _fetch_json(listing["document_url"])
    publishers = document.get("publishers")
    if not isinstance(publishers, list) or not any(
        isinstance(row, dict) and type(row.get("netuid")) is int and row.get("netuid") == netuid
        and row.get("hotkey") == publisher_hotkey
        for row in publishers
    ):
        raise ContractError("service document does not bind the chain publisher and netuid")
    entries = document.get("services")
    if not isinstance(entries, list) or len(entries) > MAX_SCHEMAS:
        raise ContractError("service document has missing or excessive service entries")
    specs = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ContractError("service entry must be an object")
        if entry.get("type") != "openapi":
            continue
        spec_url = _numeric_loopback_url(entry.get("endpoint"))
        spec, spec_digest = _fetch_json(spec_url)
        if not isinstance(spec.get("openapi"), str) or not isinstance(spec.get("paths"), dict):
            raise ContractError("service OpenAPI document lacks a version or paths object")
        specs.append({"type": "openapi", "url": spec_url, "sha256": spec_digest, "document": spec})
    if not specs:
        raise ContractError("service document does not contain a supported OpenAPI entry")
    return {"schema": "fettle-native-service-inspection-v1", "network_scope": "local",
            "genesis_hash": catalog["genesis_hash"], "endpoint": catalog["endpoint"], "netuid": netuid,
            "finalized_block": catalog["finalized_block"], "finalized_hash": catalog["finalized_hash"],
            "manifest_digest": catalog["manifest_digest"], "publisher_hotkey": publisher_hotkey,
            "owner": listing["owner"], "document_url": listing["document_url"],
            "document_sha256": document_digest, "document": document, "openapi": specs,
            "document_provenance": "fetched-untrusted-publisher-claim",
            "operation_tested": False, "payment_verified": False, "wallet_accessed": False, "chain_write": False}
