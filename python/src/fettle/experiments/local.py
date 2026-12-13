"""Capture and compare real networkless Python test runs.

An experiment includes filtered source, integrity checks and a redacted result.
Reproduction runs the captured snapshot in the existing sandbox; it does not
provision a matching OS or recreate any chain. Recorded-result replay is read-only.
"""
from __future__ import annotations

import json
import os
import platform
import sys
import uuid
from pathlib import Path
from typing import Any

from fettle.core.contracts import ContractError, canonical_json, safe_project_path, sha256_digest, utc_now
from fettle.evidence.bundle import Check, CheckStatus, export_bundle, verify_bundle
from fettle.sandbox import MAX_SNAPSHOT_BYTES, MAX_SNAPSHOT_FILES, TestRunResult, run_project_tests
from fettle.workspace import MAX_FILE_BYTES, list_project_files, load_manifest, read_project_file

SCHEMA = "fettle-local-experiment-v1"
LIMITATIONS = [
    "This is a local sandboxed unittest run, not a chain operation or economic simulation.",
    "The source snapshot excludes known sensitive paths but is not a secret-content scanner; review before sharing.",
    "Runtime identity is compared; the operating system and dependencies are not recreated or locked by Fettle.",
    "A checksum proves integrity against the supplied index, not author identity or independent verification.",
    "One timing sample is affected by host load and is not a benchmark or statistical comparison.",
]


def _runtime() -> dict[str, str]:
    return {"python": platform.python_version(), "implementation": platform.python_implementation(),
            "platform": platform.platform(), "executable": str(Path(sys.executable).resolve())}


def _files(root: Path) -> tuple[dict[str, bytes], dict[str, str]]:
    content: dict[str, bytes] = {}
    digests: dict[str, str] = {}
    total = 0
    for path in list_project_files(root):
        if len(content) >= MAX_SNAPSHOT_FILES:
            raise ContractError("experiment snapshot exceeds the file-count limit")
        data, digest = read_project_file(root, path)
        total += len(data)
        if total > MAX_SNAPSHOT_BYTES:
            raise ContractError("experiment snapshot exceeds the size limit")
        content[path] = data
        digests[path] = digest
    if "fettle.project.json" not in content or not any(p.startswith("tests/") and p.endswith(".py") for p in content):
        raise ContractError("experiment needs a manifest and at least one Python test file")
    return content, digests


def _destination(destination: Path, source: Path) -> Path:
    destination = destination.expanduser().absolute()
    try:
        parent = destination.parent.resolve(strict=True)
        source = source.resolve(strict=True)
    except OSError as exc:
        raise ContractError("experiment destination parent and source must exist") from exc
    target = parent / destination.name
    if target == source or source in target.parents:
        raise ContractError("experiment destination must be outside the source project")
    try:
        target.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise ContractError("experiment destination exists; refusing to overwrite") from exc
    return target


def _write_project(root: Path, content: dict[str, bytes]) -> None:
    root.mkdir(mode=0o700)
    for name, data in sorted(content.items()):
        path = safe_project_path(name)
        target = root.joinpath(*path.parts)
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)


def _result(result: TestRunResult) -> dict[str, Any]:
    return {"status": result.status, "exit_code": result.exit_code,
            "duration_seconds": f"{result.duration_seconds:.6f}",
            "output_sha256": sha256_digest(result.output.encode("utf-8")),
            "output_truncated": result.output_truncated, "sandbox": result.sandbox,
            "snapshot_digest": result.snapshot_digest, "included_files": result.included_files}


def _record(target: Path, *, index: dict[str, str], result: TestRunResult,
            kind: str, timeout_seconds: int, parent_digest: str | None = None,
            change: dict[str, str] | None = None) -> dict[str, Any]:
    source_digest = sha256_digest(canonical_json(index))
    if result.snapshot_digest != source_digest:
        raise ContractError("sandbox snapshot differs from captured project; evidence was not recorded")
    manifest = load_manifest(target / "project")
    run = {"schema": SCHEMA, "experiment_id": uuid.uuid4().hex, "kind": kind,
           "observed_at": utc_now(), "project_id": manifest.project_id, "network": manifest.network.to_dict(),
           "project_revision": manifest.revision, "snapshot_digest": source_digest,
           "runtime": _runtime(), "operation": "sandboxed-python-unittest-v1",
           "timeout_seconds": timeout_seconds, "seed": None, "participants": [], "result": _result(result),
           "parent_evidence_digest": parent_digest, "change": change,
           "observation": "author-observed", "limitations": LIMITATIONS}
    status = CheckStatus.PASSED if result.status == "passed" else CheckStatus.FAILED
    export_bundle(target / "evidence", {"schema": SCHEMA, "experiment_id": run["experiment_id"],
        "project_id": manifest.project_id, "network": manifest.network.to_dict(), "snapshot_digest": source_digest,
        "release_qualification": False},
        [Check("local_unittest", status, False, "sandboxed-python-unittest-v1", ("artifacts/run.json",))],
        evidence_artifacts={"artifacts/run.json": canonical_json(run) + b"\n",
                            "artifacts/snapshot-index.json": canonical_json(index) + b"\n"})
    run["evidence_digest"] = sha256_digest(canonical_json(run))
    return run


def capture(root: Path, destination: Path, *, allow_project_code: bool, timeout_seconds: int = 120) -> dict[str, Any]:
    """Copy filtered project source and execute its Python tests once with consent."""
    if allow_project_code is not True:
        raise ContractError("experiment executes project code; explicit consent is required")
    load_manifest(root)
    content, index = _files(root)
    target = _destination(destination, root)
    _write_project(target / "project", content)
    result = run_project_tests(target / "project", timeout_seconds=timeout_seconds, allow_project_code=True)
    return _record(target, index=index, result=result, kind="capture", timeout_seconds=timeout_seconds)


def _load(experiment: Path) -> tuple[dict[str, Any], dict[str, str], dict[str, bytes]]:
    experiment = experiment.expanduser().resolve(strict=True)
    evidence = experiment / "evidence"
    try:
        results = verify_bundle(evidence)
        if not results or not all(results.values()):
            raise ContractError("experiment evidence integrity check failed")
        run_bytes, _ = read_project_file(evidence, "artifacts/run.json")
        index_bytes, _ = read_project_file(evidence, "artifacts/snapshot-index.json")
        manifest_bytes, _ = read_project_file(evidence, "manifest.json")
        run = json.loads(run_bytes)
        index = json.loads(index_bytes)
        evidence_manifest = json.loads(manifest_bytes)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError("experiment evidence is unreadable") from exc
    if (not isinstance(run, dict) or run.get("schema") != SCHEMA or not isinstance(index, dict)
            or not isinstance(run.get("result"), dict) or not isinstance(run.get("runtime"), dict)
            or isinstance(run.get("timeout_seconds"), bool) or not isinstance(run.get("timeout_seconds"), int)
            or run["result"].get("status") not in {"passed", "failed", "cancelled", "timeout"}
            or not isinstance(run["result"].get("output_sha256"), str)
            or "exit_code" not in run["result"] or "duration_seconds" not in run["result"]):
        raise ContractError("unsupported experiment record")
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in index.items()):
        raise ContractError("invalid snapshot index")
    content, actual = _files(experiment / "project")
    digest = sha256_digest(canonical_json(index))
    if (actual != index or run.get("snapshot_digest") != digest or
            evidence_manifest.get("snapshot_digest") != digest or
            evidence_manifest.get("experiment_id") != run.get("experiment_id") or
            evidence_manifest.get("project_id") != run.get("project_id") or
            evidence_manifest.get("network") != run.get("network")):
        raise ContractError("experiment snapshot or identity does not match its evidence")
    manifest = load_manifest(experiment / "project")
    if run.get("network") != manifest.network.to_dict() or run.get("project_id") != manifest.project_id:
        raise ContractError("experiment project or network identity does not match its snapshot")
    return run, index, content


def replay(experiment: Path) -> dict[str, Any]:
    """Read a verified recorded result; this performs no new execution."""
    run, _, _ = _load(experiment)
    return {"mode": "recorded-result-replay", "execution_performed": False,
            "recorded_experiment": run, "evidence_digest": sha256_digest(canonical_json(run)),
            "notice": "Recorded result only; no inputs were rerun and no live chain was queried."}


def replay_inputs(experiment: Path, destination: Path, *, allow_project_code: bool,
                  timeout_seconds: int = 120) -> dict[str, Any]:
    """Execute the captured project/test inputs again on the current local runtime.

    This deliberately does not claim the environment has been reconstructed.
    A distinct evidence bundle records the actual new execution and its runtime.
    """
    if allow_project_code is not True:
        raise ContractError("input replay executes captured code; explicit consent is required")
    baseline, index, content = _load(experiment)
    target = _destination(destination, experiment)
    _write_project(target / "project", content)
    result = run_project_tests(target / "project", timeout_seconds=timeout_seconds, allow_project_code=True)
    record = _record(target, index=index, result=result, kind="input-replay", timeout_seconds=timeout_seconds,
                     parent_digest=sha256_digest(canonical_json(baseline)))
    return {"record": record, "execution_performed": True,
            "runtime_matches_capture": baseline["runtime"] == record["runtime"],
            "timeout_matches_capture": baseline["timeout_seconds"] == timeout_seconds,
            "notice": "Captured project/test inputs were run again locally; no chain state was replayed."}


def reproduce(experiment: Path, destination: Path, *, allow_project_code: bool,
              timeout_seconds: int = 120) -> dict[str, Any]:
    """Rerun the captured snapshot under the current matching local runtime."""
    if allow_project_code is not True:
        raise ContractError("reproduction executes captured code; explicit consent is required")
    baseline, index, content = _load(experiment)
    if baseline.get("runtime") != _runtime():
        raise ContractError("runtime differs from capture; exact local reproduction is blocked")
    if timeout_seconds != baseline["timeout_seconds"]:
        raise ContractError("timeout differs from capture; exact local reproduction is blocked")
    target = _destination(destination, experiment)
    _write_project(target / "project", content)
    result = run_project_tests(target / "project", timeout_seconds=timeout_seconds, allow_project_code=True)
    record = _record(target, index=index, result=result, kind="reproduction", timeout_seconds=timeout_seconds,
                     parent_digest=sha256_digest(canonical_json(baseline)))
    return {"record": record, "comparison": {"status_matches": baseline["result"]["status"] == result.status,
            "exit_code_matches": baseline["result"]["exit_code"] == result.exit_code,
            "output_digest_matches": baseline["result"]["output_sha256"] == record["result"]["output_sha256"],
            "timing_comparable_as_benchmark": False},
            "notice": "A fresh local execution, not independent reproduction or environment reconstruction."}


def counterfactual(experiment: Path, destination: Path, *, path: str, content: bytes,
                   expected_digest: str, allow_project_code: bool, timeout_seconds: int = 120) -> dict[str, Any]:
    """Run a captured snapshot with one explicitly identified file replacement."""
    if allow_project_code is not True:
        raise ContractError("counterfactual executes changed code; explicit consent is required")
    path = safe_project_path(path).as_posix()
    if path == "fettle.project.json":
        raise ContractError("counterfactual cannot change network or project identity")
    if not isinstance(content, bytes) or len(content) > MAX_FILE_BYTES:
        raise ContractError("replacement must be bounded file bytes")
    baseline, index, files = _load(experiment)
    if baseline.get("runtime") != _runtime():
        raise ContractError("runtime differs from capture; counterfactual comparison is blocked")
    if timeout_seconds != baseline["timeout_seconds"]:
        raise ContractError("timeout differs from capture; counterfactual comparison is blocked")
    if path not in files or index[path] != expected_digest:
        raise ContractError("counterfactual file is absent or its reviewed digest does not match")
    replacement_digest = sha256_digest(content)
    if replacement_digest == expected_digest:
        raise ContractError("counterfactual must change exactly one file")
    files[path] = content
    candidate_index = {**index, path: replacement_digest}
    target = _destination(destination, experiment)
    _write_project(target / "project", files)
    result = run_project_tests(target / "project", timeout_seconds=timeout_seconds, allow_project_code=True)
    record = _record(target, index=candidate_index, result=result, kind="counterfactual", timeout_seconds=timeout_seconds,
                     parent_digest=sha256_digest(canonical_json(baseline)),
                     change={"path": path, "before_digest": expected_digest, "after_digest": replacement_digest})
    return {"record": record, "comparison": {"baseline_status": baseline["result"]["status"],
            "candidate_status": result.status, "baseline_exit_code": baseline["result"]["exit_code"],
            "candidate_exit_code": result.exit_code, "baseline_seconds": baseline["result"]["duration_seconds"],
            "candidate_seconds": record["result"]["duration_seconds"], "timing_comparable_as_benchmark": False},
            "notice": "One source file changed; a single timing sample cannot establish performance impact."}
