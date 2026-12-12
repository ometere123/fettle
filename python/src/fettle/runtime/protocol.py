from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from fettle.core.contracts import ContractError, NetworkIdentity, NetworkMode


class Operation(StrEnum):
    DOCTOR = "doctor"
    PROJECT_VALIDATE = "project.validate"
    PROJECT_EXPORT = "project.export"
    TEST_RUN = "test.run"
    LOCALNET_START = "localnet.start"
    LOCALNET_STOP = "localnet.stop"
    CHAIN_PLAN = "chain.plan"
    CHAIN_EXECUTE = "chain.execute"
    SERVICE_INSPECT = "service.inspect"
    SERVICE_CALL = "service.call"
    RELEASE_QUALIFY = "release.qualify"


@dataclass(frozen=True, slots=True)
class RunnerCommand:
    command_id: str
    project_id: str
    principal_id: str
    operation: Operation
    network: NetworkIdentity
    input_digest: str
    idempotency_key: str
    timeout_seconds: int
    capabilities: tuple[str, ...] = ()
    reviewed_plan_digest: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.operation, Operation) or not isinstance(self.network, NetworkIdentity):
            raise ContractError("operation and network must use the shared protocol types")
        if not all(isinstance(value, str) and value for value in (self.command_id, self.project_id, self.principal_id, self.idempotency_key)):
            raise ContractError("runner command requires command, project and principal IDs")
        if not re.fullmatch(r"[a-z][a-z0-9_-]{1,62}", self.project_id):
            raise ContractError("project_id must use the shared project identifier format")
        if not isinstance(self.input_digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", self.input_digest):
            raise ContractError("input_digest must be a SHA-256 digest")
        if isinstance(self.timeout_seconds, bool) or not isinstance(self.timeout_seconds, int) or not 1 <= self.timeout_seconds <= 3600:
            raise ContractError("timeout_seconds must be between 1 and 3600")
        if not isinstance(self.capabilities, tuple) or any(not isinstance(item, str) or not item for item in self.capabilities) or len(self.capabilities) != len(set(self.capabilities)):
            raise ContractError("capabilities must be unique non-empty strings")
        if self.reviewed_plan_digest is not None and (not isinstance(self.reviewed_plan_digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", self.reviewed_plan_digest)):
            raise ContractError("reviewed_plan_digest must be a SHA-256 digest or null")
        if self.network.mode is NetworkMode.MAINNET and self.operation in (Operation.CHAIN_EXECUTE, Operation.SERVICE_CALL):
            raise ContractError("mainnet chain execution and service calls are blocked in the unattended runner")
        if self.operation is Operation.CHAIN_EXECUTE:
            if self.network.mode is NetworkMode.FIXTURE or self.network.genesis_hash is None:
                raise ContractError("chain execution requires an identified non-fixture chain")
            if self.reviewed_plan_digest is None or self.reviewed_plan_digest != self.input_digest:
                raise ContractError("chain execution requires a reviewed plan bound to the exact input digest")
        if self.operation is Operation.SERVICE_CALL and self.network.mode is not NetworkMode.LOCAL:
            if self.reviewed_plan_digest is None or self.reviewed_plan_digest != self.input_digest:
                raise ContractError("non-local service calls require a reviewed plan bound to the exact input digest")
        if self.operation in (Operation.LOCALNET_START, Operation.LOCALNET_STOP) and self.network.mode is not NetworkMode.LOCAL:
            raise ContractError("localnet lifecycle commands must use local network mode")

    def to_dict(self) -> dict[str, object]:
        return {
            "command_id": self.command_id,
            "project_id": self.project_id,
            "principal_id": self.principal_id,
            "operation": self.operation.value,
            "network": self.network.to_dict(),
            "input_digest": self.input_digest,
            "idempotency_key": self.idempotency_key,
            "timeout_seconds": self.timeout_seconds,
            "capabilities": list(self.capabilities),
            "reviewed_plan_digest": self.reviewed_plan_digest,
        }

    @classmethod
    def from_dict(cls, value: dict[str, object]) -> RunnerCommand:
        required = {"command_id", "project_id", "principal_id", "operation", "network", "input_digest", "idempotency_key", "timeout_seconds", "capabilities"}
        allowed = required | {"reviewed_plan_digest"}
        if not isinstance(value, dict) or required - set(value) or set(value) - allowed:
            raise ContractError("runner command fields do not match the shared v1 schema")
        network_value = value["network"]
        if not isinstance(network_value, dict) or set(network_value) != {"mode", "genesis_hash", "endpoint"}:
            raise ContractError("runner command network must be a network identity object")
        try:
            network = NetworkIdentity(
                NetworkMode(network_value["mode"]),
                network_value["genesis_hash"],
                network_value["endpoint"],
            )
            operation = Operation(value["operation"])
        except (TypeError, ValueError) as exc:
            raise ContractError("runner command operation or network mode is unsupported") from exc
        capabilities = value["capabilities"]
        if not isinstance(capabilities, list):
            raise ContractError("runner command capabilities must be a JSON array")
        return cls(
            command_id=value["command_id"], project_id=value["project_id"], principal_id=value["principal_id"],
            operation=operation, network=network, input_digest=value["input_digest"],
            idempotency_key=value["idempotency_key"], timeout_seconds=value["timeout_seconds"],
            capabilities=tuple(capabilities), reviewed_plan_digest=value.get("reviewed_plan_digest"),
        )
