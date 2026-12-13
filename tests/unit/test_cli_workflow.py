from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class CliWorkflowTests(unittest.TestCase):
    def call(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "fettle.cli", *arguments],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def test_cli_project_editor_draft_and_portable_export(self) -> None:
        with tempfile.TemporaryDirectory() as parent:
            root = Path(parent) / "real-project"
            created = self.call("init", str(root), "--name", "CLI Project", "--id", "cli_project")
            self.assertEqual(created.returncode, 0, created.stderr)
            listing = self.call("project", "list", parent, "--json")
            self.assertEqual(json.loads(listing.stdout)[0]["manifest"]["project_id"], "cli_project")

            write = self.call("file", "write", "src/example.txt", "--project", str(root), "--content", "first", "--create", "--json")
            self.assertEqual(write.returncode, 0, write.stderr)
            initial = json.loads(write.stdout)
            update = self.call("file", "write", "src/example.txt", "--project", str(root), "--content", "saved", "--if-match", initial["digest"], "--json")
            self.assertEqual(update.returncode, 0, update.stderr)
            stale = self.call("file", "write", "src/example.txt", "--project", str(root), "--content", "lost", "--if-match", initial["digest"])
            self.assertEqual(stale.returncode, 2)
            self.assertIn("changed since it was read", stale.stderr)

            draft = self.call("file", "draft", "save", "src/example.txt", "--project", str(root), "--content", "recovered")
            self.assertEqual(draft.returncode, 0, draft.stderr)
            recovery = self.call("file", "draft", "recover", "src/example.txt", "--project", str(root))
            self.assertEqual(recovery.returncode, 0, recovery.stderr)
            read = self.call("file", "read", "src/example.txt", "--project", str(root), "--json")
            self.assertEqual(json.loads(read.stdout)["content"], "recovered")

            renamed = self.call("file", "rename", "src/example.txt", "src/final.txt", "--project", str(root), "--if-match", json.loads(read.stdout)["digest"], "--json")
            self.assertEqual(renamed.returncode, 0, renamed.stderr)
            archive = Path(parent) / "project.zip"
            exported = self.call("project", "export", str(root), "--output", str(archive), "--json")
            self.assertEqual(exported.returncode, 0, exported.stderr)
            self.assertTrue(archive.is_file())


if __name__ == "__main__":
    unittest.main()
