"""Executable, offline Academy lessons using the shared project and evaluator."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fettle.core.contracts import ContractError, canonical_json, sha256_digest
from fettle.evaluation import evaluate_exact_json, parse_json
from fettle.starters import evaluate_starter
from fettle.workspace import load_manifest, read_project_file

LESSONS: dict[str, dict[str, Any]] = {
    "first-transform": {
        "id": "first-transform", "title": "Evaluate a CPU starter", "roles": ["beginner", "miner", "validator"],
        "prerequisites": ["A local Fettle project created with fettle init"],
        "explanation": "A miner returns a response; a validator compares it with a transparent policy. This lesson runs a local CPU function and makes no chain transaction.",
        "task": "Create academy/first-transform.json in your project with an input object containing text and an expected object containing the uppercase text. Run the lesson check.",
        "example": {"input": {"text": "hello fettle"}, "expected": {"text": "HELLO FETTLE"}},
        "glossary": {"miner": "A participant that serves work.", "validator": "A participant that evaluates responses.", "localnet": "A separate local chain using development identities."},
        "completion": "The real transform starter returns the supplied expected JSON under exact-json-match-v1.",
        "troubleshooting": "Use UTF-8 JSON with exactly input and expected fields; input must contain text.",
        "next": "Inspect the starter with fettle starter evaluate transform --help.",
        "reference": "https://www.bittensor.com/docs/guides/local-development",
        "mode": "local-cpu", "cost": "none", "network_write": False,
    }
}


def list_lessons() -> list[dict[str, Any]]:
    return [{"id": item["id"], "title": item["title"], "roles": list(item["roles"]), "mode": item["mode"]} for item in LESSONS.values()]


def lesson_details(lesson_id: str) -> dict[str, Any]:
    if lesson_id not in LESSONS:
        raise ContractError("unknown Academy lesson")
    # Return a copy so callers cannot modify the catalog.
    return json.loads(json.dumps(LESSONS[lesson_id]))


def check_lesson(root: Path, lesson_id: str) -> dict[str, Any]:
    lesson = lesson_details(lesson_id)
    manifest = load_manifest(root)
    relative = "academy/first-transform.json"
    try:
        raw, source_digest = read_project_file(root, relative)
        payload = parse_json(raw)
    except (OSError, UnicodeError, ContractError) as exc:
        raise ContractError(f"lesson input could not be read: {lesson['troubleshooting']}") from exc
    if not isinstance(payload, dict) or set(payload) != {"input", "expected"}:
        raise ContractError("lesson input must have exactly input and expected fields")
    try:
        actual = evaluate_starter("transform", payload["input"])
        evaluation = evaluate_exact_json(payload["expected"], actual)
    except (ValueError, TypeError) as exc:
        raise ContractError(f"lesson input is invalid: {exc}") from exc
    evidence = {
        "schema": "fettle-academy-check-v1", "lesson_id": lesson_id, "project_id": manifest.project_id,
        "source_path": relative, "source_digest": source_digest, "actual": actual,
        "evaluation": evaluation, "status": "passed" if evaluation["matched"] else "failed",
        "mode": "local-cpu", "network_write": False, "cost": "none",
    }
    evidence["evidence_digest"] = sha256_digest(canonical_json(evidence))
    return evidence
