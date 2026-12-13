"""Versioned contracts shared by the CLI, runner and Studio API.

The first milestone intentionally uses the Python standard library. Optional
chain libraries never become a prerequisite for inspecting or validating a project.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import stat
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Iterable, Iterator
from urllib.parse import urlsplit

SCHEMA_VERSION = 1
ID_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{1,62}$")


class ContractError(ValueError):
    """A user-correctable contract or policy violation."""


class NetworkMode(StrEnum):
    LOCAL = "local"
    TESTNET = "testnet"
    MAINNET = "mainnet"
    DEVNET = "devnet"
    FIXTURE = "fixture"


class Provenance(StrEnum):
    MANIFEST = "manifest"
    SOURCE = "source_analysis"
    OBSERVED = "observed_event"
    DECLARED = "user_declared"
    DERIVED = "derived"


@dataclass(frozen=True, slots=True)
class NetworkIdentity:
    mode: NetworkMode
    genesis_hash: str | None = None
    endpoint: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.mode, NetworkMode):
            raise ContractError("network mode must use the shared protocol enum")
        if self.genesis_hash is not None:
            if not isinstance(self.genesis_hash, str) or not re.fullmatch(r"0x[0-9a-fA-F]{64}", self.genesis_hash):
                raise ContractError("genesis_hash must be a 32-byte 0x-prefixed value or null")
        if self.mode is NetworkMode.FIXTURE and self.genesis_hash is not None:
            raise ContractError("fixture mode cannot claim a chain genesis hash")
        if self.endpoint is not None:
            if not isinstance(self.endpoint, str) or not self.endpoint:
                raise ContractError("network endpoint must be a non-empty URL or null")
            try:
                parsed = urlsplit(self.endpoint)
                port = parsed.port
                host = parsed.hostname
                if host is None:
                    raise ValueError("missing host")
                if ":" in host:
                    ipaddress.IPv6Address(host)
                elif not re.fullmatch(r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(?:\.(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?))*\.?", host):
                    raise ValueError("invalid host")
            except ValueError as exc:
                raise ContractError("network endpoint must be a valid URL") from exc
            if parsed.scheme not in {"http", "https", "ws", "wss"} or not parsed.hostname or parsed.netloc.endswith(":") or (port is not None and not 0 < port <= 65535) or parsed.username or parsed.password or parsed.query or parsed.fragment or any(ch.isspace() for ch in self.endpoint):
                raise ContractError("network endpoint must be an HTTP(S)/WS(S) URL without credentials, query or fragment")

    def to_dict(self) -> dict[str, str | None]:
        return {"mode": self.mode.value, "genesis_hash": self.genesis_hash, "endpoint": self.endpoint}


@dataclass(frozen=True, slots=True)
class ProjectManifest:
    project_id: str
    name: str
    kind: str
    network: NetworkIdentity
    revision: str | None = None
    schema_version: int = SCHEMA_VERSION
    task_schema: str | None = None
    response_schema: str | None = None
    extensions: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.network, NetworkIdentity):
            raise ContractError("network must use NetworkIdentity")
        if not isinstance(self.project_id, str) or not ID_PATTERN.fullmatch(self.project_id):
            raise ContractError("project_id must start with a letter and contain 2-63 lowercase characters, digits, _ or -")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ContractError("name cannot be empty")
        if not isinstance(self.kind, str) or self.kind not in {"subnet", "consumer", "composition", "component"}:
            raise ContractError("kind must be subnet, consumer, composition or component")
        if isinstance(self.schema_version, bool) or not isinstance(self.schema_version, int) or self.schema_version != SCHEMA_VERSION:
            raise ContractError(f"unsupported schema_version {self.schema_version}; expected {SCHEMA_VERSION}")
        if self.revision is not None and (not isinstance(self.revision, str) or not re.fullmatch(r"[0-9a-f]{7,64}", self.revision)):
            raise ContractError("revision must be a lowercase Git object ID")
        if not isinstance(self.extensions, dict):
            raise ContractError("extensions must be an object")
        for value in (self.task_schema, self.response_schema):
            if value is not None:
                if not isinstance(value, str):
                    raise ContractError("schema paths must be strings or null")
                safe_project_path(value)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> ProjectManifest:
        if not isinstance(value, dict):
            raise ContractError("manifest must be a JSON object")
        allowed = {"schema_version", "project_id", "name", "kind", "network", "revision", "task_schema", "response_schema", "extensions"}
        missing = allowed - set(value)
        if missing:
            raise ContractError(f"missing manifest fields: {', '.join(sorted(missing))}")
        unknown = set(value) - allowed
        if unknown:
            raise ContractError(f"unknown manifest fields: {', '.join(sorted(unknown))}")
        net = value.get("network")
        network_fields = {"mode", "genesis_hash", "endpoint"}
        if not isinstance(net, dict) or set(net) - network_fields or network_fields - set(net):
            raise ContractError("network must contain only mode, genesis_hash and endpoint")
        try:
            mode = NetworkMode(net.get("mode"))
        except (TypeError, ValueError) as exc:
            raise ContractError("network.mode must be a supported mode") from exc
        return cls(
            schema_version=value.get("schema_version", SCHEMA_VERSION),
            project_id=value.get("project_id", ""), name=value.get("name", ""),
            kind=value.get("kind", ""), network=NetworkIdentity(mode, net.get("genesis_hash"), net.get("endpoint")),
            revision=value.get("revision"), task_schema=value.get("task_schema"),
            response_schema=value.get("response_schema"), extensions=value.get("extensions", {}),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version, "project_id": self.project_id, "name": self.name,
            "kind": self.kind, "network": self.network.to_dict(),
            "revision": self.revision, "task_schema": self.task_schema,
            "response_schema": self.response_schema, "extensions": self.extensions,
        }


def safe_project_path(value: str) -> PurePosixPath:
    """Validate a manifest path without following links or touching the filesystem."""
    if not isinstance(value, str):
        raise ContractError("project path must be a string")
    path = PurePosixPath(value)
    if not value or "\x00" in value or path.is_absolute() or any(part in ("", ".", "..") for part in value.split("/")) or "\\" in value:
        raise ContractError(f"unsafe project-relative path: {value!r}")
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", value):
        raise ContractError(f"project path contains unsupported characters: {value!r}")
    return path


def resolve_project_file(root: Path, relative: str) -> Path:
    """Resolve an existing regular project file for display or metadata use.

    This path result is not a safe execution handle: security-sensitive reads
    should use :func:`open_project_file`, which opens every component relative
    to a directory descriptor with no-follow flags.
    """
    safe_project_path(relative)
    try:
        root = root.resolve(strict=True)
    except OSError as exc:
        raise ContractError("project root does not exist") from exc
    candidate = root.joinpath(*PurePosixPath(relative).parts)
    current = root
    for part in PurePosixPath(relative).parts:
        current = current / part
        if current.is_symlink():
            raise ContractError("project paths may not traverse symlinks")
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise ContractError("project file does not exist") from exc
    if root not in resolved.parents:
        raise ContractError("project path escapes project root")
    if not stat.S_ISREG(resolved.stat().st_mode):
        raise ContractError("project path must resolve to a regular file")
    return resolved


@contextmanager
def open_project_file(root: Path, relative: str) -> Iterator[BinaryIO]:
    """Open a project file without following symlinks or path replacements.

    The function intentionally fails closed on platforms without the required
    directory/no-follow primitives. It is read-only; writes need a separate
    atomic, directory-descriptor-based API.
    """
    parts = safe_project_path(relative).parts
    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
        raise ContractError("safe no-follow file access is unavailable on this platform")
    try:
        root_path = root.resolve(strict=True)
    except OSError as exc:
        raise ContractError("project root does not exist") from exc
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    file_flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    directory_fd: int | None = None
    file_fd: int | None = None
    try:
        directory_fd = os.open(root_path, directory_flags)
        for part in parts[:-1]:
            next_fd = os.open(part, directory_flags, dir_fd=directory_fd)
            os.close(directory_fd)
            directory_fd = next_fd
        file_fd = os.open(parts[-1], file_flags, dir_fd=directory_fd)
        if not stat.S_ISREG(os.fstat(file_fd).st_mode):
            raise ContractError("project path must resolve to a regular file")
        with os.fdopen(file_fd, "rb") as stream:
            file_fd = None
            yield stream
    except OSError as exc:
        raise ContractError("project file could not be opened safely") from exc
    finally:
        if file_fd is not None:
            os.close(file_fd)
        if directory_fd is not None:
            os.close(directory_fd)


def canonical_json(value: Any) -> bytes:
    """Stable UTF-8 JSON; floats are forbidden in integrity-bearing values."""
    def check(item: Any, path: str = "$") -> None:
        if isinstance(item, float):
            raise ContractError(f"floating point value at {path}; use an integer or decimal string")
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise ContractError(f"non-string object key at {path}")
                check(child, f"{path}.{key}")
        elif isinstance(item, (list, tuple)):
            for index, child in enumerate(item):
                check(child, f"{path}[{index}]")
    check(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha256_digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


@dataclass(frozen=True, slots=True)
class GraphNode:
    node_id: str
    kind: str
    label: str
    revision: str | None = None


@dataclass(frozen=True, slots=True)
class GraphEdge:
    source: str
    target: str
    relation: str
    provenance: Provenance
    confidence: str = "confirmed"
    evidence_ref: str | None = None


@dataclass(frozen=True, slots=True)
class IntelligenceGraph:
    nodes: tuple[GraphNode, ...]
    edges: tuple[GraphEdge, ...]

    def __post_init__(self) -> None:
        ids = [node.node_id for node in self.nodes]
        if len(ids) != len(set(ids)):
            raise ContractError("graph node IDs must be unique")
        known = set(ids)
        if any(edge.source not in known or edge.target not in known for edge in self.edges):
            raise ContractError("graph edge references an unknown node")

    def impact(self, changed_ids: Iterable[str]) -> list[str]:
        """Return transitive dependents, preserving stable graph order."""
        known = {node.node_id for node in self.nodes}
        changed = set(changed_ids)
        frontier = changed.copy()
        unknown = changed - known
        if unknown:
            raise ContractError(f"unknown changed graph node(s): {', '.join(sorted(unknown))}")
        affected: set[str] = set()
        while frontier:
            reached = {edge.target for edge in self.edges if edge.source in frontier} - affected - changed
            affected.update(reached)
            frontier = reached
        return [node.node_id for node in self.nodes if node.node_id in affected]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
