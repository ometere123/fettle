from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from fettle.core.contracts import ContractError, canonical_json, open_project_file, safe_project_path, sha256_digest


class CheckStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    BLOCKED = "blocked"
    STALE = "stale"


@dataclass(frozen=True, slots=True)
class Check:
    check_id: str
    status: CheckStatus
    required: bool
    method: str
    evidence_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.check_id, str) or not self.check_id or not isinstance(self.method, str) or not self.method:
            raise ContractError("check_id and method are required")
        if not isinstance(self.status, CheckStatus):
            raise ContractError("check status must use CheckStatus")
        if not isinstance(self.required, bool) or not isinstance(self.evidence_refs, tuple):
            raise ContractError("required must be boolean and evidence_refs must be a tuple")
        for reference in self.evidence_refs:
            if not safe_project_path(reference).as_posix().startswith("artifacts/"):
                raise ContractError("evidence references must point under artifacts/")

    def to_dict(self) -> dict[str, Any]:
        return {
            "check_id": self.check_id,
            "status": self.status.value,
            "required": self.required,
            "method": self.method,
            "evidence_refs": list(self.evidence_refs),
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Check:
        required = {"check_id", "status", "required", "method", "evidence_refs"}
        if not isinstance(value, dict) or set(value) != required or not isinstance(value["evidence_refs"], list):
            raise ContractError("evidence check fields do not match the shared v1 schema")
        try:
            status = CheckStatus(value["status"])
        except (TypeError, ValueError) as exc:
            raise ContractError("evidence check status is unsupported") from exc
        return cls(value["check_id"], status, value["required"], value["method"], tuple(value["evidence_refs"]))


def qualifies(checks: list[Check], available_evidence_refs: set[str] | frozenset[str] | None = None) -> bool:
    """Require each passing check's refs to exist in the caller's evidence index.

    The caller must supply refs verified against actual artifacts. A digest or
    non-empty string alone does not establish the existence of evidence.
    """
    required_checks = [check for check in checks if check.required]
    if not required_checks or available_evidence_refs is None:
        return False
    return all(
        c.status is CheckStatus.PASSED
        and bool(c.evidence_refs)
        and set(c.evidence_refs).issubset(available_evidence_refs)
        for c in required_checks
    )


def export_bundle(
    destination: Path,
    manifest: dict[str, Any],
    checks: list[Check],
    trace_ndjson: bytes = b"",
    evidence_artifacts: dict[str, bytes] | None = None,
) -> dict[str, str]:
    """Write a compact, portable, content-addressed evidence bundle."""
    artifact_contents: dict[str, bytes] = {}
    for name, content in (evidence_artifacts or {}).items():
        relative = safe_project_path(name)
        artifact_name = relative.as_posix()
        if not artifact_name.startswith("artifacts/"):
            raise ContractError("evidence artifact paths must be under artifacts/")
        if not isinstance(content, bytes) or artifact_name in artifact_contents:
            raise ContractError("evidence artifact content must be bytes with unique paths")
        artifact_contents[artifact_name] = content
    for name in artifact_contents:
        if any(other.startswith(name + "/") or name.startswith(other + "/") for other in artifact_contents if other != name):
            raise ContractError("evidence artifact paths cannot shadow directories")
    available_refs = set(artifact_contents)
    if any(not set(check.evidence_refs).issubset(available_refs) for check in checks):
        raise ContractError("every evidence reference must name an artifact in this bundle")

    payloads: dict[str, bytes] = {
        "manifest.json": canonical_json(manifest) + b"\n",
        "checks.json": canonical_json([check.to_dict() for check in checks]) + b"\n",
        "trace.ndjson": trace_ndjson,
    }
    destination.mkdir(parents=True, exist_ok=False)
    (destination / "artifacts").mkdir()
    digests: dict[str, str] = {}
    for name, content in payloads.items():
        (destination / name).write_bytes(content)
        digests[name] = "sha256:" + hashlib.sha256(content).hexdigest()
    for artifact_name, content in artifact_contents.items():
        relative = safe_project_path(artifact_name)
        target = destination.joinpath(*relative.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        digests[artifact_name] = "sha256:" + hashlib.sha256(content).hexdigest()
    sums = "".join(f"{digest.split(':', 1)[1]}  {name}\n" for name, digest in sorted(digests.items()))
    (destination / "sha256sums.txt").write_text(sums, encoding="ascii")
    return digests


def verify_bundle(directory: Path) -> dict[str, bool]:
    required = {"manifest.json", "checks.json", "trace.ndjson"}
    try:
        with open_project_file(directory, "sha256sums.txt") as stream:
            sums_content = stream.read().decode("ascii")
    except (OSError, UnicodeError) as exc:
        raise ContractError("sha256sums.txt is missing or unsafe") from exc
    entries: dict[str, str] = {}
    for line in sums_content.splitlines():
        try:
            expected, name = line.split("  ", 1)
        except ValueError as exc:
            raise ContractError("invalid checksum manifest") from exc
        if not re.fullmatch(r"[0-9a-f]{64}", expected) or name in entries:
            raise ContractError("invalid or duplicate checksum entry")
        relative = safe_project_path(name)
        normalized = relative.as_posix()
        if normalized != name or (name not in required and not name.startswith("artifacts/")):
            raise ContractError("checksum path is outside the bundle contract")
        entries[name] = expected
    if not required.issubset(entries):
        raise ContractError("checksum manifest is missing required bundle files")

    results: dict[str, bool] = {}
    for name, expected in entries.items():
        try:
            with open_project_file(directory, name) as stream:
                actual = hashlib.sha256(stream.read()).hexdigest()
            results[name] = actual == expected
        except (OSError, ContractError):
            results[name] = False

    if not all(results.get(name, False) for name in required):
        return results
    try:
        with open_project_file(directory, "checks.json") as stream:
            checks_payload = json.loads(stream.read())
        with open_project_file(directory, "manifest.json") as stream:
            manifest_payload = json.loads(stream.read())
        if not isinstance(checks_payload, list) or not isinstance(manifest_payload, dict):
            raise ValueError("manifest must be an object and checks must be a list")
        available = set(entries)
        refs_valid = True
        for check in checks_payload:
            try:
                parsed = Check.from_dict(check)
            except (ContractError, TypeError):
                refs_valid = False
                break
            if any(ref not in available for ref in parsed.evidence_refs):
                refs_valid = False
                break
        results["evidence_references"] = refs_valid
    except (OSError, ContractError, json.JSONDecodeError, UnicodeError, ValueError):
        results["evidence_references"] = False
    return results
