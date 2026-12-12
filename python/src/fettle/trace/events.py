from __future__ import annotations

from dataclasses import asdict, dataclass
import re
from datetime import datetime
from typing import Any

from fettle.core.contracts import ContractError, NetworkIdentity, NetworkMode, sha256_digest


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
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 1:
            raise ContractError("trace sequence starts at 1")
        if not isinstance(self.payload_digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", self.payload_digest):
            raise ContractError("trace payload_digest must be a SHA-256 digest")
        text_fields = (self.event_id, self.run_id, self.trace_id, self.event_type, self.source, self.project_revision)
        if any(not isinstance(value, str) or not value for value in text_fields):
            raise ContractError("event, run, trace, type, source and project revision are required")
        try:
            if not isinstance(self.observed_at, str):
                raise ValueError("not a string")
            parsed = datetime.fromisoformat(self.observed_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ContractError("observed_at must be an ISO 8601 timestamp") from exc
        if parsed.tzinfo is None:
            raise ContractError("observed_at must include a timezone")
        if not isinstance(self.status, str) or self.status not in {"observed", "derived", "annotated", "fixture", "simulated", "blocked", "stale"}:
            raise ContractError(f"unsupported trace status: {self.status}")
        if self.parent_span_id is not None and (not isinstance(self.parent_span_id, str) or not self.parent_span_id):
            raise ContractError("parent_span_id must be a non-empty string or null")
        if self.correlation is not None and (not isinstance(self.correlation, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in self.correlation.items())):
            raise ContractError("correlation must be a string-to-string object or null")

    def to_dict(self) -> dict[str, Any]:
        """Serialize the Python event into the canonical v1 JSON wire shape."""
        network = asdict(self.network)
        network["mode"] = self.network.mode.value
        return {
            "schema_version": 1,
            "event_id": self.event_id,
            "run_id": self.run_id,
            "sequence": self.sequence,
            "type": self.event_type,
            "network": network,
            "project_revision": self.project_revision,
            "trace_id": self.trace_id,
            "observed_at": self.observed_at,
            "source": self.source,
            "payload_digest": self.payload_digest,
            "status": self.status,
            "parent_span_id": self.parent_span_id,
            "correlation": self.correlation,
            "redaction": self.redaction,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> TraceEvent:
        required = {
            "schema_version", "event_id", "run_id", "sequence", "type", "network",
            "project_revision", "trace_id", "observed_at", "source", "payload_digest",
            "status", "parent_span_id", "correlation", "redaction",
        }
        if not isinstance(value, dict) or set(value) != required:
            raise ContractError("trace event fields do not match the shared v1 schema")
        if isinstance(value["schema_version"], bool) or value["schema_version"] != 1:
            raise ContractError("unsupported trace schema version")
        network_value = value["network"]
        if not isinstance(network_value, dict) or set(network_value) != {"mode", "genesis_hash", "endpoint"}:
            raise ContractError("trace network must be a network identity object")
        try:
            network = NetworkIdentity(
                NetworkMode(network_value["mode"]),
                network_value["genesis_hash"],
                network_value["endpoint"],
            )
        except (TypeError, ValueError) as exc:
            raise ContractError("trace network mode is unsupported") from exc
        return cls(
            event_id=value["event_id"], run_id=value["run_id"], sequence=value["sequence"],
            event_type=value["type"], network=network, project_revision=value["project_revision"],
            trace_id=value["trace_id"], observed_at=value["observed_at"], source=value["source"],
            payload_digest=value["payload_digest"], status=value["status"],
            parent_span_id=value["parent_span_id"], correlation=value["correlation"],
            redaction=value["redaction"],
        )

    @classmethod
    def from_payload(cls, *, payload: bytes, **fields: object) -> TraceEvent:
        return cls(payload_digest=sha256_digest(payload), **fields)  # type: ignore[arg-type]
