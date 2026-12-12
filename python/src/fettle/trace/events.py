from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from fettle.core.contracts import ContractError, NetworkIdentity, sha256_digest


@dataclass(frozen=True, slots=True)
class TraceEvent:
    event_id: str
    run_id: str
    sequence: int
    event_type: str
    network: NetworkIdentity
    project_revision: str
    trace_id: str
    observed_at: str
    source: str
    payload_digest: str
    status: str = "observed"
    parent_span_id: str | None = None
    correlation: dict[str, str] | None = None
    redaction: str = "payload_omitted"

    def __post_init__(self) -> None:
        if not isinstance(self.network, NetworkIdentity):
            raise ContractError("trace network must be a NetworkIdentity")
        if self.sequence < 1:
            raise ContractError("trace sequence starts at 1")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", self.payload_digest):
            raise ContractError("trace payload_digest must be a SHA-256 digest")
        if not self.event_id or not self.run_id or not self.trace_id or not self.event_type or not self.source or not self.project_revision:
            raise ContractError("event, run, trace, type, source and project revision are required")
        try:
            parsed = datetime.fromisoformat(self.observed_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ContractError("observed_at must be an ISO 8601 timestamp") from exc
        if parsed.tzinfo is None:
            raise ContractError("observed_at must include a timezone")
        if self.status not in {"observed", "derived", "annotated", "fixture", "simulated", "blocked", "stale"}:
            raise ContractError(f"unsupported trace status: {self.status}")

    @classmethod
    def from_payload(cls, *, payload: bytes, **fields: object) -> TraceEvent:
        return cls(payload_digest=sha256_digest(payload), **fields)  # type: ignore[arg-type]
