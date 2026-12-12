from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from fettle import __version__
from fettle.core.contracts import ContractError, ProjectManifest


def _doctor() -> dict[str, object]:
    sdk_version = None
    try:
        sdk_version = importlib.metadata.version("bittensor")
    except importlib.metadata.PackageNotFoundError:
        pass
    docker = shutil.which("docker")
    daemon = False
    docker_error = None
    if docker:
        try:
            probe = subprocess.run([docker, "info", "--format", "{{.ServerVersion}}"], capture_output=True, text=True, timeout=8, check=False)
            daemon = probe.returncode == 0
            docker_error = None if daemon else probe.stderr.strip()[:300]
        except subprocess.TimeoutExpired:
            docker_error = "Docker daemon did not respond within 8 seconds"
    localnet_rpc = False
    try:
        request = urllib.request.Request(
            "http://127.0.0.1:9944",
            data=b'{"id":1,"jsonrpc":"2.0","method":"system_health","params":[]}',
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urllib.request.urlopen(request, timeout=2) as response:
            localnet_rpc = response.status == 200 and "result" in json.loads(response.read())
    except (OSError, urllib.error.URLError, json.JSONDecodeError):
        localnet_rpc = False
    if not docker:
        remediation = "Install Docker Engine and start its daemon; then rerun fettle doctor."
    elif not daemon:
        remediation = docker_error or "Start Docker Engine and ensure the current user can access its daemon."
    elif not localnet_rpc:
        remediation = "Start the pinned local chain with scripts/localnet.sh start; then rerun fettle doctor."
    else:
        remediation = None
    return {
        "fettle_version": __version__, "python": platform.python_version(), "platform": platform.platform(),
        "docker_cli": docker is not None, "docker_daemon": daemon, "localnet_rpc": localnet_rpc, "bittensor_sdk": sdk_version,
        "project_root": os.environ.get("FETTLE_PROJECT_ROOT"),
        "network_mode": "local", "status": "ready" if daemon and localnet_rpc else "blocked",
        "remediation": remediation,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fettle", description="Evidence-first Bittensor developer workspace")
    parser.add_argument("--version", action="version", version=f"fettle {__version__}")
    sub = parser.add_subparsers(dest="command")
    doctor = sub.add_parser("doctor", help="inspect actual local capabilities")
    doctor.add_argument("--json", action="store_true")
    validate = sub.add_parser("project-validate", help="validate fettle.project.json")
    validate.add_argument("path", nargs="?", default="fettle.project.json")
    verify = sub.add_parser("evidence-verify", help="verify a bundle's SHA-256 checksums")
    verify.add_argument("path")
    args = parser.parse_args(argv)
    if args.command == "doctor":
        result = _doctor()
        if args.json:
            print(json.dumps(result, sort_keys=True))
        else:
            for key, value in result.items():
                print(f"{key}: {value}")
        return 0 if result["status"] == "ready" else 3
    if args.command == "project-validate":
        try:
            value = json.loads(Path(args.path).read_text(encoding="utf-8"))
            ProjectManifest.from_dict(value)
        except (OSError, json.JSONDecodeError, ContractError, TypeError) as exc:
            print(f"Invalid project manifest: {exc}", file=sys.stderr)
            return 2
        print(f"Valid project manifest: {args.path}")
        return 0
    if args.command == "evidence-verify":
        from fettle.evidence.bundle import verify_bundle
        try:
            results = verify_bundle(Path(args.path))
        except (OSError, ContractError) as exc:
            print(f"Evidence verification failed: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(results, sort_keys=True))
        return 0 if results and all(results.values()) else 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
