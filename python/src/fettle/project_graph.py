"""Declared project dependency graph and evidence-bound qualification snapshots.

A graph describes dependencies; it does not execute checks or discover imports.
All declared relationships retain their provenance and are reported as declarations.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fettle.core.contracts import ContractError, GraphEdge, GraphNode, IntelligenceGraph, Provenance, canonical_json, sha256_digest
from fettle.evaluation import parse_json
from fettle.evidence.bundle import Check, qualifies, verify_bundle
from fettle.workspace import load_manifest, read_project_file

GRAPH_PATH = "fettle.graph.json"
_NODE_ID = re.compile(r"[a-z][a-z0-9_-]{1,62}\Z")
_ALLOWED_KINDS = {"schema", "scoring", "source", "runtime", "dependency", "service", "client", "test", "check", "release"}


def load_project_graph(root: Path) -> tuple[IntelligenceGraph, dict[str, dict[str, Any]], str]:
    """Read a bounded, explicitly declared graph without following project symlinks."""
    load_manifest(root)
    raw, digest = read_project_file(root, GRAPH_PATH)
    data = parse_json(raw)
    if not isinstance(data, dict) or set(data) != {"version", "nodes", "edges"} or type(data["version"]) is not int or data["version"] != 1:
        raise ContractError("graph requires version 1 and nodes and edges arrays")
    nodes, edges = data["nodes"], data["edges"]
    if not isinstance(nodes, list) or not isinstance(edges, list) or len(nodes) > 1000 or len(edges) > 4000:
        raise ContractError("graph nodes and edges must be bounded arrays")
    descriptions: dict[str, dict[str, Any]] = {}
    graph_nodes = []
    for node in nodes:
        if not isinstance(node, dict) or set(node) != {"id", "kind", "label", "path", "check_id"}:
            raise ContractError("each graph node requires id, kind, label, path and check_id")
        node_id, kind, label = node["id"], node["kind"], node["label"]
        if not isinstance(node_id, str) or not _NODE_ID.fullmatch(node_id) or node_id in descriptions:
            raise ContractError("graph node IDs must be unique lowercase identifiers")
        if not isinstance(kind, str) or kind not in _ALLOWED_KINDS or not isinstance(label, str) or not label.strip() or len(label) > 200:
            raise ContractError("graph node kind or label is invalid")
        path, check_id = node["path"], node["check_id"]
        if path is not None:
            from fettle.core.contracts import safe_project_path
            safe_project_path(path)
        if kind == "check":
            if not isinstance(check_id, str) or not check_id or len(check_id) > 128 or path is not None:
                raise ContractError("check nodes need a check_id and no path")
        elif check_id is not None:
            raise ContractError("only check nodes may have a check_id")
        if kind in {"schema", "scoring", "source", "runtime", "dependency", "service", "client", "test"} and path is None:
            raise ContractError("file-backed graph nodes require a project-relative path")
        descriptions[node_id] = node
        graph_nodes.append(GraphNode(node_id, kind, label))
    check_ids = [n["check_id"] for n in nodes if n["kind"] == "check"]
    if len(check_ids) != len(set(check_ids)):
        raise ContractError("check node check_id values must be unique")
    graph_edges = []
    seen_edges = set()
    for edge in edges:
        if not isinstance(edge, dict) or set(edge) != {"source", "target"}:
            raise ContractError("each graph edge requires source and target")
        source, target = edge["source"], edge["target"]
        if not isinstance(source, str) or not isinstance(target, str) or (source, target) in seen_edges:
            raise ContractError("graph edges must be unique string pairs")
        seen_edges.add((source, target))
        graph_edges.append(GraphEdge(source, target, "invalidates", Provenance.DECLARED, "declared", GRAPH_PATH))
    return IntelligenceGraph(tuple(graph_nodes), tuple(graph_edges)), descriptions, digest


def _file_digests(root: Path, nodes: dict[str, dict[str, Any]]) -> dict[str, str | None]:
    result: dict[str, str | None] = {}
    for node_id, node in nodes.items():
        path = node["path"]
        if path is not None:
            try:
                _, result[node_id] = read_project_file(root, path)
            except (OSError, ContractError):
                # Missing, unreadable, or unsafe files must never qualify as unchanged.
                result[node_id] = None
    return result


def capture_qualification(root: Path, bundle: Path) -> dict[str, Any]:
    """Capture current graph inputs and a verified evidence bundle for later staleness checks."""
    graph, nodes, graph_digest = load_project_graph(root)
    del graph
    manifest = load_manifest(root)
    _, manifest_digest = read_project_file(root, "fettle.project.json")
    files = _file_digests(root, nodes)
    verification = verify_bundle(bundle)
    if not verification or not all(verification.values()):
        raise ContractError("evidence bundle verification failed")
    from fettle.core.contracts import open_project_file
    with open_project_file(bundle, "manifest.json") as stream:
        bundle_manifest = parse_json(stream.read(65_537))
    if not isinstance(bundle_manifest, dict) or bundle_manifest.get("project_id") != manifest.project_id or bundle_manifest.get("project_manifest_digest") != manifest_digest or bundle_manifest.get("network") != manifest.network.to_dict():
        raise ContractError("bundle project, manifest digest or network does not match this project")
    with open_project_file(bundle, "checks.json") as stream:
        parsed = parse_json(stream.read(65_537))
    if not isinstance(parsed, list):
        raise ContractError("bundle checks must be a list")
    checks = [Check.from_dict(item) for item in parsed]
    if len({c.check_id for c in checks}) != len(checks):
        raise ContractError("bundle check IDs must be unique")
    graph_checks = {n["check_id"] for n in nodes.values() if n["kind"] == "check"}
    required = {c.check_id for c in checks if c.required}
    if not required or not required.issubset(graph_checks):
        raise ContractError("every required evidence check must be represented in the graph")
    if any(value is None for value in files.values()):
        raise ContractError("all graph files must be safely readable before qualification")
    available = {name for name, valid in verification.items() if valid and name.startswith("artifacts/")}
    bundle_qualified = qualifies(checks, available)
    with open_project_file(bundle, "sha256sums.txt") as stream:
        bundle_digest = sha256_digest(stream.read(4 * 1024 * 1024 + 1))
    snapshot: dict[str, Any] = {
        "schema": "fettle-qualification-snapshot-v1", "project_id": manifest.project_id,
        "manifest_digest": manifest_digest, "graph_digest": graph_digest, "files": files,
        "checks": [c.to_dict() for c in checks], "bundle_digest": bundle_digest,
        "bundle_qualified": bundle_qualified,
    }
    snapshot["snapshot_digest"] = sha256_digest(canonical_json(snapshot))
    return snapshot


def assess_qualification(root: Path, bundle: Path, snapshot: object) -> dict[str, Any]:
    """Recheck evidence and project inputs; never mutate historical evidence."""
    if not isinstance(snapshot, dict) or set(snapshot) != {"schema", "project_id", "manifest_digest", "graph_digest", "files", "checks", "bundle_digest", "bundle_qualified", "snapshot_digest"}:
        raise ContractError("invalid qualification snapshot")
    body = {k: v for k, v in snapshot.items() if k != "snapshot_digest"}
    if snapshot["schema"] != "fettle-qualification-snapshot-v1" or sha256_digest(canonical_json(body)) != snapshot["snapshot_digest"]:
        raise ContractError("qualification snapshot digest does not match")
    current = capture_qualification(root, bundle)
    graph, nodes, _ = load_project_graph(root)
    if current["project_id"] != snapshot["project_id"]:
        raise ContractError("snapshot belongs to another project")
    graph_changed = current["graph_digest"] != snapshot["graph_digest"]
    manifest_changed = current["manifest_digest"] != snapshot["manifest_digest"]
    bundle_changed = current["bundle_digest"] != snapshot["bundle_digest"]
    previous_files = snapshot["files"]
    if not isinstance(previous_files, dict):
        raise ContractError("invalid snapshot file digests")
    changed = sorted(k for k, digest in current["files"].items() if previous_files.get(k) != digest)
    impacted = graph.impact(changed)
    affected_check_ids = {nodes[node_id]["check_id"] for node_id in impacted if nodes[node_id]["kind"] == "check"}
    checks = [Check.from_dict(item) for item in current["checks"]]
    required_affected = sorted(c.check_id for c in checks if c.required and c.check_id in affected_check_ids)
    reasons = []
    if graph_changed: reasons.append("dependency graph changed")
    if manifest_changed: reasons.append("project manifest changed")
    if bundle_changed: reasons.append("evidence bundle changed")
    if required_affected: reasons.append("required checks affected by changed project inputs")
    if changed and not required_affected: reasons.append("changed inputs need dependency coverage review")
    if not current["bundle_qualified"]: reasons.append("required evidence checks are not all passed")
    return {"status": "stale" if reasons else "current", "evidence_current": not reasons,
            "release_qualified": False,
            "reasons": reasons, "changed_nodes": changed, "affected_nodes": impacted,
            "affected_required_checks": required_affected, "graph_provenance": "user_declared",
            "snapshot_digest": snapshot["snapshot_digest"], "historical_evidence_modified": False,
            "limitations": ["Graph edges are user declarations; completeness is not verified.",
                            "Snapshot digests detect accidental edits, not deliberate forgery.",
                            "This check does not establish source revision, receipt finality, or release eligibility."]}
