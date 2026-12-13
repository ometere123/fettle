"""Bounded, non-executing compatibility assessment for local projects."""
from __future__ import annotations

import ast
import re
import tomllib
from pathlib import Path
from typing import Any

from fettle.core.contracts import ContractError
from fettle.workspace import list_project_files, load_manifest, read_project_file

SDK_PIN = "11.3.11"
DOCS = "https://www.bittensor.com/docs/migration"
LIMIT_FILES = 1000
LIMIT_BYTES = 8 * 1024 * 1024
LEGACY_MODULES = ("bittensor.core", "bittensor.subtensor", "bittensor.axon", "bittensor.dendrite")


def assess_project(root: Path) -> dict[str, Any]:
    """Inspect visible project files; never install dependencies or execute code.

    This is a conservative rule-based assessment, not a complete resolver.
    Unsupported constraint syntax is reported as unknown rather than guessed.
    """
    manifest = load_manifest(root)
    paths = list_project_files(root)
    candidates = [p for p in paths if p.endswith('.py') or Path(p).name in {'requirements.txt', 'pyproject.toml'}]
    if len(candidates) > LIMIT_FILES:
        raise ContractError(f"compatibility scan exceeds {LIMIT_FILES} candidate files")
    findings: list[dict[str, Any]] = []
    declarations: list[dict[str, str]] = []
    total = 0
    for path in candidates:
        raw, digest = read_project_file(root, path)
        total += len(raw)
        if total > LIMIT_BYTES:
            raise ContractError("compatibility scan exceeds its 8 MiB input limit")
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError:
            findings.append({'kind': 'unreadable-source', 'path': path, 'digest': digest, 'severity': 'unknown'})
            continue
        if path.endswith('.py'):
            try:
                tree = ast.parse(text, filename=path)
            except SyntaxError as exc:
                findings.append({'kind': 'python-syntax-error', 'path': path, 'line': exc.lineno, 'severity': 'unknown'})
                continue
            for node in ast.walk(tree):
                modules = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ''] if isinstance(node, ast.ImportFrom) and node.level == 0 else []
                for module in modules:
                    if any(module == legacy or module.startswith(legacy + '.') for legacy in LEGACY_MODULES):
                        findings.append({'kind': 'legacy-sdk-import', 'path': path, 'line': node.lineno,
                                         'module': module, 'severity': 'action-required', 'reference': DOCS,
                                         'remediation': 'Review the SDK v11 migration guide and replace this import with a supported v11 interface.'})
            continue
        if Path(path).name == 'requirements.txt':
            entries = [(line.strip(), index) for index, line in enumerate(text.splitlines(), 1) if line.strip() and not line.lstrip().startswith('#')]
        else:
            try:
                parsed = tomllib.loads(text)
                project = parsed.get('project', {})
                entries = [(value, None) for value in project.get('dependencies', []) if isinstance(value, str)]
                for values in project.get('optional-dependencies', {}).values():
                    if isinstance(values, list):
                        entries.extend((value, None) for value in values if isinstance(value, str))
            except (tomllib.TOMLDecodeError, AttributeError, TypeError):
                findings.append({'kind': 'dependency-file-unreadable', 'path': path, 'severity': 'unknown'})
                continue
        for entry, line in entries:
            if not re.match(r'^bittensor(?:\s|\[|[<>=!~;@]|$)', entry, re.IGNORECASE):
                continue
            declaration = {'path': path, 'requirement': entry}
            declarations.append(declaration)
            match = re.fullmatch(r'bittensor\s*==\s*([0-9]+\.[0-9]+\.[0-9]+)', entry, re.IGNORECASE)
            if not match:
                findings.append({'kind': 'sdk-constraint-unresolved', 'path': path, 'line': line, 'severity': 'unknown',
                                 'requirement': entry, 'reference': DOCS,
                                 'remediation': f'Review this constraint against the tested SDK {SDK_PIN}; resolve it in your own environment.'})
            elif match.group(1) != SDK_PIN:
                findings.append({'kind': 'sdk-pin-mismatch', 'path': path, 'line': line, 'severity': 'action-required',
                                 'requirement': entry, 'tested_sdk': SDK_PIN, 'reference': DOCS,
                                 'remediation': 'Review SDK migration and resolve the pin before running an integration.'})
    exact_pins = {m.group(1) for d in declarations if (m := re.fullmatch(r'bittensor\s*==\s*([0-9]+\.[0-9]+\.[0-9]+)', d['requirement'], re.IGNORECASE))}
    if len(exact_pins) > 1:
        findings.append({'kind': 'distinct-exact-pins', 'severity': 'unknown', 'pins': sorted(exact_pins),
                         'reference': DOCS, 'remediation': 'Check whether these declarations are installed together; separate dependency groups may be valid.'})
    for path in sorted({item['path'] for item in declarations if Path(item['path']).name == 'requirements.txt'}):
        pins = {m.group(1) for item in declarations if item['path'] == path
                if (m := re.fullmatch(r'bittensor\s*==\s*([0-9]+\.[0-9]+\.[0-9]+)', item['requirement'], re.IGNORECASE))}
        if len(pins) > 1:
            findings.append({'kind': 'conflicting-exact-pins', 'path': path, 'severity': 'action-required',
                             'pins': sorted(pins), 'reference': DOCS,
                             'remediation': 'Reconcile the incompatible exact SDK pins in this requirements file.'})
    if not declarations:
        findings.append({'kind': 'sdk-pin-not-found', 'severity': 'unknown', 'reference': DOCS,
                         'remediation': f'No supported SDK declaration was found; review the tested version {SDK_PIN}.'})
    return {'schema': 'fettle-compatibility-v1', 'project_id': manifest.project_id, 'tested_sdk': SDK_PIN,
            'status': 'findings' if findings else 'no-findings-in-supported-rules', 'findings': findings,
            'files_inspected': len(candidates), 'bytes_inspected': total, 'execution_performed': False,
            'changes_made': False, 'limitations': ['Static rules do not resolve dependencies, inspect lockfiles or evaluate environment markers.', 'Absence of findings is not proof of compatibility.']}
