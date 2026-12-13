from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from fettle.academy import check_lesson, lesson_details
from fettle.core.contracts import ContractError
from fettle.workspace import initialize_project


class AcademyTests(unittest.TestCase):
    def test_exercise_runs_real_starter_and_detects_wrong_prediction(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            initialize_project(root, project_id="academy_test", name="Academy")
            (root / "academy").mkdir()
            path = root / "academy/first-transform.json"
            path.write_text(json.dumps({"input": {"text": "hello"}, "expected": {"text": "wrong"}}))
            failed = check_lesson(root, "first-transform")
            self.assertEqual(failed["status"], "failed")
            self.assertEqual(failed["actual"], {"text": "HELLO"})
            path.write_text(json.dumps({"input": {"text": "hello"}, "expected": {"text": "HELLO"}}))
            passed = check_lesson(root, "first-transform")
            self.assertEqual(passed["status"], "passed")
            self.assertNotEqual(failed["source_digest"], passed["source_digest"])
            self.assertFalse(passed["network_write"])

    def test_unknown_lesson_and_malformed_exercise_fail_closed(self) -> None:
        with self.assertRaises(ContractError):
            lesson_details("unknown")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            initialize_project(root, project_id="academy_test", name="Academy")
            (root / "academy").mkdir()
            (root / "academy/first-transform.json").write_text('{"input": {}}')
            with self.assertRaises(ContractError):
                check_lesson(root, "first-transform")
