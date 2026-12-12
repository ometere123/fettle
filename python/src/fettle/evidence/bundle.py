from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from fettle.core.contracts import ContractError, canonical_json, sha256_digest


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


def qualifies(checks: list[Check]) -> bool:
    """A release passes only when every required check has a recorded evidence ref."""
    required_checks = [check for check in checks if check.required]
    if not required_checks:
        return False
    return all(c.status is CheckStatus.PASSED and bool(c.evidence_refs) for c in required_checks)


def export_bundle(destination: Path, manifest: dict[str, Any], checks: list[Check], trace_ndjson: bytes = b"") -> dict[str, str]:
    """Write a compact, portable, content-addressed evidence bundle."""
    destination.mkdir(parents=True, exist_ok=False)
    (destination / "artifacts").mkdir()
    payloads: dict[str, bytes] = {
        "manifest.json": canonical_json(manifest) + b"\n",
        "checks.json": canonical_json([{"check_id": c.check_id, "status": c.status.value, "required": c.required, "method": c.method, "evidence_refs": list(c.evidence_refs)} for c in checks]) + b"\n",
        "trace.ndjson": trace_ndjson,
    }
    digests: dict[str, str] = {}
    for name, content in payloads.items():
        (destination / name).write_bytes(content)
        digests[name] = "sha256:" + hashlib.sha256(content).hexdigest()
    sums = "".join(f"{digest.split(':', 1)[1]}  {name}\n" for name, digest in sorted(digests.items()))
    (destination / "sha256sums.txt").write_text(sums, encoding="ascii")
    return digests


def verify_bundle(directory: Path) -> dict[str, bool]:
    sums_path = directory / "sha256sums.txt"
    if not sums_path.is_file():
        raise ContractError("sha256sums.txt is missing")
    results: dict[str, bool] = {}
    for line in sums_path.read_text(encoding="ascii").splitlines():
        try:
            expected, name = line.split("  ", 1)
        except ValueError as exc:
            raise ContractError("invalid checksum manifest") from exc
        candidate = directory / name
        if candidate.parent != directory or not candidate.is_file():
            results[name] = False
            continue
        results[name] = hashlib.sha256(candidate.read_bytes()).hexdigest() == expected
    return results
