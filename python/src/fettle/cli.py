from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from fettle import __version__
from fettle.core.contracts import ContractError, ProjectManifest, open_project_file
from fettle.evaluation import evaluate_exact_json, parse_json, plan_bounded_weights
from fettle.network import bind_local_project, plan_local_weights
from fettle.sandbox import run_project_tests
from fettle.workspace import (
    discover_projects,
    export_project,
    import_project,
    initialize_project,
    list_project_files,
    load_manifest,
    project_summary,
    read_project_file,
    recover_draft,
    rename_project_file,
    save_draft,
    search_project,
    write_project_file,
)
from fettle.starters import STARTERS, evaluate_starter, list_starters, parse_trusted_callers, serve_starter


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
        "safe_project_test_sandbox": shutil.which("bwrap") is not None and sys.platform == "linux",
    }


def _project_root(path: str | None) -> Path:
    selected = path or os.environ.get("FETTLE_PROJECT_ROOT") or "."
    return Path(selected).expanduser()


def _read_content(value: str) -> bytes:
    if value == "-":
        return sys.stdin.buffer.read(4 * 1024 * 1024 + 1)
    return value.encode("utf-8")


def _print_json(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, sort_keys=True))


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "_", value.lower()).strip("_-")
    if not slug or not slug[0].isalpha():
        slug = "project_" + slug
    return slug[:63]


def _interactive_home() -> int:
    while True:
        print(f"Fettle {__version__}  ·  local developer workspace")
        try:
            summary = project_summary(Path.cwd())
        except (OSError, ContractError):
            print("Project: none selected  ·  start with `fettle init <path>`")
        else:
            manifest = summary["manifest"]
            print(f"Project: {manifest['name']}  ·  network: {manifest['network']['mode']}  ·  runner: not started")
        print()
        print("  1  Open local Studio")
        print("  2  Inspect project")
        print("  3  Check local capabilities")
        print("  h  Command help")
        print("  0  Exit")
        try:
            choice = input("Choose an action › ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "1":
            return main(["studio"])
        if choice == "2":
            return main(["project", "open", "."])
        if choice == "3":
            return main(["doctor"])
        if choice == "h":
            return main(["--help"])
        if choice in ("", "0", "q", "quit", "exit"):
            return 0
        print("Choose 1, 2, 3, h or 0.")


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if not argv and sys.stdin.isatty():
        return _interactive_home()
    parser = argparse.ArgumentParser(prog="fettle", description="Evidence-first Bittensor developer workspace")
    parser.add_argument("--version", action="version", version=f"fettle {__version__}")
    sub = parser.add_subparsers(dest="command")
    doctor = sub.add_parser("doctor", help="inspect actual local capabilities")
    doctor.add_argument("--json", action="store_true")
    validate = sub.add_parser("project-validate", help="validate fettle.project.json")
    validate.add_argument("path", nargs="?", default="fettle.project.json")
    verify = sub.add_parser("evidence-verify", help="verify a bundle's SHA-256 checksums")
    verify.add_argument("path")
    init = sub.add_parser("init", help="create a local Fettle project without executing code")
    init.add_argument("path", nargs="?", default=".")
    init.add_argument("--name")
    init.add_argument("--id")
    init.add_argument("--kind", choices=("subnet", "consumer", "composition", "component"), default="subnet")
    init.add_argument("--network", choices=("local", "testnet", "mainnet", "devnet", "fixture"), default="local")
    project = sub.add_parser("project", help="inspect real local Fettle projects")
    project_actions = project.add_subparsers(dest="project_action", required=True)
    project_list = project_actions.add_parser("list", help="find manifests below a directory")
    project_list.add_argument("path", nargs="?", default=".")
    project_list.add_argument("--json", action="store_true")
    project_open = project_actions.add_parser("open", help="validate and describe a project")
    project_open.add_argument("path", nargs="?", default=".")
    project_open.add_argument("--json", action="store_true")
    project_import = project_actions.add_parser("import", help="copy a local source tree without executing it")
    project_import.add_argument("source")
    project_import.add_argument("--destination", required=True)
    project_import.add_argument("--id")
    project_import.add_argument("--name")
    project_import.add_argument("--json", action="store_true")
    project_export = project_actions.add_parser("export", help="write a source archive with an integrity report")
    project_export.add_argument("path", nargs="?", default=".")
    project_export.add_argument("--output", required=True)
    project_export.add_argument("--json", action="store_true")
    files = sub.add_parser("file", help="inspect and safely edit project files")
    file_actions = files.add_subparsers(dest="file_action", required=True)
    file_list = file_actions.add_parser("list", help="list visible regular project files")
    file_list.add_argument("--project", default=None)
    file_list.add_argument("--json", action="store_true")
    file_read = file_actions.add_parser("read", help="read a project file and its content digest")
    file_read.add_argument("path")
    file_read.add_argument("--project", default=None)
    file_read.add_argument("--json", action="store_true")
    file_write = file_actions.add_parser("write", help="create or compare-and-swap save a file")
    file_write.add_argument("path")
    file_write.add_argument("--project", default=None)
    file_write.add_argument("--content", required=True, help="UTF-8 text or '-' to read stdin")
    write_intent = file_write.add_mutually_exclusive_group(required=True)
    write_intent.add_argument("--if-match", help="digest returned by file read")
    write_intent.add_argument("--create", action="store_true", help="require that the file is absent")
    file_write.add_argument("--json", action="store_true")
    file_rename = file_actions.add_parser("rename", help="rename a file without overwriting a destination")
    file_rename.add_argument("source")
    file_rename.add_argument("destination")
    file_rename.add_argument("--project", default=None)
    file_rename.add_argument("--if-match", required=True)
    file_rename.add_argument("--json", action="store_true")
    file_search = file_actions.add_parser("search", help="search bounded UTF-8 text in project files")
    file_search.add_argument("query")
    file_search.add_argument("--project", default=None)
    file_search.add_argument("--case-sensitive", action="store_true")
    file_search.add_argument("--json", action="store_true")
    file_draft = file_actions.add_parser("draft", help="save or recover a local unsaved draft")
    draft_actions = file_draft.add_subparsers(dest="draft_action", required=True)
    draft_save = draft_actions.add_parser("save", help="store an uncommitted draft under .fettle/drafts")
    draft_save.add_argument("path")
    draft_save.add_argument("--content", required=True, help="UTF-8 text or '-' to read stdin")
    draft_save.add_argument("--project", default=None)
    draft_show = draft_actions.add_parser("show", help="print a locally stored draft")
    draft_show.add_argument("path")
    draft_show.add_argument("--project", default=None)
    draft_recover = draft_actions.add_parser("recover", help="recover only when the original file has not changed")
    draft_recover.add_argument("path")
    draft_recover.add_argument("--project", default=None)
    run = sub.add_parser("test", help="run project unittest files in a bounded, networkless sandbox")
    run.add_argument("--project", default=None)
    run.add_argument("--timeout", type=int, default=120)
    run.add_argument("--allow-project-code", action="store_true", help="confirm that you reviewed and authorize execution of project tests")
    run.add_argument("--json", action="store_true")
    runner = sub.add_parser("runner", help="manage persistent isolated project test jobs")
    runner_actions = runner.add_subparsers(dest="runner_action", required=True)
    runner_start = runner_actions.add_parser("start", help="start a persistent sandboxed test job")
    runner_start.add_argument("--project", default=None)
    runner_start.add_argument("--timeout", type=int, default=120)
    runner_start.add_argument("--allow-project-code", action="store_true")
    runner_start.add_argument("--json", action="store_true")
    for action in ("status", "logs", "cancel"):
        runner_action = runner_actions.add_parser(action, help=f"{action} a persistent test job")
        runner_action.add_argument("job_id")
        runner_action.add_argument("--json", action="store_true")
    runner_recover = runner_actions.add_parser("recover", help="start a fresh test after an interrupted job")
    runner_recover.add_argument("job_id")
    runner_recover.add_argument("--allow-project-code", action="store_true")
    runner_recover.add_argument("--json", action="store_true")
    academy = sub.add_parser("academy", help="learn with executable local lessons")
    academy_actions = academy.add_subparsers(dest="academy_action", required=True)
    academy_list = academy_actions.add_parser("list", help="list lessons")
    academy_list.add_argument("--json", action="store_true")
    academy_show = academy_actions.add_parser("show", help="show a lesson")
    academy_show.add_argument("lesson")
    academy_show.add_argument("--json", action="store_true")
    academy_check = academy_actions.add_parser("check", help="check a lesson against a project")
    academy_check.add_argument("lesson")
    academy_check.add_argument("--project", default=None)
    academy_check.add_argument("--json", action="store_true")
    relay = sub.add_parser("relay", help="generate a local service consumer")
    relay_actions = relay.add_subparsers(dest="relay_action", required=True)
    relay_generate = relay_actions.add_parser("generate", help="generate a signed local starter consumer")
    relay_generate.add_argument("--destination", required=True)
    relay_generate.add_argument("--json", action="store_true")
    graph = sub.add_parser("graph", help="inspect declared project dependencies and evidence staleness")
    graph_actions = graph.add_subparsers(dest="graph_action", required=True)
    for action in ("inspect", "capture", "assess"):
        graph_action = graph_actions.add_parser(action, help={"inspect": "inspect declared dependencies", "capture": "capture verified evidence and inputs", "assess": "check a snapshot against current inputs"}[action])
        graph_action.add_argument("--project", default=None)
        if action in {"capture", "assess"}:
            graph_action.add_argument("--bundle", required=True, help="path to an evidence bundle")
        if action == "assess":
            graph_action.add_argument("--snapshot", required=True, help="JSON snapshot file, or '-' for stdin")
        graph_action.add_argument("--json", action="store_true")
    studio = sub.add_parser("studio", help="serve the local, loopback-only project editor")
    studio.add_argument("--project", default=None)
    studio.add_argument("--port", type=int, default=0, help="loopback TCP port (default: choose an available port)")
    evaluation = sub.add_parser("evaluate", help="score a response with a deterministic local policy")
    evaluation_actions = evaluation.add_subparsers(dest="evaluation_action", required=True)
    evaluation_compare = evaluation_actions.add_parser("compare", help="compare expected and actual JSON values")
    evaluation_compare.add_argument("--input", required=True, help="JSON object with expected and actual values, or '-' for stdin")
    evaluation_compare.add_argument("--json", action="store_true")
    network = sub.add_parser("network", help="bind a local project to a verified loopback chain")
    network_actions = network.add_subparsers(dest="network_action", required=True)
    network_bind = network_actions.add_parser("bind-local", help="read the local Subtensor genesis and bind the project manifest")
    network_bind.add_argument("--project", default=None)
    network_bind.add_argument("--endpoint", required=True, help="loopback ws:// or wss:// Subtensor endpoint")
    network_bind.add_argument("--json", action="store_true")
    weights = sub.add_parser("weights", help="create an unsigned, bounded weight plan")
    weight_actions = weights.add_subparsers(dest="weight_action", required=True)
    weight_plan = weight_actions.add_parser("plan", help="normalize evaluation scores without submitting to a chain")
    weight_plan.add_argument("--input", required=True, help="JSON object with scores and max_weight, or '-' for stdin")
    weight_plan.add_argument("--json", action="store_true")
    weight_chain_plan = weight_actions.add_parser("chain-plan", help="read local subnet limits and build an unsigned plan")
    weight_chain_plan.add_argument("--project", default=None)
    weight_chain_plan.add_argument("--netuid", type=int, required=True)
    weight_chain_plan.add_argument("--input", required=True, help="JSON object containing scores, or '-' for stdin")
    weight_chain_plan.add_argument("--json", action="store_true")
    weight_apply = weight_actions.add_parser(
        "apply-local", help="review and human-approve a zero-fee localnet weight operation"
    )
    weight_apply.add_argument("--project", default=None)
    weight_apply.add_argument("--netuid", type=int, required=True)
    weight_apply.add_argument("--input", required=True, help="JSON object containing scores, or '-' for stdin")
    weight_apply.add_argument("--wallet", required=True, help="local wallet name")
    weight_apply.add_argument("--hotkey", required=True, help="wallet hotkey name")
    weight_apply.add_argument("--wallet-path", default="~/.bittensor/wallets")
    weight_apply.add_argument("--confirm-digest", help="exact sha256 digest from the reviewed first invocation")
    weight_apply.add_argument("--confirm-expires-at", type=int, help="expiry epoch printed with the reviewed digest")
    weight_apply.add_argument("--json", action="store_true")
    starter = sub.add_parser("starter", help="inspect, evaluate or serve a deterministic CPU starter")
    starter_actions = starter.add_subparsers(dest="starter_action", required=True)
    starter_list = starter_actions.add_parser("list", help="list the CPU starters")
    starter_list.add_argument("--json", action="store_true")
    starter_evaluate = starter_actions.add_parser("evaluate", help="evaluate one starter input without starting a service")
    starter_evaluate.add_argument("name", choices=tuple(STARTERS))
    starter_evaluate.add_argument("--input", required=True, help="JSON object or '-' to read stdin")
    starter_evaluate.add_argument("--json", action="store_true")
    starter_serve = starter_actions.add_parser("serve", help="serve a signed CPU starter on loopback; this does not publish it on chain")
    starter_serve.add_argument("name", choices=tuple(STARTERS))
    starter_serve.add_argument("--owner-hotkey", required=True, help="receiver hotkey SS58 address; only its public address is used")
    starter_serve.add_argument("--trusted-caller", action="append", default=[], metavar="HOTKEY=SCHEME")
    starter_serve.add_argument("--allow-caller", action="append", default=[], metavar="HOTKEY")
    starter_serve.add_argument("--bind", default="127.0.0.1", choices=("127.0.0.1",))
    starter_serve.add_argument("--port", type=int, default=8765)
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
            manifest_path = Path(args.path).expanduser()
            if manifest_path.is_dir():
                load_manifest(manifest_path)
            else:
                with open_project_file(manifest_path.parent, manifest_path.name) as stream:
                    ProjectManifest.from_dict(json.loads(stream.read()))
        except (OSError, json.JSONDecodeError, ContractError, TypeError) as exc:
            print(f"Invalid project manifest: {exc}", file=sys.stderr)
            return 2
        print(f"Valid project manifest: {args.path}")
        return 0
    if args.command == "init":
        path = Path(args.path).expanduser()
        name = args.name or (path.name if path.name not in ("", ".") else Path.cwd().name)
        try:
            manifest = initialize_project(
                path,
                project_id=args.id or _slug(name),
                name=name,
                kind=args.kind,
                network_mode=args.network,
            )
        except (OSError, ContractError) as exc:
            print(f"Project creation failed: {exc}", file=sys.stderr)
            return 2
        print(f"Created {manifest.kind} project '{manifest.name}' at {path.resolve()}")
        print(f"Network: {manifest.network.mode.value} configuration, chain identity not selected")
        print("Next: fettle project open . && fettle doctor")
        return 0
    if args.command == "project":
        try:
            if args.project_action == "import":
                result = import_project(
                    Path(args.source).expanduser(),
                    Path(args.destination),
                    project_id=args.id,
                    name=args.name,
                )
                if args.json:
                    _print_json(result)
                else:
                    manifest = result["project"]["manifest"]
                    print(f"Imported {manifest['name']} to {result['destination']}")
                    print("Source code was copied for review; no imported code was executed.")
                    print(f"License files listed: {', '.join(result['report']['license_files']) or 'none found'}")
                    print(f"Dependency files listed: {', '.join(result['report']['dependency_files']) or 'none found'}")
                return 0
            if args.project_action == "export":
                result = export_project(Path(args.path).expanduser(), Path(args.output))
                if args.json:
                    _print_json(result)
                else:
                    print(f"Exported {result['file_count']} files ({result['total_bytes']} bytes) to {result['destination']}")
                    print("The archive includes fettle-export.json with per-file SHA-256 digests.")
                return 0
            if args.project_action == "list":
                result = discover_projects(Path(args.path).expanduser())
                if args.json:
                    _print_json(result)
                elif not result:
                    print("No valid Fettle projects found.")
                else:
                    for project_info in result:
                        manifest = project_info["manifest"]
                        print(f"{manifest['project_id']:<24} {manifest['kind']:<12} {manifest['name']}  {project_info['root']}")
                return 0
            result = project_summary(Path(args.path).expanduser())
            if args.json:
                _print_json(result)
            else:
                manifest = result["manifest"]
                print(f"Project: {manifest['name']} ({manifest['project_id']})")
                print(f"Kind: {manifest['kind']}")
                print(f"Root: {result['root']}")
                network = manifest["network"]
                identity = network["genesis_hash"] or "chain identity not selected"
                print(f"Network: {network['mode']} ({identity})")
                print("Runner: not started")
            return 0
        except (OSError, ContractError) as exc:
            print(f"Project operation failed: {exc}", file=sys.stderr)
            return 2
    if args.command == "file":
        root = _project_root(getattr(args, "project", None))
        try:
            load_manifest(root)
            if args.file_action == "list":
                result = list_project_files(root)
                if args.json:
                    _print_json(result)
                else:
                    for path in result:
                        print(path)
                return 0
            if args.file_action == "read":
                content, digest = read_project_file(root, args.path)
                text = content.decode("utf-8")
                if args.json:
                    _print_json({"path": args.path, "digest": digest, "content": text})
                else:
                    print(f"# {args.path}  {digest}")
                    sys.stdout.write(text)
                    if not text.endswith("\n"):
                        print()
                return 0
            if args.file_action == "write":
                payload = _read_content(args.content)
                result = write_project_file(
                    root,
                    args.path,
                    payload,
                    expected_digest=args.if_match,
                    create_new=args.create,
                )
                if args.json:
                    _print_json(result.__dict__ if hasattr(result, "__dict__") else {
                        "path": result.path, "created": result.created, "old_digest": result.old_digest, "digest": result.digest,
                    })
                else:
                    action = "Created" if result.created else "Saved"
                    print(f"{action} {result.path}  {result.digest}")
                return 0
            if args.file_action == "rename":
                result = rename_project_file(root, args.source, args.destination, args.if_match)
                if args.json:
                    _print_json(result)
                else:
                    print(f"Renamed {result['from']} to {result['to']}  {result['digest']}")
                return 0
            if args.file_action == "search":
                result = search_project(root, args.query, case_sensitive=args.case_sensitive)
                if args.json:
                    _print_json(result)
                else:
                    for match in result:
                        print(f"{match['path']}:{match['line']}: {match['text']}")
                    if not result:
                        print("No matches.")
                return 0
            if args.file_action == "draft":
                if args.draft_action == "save":
                    result = save_draft(root, args.path, _read_content(args.content))
                    _print_json(result)
                    return 0
                if args.draft_action == "show":
                    draft_path = ".fettle/drafts/" + __import__("hashlib").sha256(args.path.encode("utf-8")).hexdigest() + ".json"
                    payload, _ = read_project_file(root, draft_path)
                    draft = json.loads(payload)
                    import base64
                    recovered = base64.b64decode(draft["content_base64"], validate=True).decode("utf-8")
                    print(recovered, end="" if recovered.endswith("\n") else "\n")
                    return 0
                result = recover_draft(root, args.path)
                _print_json({"path": result.path, "created": result.created, "digest": result.digest})
                return 0
        except (OSError, UnicodeError, json.JSONDecodeError, ContractError) as exc:
            print(f"File operation failed: {exc}", file=sys.stderr)
            return 2
    if args.command == "relay":
        from fettle.relay.consumer import generate_local_consumer
        try:
            result = generate_local_consumer(Path(args.destination).expanduser())
        except (OSError, ContractError) as exc:
            print(f"Relay generation failed: {exc}", file=sys.stderr)
            return 2
        if args.json:
            _print_json(result)
        else:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    if args.command == "academy":
        from fettle.academy import check_lesson, lesson_details, list_lessons
        try:
            if args.academy_action == "list":
                result = list_lessons()
            elif args.academy_action == "show":
                result = lesson_details(args.lesson)
            else:
                result = check_lesson(_project_root(args.project), args.lesson)
        except (OSError, ContractError) as exc:
            print(f"Academy operation failed: {exc}", file=sys.stderr)
            return 2
        if args.json:
            _print_json(result)
        else:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if args.academy_action != "check" or result.get("status") == "passed" else 1
    if args.command == "runner":
        from fettle.runtime.jobs import cancel, inspect, recover, start_test
        try:
            if args.runner_action == "start":
                result = start_test(_project_root(args.project), timeout_seconds=args.timeout, allow_project_code=args.allow_project_code)
            elif args.runner_action == "cancel":
                result = cancel(args.job_id)
            elif args.runner_action == "recover":
                result = recover(args.job_id, allow_project_code=args.allow_project_code)
            else:
                result = inspect(args.job_id)
        except (OSError, ContractError, __import__("sqlite3").Error) as exc:
            print(f"Runner operation failed: {exc}", file=sys.stderr)
            return 2
        if args.json:
            _print_json(result)
        elif args.runner_action == "logs":
            payload = result.get("result") or {}
            print(payload.get("output", "Output is available after the job completes."))
        else:
            print(f"Job {result['id']} · {result['operation']} · {result['status']}")
            if result.get("recovery"):
                print(result["recovery"])
        return 0
    if args.command == "test":
        try:
            result = run_project_tests(_project_root(args.project), timeout_seconds=args.timeout, allow_project_code=args.allow_project_code)
        except (OSError, ContractError, subprocess.SubprocessError) as exc:
            print(f"Test run blocked: {exc}", file=sys.stderr)
            return 3
        if args.json:
            _print_json(result.to_dict())
        else:
            print(f"Project test status: {result.status} ({result.duration_seconds:.2f}s; {result.sandbox})")
            sys.stdout.write(result.output)
            if result.output and not result.output.endswith("\n"):
                print()
        return 0 if result.status == "passed" else 1
    if args.command == "graph":
        from fettle.project_graph import assess_qualification, capture_qualification, load_project_graph
        try:
            root = _project_root(args.project)
            if args.graph_action == "inspect":
                graph, nodes, digest = load_project_graph(root)
                result = {"graph_digest": digest, "provenance": "user_declared", "nodes": list(nodes.values()),
                          "edges": [{"source": edge.source, "target": edge.target, "provenance": edge.provenance.value} for edge in graph.edges]}
            elif args.graph_action == "capture":
                result = capture_qualification(root, Path(args.bundle).expanduser())
            else:
                if args.snapshot == "-":
                    raw = sys.stdin.buffer.read(65_537)
                else:
                    with Path(args.snapshot).expanduser().open("rb") as stream:
                        raw = stream.read(65_537)
                result = assess_qualification(root, Path(args.bundle).expanduser(), parse_json(raw))
        except (OSError, ContractError) as exc:
            print(f"Graph operation failed: {exc}", file=sys.stderr)
            return 2
        if args.json or args.graph_action == "capture":
            _print_json(result)
        else:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        return 1 if args.graph_action == "assess" and not result["evidence_current"] else 0
    if args.command == "studio":
        from fettle.studio_server import serve
        try:
            root = _project_root(args.project).resolve(strict=True)
            load_manifest(root)
            if not 0 <= args.port <= 65535:
                raise ContractError("port must be between 0 and 65535")
            serve(root, args.port)
        except (OSError, ContractError) as exc:
            print(f"Studio could not start: {exc}", file=sys.stderr)
            return 3
        return 0
    if args.command == "evaluate":
        try:
            raw = sys.stdin.buffer.read(65_537) if args.input == "-" else args.input
            payload = parse_json(raw)
            if not isinstance(payload, dict) or set(payload) != {"expected", "actual"}:
                raise ContractError("evaluation input must contain only expected and actual fields")
            result = evaluate_exact_json(payload["expected"], payload["actual"])
        except (OSError, ContractError) as exc:
            print(f"Evaluation input rejected: {exc}", file=sys.stderr)
            return 2
        if args.json:
            _print_json(result)
        else:
            state = "match" if result["matched"] else "mismatch"
            print(f"{result['policy']}: {state}, score={result['score']}")
            print(f"Expected digest: {result['expected_digest']}")
            print(f"Actual digest:   {result['actual_digest']}")
        return 0
    if args.command == "network":
        try:
            result = bind_local_project(_project_root(args.project), args.endpoint)
        except (OSError, ContractError) as exc:
            print(f"Local network binding failed: {exc}", file=sys.stderr)
            return 3
        if args.json:
            _print_json(result)
        else:
            print(f"Bound {result['project_id']} to local chain {result['genesis_hash']} at finalized block {result['finalized_block']}")
            print(f"Manifest updated: {'yes' if result['manifest_updated'] else 'already bound'}; chain operation: none.")
        return 0
    if args.command == "weights":
        try:
            raw = sys.stdin.buffer.read(65_537) if args.input == "-" else args.input
            payload = parse_json(raw)
            if args.weight_action == "plan":
                if not isinstance(payload, dict) or set(payload) != {"scores", "max_weight"}:
                    raise ContractError("weight input must contain only scores and max_weight fields")
                result = plan_bounded_weights(payload["scores"], max_weight=payload["max_weight"])
            elif args.weight_action == "chain-plan":
                if not isinstance(payload, dict) or set(payload) != {"scores"}:
                    raise ContractError("chain-plan input must contain only a scores field")
                result = plan_local_weights(_project_root(args.project), args.netuid, payload["scores"])
            else:
                if not isinstance(payload, dict) or set(payload) != {"scores"}:
                    raise ContractError("apply-local input must contain only a scores field")
                from fettle.chain_weights import apply_local_weights

                result = apply_local_weights(
                    _project_root(args.project),
                    netuid=args.netuid,
                    scores=payload["scores"],
                    wallet_name=args.wallet,
                    hotkey_name=args.hotkey,
                    wallet_path=Path(args.wallet_path),
                    confirm_digest=args.confirm_digest,
                    confirm_expires_at=args.confirm_expires_at,
                )
        except (OSError, ContractError) as exc:
            print(f"Weight operation rejected: {exc}", file=sys.stderr)
            return 2
        if args.json:
            _print_json(result)
        else:
            if args.weight_action == "apply-local":
                print(f"Status: {result['status']}; network: local; dispatch: {result['dispatch']}")
                if result.get("endpoint"):
                    print(f"Endpoint: {result['endpoint']}; genesis: {result.get('genesis_hash')}")
                print(f"Netuid: {result['netuid']}")
                sdk_plan = result.get("sdk_plan", {})
                if sdk_plan.get("signer_address"):
                    print(f"Signer: {args.wallet}/{args.hotkey} ({sdk_plan['signer_address']})")
                if "fee_tao" in sdk_plan:
                    print(f"Quoted fee: {sdk_plan['fee_tao']} TAO; warnings: {len(sdk_plan.get('warnings', []))}; violations: {len(sdk_plan.get('violations', []))}")
                for row in result.get("weights", []):
                    print(f"UID {row['uid']:<5} score={row['score']:<8} weight={row['weight']}")
                if result.get("approval_digest"):
                    print(f"Approval digest: {result['approval_digest']}")
                if result.get("approval_expires_at_epoch"):
                    print(f"Approval expires at epoch: {result['approval_expires_at_epoch']}")
                if result["status"] == "approval-required":
                    print("Review the plan, then repeat the command with --confirm-digest and --confirm-expires-at from this review.")
                elif result["status"] == "verified-localnet":
                    print("Finalized local chain readback matches the approved weights.")
                elif result["status"] == "submitted-pending":
                    print("A finalized commit exists; weight reveal/application is still pending.")
                elif result["status"] == "blocked":
                    print("SDK policy blocked this plan; no chain write was submitted.")
                elif result.get("error"):
                    print(result["error"])
            else:
                print(f"{result['policy']}: unsigned plan; sum={result['sum']}; max={result['max_weight']}")
                for row in result["weights"]:
                    print(f"UID {row['uid']:<5} score={row['score']:<8} weight={row['weight']}")
                print("Network: not selected; chain operation: not submitted.")
        if args.weight_action != "apply-local":
            return 0
        if result["status"] in {"approval-required", "verified-localnet", "submitted-pending"}:
            return 0
        if result["status"] in {"submission-outcome-unknown", "submitted-unreconciled"}:
            return 4
        return 2
    if args.command == "starter":
        if args.starter_action == "list":
            result = list_starters()
            if args.json:
                _print_json(result)
            else:
                for item in result:
                    print(f"{item['name']:<12} {item['description']}  ({item['runtime']}, no payment)")
            return 0
        if args.starter_action == "evaluate":
            try:
                raw = sys.stdin.read(16_385) if args.input == "-" else args.input
                payload = json.loads(raw)
                result = {"starter": args.name, "output": evaluate_starter(args.name, payload)}
            except (json.JSONDecodeError, ValueError, OSError) as exc:
                print(f"Starter input rejected: {exc}", file=sys.stderr)
                return 2
            if args.json:
                _print_json(result)
            else:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        try:
            try:
                import bittensor as bt
            except ImportError as exc:
                raise ContractError("signed starter services need the optional SDK: install with `pip install -e '.[bittensor]'`") from exc
            trusted_callers = parse_trusted_callers(args.trusted_caller, parse_scheme=bt.http_auth.parse_crypto_type)
            serve_starter(
                args.name,
                owner_hotkey=args.owner_hotkey,
                trusted_callers=trusted_callers,
                allowed_callers=set(args.allow_caller),
                port=args.port,
                bind=args.bind,
            )
        except (ContractError, OSError, ValueError) as exc:
            print(f"Starter service could not start: {exc}", file=sys.stderr)
            return 3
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
