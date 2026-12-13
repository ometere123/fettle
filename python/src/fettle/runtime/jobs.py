"""Persistent, explicitly authorized project test jobs.

Only the existing isolated unittest operation is supported. A worker never
executes a user-provided command and never resumes a job automatically.
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from fettle.core.contracts import ContractError, utc_now
from fettle.sandbox import MAX_TEST_SECONDS, run_project_tests
from fettle.workspace import load_manifest


def _state_dir() -> Path:
    # Explicit override is useful for isolated installations and integration tests.
    path = Path(os.environ.get("FETTLE_RUNNER_STATE", "~/.local/state/fettle/runner")).expanduser().absolute()
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        raise ContractError("runner state must be a private directory, not a symlink")
    info = path.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ContractError("runner state directory must be owned by the current user and private (0700)")
    db = path / "jobs.sqlite3"
    if db.is_symlink():
        raise ContractError("runner database may not be a symlink")
    return path


def _connect() -> sqlite3.Connection:
    directory = _state_dir()
    db = directory / "jobs.sqlite3"
    fd = os.open(db, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ContractError("runner database must be private and owned by the current user")
    finally:
        os.close(fd)
    connection = sqlite3.connect(str(db), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("""CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY, project_root TEXT NOT NULL, project_id TEXT NOT NULL,
        status TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL,
        timeout_seconds INTEGER NOT NULL, cancel_requested INTEGER NOT NULL DEFAULT 0,
        result TEXT, worker_pid INTEGER, worker_start TEXT
    )""")
    connection.commit()
    return connection


def _start_identity(pid: int) -> str | None:
    try:
        # Linux /proc stat field 22. The process name can contain spaces and ')'.
        value = Path(f"/proc/{pid}/stat").read_text()
        fields = value[value.rfind(")") + 2:].split()
        return None if fields[0] == "Z" else fields[19]
    except (OSError, IndexError):
        return None


def _job_id(job_id: str) -> str:
    if not isinstance(job_id, str) or len(job_id) != 32 or any(c not in "0123456789abcdef" for c in job_id):
        raise ContractError("job ID must be 32 lowercase hexadecimal characters")
    return job_id


def start_test(root: Path, *, timeout_seconds: int, allow_project_code: bool) -> dict[str, Any]:
    if not allow_project_code:
        raise ContractError("project tests execute code; pass --allow-project-code after review")
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or not 1 <= timeout_seconds <= MAX_TEST_SECONDS:
        raise ContractError(f"timeout must be between 1 and {MAX_TEST_SECONDS} seconds")
    root = root.expanduser().resolve(strict=True)
    manifest = load_manifest(root)
    job_id = secrets.token_hex(16)
    now = utc_now()
    with _connect() as db:
        db.execute("INSERT INTO jobs (id,project_root,project_id,status,created,updated,timeout_seconds) VALUES (?,?,?,?,?,?,?)",
                   (job_id, str(root), manifest.project_id, "queued", now, now, timeout_seconds))
    try:
        # Worker supports one fixed operation. Its input is looked up in our private store.
        process = subprocess.Popen([sys.executable, "-m", "fettle.runtime.jobs", "worker", job_id],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, close_fds=True)
        with _connect() as db:
            db.execute("UPDATE jobs SET worker_pid=?,worker_start=? WHERE id=? AND status='queued'",
                       (process.pid, _start_identity(process.pid), job_id))
    except OSError:
        with _connect() as db:
            db.execute("UPDATE jobs SET status='blocked',updated=?,result=? WHERE id=?", (utc_now(), json.dumps({"error":"worker could not start"}), job_id))
        raise ContractError("runner worker could not start")
    return inspect(job_id)


def inspect(job_id: str) -> dict[str, Any]:
    with _connect() as db:
        row = db.execute("SELECT * FROM jobs WHERE id=?", (_job_id(job_id),)).fetchone()
    if row is None:
        raise ContractError("runner job not found")
    item = dict(row)
    item["cancel_requested"] = bool(item["cancel_requested"])
    item["result"] = json.loads(item["result"]) if item["result"] else None
    item["operation"] = "test.run"
    # Never signal a PID based on stored state. Report an absent/replaced worker.
    if item["status"] in {"queued", "running"} and item["worker_pid"] and item["worker_start"]:
        if _start_identity(item["worker_pid"]) != item["worker_start"]:
            item["status"] = "interrupted"
            item["recovery"] = "inspect the result and explicitly start a new test job"
    return item


def cancel(job_id: str) -> dict[str, Any]:
    job_id = _job_id(job_id)
    with _connect() as db:
        changed = db.execute("UPDATE jobs SET cancel_requested=1, updated=? WHERE id=? AND status IN ('queued','running')", (utc_now(), job_id)).rowcount
    if not changed:
        item = inspect(job_id)
        raise ContractError(f"job cannot be cancelled in status {item['status']}")
    return inspect(job_id)


def recover(job_id: str, *, allow_project_code: bool) -> dict[str, Any]:
    """Start a fresh test only after an explicit recovery request and consent."""
    previous = inspect(job_id)
    if previous["status"] != "interrupted":
        raise ContractError("only an interrupted test job can be recovered")
    result = start_test(Path(previous["project_root"]), timeout_seconds=previous["timeout_seconds"], allow_project_code=allow_project_code)
    result["recovered_from"] = previous["id"]
    return result


def _worker(job_id: str) -> None:
    job_id = _job_id(job_id)
    with _connect() as db:
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None or row["status"] != "queued":
            return
        if row["cancel_requested"]:
            db.execute("UPDATE jobs SET status='cancelled',updated=? WHERE id=?", (utc_now(), job_id))
            return
        changed = db.execute("UPDATE jobs SET status='running',updated=?,worker_pid=?,worker_start=? WHERE id=? AND status='queued'", (utc_now(), os.getpid(), _start_identity(os.getpid()), job_id)).rowcount
        if not changed:
            return
    def cancelled() -> bool:
        with _connect() as db:
            current = db.execute("SELECT cancel_requested FROM jobs WHERE id=?", (job_id,)).fetchone()
        return current is None or bool(current[0])
    try:
        result = run_project_tests(Path(row["project_root"]), timeout_seconds=row["timeout_seconds"], allow_project_code=True, cancel_requested=cancelled)
        status, payload = result.status, result.to_dict()
    except Exception as exc:
        status, payload = "blocked", {"error_type": type(exc).__name__, "error": str(exc)[:500] if isinstance(exc, ContractError) else "test worker failed"}
    with _connect() as db:
        db.execute("UPDATE jobs SET status=?,updated=?,result=? WHERE id=?", (status, utc_now(), json.dumps(payload), job_id))


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[1] != "worker":
        raise SystemExit("internal worker invocation only")
    _worker(sys.argv[2])


if __name__ == "__main__":
    main()
