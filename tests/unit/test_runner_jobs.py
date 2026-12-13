from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from fettle.workspace import initialize_project


class RunnerJobTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "project"
        initialize_project(self.root, project_id="runner_test", name="Runner test")
        self.state = self.base / "state"
        self.env = {**os.environ, "FETTLE_RUNNER_STATE": str(self.state)}

    def cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-m", "fettle.cli", "runner", *args], env=self.env,
                              capture_output=True, text=True, timeout=20, check=False)

    def wait_status(self, job: str, statuses: set[str], timeout: float = 20) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            result = self.cli("status", job, "--json")
            self.assertEqual(result.returncode, 0, result.stderr)
            state = json.loads(result.stdout)
            if state["status"] in statuses:
                return state
            time.sleep(0.1)
        self.fail(f"job did not reach {statuses}: {state}")

    def test_job_persists_result_after_cli_exits(self) -> None:
        (self.root / "tests" / "test_example.py").write_text("import unittest\nclass Example(unittest.TestCase):\n def test_ok(self): self.assertEqual(2 + 2, 4)\n")
        denied = self.cli("start", "--project", str(self.root), "--json")
        self.assertEqual(denied.returncode, 2)
        started = self.cli("start", "--project", str(self.root), "--allow-project-code", "--json")
        self.assertEqual(started.returncode, 0, started.stderr)
        job = json.loads(started.stdout)["id"]
        state = self.wait_status(job, {"passed", "failed", "blocked", "interrupted"})
        self.assertEqual(state["status"], "passed", state)
        self.assertIn("test_ok", state["result"]["output"])
        self.assertEqual(state["result"]["sandbox"].split(":")[0], "bubblewrap")
        logs = self.cli("logs", job)
        self.assertIn("test_ok", logs.stdout)

    def test_cancel_is_persistent_and_terminates_the_sandbox(self) -> None:
        (self.root / "tests" / "test_wait.py").write_text("import time, unittest\nclass Example(unittest.TestCase):\n def test_wait(self): time.sleep(30)\n")
        started = self.cli("start", "--project", str(self.root), "--allow-project-code", "--timeout", "60", "--json")
        self.assertEqual(started.returncode, 0, started.stderr)
        job = json.loads(started.stdout)["id"]
        self.wait_status(job, {"running"})
        response = self.cli("cancel", job, "--json")
        self.assertEqual(response.returncode, 0, response.stderr)
        state = self.wait_status(job, {"cancelled", "blocked", "interrupted"})
        self.assertEqual(state["status"], "cancelled", state)
        self.assertTrue(state["cancel_requested"])

    def test_unknown_and_malformed_ids_are_rejected(self) -> None:
        for job in ("../bad", "f" * 32):
            self.assertEqual(self.cli("status", job).returncode, 2)

    def test_interrupted_job_requires_explicit_new_consent_to_recover(self) -> None:
        (self.root / "tests" / "test_wait.py").write_text("import time, unittest\nclass Example(unittest.TestCase):\n def test_wait(self): time.sleep(30)\n")
        started = self.cli("start", "--project", str(self.root), "--allow-project-code", "--timeout", "60", "--json")
        self.assertEqual(started.returncode, 0, started.stderr)
        job = json.loads(started.stdout)["id"]
        running = self.wait_status(job, {"running"})
        os.kill(running["worker_pid"], signal.SIGKILL)
        self.wait_status(job, {"interrupted"})
        denied = self.cli("recover", job, "--json")
        self.assertEqual(denied.returncode, 2)
        recovered = self.cli("recover", job, "--allow-project-code", "--json")
        self.assertEqual(recovered.returncode, 0, recovered.stderr)
        new_job = json.loads(recovered.stdout)
        self.assertEqual(new_job["recovered_from"], job)
        self.assertNotEqual(new_job["id"], job)
        self.assertEqual(self.cli("cancel", new_job["id"]).returncode, 0)
        self.wait_status(new_job["id"], {"cancelled"})
