from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fettle.core.contracts import ContractError
from fettle.foundry import apply_foundry, preview_foundry
from fettle.sandbox import run_project_tests
from fettle.workspace import initialize_project, load_manifest


class FoundryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "project"
        initialize_project(self.root, project_id="foundry_demo", name="Foundry Demo")
        self.spec = {"version": 1, "task": {"field": "text", "max_length": 20}, "scoring": {"policy": "exact"}}

    def generate(self, spec: dict) -> dict:
        plan = preview_foundry(self.root, spec)
        self.assertEqual(plan["status"], "ready")
        return apply_foundry(self.root, spec, plan["plan_digest"])

    def test_preview_apply_and_regenerate_real_code_and_tests(self) -> None:
        custom = self.root / "src/custom.py"
        custom.write_text("custom = 42\n")
        before = sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*") if p.is_file())
        first = preview_foundry(self.root, self.spec)
        self.assertEqual(first["status"], "ready")
        self.assertIn('+FIELD = \'text\'', next(c["diff"] for c in first["changes"] if c["path"] == "src/foundry_reference.py"))
        self.assertEqual(before, sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*") if p.is_file()))
        result = apply_foundry(self.root, self.spec, first["plan_digest"])
        self.assertEqual(result["status"], "applied")
        self.assertFalse(result["code_executed"])
        self.assertEqual(load_manifest(self.root).task_schema, "foundry/task.schema.json")
        self.assertEqual(json.loads((self.root / "foundry/task.schema.json").read_text())["properties"]["text"]["maxLength"], 20)
        self.assertEqual(custom.read_text(), "custom = 42\n")
        try:
            run = run_project_tests(self.root, timeout_seconds=30, allow_project_code=True)
        except ContractError as exc:
            if "bubblewrap" in str(exc):
                self.skipTest(str(exc))
            raise
        self.assertEqual(run.status, "passed", run.output)
        self.assertIn("Ran 3 tests", run.output)
        changed = {"version": 1, "task": {"field": "message", "max_length": 50}, "scoring": {"policy": "casefold"}}
        second = preview_foundry(self.root, changed)
        self.assertEqual(second["status"], "ready")
        self.assertIn("casefold", next(c["diff"] for c in second["changes"] if c["path"] == "src/foundry_reference.py"))
        apply_foundry(self.root, changed, second["plan_digest"])
        self.assertEqual(custom.read_text(), "custom = 42\n")
        self.assertEqual(json.loads((self.root / "foundry/task.schema.json").read_text())["properties"]["message"]["maxLength"], 50)
        rerun = run_project_tests(self.root, timeout_seconds=30, allow_project_code=True)
        self.assertEqual(rerun.status, "passed", rerun.output)
        self.assertEqual(preview_foundry(self.root, changed)["changes"], [])

    def test_conflicts_and_stale_approval_never_overwrite_custom_changes(self) -> None:
        target = self.root / "src/foundry_reference.py"
        target.write_text("# custom code\n")
        plan = preview_foundry(self.root, self.spec)
        self.assertEqual(plan["status"], "blocked")
        with self.assertRaisesRegex(ContractError, "blocked by file conflicts"):
            apply_foundry(self.root, self.spec, plan["plan_digest"])
        self.assertEqual(target.read_text(), "# custom code\n")
        target.unlink()
        plan = preview_foundry(self.root, self.spec)
        target.write_text("# appeared after preview\n")
        with self.assertRaises(ContractError):
            apply_foundry(self.root, self.spec, plan["plan_digest"])
        self.assertEqual(target.read_text(), "# appeared after preview\n")
        target.unlink()
        self.generate(self.spec)
        target.write_text("# edited generated file\n")
        self.assertEqual(preview_foundry(self.root, self.spec)["status"], "blocked")
        self.assertEqual(target.read_text(), "# edited generated file\n")

    def test_manifest_edits_invalidate_review_and_foreign_schema_is_preserved(self) -> None:
        plan = preview_foundry(self.root, self.spec)
        manifest_path = self.root / "fettle.project.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["name"] = "Changed independently"
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ContractError, "review changed"):
            apply_foundry(self.root, self.spec, plan["plan_digest"])
        self.assertFalse((self.root / "src/foundry_reference.py").exists())
        manifest["task_schema"] = "schemas/custom.json"
        manifest_path.write_text(json.dumps(manifest))
        self.assertEqual(preview_foundry(self.root, self.spec)["status"], "blocked")
        self.assertEqual(json.loads(manifest_path.read_text())["task_schema"], "schemas/custom.json")

    def test_symlink_and_invalid_spec_are_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as external:
            (self.root / "foundry").symlink_to(external, target_is_directory=True)
            with self.assertRaises(ContractError):
                preview_foundry(self.root, self.spec)
            self.assertEqual(list(Path(external).iterdir()), [])
        bad = {"version": 1, "task": {"field": "x');__import__('os')", "max_length": 4}, "scoring": {"policy": "exact"}}
        with self.assertRaises(ContractError):
            preview_foundry(self.root, bad)

    def test_partial_write_failure_is_explicit_and_no_lock_is_written(self) -> None:
        plan = preview_foundry(self.root, self.spec)
        from fettle import foundry
        original = foundry.write_project_file
        calls = 0
        def fail_second(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise ContractError("injected concurrent conflict")
            return original(*args, **kwargs)
        with patch("fettle.foundry.write_project_file", side_effect=fail_second):
            with self.assertRaisesRegex(ContractError, "applied paths: foundry/spec.json"):
                apply_foundry(self.root, self.spec, plan["plan_digest"])
        self.assertFalse((self.root / "foundry/generated.lock.json").exists())
        self.assertEqual(preview_foundry(self.root, self.spec)["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
