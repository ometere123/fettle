from __future__ import annotations

import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError
from fettle.core.contracts import NetworkIdentity, NetworkMode


ROOT = Path(__file__).resolve().parents[2]


class SharedSchemaTests(unittest.TestCase):
    def validate(self, schema_name: str, value: dict[str, object]) -> None:
        schema = json.loads((ROOT / "packages/contracts" / schema_name).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(value)

    def test_python_project_manifest_contract(self) -> None:
        from fettle.core.contracts import ProjectManifest
        manifest = ProjectManifest("schema_lab", "Schema Lab", "subnet", NetworkIdentity(NetworkMode.LOCAL)).to_dict()
        self.validate("project-manifest.schema.json", manifest)

    def test_runner_trace_and_evidence_schemas(self) -> None:
        digest = "sha256:" + "a" * 64
        self.validate("runner-command.schema.json", {
            "command_id": "cmd_1", "project_id": "schema_lab", "principal_id": "local-user",
            "operation": "project.validate", "network": "local", "input_digest": digest,
            "idempotency_key": "once", "timeout_seconds": 30, "capabilities": [],
        })
        self.validate("trace-event.schema.json", {
            "schema_version": 1, "event_id": "evt_1", "run_id": "run_1", "sequence": 1,
            "type": "test.completed", "network": {"mode": "local", "genesis_hash": None, "endpoint": None},
            "project_revision": "tree:abc", "trace_id": "trace_1", "parent_span_id": None,
            "correlation": {}, "observed_at": "2026-12-12T00:00:00Z", "source": "test",
            "payload_digest": digest, "status": "observed", "redaction": "payload_omitted",
        })
        self.validate("evidence-check.schema.json", {
            "check_id": "contracts", "status": "passed", "required": True,
            "method": "unittest", "evidence_refs": ["tests/unit/test_contracts.py"],
        })

    def test_schema_rejects_shell_command_and_unknown_manifest_keys(self) -> None:
        schema = json.loads((ROOT / "packages/contracts/runner-command.schema.json").read_text(encoding="utf-8"))
        with self.assertRaises(ValidationError):
            Draft202012Validator(schema).validate({"command_id": "x", "operation": "shell", "command": "rm -rf /"})
        manifest_schema = json.loads((ROOT / "packages/contracts/project-manifest.schema.json").read_text(encoding="utf-8"))
        with self.assertRaises(ValidationError):
            Draft202012Validator(manifest_schema).validate({"schema_version": 1, "project_id": "schema_lab", "name": "Schema Lab", "kind": "subnet", "network": {"mode": "local", "genesis_hash": None, "endpoint": None}, "revision": None, "task_schema": None, "response_schema": None, "extensions": {}, "shell": True})


if __name__ == "__main__":
    unittest.main()
