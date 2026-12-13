from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fettle.core.contracts import ContractError
from fettle.evidence.bundle import Check, CheckStatus, export_bundle
from fettle.project_graph import assess_qualification, capture_qualification, load_project_graph
from fettle.workspace import initialize_project, read_project_file


def node(node_id: str, kind: str, *, path: str | None = None, check_id: str | None = None) -> dict:
    return {"id": node_id, "kind": kind, "label": node_id, "path": path, "check_id": check_id}


class ProjectGraphTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "project"
        manifest = initialize_project(self.root, project_id="graph_test", name="Graph test")
        (self.root / "schemas/task.json").write_text('{"type":"string"}')
        (self.root / "tests/test_task.py").write_text("# existing test\n")
        self.graph = {"version": 1, "nodes": [
            node("schema", "schema", path="schemas/task.json"),
            node("test", "test", path="tests/test_task.py"),
            node("check", "check", check_id="unit"), node("release", "release"),
        ], "edges": [
            {"source": "schema", "target": "test"}, {"source": "test", "target": "check"},
            {"source": "check", "target": "release"}, {"source": "release", "target": "test"},
        ]}
        self.write_graph()
        self.bundle = Path(self.tmp.name) / "bundle"
        _, digest = read_project_file(self.root, "fettle.project.json")
        export_bundle(self.bundle, {"project_id": manifest.project_id, "project_manifest_digest": digest,
                                   "network": manifest.network.to_dict()},
                      [Check("unit", CheckStatus.PASSED, True, "unittest", ("artifacts/results.txt",))],
                      evidence_artifacts={"artifacts/results.txt": b"test output"})

    def write_graph(self) -> None:
        (self.root / "fettle.graph.json").write_text(json.dumps(self.graph))

    def test_schema_change_invalidates_required_check_and_preserves_evidence(self) -> None:
        snapshot = capture_qualification(self.root, self.bundle)
        self.assertTrue(assess_qualification(self.root, self.bundle, snapshot)["evidence_current"])
        before = (self.bundle / "artifacts/results.txt").read_bytes()
        (self.root / "schemas/task.json").write_text('{"type":"integer"}')
        assessment = assess_qualification(self.root, self.bundle, snapshot)
        self.assertFalse(assessment["evidence_current"])
        self.assertEqual(assessment["changed_nodes"], ["schema"])
        self.assertEqual(assessment["affected_required_checks"], ["unit"])
        self.assertEqual(assessment["affected_nodes"], ["test", "check", "release"])
        self.assertEqual(before, (self.bundle / "artifacts/results.txt").read_bytes())

    def test_cli_capture_and_assess_changed_schema(self) -> None:
        base = [sys.executable, "-m", "fettle.cli", "graph"]
        captured = subprocess.run(base + ["capture", "--project", str(self.root), "--bundle", str(self.bundle), "--json"], capture_output=True, text=True, check=False)
        self.assertEqual(captured.returncode, 0, captured.stderr)
        snapshot = Path(self.tmp.name) / "snapshot.json"
        snapshot.write_text(captured.stdout)
        (self.root / "schemas/task.json").write_text('{"type":"integer"}')
        assessed = subprocess.run(base + ["assess", "--project", str(self.root), "--bundle", str(self.bundle), "--snapshot", str(snapshot), "--json"], capture_output=True, text=True, check=False)
        self.assertEqual(assessed.returncode, 1, assessed.stderr)
        result = json.loads(assessed.stdout)
        self.assertEqual(result["affected_required_checks"], ["unit"])
        self.assertFalse(result["release_qualified"])

    def test_bundle_tampering_and_missing_files_fail_closed(self) -> None:
        snapshot = capture_qualification(self.root, self.bundle)
        (self.bundle / "artifacts/results.txt").write_text("tampered")
        with self.assertRaisesRegex(ContractError, "verification failed"):
            assess_qualification(self.root, self.bundle, snapshot)
        (self.root / "schemas/task.json").unlink()
        with self.assertRaises(ContractError):
            capture_qualification(self.root, self.bundle)

    def test_snapshot_and_project_network_mismatch_rejected(self) -> None:
        snapshot = capture_qualification(self.root, self.bundle)
        snapshot["project_id"] = "another_project"
        with self.assertRaisesRegex(ContractError, "digest"):
            assess_qualification(self.root, self.bundle, snapshot)
        raw = json.loads((self.root / "fettle.project.json").read_text())
        raw["network"]["mode"] = "testnet"
        (self.root / "fettle.project.json").write_text(json.dumps(raw))
        with self.assertRaisesRegex(ContractError, "bundle project"):
            capture_qualification(self.root, self.bundle)

    def test_failed_required_check_never_qualifies(self) -> None:
        manifest = json.loads((self.bundle / "manifest.json").read_text())
        failed_bundle = Path(self.tmp.name) / "failed-bundle"
        export_bundle(failed_bundle, manifest,
                      [Check("unit", CheckStatus.FAILED, True, "unittest", ("artifacts/results.txt",))],
                      evidence_artifacts={"artifacts/results.txt": b"failure"})
        snapshot = capture_qualification(self.root, failed_bundle)
        assessment = assess_qualification(self.root, failed_bundle, snapshot)
        self.assertEqual(assessment["status"], "stale")
        self.assertFalse(assessment["evidence_current"])
        self.assertFalse(assessment["release_qualified"])

    def test_unmapped_source_change_needs_dependency_review(self) -> None:
        (self.root / "src/extra.py").write_text("x = 1\n")
        self.graph["nodes"].append(node("extra", "source", path="src/extra.py"))
        self.write_graph()
        snapshot = capture_qualification(self.root, self.bundle)
        (self.root / "src/extra.py").write_text("x = 2\n")
        assessment = assess_qualification(self.root, self.bundle, snapshot)
        self.assertFalse(assessment["evidence_current"])
        self.assertIn("changed inputs need dependency coverage review", assessment["reasons"])

    def test_declared_graph_requires_known_edges_and_all_required_checks(self) -> None:
        self.graph["edges"].append({"source": "missing", "target": "test"})
        self.write_graph()
        with self.assertRaisesRegex(ContractError, "unknown node"):
            load_project_graph(self.root)
        self.graph["edges"].pop()
        self.graph["nodes"] = [item for item in self.graph["nodes"] if item["kind"] != "check"]
        self.graph["edges"] = []
        self.write_graph()
        with self.assertRaisesRegex(ContractError, "every required evidence check"):
            capture_qualification(self.root, self.bundle)


if __name__ == "__main__":
    unittest.main()
