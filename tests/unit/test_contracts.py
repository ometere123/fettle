from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fettle.core.contracts import (
    ContractError, GraphEdge, GraphNode, IntelligenceGraph, NetworkIdentity, NetworkMode,
    ProjectManifest, Provenance, canonical_json, resolve_project_file, safe_project_path,
)
from fettle.evidence.bundle import Check, CheckStatus, export_bundle, qualifies, verify_bundle
from fettle.runtime.protocol import Operation, RunnerCommand
from fettle.trace.events import TraceEvent


class ProjectContractTests(unittest.TestCase):
    def test_manifest_round_trip_is_network_scoped(self) -> None:
        manifest = ProjectManifest.from_dict({
            "schema_version": 1, "project_id": "retrieval_lab", "name": "Retrieval Lab",
            "kind": "subnet", "network": {"mode": "local", "genesis_hash": None, "endpoint": None},
            "revision": None, "task_schema": "schemas/task.json", "response_schema": None, "extensions": {},
        })
        self.assertEqual(ProjectManifest.from_dict(manifest.to_dict()), manifest)
        fixture = ProjectManifest("fixture_demo", "Fixture demo", "consumer", NetworkIdentity(NetworkMode.FIXTURE))
        self.assertEqual(fixture.network.mode, NetworkMode.FIXTURE)

    def test_manifest_rejects_mixed_network_and_unknown_keys(self) -> None:
        with self.assertRaises(ContractError):
            NetworkIdentity(NetworkMode.FIXTURE, "0x" + "a" * 64)
        with self.assertRaises(ContractError):
            ProjectManifest.from_dict({"project_id": "a", "name": "x", "kind": "subnet", "network": {"mode": "local"}, "surprise": True})

    def test_path_traversal_and_symlinks_are_rejected(self) -> None:
        for path in ("../outside", "a/../../outside", "/etc/passwd", "a\\..\\secret"):
            with self.subTest(path=path), self.assertRaises(ContractError):
                safe_project_path(path)
        with self.assertRaises(ContractError):
            safe_project_path("a//b")
        with tempfile.TemporaryDirectory() as root_name, tempfile.TemporaryDirectory() as other_name:
            root = Path(root_name)
            outside = Path(other_name) / "secret"
            outside.write_text("secret", encoding="utf-8")
            (root / "escape").symlink_to(outside)
            with self.assertRaises(ContractError):
                resolve_project_file(root, "escape")

    def test_canonical_json_has_stable_order_and_rejects_float(self) -> None:
        self.assertEqual(canonical_json({"z": 1, "a": ["x"]}), b'{"a":["x"],"z":1}')
        with self.assertRaises(ContractError):
            canonical_json({"amount": 0.1})


class GraphTests(unittest.TestCase):
    def test_impact_walk_is_transitive_and_stable(self) -> None:
        graph = IntelligenceGraph(
            nodes=(GraphNode("schema", "schema", "Task"), GraphNode("miner", "participant", "Miner"), GraphNode("client", "client", "Generated client"), GraphNode("release", "release", "Release")),
            edges=(GraphEdge("schema", "miner", "invalidates", Provenance.MANIFEST), GraphEdge("miner", "client", "invalidates", Provenance.DERIVED), GraphEdge("client", "release", "invalidates", Provenance.DERIVED)),
        )
        self.assertEqual(graph.impact(["schema"]), ["miner", "client", "release"])
        with self.assertRaises(ContractError):
            graph.impact(["missing"])


class RunnerPolicyTests(unittest.TestCase):
    def command(self, **changes: object) -> RunnerCommand:
        values: dict[str, object] = {"command_id": "cmd_1", "project_id": "project_1", "principal_id": "local-user", "operation": Operation.TEST_RUN, "network": NetworkMode.LOCAL, "input_digest": "sha256:" + "a" * 64, "idempotency_key": "run_1", "timeout_seconds": 30}
        values.update(changes)
        return RunnerCommand(**values)  # type: ignore[arg-type]

    def test_mainnet_write_and_unbound_approval_fail_closed(self) -> None:
        with self.assertRaises(ContractError):
            self.command(operation=Operation.CHAIN_EXECUTE, network=NetworkMode.MAINNET, approval_digest="sha256:" + "a" * 64)
        with self.assertRaises(ContractError):
            self.command(operation=Operation.CHAIN_EXECUTE, approval_digest="sha256:" + "b" * 64)
        self.assertEqual(self.command().operation, Operation.TEST_RUN)


class TraceAndEvidenceTests(unittest.TestCase):
    def test_trace_requires_digest_and_sequence(self) -> None:
        fields = {"event_id": "evt_1", "run_id": "run_1", "sequence": 1, "event_type": "task.observed", "network": NetworkIdentity(NetworkMode.LOCAL), "project_revision": "working-tree:abc", "trace_id": "trace_1", "observed_at": "2026-12-12T00:00:00Z", "source": "unit-test", "payload_digest": "sha256:" + "b" * 64}
        self.assertEqual(TraceEvent(**fields).status, "observed")
        with self.assertRaises(ContractError):
            TraceEvent(**{**fields, "sequence": 0})

    def test_release_needs_required_passed_evidence_and_tampering_is_detected(self) -> None:
        checks = [Check("unit", CheckStatus.PASSED, True, "unittest", ("test-output.txt",)), Check("chain", CheckStatus.BLOCKED, True, "localnet not run")]
        self.assertFalse(qualifies(checks))
        self.assertFalse(qualifies([Check("optional", CheckStatus.PASSED, False, "unit", ("proof",))]))
        with tempfile.TemporaryDirectory() as parent:
            bundle_path = Path(parent) / "bundle"
            export_bundle(bundle_path, {"network": "fixture", "scope": "unit"}, checks)
            self.assertTrue(all(verify_bundle(bundle_path).values()))
            (bundle_path / "manifest.json").write_text("{}", encoding="utf-8")
            self.assertFalse(verify_bundle(bundle_path)["manifest.json"])


if __name__ == "__main__":
    unittest.main()
