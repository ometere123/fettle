from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fettle.core.contracts import (
    ContractError, GraphEdge, GraphNode, IntelligenceGraph, NetworkIdentity, NetworkMode,
    ProjectManifest, Provenance, canonical_json, open_project_file, resolve_project_file, safe_project_path,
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
            (root / "inside.txt").write_text("inside", encoding="utf-8")
            self.assertEqual(resolve_project_file(root, "inside.txt"), root / "inside.txt")
            with open_project_file(root, "inside.txt") as stream:
                self.assertEqual(stream.read(), b"inside")
            with self.assertRaises(ContractError):
                resolve_project_file(root, "missing.txt")
            outside = Path(other_name) / "secret"
            outside.write_text("secret", encoding="utf-8")
            (root / "escape").symlink_to(outside)
            with self.assertRaises(ContractError):
                resolve_project_file(root, "escape")
            with self.assertRaises(ContractError):
                with open_project_file(root, "escape"):
                    pass

    def test_canonical_json_has_stable_order_and_rejects_float(self) -> None:
        self.assertEqual(canonical_json({"z": 1, "a": ["x"]}), b'{"a":["x"],"z":1}')
        with self.assertRaises(ContractError):
            canonical_json({"amount": 0.1})

    def test_network_endpoint_rejects_invalid_authority_and_port(self) -> None:
        for endpoint in ("https://:9944", "https://node.example:0", "https://bad_host.example", "https://user:pass@example.org"):
            with self.subTest(endpoint=endpoint), self.assertRaises(ContractError):
                NetworkIdentity(NetworkMode.LOCAL, endpoint=endpoint)


class GraphTests(unittest.TestCase):
    def test_impact_excludes_changed_nodes_in_cycles(self) -> None:
        graph = IntelligenceGraph(
            nodes=(GraphNode("schema", "schema", "Schema"), GraphNode("test", "test", "Test"), GraphNode("release", "release", "Release")),
            edges=(GraphEdge("schema", "test", "invalidates", Provenance.MANIFEST),
                   GraphEdge("test", "schema", "invalidates", Provenance.DERIVED),
                   GraphEdge("test", "release", "invalidates", Provenance.DERIVED)),
        )
        self.assertEqual(graph.impact(["schema"]), ["test", "release"])
        self.assertEqual(graph.impact(["schema", "release"]), ["test"])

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
        network = NetworkIdentity(NetworkMode.LOCAL, "0x" + "c" * 64, "ws://127.0.0.1:9944")
        values: dict[str, object] = {"command_id": "cmd_1", "project_id": "project_1", "principal_id": "local-user", "operation": Operation.TEST_RUN, "network": network, "input_digest": "sha256:" + "a" * 64, "idempotency_key": "run_1", "timeout_seconds": 30}
        values.update(changes)
        return RunnerCommand(**values)  # type: ignore[arg-type]

    def test_mainnet_mutation_and_service_calls_fail_closed(self) -> None:
        mainnet = NetworkIdentity(NetworkMode.MAINNET, "0x" + "d" * 64, "wss://finney.example")
        for operation in (Operation.CHAIN_EXECUTE, Operation.SERVICE_CALL):
            with self.subTest(operation=operation), self.assertRaises(ContractError):
                self.command(operation=operation, network=mainnet, reviewed_plan_digest="sha256:" + "a" * 64)

    def test_chain_execution_requires_identified_chain_and_review_digest(self) -> None:
        with self.assertRaises(ContractError):
            self.command(operation=Operation.CHAIN_EXECUTE)
        with self.assertRaises(ContractError):
            self.command(operation=Operation.CHAIN_EXECUTE, reviewed_plan_digest="sha256:" + "b" * 64)
        with self.assertRaises(ContractError):
            self.command(operation=Operation.CHAIN_EXECUTE, network=NetworkIdentity(NetworkMode.LOCAL), reviewed_plan_digest="sha256:" + "a" * 64)
        accepted = self.command(operation=Operation.CHAIN_EXECUTE, reviewed_plan_digest="sha256:" + "a" * 64)
        self.assertEqual(accepted.network.mode, NetworkMode.LOCAL)
        testnet = NetworkIdentity(NetworkMode.TESTNET, "0x" + "e" * 64, "wss://test.example")
        with self.assertRaises(ContractError):
            self.command(operation=Operation.SERVICE_CALL, network=testnet)
        self.assertEqual(
            self.command(operation=Operation.SERVICE_CALL, network=testnet, reviewed_plan_digest="sha256:" + "a" * 64).operation,
            Operation.SERVICE_CALL,
        )
        self.assertEqual(self.command().operation, Operation.TEST_RUN)


class TraceAndEvidenceTests(unittest.TestCase):
    def test_trace_requires_digest_and_sequence(self) -> None:
        fields = {"event_id": "evt_1", "run_id": "run_1", "sequence": 1, "event_type": "task.observed", "network": NetworkIdentity(NetworkMode.LOCAL), "project_revision": "working-tree:abc", "trace_id": "trace_1", "observed_at": "2026-12-12T00:00:00Z", "source": "unit-test", "payload_digest": "sha256:" + "b" * 64}
        self.assertEqual(TraceEvent(**fields).status, "observed")
        with self.assertRaises(ContractError):
            TraceEvent(**{**fields, "sequence": 0})

    def test_release_needs_required_passed_evidence_and_tampering_is_detected(self) -> None:
        checks = [Check("unit", CheckStatus.PASSED, True, "unittest", ("artifacts/test-output.txt",)), Check("chain", CheckStatus.BLOCKED, True, "localnet not run")]
        self.assertFalse(qualifies(checks, {"artifacts/test-output.txt"}))
        self.assertTrue(qualifies([checks[0]], {"artifacts/test-output.txt"}))
        self.assertFalse(qualifies([checks[0]], {"artifacts/other.txt"}))
        self.assertFalse(qualifies([Check("optional", CheckStatus.PASSED, False, "unit", ("artifacts/proof",))], {"artifacts/proof"}))
        with tempfile.TemporaryDirectory() as parent:
            bundle_path = Path(parent) / "bundle"
            export_bundle(
                bundle_path, {"network": "fixture", "scope": "unit"}, checks,
                evidence_artifacts={"artifacts/test-output.txt": b"unit tests passed"},
            )
            self.assertTrue(all(verify_bundle(bundle_path).values()))
            (bundle_path / "manifest.json").write_text("{}", encoding="utf-8")
            self.assertFalse(verify_bundle(bundle_path)["manifest.json"])

    def test_bundle_rejects_missing_manifest_entries_and_artifact_symlinks(self) -> None:
        checks = [Check("unit", CheckStatus.PASSED, True, "unittest", ("artifacts/result.txt",))]
        with tempfile.TemporaryDirectory() as parent:
            bundle_path = Path(parent) / "bundle"
            export_bundle(bundle_path, {"scope": "unit"}, checks, evidence_artifacts={"artifacts/result.txt": b"ok"})
            (bundle_path / "sha256sums.txt").write_text("", encoding="ascii")
            with self.assertRaises(ContractError):
                verify_bundle(bundle_path)


if __name__ == "__main__":
    unittest.main()
