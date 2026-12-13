"""Bounded, network-isolated execution of a project's Python unittest suite."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import sysconfig
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from fettle.core.contracts import ContractError
from fettle.core.contracts import canonical_json, sha256_digest
from fettle.workspace import _root_path, list_project_files, load_manifest, read_project_file

MAX_OUTPUT_BYTES = 256 * 1024
MAX_TEST_SECONDS = 300
MAX_SNAPSHOT_BYTES = 100 * 1024 * 1024
MAX_SNAPSHOT_FILES = 5000


@dataclass(frozen=True, slots=True)
class TestRunResult:
    status: str
    command: tuple[str, ...]
    exit_code: int | None
    duration_seconds: float
    output: str
    output_truncated: bool
    sandbox: str
    snapshot_digest: str
    included_files: int

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "command": list(self.command),
            "exit_code": self.exit_code,
            "duration_seconds": round(self.duration_seconds, 3),
            "output": self.output,
            "output_truncated": self.output_truncated,
            "sandbox": self.sandbox,
            "snapshot_digest": self.snapshot_digest,
            "included_files": self.included_files,
        }


def _resource_limits() -> None:
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (MAX_TEST_SECONDS, MAX_TEST_SECONDS + 1))
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_OUTPUT_BYTES * 4, MAX_OUTPUT_BYTES * 4))
    resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))
    resource.setrlimit(resource.RLIMIT_NPROC, (128, 128))
    resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3, 2 * 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def _sandbox_command(root: Path) -> tuple[list[str], str]:
    bwrap = shutil.which("bwrap")
    if os.name != "posix" or sys.platform != "linux" or bwrap is None:
        raise ContractError("project tests are blocked: Linux bubblewrap is required; no unsandboxed fallback is available")
    required_mounts = (Path("/usr"), Path("/bin"), Path("/etc"), Path("/proc"), Path("/dev"))
    if any(not path.exists() for path in required_mounts):
        raise ContractError("project tests are blocked: required Linux sandbox mounts are unavailable")
    command = [
        bwrap,
        "--die-with-parent",
        "--unshare-net",
        "--unshare-pid",
        "--new-session",
        "--ro-bind", "/usr", "/usr",
        "--ro-bind", "/bin", "/bin",
        "--ro-bind", "/etc", "/etc",
    ]
    for mount in (Path("/lib"), Path("/lib64")):
        if mount.exists():
            command.extend(("--ro-bind", str(mount), str(mount)))
    command.extend((
        "--proc", "/proc",
        "--dev", "/dev",
        "--size", str(128 * 1024 * 1024), "--tmpfs", "/tmp",
        "--size", str(16 * 1024 * 1024), "--tmpfs", "/home",
        "--dir", "/home/fettle",
        "--ro-bind", str(root), "/fettle-project",
        "--size", str(64 * 1024 * 1024), "--tmpfs", "/workspace",
        "--chdir", "/workspace",
        "--clearenv",
        "--setenv", "HOME", "/home/fettle",
        "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin",
        "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
        "--setenv", "PYTHONUNBUFFERED", "1",
    ))
    resolved_python = Path(sys.executable).resolve(strict=True)
    resolved_base_prefix = Path(sys.base_prefix).resolve(strict=True)
    try:
        relative_python = resolved_python.relative_to(resolved_base_prefix)
    except ValueError as exc:
        raise ContractError("project tests are blocked: Python runtime is outside its declared base prefix") from exc
    command.extend(("--ro-bind", sys.base_prefix, "/fettle-base"))
    python_path = "/fettle-base/" + relative_python.as_posix()
    library_dirs: list[str] = []
    configured_library_dir = sysconfig.get_config_var("LIBDIR")
    candidates = [Path(configured_library_dir)] if configured_library_dir else []
    candidates.append(resolved_base_prefix / "lib")
    for candidate in candidates:
        if not candidate.is_dir():
            continue
        try:
            relative_library_dir = candidate.resolve(strict=True).relative_to(resolved_base_prefix)
        except (OSError, ValueError):
            continue
        sandbox_library_dir = "/fettle-base/" + relative_library_dir.as_posix()
        if sandbox_library_dir not in library_dirs:
            library_dirs.append(sandbox_library_dir)
    if library_dirs:
        command.extend(("--setenv", "LD_LIBRARY_PATH", os.pathsep.join(library_dirs)))
    extra_paths = ["/fettle-project/python/src"]
    if (root / "src").is_dir():
        extra_paths.insert(0, "/fettle-project/src")
    if sys.prefix != sys.base_prefix:
        host_site = Path(sys.prefix) / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
        if host_site.is_dir():
            command.extend(("--dir", "/fettle-runtime", "--ro-bind", str(host_site), "/fettle-runtime/site-packages"))
            extra_paths.insert(0, "/fettle-runtime/site-packages")
    command.extend(("--setenv", "PYTHONPATH", os.pathsep.join(extra_paths)))
    command.extend((python_path, "-m", "unittest", "discover", "-s", "/fettle-project/tests", "-v"))
    return command, "bubblewrap:networkless,pid-namespace,read-only-system,read-only-source,writable-quota-scratch,resource-limited"


def run_project_tests(root: Path, *, timeout_seconds: int = 120, allow_project_code: bool = False) -> TestRunResult:
    if not allow_project_code:
        raise ContractError("project tests execute project code; review the files and pass --allow-project-code to consent")
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or not 1 <= timeout_seconds <= MAX_TEST_SECONDS:
        raise ContractError(f"timeout must be between 1 and {MAX_TEST_SECONDS} seconds")
    source_root = _root_path(root)
    load_manifest(source_root)
    tests_dir = source_root / "tests"
    if tests_dir.is_symlink() or not tests_dir.is_dir():
        raise ContractError("project has no regular tests/ directory")
    with tempfile.TemporaryDirectory(prefix="fettle-test-snapshot-") as snapshot_dir:
        snapshot_root = Path(snapshot_dir) / "project"
        snapshot_root.mkdir(mode=0o700)
        file_digests: dict[str, str] = {}
        snapshot_bytes = 0
        for relative in list_project_files(source_root):
            if len(file_digests) >= MAX_SNAPSHOT_FILES:
                raise ContractError("project test snapshot exceeds the 5000-file limit")
            payload, digest = read_project_file(source_root, relative)
            snapshot_bytes += len(payload)
            if snapshot_bytes > MAX_SNAPSHOT_BYTES:
                raise ContractError("project test snapshot exceeds the 100 MiB limit")
            target = snapshot_root.joinpath(*Path(relative).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
            file_digests[relative] = digest
        if "fettle.project.json" not in file_digests:
            raise ContractError("project test snapshot is missing its manifest")
        if not any(path.startswith("tests/") and path.endswith(".py") for path in file_digests):
            raise ContractError("project has no Python tests to run")
        snapshot_digest = sha256_digest(canonical_json(file_digests))
        command, sandbox = _sandbox_command(snapshot_root)
        probe = command[:]
        probe[-len((sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v")):] = ["/usr/bin/true"]
        preflight = subprocess.run(probe, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=5, check=False)
        if preflight.returncode != 0:
            detail = preflight.stderr.decode("utf-8", errors="replace")[:300]
            raise ContractError(f"bubblewrap preflight failed; tests were not run ({detail.strip()})")
        started = time.monotonic()
        with tempfile.TemporaryFile() as output:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                preexec_fn=_resource_limits,
                close_fds=True,
            )
            status = "passed"
            try:
                exit_code = process.wait(timeout=timeout_seconds)
                if exit_code != 0:
                    status = "failed"
            except subprocess.TimeoutExpired:
                status = "timeout"
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                    process.wait(timeout=2)
                except (ProcessLookupError, subprocess.TimeoutExpired):
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait()
                exit_code = None
            output.flush()
            output.seek(0)
            raw = output.read(MAX_OUTPUT_BYTES + 1)
    truncated = len(raw) > MAX_OUTPUT_BYTES
    if truncated:
        raw = raw[:MAX_OUTPUT_BYTES]
    decoded = raw.decode("utf-8", errors="replace")
    if truncated:
        decoded += "\n[output truncated at 256 KiB]"
    return TestRunResult(status, tuple(command), exit_code, time.monotonic() - started, decoded, truncated, sandbox, snapshot_digest, len(file_digests))
