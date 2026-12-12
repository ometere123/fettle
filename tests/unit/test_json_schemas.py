from __future__ import annotations

import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError
from fettle.core.contracts import ContractError, NetworkIdentity, NetworkMode, ProjectManifest
from fettle.evidence.bundle import Check, CheckStatus
from fettle.runtime.protocol import Operation, RunnerCommand
from fettle.trace.events import TraceEvent


ROOT = Path(__file__).resolve().parents[2]


class SharedSchemaTests(unittest.TestCase):
    def validate(self, schema_name: str, value: dict[str, object]) -> None:
        schema = json.loads((ROOT / "packages/contracts" / schema_name).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(value)

    def test_python_project_manifest_contract(self) -> None:
        manifest = ProjectManifest("schema_lab", "Schema Lab", "subnet", NetworkIdentity(NetworkMode.LOCAL)).to_dict()
        self.validate("project-manifest.schema.json", manifest)

    def test_manifest_python_and_schema_reject_the_same_edges(self) -> None:
        base = {
            "schema_version": 1, "project_id": "schema_lab", "name": "Schema Lab", "kind": "subnet",
            "network": {"mode": "local", "genesis_hash": None, "endpoint": None},
            "revision": None, "task_schema": None, "response_schema": None, "extensions": {},
        }
        schema = json.loads((ROOT / "packages/contracts/project-manifest.schema.json").read_text(encoding="utf-8"))
        validator = Draft202012Validator(schema)
        for mutate in (
            lambda value: value.update(name="   "),
            lambda value: value.update(task_schema="schemas/"),
            lambda value: value.update(extensions=[]),
            lambda value: value.update(schema_version=True),
            lambda value: value["network"].update(mode="fixture", genesis_hash="0x" + "a" * 64),
            lambda value: value["network"].update(mode="unknown"),
            lambda value: value["network"].update(endpoint="https://user:pass@example.org"),
            lambda value: value["network"].update(endpoint="https://:9944"),
            lambda value: value["network"].update(endpoint="https://node.example:0"),
            lambda value: value["network"].update(endpoint="https://bad_host.example"),
        ):
            invalid = json.loads(json.dumps(base))
            mutate(invalid)
            with self.subTest(value=invalid):
                with self.assertRaises(ContractError):
                    ProjectManifest.from_dict(invalid)
                self.assertFalse(validator.is_valid(invalid))

    def test_runner_trace_and_evidence_schemas(self) -> None:
        digest = "sha256:" + "a" * 64
        command = RunnerCommand(
            command_id="cmd_1", project_id="schema_lab", principal_id="local-user",
            operation=Operation.PROJECT_VALIDATE, network=NetworkIdentity(NetworkMode.LOCAL),
            input_digest=digest, idempotency_key="once", timeout_seconds=30,
        )
        command_wire = command.to_dict()
        self.validate("runner-command.schema.json", command_wire)
        self.assertEqual(RunnerCommand.from_dict(command_wire), command)
        event = TraceEvent.from_payload(
            event_id="evt_1", run_id="run_1", sequence=1, event_type="test.completed",
            network=NetworkIdentity(NetworkMode.LOCAL), project_revision="tree:abc", trace_id="trace_1",
            observed_at="2026-12-12T00:00:00Z", source="test", payload=b"observed",
        )
        event_wire = event.to_dict()
        self.validate("trace-event.schema.json", event_wire)
        self.assertEqual(TraceEvent.from_dict(event_wire), event)
        check = Check("contracts", CheckStatus.PASSED, True, "unittest", ("artifacts/unit.json",))
        self.validate("evidence-check.schema.json", check.to_dict())

    def test_schema_rejects_shell_command_and_unknown_manifest_keys(self) -> None:
        schema = json.loads((ROOT / "packages/contracts/runner-command.schema.json").read_text(encoding="utf-8"))
        with self.assertRaises(ValidationError):
            Draft202012Validator(schema).validate({"command_id": "x", "operation": "shell", "command": "rm -rf /"})
        safe_command = {
            "command_id": "cmd_1", "project_id": "schema_lab", "principal_id": "local-user",
            "operation": "service.call", "network": {"mode": "mainnet", "genesis_hash": "0x" + "a" * 64, "endpoint": "wss://finney.example"},
            "input_digest": "sha256:" + "b" * 64, "idempotency_key": "once", "timeout_seconds": 30, "capabilities": [],
        }
        self.assertFalse(Draft202012Validator(schema).is_valid(safe_command))
        chain_command = {
            "command_id": "cmd_2", "project_id": "schema_lab", "principal_id": "local-user",
            "operation": "chain.execute", "network": {"mode": "local", "genesis_hash": "0x" + "c" * 64, "endpoint": "ws://127.0.0.1:9944"},
            "input_digest": "sha256:" + "b" * 64, "idempotency_key": "once", "timeout_seconds": 30, "capabilities": [],
        }
        self.assertFalse(Draft202012Validator(schema).is_valid(chain_command))
        chain_command["reviewed_plan_digest"] = "sha256:" + "b" * 64
        self.assertTrue(Draft202012Validator(schema).is_valid(chain_command))
        chain_command["reviewed_plan_digest"] = None
        self.assertFalse(Draft202012Validator(schema).is_valid(chain_command))
        manifest_schema = json.loads((ROOT / "packages/contracts/project-manifest.schema.json").read_text(encoding="utf-8"))
        with self.assertRaises(ValidationError):
            Draft202012Validator(manifest_schema).validate({"schema_version": 1, "project_id": "schema_lab", "name": "Schema Lab", "kind": "subnet", "network": {"mode": "local", "genesis_hash": None, "endpoint": None}, "revision": None, "task_schema": None, "response_schema": None, "extensions": {}, "shell": True})


if __name__ == "__main__":
    unittest.main()
