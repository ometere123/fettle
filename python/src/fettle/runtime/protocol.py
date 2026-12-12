from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from fettle.core.contracts import ContractError, NetworkMode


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
    network: NetworkMode
    input_digest: str
    idempotency_key: str
    timeout_seconds: int
    capabilities: tuple[str, ...] = ()
    approval_digest: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.operation, Operation) or not isinstance(self.network, NetworkMode):
            raise ContractError("operation and network must use the shared protocol enums")
        if not self.command_id or not self.project_id or not self.principal_id:
            raise ContractError("runner command requires command, project and principal IDs")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", self.input_digest):
            raise ContractError("input_digest must be a SHA-256 digest")
        if not 1 <= self.timeout_seconds <= 3600:
            raise ContractError("timeout_seconds must be between 1 and 3600")
        if not self.idempotency_key:
            raise ContractError("idempotency_key is required")
        if self.operation is Operation.CHAIN_EXECUTE:
            if self.network is NetworkMode.MAINNET:
                raise ContractError("mainnet execution is not available through the unattended runner")
            if self.approval_digest is None or self.approval_digest != self.input_digest:
                raise ContractError("chain execution requires human approval bound to the exact input digest")
        if self.operation in (Operation.LOCALNET_START, Operation.LOCALNET_STOP) and self.network is not NetworkMode.LOCAL:
            raise ContractError("localnet lifecycle commands must use local network mode")
