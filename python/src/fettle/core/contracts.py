"""Versioned contracts shared by the CLI, runner and Studio API.

The first milestone intentionally uses the Python standard library. Optional
chain libraries never become a prerequisite for inspecting or validating a project.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any, Iterable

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
        if self.mode in (NetworkMode.LOCAL, NetworkMode.TESTNET, NetworkMode.MAINNET, NetworkMode.DEVNET) and self.genesis_hash is not None and not re.fullmatch(r"0x[0-9a-fA-F]{64}", self.genesis_hash):
            raise ContractError("genesis_hash must be a 32-byte 0x-prefixed value")
        if self.mode is NetworkMode.FIXTURE and self.genesis_hash is not None:
            raise ContractError("fixture mode cannot claim a chain genesis hash")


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
        if not ID_PATTERN.fullmatch(self.project_id):
            raise ContractError("project_id must start with a letter and contain 2-63 lowercase characters, digits, _ or -")
        if not self.name.strip():
            raise ContractError("name cannot be empty")
        if self.kind not in {"subnet", "consumer", "composition", "component"}:
            raise ContractError("kind must be subnet, consumer, composition or component")
        if self.schema_version != SCHEMA_VERSION:
            raise ContractError(f"unsupported schema_version {self.schema_version}; expected {SCHEMA_VERSION}")
        if self.revision is not None and not re.fullmatch(r"[0-9a-f]{7,64}", self.revision):
            raise ContractError("revision must be a lowercase Git object ID")
        for value in (self.task_schema, self.response_schema):
            if value is not None:
                safe_project_path(value)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> ProjectManifest:
        allowed = {"schema_version", "project_id", "name", "kind", "network", "revision", "task_schema", "response_schema", "extensions"}
        unknown = set(value) - allowed
        if unknown:
            raise ContractError(f"unknown manifest fields: {', '.join(sorted(unknown))}")
        net = value.get("network")
        if not isinstance(net, dict) or set(net) - {"mode", "genesis_hash", "endpoint"}:
            raise ContractError("network must contain only mode, genesis_hash and endpoint")
        return cls(
            schema_version=value.get("schema_version", SCHEMA_VERSION),
            project_id=value.get("project_id", ""), name=value.get("name", ""),
            kind=value.get("kind", ""), network=NetworkIdentity(NetworkMode(net.get("mode")), net.get("genesis_hash"), net.get("endpoint")),
            revision=value.get("revision"), task_schema=value.get("task_schema"),
            response_schema=value.get("response_schema"), extensions=value.get("extensions", {}),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version, "project_id": self.project_id, "name": self.name,
            "kind": self.kind, "network": {"mode": self.network.mode.value, "genesis_hash": self.network.genesis_hash, "endpoint": self.network.endpoint},
            "revision": self.revision, "task_schema": self.task_schema,
            "response_schema": self.response_schema, "extensions": self.extensions,
        }


def safe_project_path(value: str) -> PurePosixPath:
    """Validate a manifest path without following links or touching the filesystem."""
    path = PurePosixPath(value)
    if not value or "\x00" in value or path.is_absolute() or any(part in ("", ".", "..") for part in value.split("/")) or "\\" in value:
        raise ContractError(f"unsafe project-relative path: {value!r}")
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", value):
        raise ContractError(f"project path contains unsupported characters: {value!r}")
    return path


def resolve_project_file(root: Path, relative: str) -> Path:
    """Resolve a regular project file and reject traversal and symlinks."""
    safe_project_path(relative)
    root = root.resolve(strict=True)
    candidate = root.joinpath(*PurePosixPath(relative).parts)
    current = root
    for part in PurePosixPath(relative).parts:
        current = current / part
        if current.is_symlink():
            raise ContractError("project paths may not traverse symlinks")
    resolved = candidate.resolve(strict=False)
    if root not in resolved.parents:
        raise ContractError("project path escapes project root")
    return resolved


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
        frontier = set(changed_ids)
        unknown = frontier - known
        if unknown:
            raise ContractError(f"unknown changed graph node(s): {', '.join(sorted(unknown))}")
        affected: set[str] = set()
        while frontier:
            reached = {edge.target for edge in self.edges if edge.source in frontier} - affected - frontier
            affected.update(reached)
            frontier = reached
        return [node.node_id for node in self.nodes if node.node_id in affected]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
