from __future__ import annotations

import tempfile
import unittest
import json
from pathlib import Path
from unittest.mock import patch

from fettle.core.contracts import ContractError, sha256_digest
from fettle.experiments.local import capture, counterfactual, replay, replay_inputs, reproduce
from fettle.workspace import initialize_project


class LocalExperimentTests(unittest.TestCase):
    def test_real_run_reproduction_counterfactual_and_recorded_replay(self) -> None:
        with tempfile.TemporaryDirectory() as parent:
            base = Path(parent)
            root = base / "source"
            initialize_project(root, project_id="experiment_test", name="Experiment")
            test_path = root / "tests/test_sample.py"
            original = b"import unittest\nclass Sample(unittest.TestCase):\n def test_value(self): self.assertEqual(2 + 2, 4)\n"
            test_path.write_bytes(original)
            (root / ".env").write_text("SECRET=example-should-not-be-copied")
            first = capture(root, base / "capture", allow_project_code=True, timeout_seconds=20)
            self.assertEqual(first["result"]["status"], "passed")
            evidence_manifest = json.loads((base / "capture/evidence/manifest.json").read_text())
            self.assertFalse(evidence_manifest["release_qualification"])
            checks = json.loads((base / "capture/evidence/checks.json").read_text())
            self.assertFalse(checks[0]["required"])
            self.assertFalse((base / "capture/project/.env").exists())
            view = replay(base / "capture")
            self.assertFalse(view["execution_performed"])
            self.assertEqual(view["mode"], "recorded-result-replay")
            rerun_inputs = replay_inputs(base / "capture", base / "input-replay", allow_project_code=True,
                                       timeout_seconds=20)
            self.assertTrue(rerun_inputs["execution_performed"])
            self.assertTrue(rerun_inputs["runtime_matches_capture"])
            self.assertEqual(rerun_inputs["record"]["result"]["status"], "passed")
            self.assertEqual(rerun_inputs["record"]["kind"], "input-replay")
            rerun = reproduce(base / "capture", base / "reproduce", allow_project_code=True, timeout_seconds=20)
            self.assertTrue(rerun["comparison"]["status_matches"])
            self.assertTrue(rerun["comparison"]["exit_code_matches"])
            changed = original.replace(b"2 + 2, 4", b"2 + 2, 5")
            candidate = counterfactual(base / "capture", base / "candidate", path="tests/test_sample.py",
                content=changed, expected_digest=sha256_digest(original), allow_project_code=True, timeout_seconds=20)
            self.assertEqual(candidate["comparison"]["baseline_status"], "passed")
            self.assertEqual(candidate["comparison"]["candidate_status"], "failed")
            self.assertEqual(test_path.read_bytes(), original)
            self.assertEqual((base / "capture/project/tests/test_sample.py").read_bytes(), original)
            self.assertNotEqual(first["snapshot_digest"], candidate["record"]["snapshot_digest"])
            self.assertFalse(candidate["comparison"]["timing_comparable_as_benchmark"])
            (base / "capture/project/tests/test_sample.py").write_bytes(changed)
            with self.assertRaisesRegex(ContractError, "snapshot"):
                replay(base / "capture")

    def test_consent_and_digest_guard_fail_before_execution(self) -> None:
        with tempfile.TemporaryDirectory() as parent:
            base = Path(parent)
            root = base / "source"
            initialize_project(root, project_id="experiment_test", name="Experiment")
            original = b"import unittest\nclass T(unittest.TestCase):\n def test_ok(self): self.assertTrue(True)\n"
            (root / "tests/test_ok.py").write_bytes(original)
            with self.assertRaisesRegex(ContractError, "consent"):
                capture(root, base / "denied", allow_project_code=False)
            self.assertFalse((base / "denied").exists())
            capture(root, base / "capture", allow_project_code=True, timeout_seconds=20)
            with self.assertRaisesRegex(ContractError, "consent"):
                replay_inputs(base / "capture", base / "denied", allow_project_code=False)
            self.assertFalse((base / "denied").exists())
            with self.assertRaisesRegex(ContractError, "reviewed digest"):
                counterfactual(base / "capture", base / "denied", path="tests/test_ok.py", content=b"changed",
                    expected_digest="sha256:" + "0" * 64, allow_project_code=True, timeout_seconds=20)
            self.assertFalse((base / "denied").exists())
            with self.assertRaisesRegex(ContractError, "network or project identity"):
                counterfactual(base / "capture", base / "denied", path="fettle.project.json", content=b"{}",
                    expected_digest="sha256:" + "0" * 64, allow_project_code=True)
            with self.assertRaisesRegex(ContractError, "outside the source"):
                reproduce(base / "capture", base / "capture", allow_project_code=True, timeout_seconds=20)
            with self.assertRaisesRegex(ContractError, "timeout differs"):
                reproduce(base / "capture", base / "other", allow_project_code=True, timeout_seconds=21)
            self.assertFalse((base / "other").exists())
            with patch("fettle.experiments.local._runtime", return_value={"python": "different"}):
                with self.assertRaisesRegex(ContractError, "runtime differs"):
                    reproduce(base / "capture", base / "other", allow_project_code=True, timeout_seconds=20)
            self.assertFalse((base / "other").exists())
            (base / "capture/evidence/artifacts/run.json").write_text("{}")
            with self.assertRaisesRegex(ContractError, "integrity"):
                replay(base / "capture")
