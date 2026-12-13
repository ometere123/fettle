"""A bounded executable designer with digest-reviewed, conflict-safe generation.

The supported preset is a CPU text transform. Generation is deterministic and
never runs generated code. Existing user files are protected by recorded content
digests and per-file compare-and-swap writes.
"""
from __future__ import annotations

import difflib
import json
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

from fettle.core.contracts import ContractError, ProjectManifest, canonical_json, sha256_digest
from fettle.evaluation import parse_json
from fettle.workspace import read_project_file, write_project_file

GENERATOR = "fettle-foundry-transform-v1"
LOCK_PATH = "foundry/generated.lock.json"
TASK_PATH = "foundry/task.schema.json"
RESPONSE_PATH = "foundry/response.schema.json"
OUTPUT_PATHS = (
    "foundry/spec.json", TASK_PATH, RESPONSE_PATH,
    "src/foundry_reference.py", "tests/test_foundry_reference.py",
    "docs/foundry-generated.md",
)
_FIELD = re.compile(r"[a-z][a-z0-9_]{0,31}\Z")
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")


def _validate_spec(spec: object) -> dict[str, Any]:
    if not isinstance(spec, dict) or set(spec) != {"version", "task", "scoring"}:
        raise ContractError("Foundry spec needs exactly version, task and scoring")
    if type(spec["version"]) is not int or spec["version"] != 1:
        raise ContractError("Foundry spec version must be 1")
    task, scoring = spec["task"], spec["scoring"]
    if not isinstance(task, dict) or set(task) != {"field", "max_length"}:
        raise ContractError("task needs exactly field and max_length")
    if not isinstance(task["field"], str) or not _FIELD.fullmatch(task["field"]):
        raise ContractError("task field must start with a lowercase letter and use at most 32 lowercase letters, digits or underscores")
    if type(task["max_length"]) is not int or not 1 <= task["max_length"] <= 4096:
        raise ContractError("task max_length must be an integer from 1 to 4096")
    if not isinstance(scoring, dict) or set(scoring) != {"policy"} or scoring["policy"] not in ("exact", "casefold"):
        raise ContractError("scoring policy must be exact or casefold")
    return {"version": 1, "task": {"field": task["field"], "max_length": task["max_length"]},
            "scoring": {"policy": scoring["policy"]}}


def _json_file(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _render(spec: dict[str, Any]) -> dict[str, bytes]:
    field, maximum, policy = spec["task"]["field"], spec["task"]["max_length"], spec["scoring"]["policy"]
    task_schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object",
                   "properties": {field: {"type": "string", "maxLength": maximum}},
                   "required": [field], "additionalProperties": False}
    response_schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object",
                       "properties": {field: {"type": "string"}}, "required": [field], "additionalProperties": False}
    source = f'''"""Generated CPU reference: {GENERATOR}; edit the Foundry specification to regenerate."""
FIELD = {field!r}
MAX_LENGTH = {maximum}
SCORING_POLICY = {policy!r}


def _valid(value):
    return isinstance(value, dict) and set(value) == {{FIELD}} and isinstance(value[FIELD], str)


def solve(task):
    """Uppercase a valid task. No network, wallet, or AI provider is used."""
    if not _valid(task) or len(task[FIELD]) > MAX_LENGTH:
        raise ValueError("task must contain only the configured text field within its length limit")
    return {{FIELD: task[FIELD].upper()}}


def score(expected, actual):
    """Score two response objects under the configured deterministic rule."""
    if not _valid(expected) or not _valid(actual):
        return 0
    left, right = expected[FIELD], actual[FIELD]
    if SCORING_POLICY == "casefold":
        left, right = left.casefold(), right.casefold()
    return int(left == right)
'''
    tests = f'''"""Generated behavioral checks for {GENERATOR}."""
import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.foundry_reference import FIELD, MAX_LENGTH, SCORING_POLICY, score, solve


class FoundryReferenceTests(unittest.TestCase):
    def test_transform(self):
        self.assertEqual(solve({{FIELD: "a"}}), {{FIELD: "A"}})

    def test_invalid_task(self):
        for task in ({{}}, {{FIELD: 5}}, {{FIELD: "x" * (MAX_LENGTH + 1)}}, {{FIELD: "a", "extra": 1}}):
            with self.subTest(task=task), self.assertRaises(ValueError):
                solve(task)

    def test_scoring_policy_and_invalid_response(self):
        self.assertEqual(score({{FIELD: "HELLO"}}, {{FIELD: "HELLO"}}), 1)
        self.assertEqual(score({{FIELD: "HELLO"}}, {{FIELD: "hello"}}), int(SCORING_POLICY == "casefold"))
        self.assertEqual(score({{FIELD: "HELLO"}}, {{FIELD: 1}}), 0)
'''
    # The response length is deliberately not bounded by the input maximum:
    # Unicode uppercase can expand a string, e.g. ß -> SS.
    doc = f'''# Generated text transform

Generated by `{GENERATOR}` from `foundry/spec.json`. The reference accepts an
object with exactly the `{field}` string field, at most {maximum} characters,
and returns its Unicode uppercase string under the same field. The response
schema has no maximum length because Unicode uppercasing can expand text.

The `{policy}` scoring rule compares the expected and actual response fields
{'exactly' if policy == 'exact' else 'after Unicode case folding'}; malformed response objects score zero.
This is a deterministic local CPU example, not a chain participant or a native
service. Review all changes and adapt the example to your actual commodity.

Run `python -m unittest discover -s tests -v` after reviewing the generated code.
'''
    return {"foundry/spec.json": _json_file(spec), TASK_PATH: _json_file(task_schema),
            RESPONSE_PATH: _json_file(response_schema), "src/foundry_reference.py": source.encode(),
            "tests/test_foundry_reference.py": tests.encode(), "docs/foundry-generated.md": doc.encode()}


def _optional_file(root: Path, path: str) -> tuple[bytes, str] | None:
    try:
        return read_project_file(root, path)
    except ContractError as exc:
        # The shared descriptor-based reader retains the underlying OSError.
        # Symlinks, permissions and all other failures are errors, not absence.
        if isinstance(exc.__cause__, FileNotFoundError):
            return None
        raise


def _prepare(root: Path, raw_spec: object) -> tuple[dict[str, Any], dict[str, bytes]]:
    root = root.expanduser().resolve(strict=True)
    manifest_raw, manifest_digest = read_project_file(root, "fettle.project.json")
    manifest = ProjectManifest.from_dict(parse_json(manifest_raw))
    spec = _validate_spec(raw_spec)
    outputs = _render(spec)
    old_lock = _optional_file(root, LOCK_PATH)
    owned: dict[str, str] = {}
    if old_lock is not None:
        lock = parse_json(old_lock[0])
        if (not isinstance(lock, dict) or set(lock) != {"generator", "project_id", "files"}
                or lock["generator"] != GENERATOR or lock["project_id"] != manifest.project_id
                or not isinstance(lock["files"], dict) or set(lock["files"]) != set(OUTPUT_PATHS)
                or any(not isinstance(v, str) or not _DIGEST.fullmatch(v) for v in lock["files"].values())):
            raise ContractError("Foundry ownership lock is invalid; review it before regeneration")
        owned = lock["files"]
    conflicts: list[dict[str, str]] = []
    changes: list[dict[str, Any]] = []
    desired: dict[str, bytes] = {}
    for path in OUTPUT_PATHS:
        before = _optional_file(root, path)
        if before is not None and path not in owned:
            conflicts.append({"path": path, "reason": "existing file is not managed by Foundry"})
            continue
        if path in owned and (before is None or before[1] != owned[path]):
            conflicts.append({"path": path, "reason": "managed file was changed or removed since generation"})
            continue
        after = outputs[path]
        old = before[0] if before is not None else b""
        if before is None or before[1] != sha256_digest(after):
            changes.append({"path": path, "action": "create" if before is None else "update",
                            "before_digest": before[1] if before else None,
                            "after_digest": sha256_digest(after),
                            "diff": "".join(difflib.unified_diff(old.decode("utf-8").splitlines(keepends=True),
                                after.decode("utf-8").splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}"))})
            desired[path] = after
    if manifest.task_schema not in (None, TASK_PATH) or manifest.response_schema not in (None, RESPONSE_PATH):
        conflicts.append({"path": "fettle.project.json", "reason": "manifest points to a different task or response schema"})
    else:
        updated = replace(manifest, task_schema=TASK_PATH, response_schema=RESPONSE_PATH)
        if updated != manifest:
            before, before_digest = manifest_raw, manifest_digest
            after = _json_file(updated.to_dict())
            changes.append({"path": "fettle.project.json", "action": "update", "before_digest": before_digest,
                            "after_digest": sha256_digest(after),
                            "diff": "".join(difflib.unified_diff(before.decode("utf-8").splitlines(keepends=True),
                                after.decode("utf-8").splitlines(keepends=True), fromfile="a/fettle.project.json", tofile="b/fettle.project.json"))})
            desired["fettle.project.json"] = after
    lock_bytes = _json_file({"generator": GENERATOR, "project_id": manifest.project_id,
                             "files": {path: sha256_digest(outputs[path]) for path in OUTPUT_PATHS}})
    if old_lock is None or old_lock[1] != sha256_digest(lock_bytes):
        old = old_lock[0] if old_lock else b""
        changes.append({"path": LOCK_PATH, "action": "create" if old_lock is None else "update",
                        "before_digest": old_lock[1] if old_lock else None, "after_digest": sha256_digest(lock_bytes),
                        "diff": "".join(difflib.unified_diff(old.decode("utf-8").splitlines(keepends=True),
                            lock_bytes.decode("utf-8").splitlines(keepends=True), fromfile=f"a/{LOCK_PATH}", tofile=f"b/{LOCK_PATH}"))})
        desired[LOCK_PATH] = lock_bytes
    result: dict[str, Any] = {"schema": "fettle-foundry-plan-v1", "project_id": manifest.project_id,
                              "manifest_digest": manifest_digest,
                              "generator": GENERATOR, "spec": spec, "changes": changes, "conflicts": conflicts,
                              "status": "blocked" if conflicts else "ready", "code_executed": False}
    result["plan_digest"] = sha256_digest(canonical_json(result))
    return result, desired


def preview_foundry(root: Path, spec: object) -> dict[str, Any]:
    """Return exact diffs and conflicts without writing or executing project code."""
    return _prepare(root, spec)[0]


def apply_foundry(root: Path, spec: object, approved_digest: str) -> dict[str, Any]:
    """Recompute the review and write only unchanged, Foundry-managed files.

    Per-file writes are atomic and compare-and-swap protected. A concurrent
    conflict may leave earlier writes applied; the exception lists those paths.
    The ownership lock is written last so partial changes cannot be silently
    treated as a successful generation.
    """
    if not isinstance(approved_digest, str) or not _DIGEST.fullmatch(approved_digest):
        raise ContractError("provide the exact sha256 plan digest from the review")
    plan, desired = _prepare(root, spec)
    if plan["status"] != "ready":
        raise ContractError("Foundry generation is blocked by file conflicts; review the plan")
    if plan["plan_digest"] != approved_digest:
        raise ContractError("Foundry review changed; inspect and approve a fresh plan")
    applied: list[str] = []
    try:
        for change in plan["changes"]:
            path = change["path"]
            before = change["before_digest"]
            write_project_file(root, path, desired[path], expected_digest=before, create_new=before is None)
            applied.append(path)
    except (OSError, ContractError) as exc:
        paths = ", ".join(applied) if applied else "none"
        raise ContractError(f"Foundry stopped during generation; applied paths: {paths}. Reinspect the project before retrying.") from exc
    return {"status": "applied", "plan_digest": approved_digest, "project_id": plan["project_id"],
            "applied_paths": applied, "code_executed": False, "network_write": False}
