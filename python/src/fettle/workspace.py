"""Local project and file services shared by Fettle's CLI and Studio.

Writes are compare-and-swap operations: callers must provide the digest they
read, or explicitly declare that a path should not already exist. File access
uses directory descriptors and refuses symlinks so a project cannot escape its
root through a replaced path component.
"""

from __future__ import annotations

import base64
import errno
import hashlib
import json
import os
import re
import secrets
import stat
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from fettle.core.contracts import (
    ContractError,
    NetworkIdentity,
    NetworkMode,
    ProjectManifest,
    canonical_json,
    open_project_file,
    safe_project_path,
    sha256_digest,
    utc_now,
)

MANIFEST_NAME = "fettle.project.json"
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_SEARCH_BYTES = 16 * 1024 * 1024
MAX_SEARCH_FILES = 4000
MAX_EXPORT_BYTES = 100 * 1024 * 1024
IGNORED_DIRS = {".git", ".hg", ".svn", ".venv", "venv", "node_modules", ".runtime", "__pycache__", ".fettle"}
SENSITIVE_DIRS = {"wallet", "wallets", "keys", "secrets", "credentials", ".aws", ".ssh", ".docker", ".kube"}
IGNORED_FILE_NAMES = {
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "private_key", "private-key", "privatekey",
    "coldkey", "hotkey", "wallet.json", "credentials.json", "token.json", "secret.json", "secrets.json",
    "secret.txt", "secrets.txt", "api_key.json", "api-keys.json", ".netrc", ".npmrc", ".pypirc", ".git-credentials",
}


def _ignored_file_name(name: str) -> bool:
    lowered = name.lower()
    return (
        lowered.startswith(".env")
        or lowered in IGNORED_FILE_NAMES
        or any(f"_{word}" in lowered or f"-{word}" in lowered for word in ("key", "secret", "token", "credential"))
        or "mnemonic" in lowered
        or lowered.endswith((".env", ".pem", ".key", ".p12", ".pfx", ".keystore", ".secret", ".token"))
    )


@dataclass(frozen=True, slots=True)
class FileWriteResult:
    path: str
    created: bool
    old_digest: str | None
    digest: str


def _root_path(root: Path) -> Path:
    try:
        resolved = root.resolve(strict=True)
    except OSError as exc:
        raise ContractError("project root does not exist") from exc
    if not resolved.is_dir():
        raise ContractError("project root must be a directory")
    return resolved


def load_manifest(root: Path) -> ProjectManifest:
    try:
        with open_project_file(_root_path(root), MANIFEST_NAME) as stream:
            value = json.loads(stream.read(MAX_FILE_BYTES + 1))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError("project manifest could not be read safely") from exc
    if not isinstance(value, dict):
        raise ContractError("project manifest must contain a JSON object")
    return ProjectManifest.from_dict(value)


def initialize_project(
    root: Path,
    *,
    project_id: str,
    name: str,
    kind: str = "subnet",
    network_mode: str = "local",
) -> ProjectManifest:
    root = root.expanduser().absolute()
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink():
        raise ContractError("project root may not be a symlink")
    if (root / MANIFEST_NAME).exists() or (root / MANIFEST_NAME).is_symlink():
        raise ContractError(f"{MANIFEST_NAME} already exists; refusing to overwrite it")
    try:
        mode = NetworkMode(network_mode)
    except ValueError as exc:
        raise ContractError("network mode must be local, testnet, mainnet, devnet or fixture") from exc
    manifest = ProjectManifest(
        project_id=project_id,
        name=name,
        kind=kind,
        network=NetworkIdentity(mode),
    )
    payload = canonical_json(manifest.to_dict()) + b"\n"
    if len(payload) > MAX_FILE_BYTES:
        raise ContractError("generated manifest is too large")
    _write_bytes(root, MANIFEST_NAME, payload, expected_digest=None, expect_absent=True, create_parents=True)
    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0))
    try:
        for directory in ("schemas", "src", "tests", "artifacts"):
            child_fd = _directory_fd(root_fd, directory, create=True)
            os.close(child_fd)
    finally:
        os.close(root_fd)
    return manifest


def project_summary(root: Path) -> dict[str, Any]:
    resolved = _root_path(root)
    manifest = load_manifest(resolved)
    with open_project_file(resolved, MANIFEST_NAME) as stream:
        raw = stream.read(MAX_FILE_BYTES + 1)
    return {
        "root": str(resolved),
        "manifest": manifest.to_dict(),
        "manifest_digest": sha256_digest(raw),
        "runner": {"status": "not-started", "network": manifest.network.to_dict()},
    }


def discover_projects(root: Path, *, max_depth: int = 5, max_directories: int = 5000) -> list[dict[str, Any]]:
    start = _root_path(root)
    found: list[dict[str, Any]] = []
    visited = 0
    for current, directories, files in os.walk(start, topdown=True, followlinks=False):
        current_path = Path(current)
        depth = len(current_path.relative_to(start).parts)
        directories[:] = sorted(
            item for item in directories
            if item not in IGNORED_DIRS and item.lower() not in SENSITIVE_DIRS and not item.startswith(".env")
            and not (current_path / item).is_symlink()
        )
        visited += 1
        if visited > max_directories:
            raise ContractError("project search stopped at the 5000-directory limit")
        if depth > max_depth:
            directories[:] = []
            continue
        if MANIFEST_NAME in files and not (current_path / MANIFEST_NAME).is_symlink():
            try:
                found.append(project_summary(current_path))
            except ContractError:
                continue
    return found


def export_project(root: Path, destination: Path) -> dict[str, Any]:
    root_path = _root_path(root)
    manifest = load_manifest(root_path)
    destination = destination.expanduser().absolute()
    parent = destination.parent.resolve(strict=True)
    destination = parent / destination.name
    if root_path == destination or root_path in destination.parents:
        raise ContractError("project exports must be written outside the project directory")
    if destination.exists() or destination.is_symlink():
        raise ContractError("export destination already exists; refusing to overwrite it")
    paths = list_project_files(root_path)
    digests: dict[str, str] = {}
    total_size = 0
    for relative in paths:
        parts = PurePosixPath(relative).parts
        leaf = parts[-1].lower()
        if any(part.lower() in {"wallet", "wallets", "keys", "secrets"} for part in parts[:-1]):
            continue
        if _ignored_file_name(leaf):
            continue
        payload, digest = read_project_file(root_path, relative)
        total_size += len(payload)
        if total_size > MAX_EXPORT_BYTES or len(digests) >= 5000:
            raise ContractError("project export exceeds the 100 MiB or 5000-file limit")
        digests[relative] = digest
    report = {
        "schema_version": 1,
        "project_id": manifest.project_id,
        "project_revision": manifest.revision,
        "exported_at": utc_now(),
        "file_count": len(digests),
        "total_bytes": total_size,
        "files": digests,
        "excluded_policy": ["VCS, runtime, virtualenv and dependency directories", "environment files", "wallet/key/secret directories and key-store files", "symlinks"],
    }
    parent_fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0))
    temporary_name = ".fettle-export-" + secrets.token_hex(12) + ".zip"
    try:
        fd = os.open(temporary_name, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), 0o600, dir_fd=parent_fd)
        with os.fdopen(fd, "w+b") as stream:
            with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                for relative in digests:
                    payload, current_digest = read_project_file(root_path, relative)
                    if current_digest != digests[relative]:
                        raise ContractError(f"project changed during export; reread before exporting ({relative})")
                    archive.writestr(relative, payload)
                archive.writestr("fettle-export.json", canonical_json(report) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary_name, destination.name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd, follow_symlinks=False)
        os.unlink(temporary_name, dir_fd=parent_fd)
        os.fsync(parent_fd)
    except FileExistsError as exc:
        raise ContractError("export destination appeared during export; no file was overwritten") from exc
    except OSError as exc:
        raise ContractError("project export could not be written safely") from exc
    finally:
        try:
            os.unlink(temporary_name, dir_fd=parent_fd)
        except OSError:
            pass
        os.close(parent_fd)
    return {"destination": str(destination), "file_count": len(digests), "total_bytes": total_size, "report": report}


def import_project(source: Path, destination: Path, *, project_id: str | None = None, name: str | None = None) -> dict[str, Any]:
    source_path = _root_path(source)
    destination = destination.expanduser().absolute()
    parent = destination.parent.resolve(strict=True)
    destination = parent / destination.name
    if destination.exists() or destination.is_symlink():
        raise ContractError("import destination already exists; refusing to merge or overwrite files")
    if source_path == destination or source_path in destination.parents or destination in source_path.parents:
        raise ContractError("source and destination must be separate project trees")
    paths = list_project_files(source_path)
    if len(paths) > 5000:
        raise ContractError("project import is limited to 5000 files")
    total_size = 0
    payloads: dict[str, bytes] = {}
    oversized_files: list[str] = []
    for relative in paths:
        try:
            payload, _ = read_project_file(source_path, relative)
        except ContractError as exc:
            if "exceeds the" in str(exc):
                oversized_files.append(relative)
                continue
            raise
        total_size += len(payload)
        if total_size > MAX_EXPORT_BYTES:
            raise ContractError("project import is limited to 100 MiB")
        payloads[relative] = payload

    original_manifest: ProjectManifest | None = None
    if MANIFEST_NAME in payloads:
        try:
            value = json.loads(payloads[MANIFEST_NAME])
            if not isinstance(value, dict):
                raise ValueError("manifest is not an object")
            original_manifest = ProjectManifest.from_dict(value)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ContractError("source contains an invalid Fettle manifest; import was cancelled") from exc

    generated_manifest = original_manifest is None
    destination.mkdir(mode=0o700)
    if generated_manifest:
        derived_name = name or source_path.name or "Imported component"
        derived_id = project_id or re.sub(r"[^a-z0-9_-]+", "_", derived_name.lower()).strip("_-")
        if not derived_id or not derived_id[0].isalpha():
            derived_id = "imported_" + derived_id
        if len(derived_id) < 2:
            derived_id = "imported_project"
        original_manifest = ProjectManifest(
            project_id=derived_id[:63],
            name=derived_name,
            kind="component",
            network=NetworkIdentity(NetworkMode.LOCAL),
            extensions={"source_import": {"status": "copied_not_executed"}},
        )
        write_project_file(destination, MANIFEST_NAME, canonical_json(original_manifest.to_dict()) + b"\n", create_new=True)
        for directory in ("schemas", "src", "tests", "artifacts"):
            root_fd = os.open(destination, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0))
            try:
                child_fd = _directory_fd(root_fd, directory, create=True)
                os.close(child_fd)
            finally:
                os.close(root_fd)

    for relative, payload in payloads.items():
        write_project_file(destination, relative, payload, create_new=True)

    license_files = [path for path in payloads if Path(path).name.lower() in {"license", "license.txt", "license.md", "copying"}]
    dependency_files = [path for path in payloads if Path(path).name.lower() in {
        "pyproject.toml", "requirements.txt", "requirements-dev.txt", "package.json", "package-lock.json",
        "pnpm-lock.yaml", "yarn.lock", "poetry.lock", "uv.lock", "cargo.toml", "go.mod", "go.sum",
    }]
    report = {
        "schema_version": 1,
        "source_name": source_path.name,
        "source_manifest_preserved": not generated_manifest,
        "source_files_copied": len(payloads),
        "source_bytes": total_size,
        "execution_performed": False,
        "license_files": sorted(license_files),
        "dependency_files": sorted(dependency_files),
        "oversized_files": sorted(oversized_files),
        "exclusions": ["VCS metadata", "virtual environments", "dependency installs", "runtime wallets", "environment files", "symlinks", "oversized files"],
    }
    write_project_file(destination, ".fettle/import-report.json", canonical_json(report) + b"\n", create_new=True)
    return {"destination": str(destination), "project": project_summary(destination), "report": report}


def _directory_fd(root_fd: int, path: str, *, create: bool) -> int:
    parts = safe_project_path(path).parts
    current_fd = os.dup(root_fd)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    try:
        for part in parts:
            if create:
                try:
                    os.mkdir(part, mode=0o755, dir_fd=current_fd)
                except FileExistsError:
                    pass
            next_fd = os.open(part, flags, dir_fd=current_fd)
            os.close(current_fd)
            current_fd = next_fd
        return current_fd
    except OSError as exc:
        os.close(current_fd)
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            raise ContractError("project paths may not traverse symlinks or non-directories") from exc
        raise ContractError("project directory could not be opened safely") from exc


def _read_bytes(root: Path, relative: str, *, limit: int = MAX_FILE_BYTES) -> bytes:
    try:
        with open_project_file(_root_path(root), relative) as stream:
            payload = stream.read(limit + 1)
    except (OSError, UnicodeError) as exc:
        raise ContractError("project file could not be opened safely") from exc
    if len(payload) > limit:
        raise ContractError(f"project file exceeds the {limit}-byte read limit")
    return payload


def read_project_file(root: Path, relative: str) -> tuple[bytes, str]:
    payload = _read_bytes(root, relative)
    return payload, sha256_digest(payload)


def _write_bytes(
    root: Path,
    relative: str,
    payload: bytes,
    *,
    expected_digest: str | None,
    expect_absent: bool,
    create_parents: bool = False,
) -> FileWriteResult:
    path = safe_project_path(relative)
    if not isinstance(payload, bytes) or len(payload) > MAX_FILE_BYTES:
        raise ContractError(f"project writes are limited to {MAX_FILE_BYTES} bytes")
    if expect_absent == (expected_digest is not None):
        raise ContractError("write requires either an expected digest or explicit create-new intent")
    root_path = _root_path(root)
    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY") or not hasattr(os, "supports_dir_fd"):
        raise ContractError("safe descriptor-based writes are unavailable on this platform")
    if os.rename not in os.supports_dir_fd:
        raise ContractError("safe descriptor-based writes are unavailable on this platform")
    try:
        import fcntl
    except ImportError as exc:
        raise ContractError("safe compare-and-swap writes require a POSIX file lock") from exc
    root_fd = os.open(root_path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0))
    parent_fd = -1
    lock_dir_fd = -1
    lock_fd = -1
    temp_name = ".fettle-write-" + secrets.token_hex(12)
    try:
        lock_dir_fd = _directory_fd(root_fd, ".fettle/locks", create=True)
        lock_name = hashlib.sha256(relative.encode("utf-8")).hexdigest() + ".lock"
        lock_fd = os.open(lock_name, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), 0o600, dir_fd=lock_dir_fd)
        lock_stat = os.fstat(lock_fd)
        if not stat.S_ISREG(lock_stat.st_mode) or lock_stat.st_nlink != 1:
            raise ContractError("project write lock is not a private regular file")
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        parent_path = PurePosixPath(*path.parts[:-1]).as_posix() if len(path.parts) > 1 else ".fettle-root"
        if len(path.parts) == 1:
            parent_fd = os.dup(root_fd)
        else:
            parent_fd = _directory_fd(root_fd, parent_path, create=create_parents)
        name = path.parts[-1]
        old_digest: str | None = None
        try:
            old_fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), dir_fd=parent_fd)
        except FileNotFoundError:
            if not expect_absent:
                raise ContractError("file changed or disappeared; reread before saving")
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.EISDIR, errno.ENOTDIR):
                raise ContractError("file writes may not follow symlinks or replace directories") from exc
            raise
        else:
            try:
                file_stat = os.fstat(old_fd)
                if not stat.S_ISREG(file_stat.st_mode):
                    raise ContractError("only regular project files can be edited")
                if expect_absent:
                    raise ContractError("file already exists; reread it before editing")
                chunks = bytearray()
                while len(chunks) <= MAX_FILE_BYTES:
                    chunk = os.read(old_fd, min(64 * 1024, MAX_FILE_BYTES + 1 - len(chunks)))
                    if not chunk:
                        break
                    chunks.extend(chunk)
                if len(chunks) > MAX_FILE_BYTES:
                    raise ContractError("existing file exceeds the edit limit")
                old_digest = sha256_digest(bytes(chunks))
                if old_digest != expected_digest:
                    raise ContractError("file changed since it was read; save cancelled")
            finally:
                os.close(old_fd)
        temp_fd = os.open(
            temp_name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0),
            0o600,
            dir_fd=parent_fd,
        )
        try:
            view = memoryview(payload)
            while view:
                written = os.write(temp_fd, view)
                view = view[written:]
            os.fsync(temp_fd)
        finally:
            os.close(temp_fd)
        if expect_absent:
            os.link(temp_name, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd, follow_symlinks=False)
            os.unlink(temp_name, dir_fd=parent_fd)
        else:
            os.replace(temp_name, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
        os.fsync(parent_fd)
        return FileWriteResult(relative, old_digest is None, old_digest, sha256_digest(payload))
    except FileExistsError as exc:
        raise ContractError("file appeared during save; reread before retrying") from exc
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            raise ContractError("file write was blocked because a path component is unsafe") from exc
        raise ContractError("project file could not be written safely") from exc
    finally:
        if parent_fd >= 0:
            try:
                os.unlink(temp_name, dir_fd=parent_fd)
            except OSError:
                pass
            os.close(parent_fd)
        if lock_fd >= 0:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
            finally:
                os.close(lock_fd)
        if lock_dir_fd >= 0:
            os.close(lock_dir_fd)
        os.close(root_fd)


def write_project_file(
    root: Path,
    relative: str,
    content: bytes,
    *,
    expected_digest: str | None = None,
    create_new: bool = False,
) -> FileWriteResult:
    return _write_bytes(
        root,
        relative,
        content,
        expected_digest=expected_digest,
        expect_absent=create_new,
        create_parents=True,
    )


def save_draft(root: Path, relative: str, content: bytes) -> dict[str, Any]:
    safe_project_path(relative)
    try:
        _, base_digest = read_project_file(root, relative)
    except ContractError as exc:
        if "could not be opened safely" not in str(exc):
            raise
        base_digest = None
    draft_id = hashlib.sha256(relative.encode("utf-8")).hexdigest()
    draft_path = f".fettle/drafts/{draft_id}.json"
    record = {
        "schema_version": 1,
        "path": relative,
        "base_digest": base_digest,
        "content_base64": base64.b64encode(content).decode("ascii"),
    }
    payload = canonical_json(record) + b"\n"
    try:
        existing, digest = read_project_file(root, draft_path)
    except ContractError:
        result = write_project_file(root, draft_path, payload, create_new=True)
    else:
        result = write_project_file(root, draft_path, payload, expected_digest=digest)
    return {"path": relative, "draft_path": draft_path, "base_digest": base_digest, "draft_digest": result.digest}


def recover_draft(root: Path, relative: str) -> FileWriteResult:
    safe_project_path(relative)
    draft_path = f".fettle/drafts/{hashlib.sha256(relative.encode('utf-8')).hexdigest()}.json"
    raw, _ = read_project_file(root, draft_path)
    try:
        record = json.loads(raw)
        if set(record) != {"schema_version", "path", "base_digest", "content_base64"}:
            raise ValueError("unexpected draft fields")
        if record["schema_version"] != 1 or record["path"] != relative:
            raise ValueError("draft does not match the requested file")
        content = base64.b64decode(record["content_base64"], validate=True)
    except (TypeError, ValueError, KeyError, json.JSONDecodeError) as exc:
        raise ContractError("draft data is invalid") from exc
    if len(content) > MAX_FILE_BYTES:
        raise ContractError("draft exceeds the project file edit limit")
    try:
        _, current_digest = read_project_file(root, relative)
    except ContractError:
        current_digest = None
    base_digest = record["base_digest"]
    if current_digest != base_digest:
        if current_digest == sha256_digest(content):
            return FileWriteResult(relative, False, current_digest, current_digest)
        raise ContractError("draft conflicts with the current file; current changes were preserved")
    return write_project_file(
        root,
        relative,
        content,
        expected_digest=current_digest,
        create_new=current_digest is None,
    )


def list_project_files(root: Path) -> list[str]:
    root_path = _root_path(root)
    files: list[str] = []
    for current, directories, names in os.walk(root_path, topdown=True, followlinks=False):
        current_path = Path(current)
        directories[:] = sorted(
            name for name in directories
            if name not in IGNORED_DIRS and name.lower() not in SENSITIVE_DIRS and not name.startswith(".env")
            and not (current_path / name).is_symlink()
        )
        for name in sorted(names):
            path = current_path / name
            if _ignored_file_name(name) or path.is_symlink():
                continue
            try:
                if path.is_file():
                    files.append(path.relative_to(root_path).as_posix())
            except OSError:
                continue
    return files


def rename_project_file(root: Path, source: str, destination: str, expected_digest: str) -> dict[str, str]:
    src = safe_project_path(source)
    dst = safe_project_path(destination)
    if src == dst:
        raise ContractError("source and destination paths are the same")
    root_path = _root_path(root)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    root_fd = os.open(root_path, flags)
    source_parent = destination_parent = source_fd = -1
    try:
        source_parent = os.dup(root_fd) if len(src.parts) == 1 else _directory_fd(root_fd, PurePosixPath(*src.parts[:-1]).as_posix(), create=False)
        destination_parent = os.dup(root_fd) if len(dst.parts) == 1 else _directory_fd(root_fd, PurePosixPath(*dst.parts[:-1]).as_posix(), create=False)
        source_fd = os.open(src.parts[-1], os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), dir_fd=source_parent)
        info = os.fstat(source_fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ContractError("rename requires a regular file with no external hard links")
        content = bytearray()
        while len(content) <= MAX_FILE_BYTES:
            chunk = os.read(source_fd, min(64 * 1024, MAX_FILE_BYTES + 1 - len(content)))
            if not chunk:
                break
            content.extend(chunk)
        if len(content) > MAX_FILE_BYTES:
            raise ContractError("file exceeds the rename integrity-check limit")
        actual_digest = sha256_digest(bytes(content))
        if actual_digest != expected_digest:
            raise ContractError("file changed since it was read; rename cancelled")
        os.link(src.parts[-1], dst.parts[-1], src_dir_fd=source_parent, dst_dir_fd=destination_parent, follow_symlinks=False)
        source_now = os.stat(src.parts[-1], dir_fd=source_parent, follow_symlinks=False)
        destination_now = os.stat(dst.parts[-1], dir_fd=destination_parent, follow_symlinks=False)
        if (source_now.st_dev, source_now.st_ino) != (info.st_dev, info.st_ino) or (destination_now.st_dev, destination_now.st_ino) != (info.st_dev, info.st_ino):
            os.unlink(dst.parts[-1], dir_fd=destination_parent)
            raise ContractError("file changed during rename; no path was removed")
        os.unlink(src.parts[-1], dir_fd=source_parent)
        os.fsync(source_parent)
        if destination_parent != source_parent:
            os.fsync(destination_parent)
        return {"from": source, "to": destination, "digest": actual_digest}
    except FileExistsError as exc:
        raise ContractError("destination already exists; rename cancelled") from exc
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            raise ContractError("rename paths may not traverse symlinks or non-directories") from exc
        raise ContractError("project file could not be renamed safely") from exc
    finally:
        if source_fd >= 0:
            os.close(source_fd)
        if source_parent >= 0:
            os.close(source_parent)
        if destination_parent >= 0:
            os.close(destination_parent)
        os.close(root_fd)


def search_project(root: Path, query: str, *, case_sensitive: bool = False) -> list[dict[str, Any]]:
    if not query:
        raise ContractError("search text cannot be empty")
    needle = query if case_sensitive else query.casefold()
    matches: list[dict[str, Any]] = []
    total = 0
    visited = 0
    for relative in list_project_files(root):
        visited += 1
        if visited > MAX_SEARCH_FILES:
            raise ContractError("search stopped at the 4000-file limit")
        try:
            content = _read_bytes(root, relative, limit=MAX_FILE_BYTES)
        except ContractError:
            continue
        total += len(content)
        if total > MAX_SEARCH_BYTES:
            raise ContractError("search stopped at the 16 MiB read limit")
        try:
            lines = content.decode("utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        for number, line in enumerate(lines, start=1):
            haystack = line if case_sensitive else line.casefold()
            if needle in haystack:
                matches.append({"path": relative, "line": number, "text": line[:1000]})
                if len(matches) >= 500:
                    return matches
    return matches
