from __future__ import annotations

import os
import resource
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from fettle.core.contracts import ContractError, sha256_digest
from fettle.sandbox import (
    MAX_OUTPUT_BYTES,
    MAX_TEST_PROCESSES,
    _process_limit_ceiling,
    _process_limit_for_current_environment,
    run_project_tests,
)
from fettle.workspace import (
    discover_projects,
    export_project,
    import_project,
    initialize_project,
    list_project_files,
    read_project_file,
    recover_draft,
    rename_project_file,
    save_draft,
    search_project,
    write_project_file,
)


class WorkspaceTests(unittest.TestCase):
    def test_sandbox_process_cap_reserves_headroom_for_shared_uid_tasks(self) -> None:
        self.assertEqual(_process_limit_ceiling(300, 1000), 300 + MAX_TEST_PROCESSES)
        self.assertEqual(_process_limit_ceiling(300, 350), 350)

    def test_nested_sandbox_reuses_the_parent_process_cap(self) -> None:
        _, hard_limit = resource.getrlimit(resource.RLIMIT_NPROC)
        with patch.dict(os.environ, {"FETTLE_SANDBOX_NPROC_LIMIT": "300"}):
            self.assertEqual(_process_limit_for_current_environment(), min(300, hard_limit))

    def create_project(self, parent: str, name: str = "demo") -> Path:
        root = Path(parent) / name
        initialize_project(root, project_id=name, name=name)
        return root

    def test_project_init_discovery_and_file_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as parent:
            root = self.create_project(parent)
            self.assertEqual(discover_projects(Path(parent))[0]["manifest"]["project_id"], "demo")
            created = write_project_file(root, "src/main.py", b"value = 'first'\n", create_new=True)
            self.assertTrue(created.created)
            payload, digest = read_project_file(root, "src/main.py")
            self.assertEqual(payload, b"value = 'first'\n")
            changed = write_project_file(root, "src/main.py", b"value = 'second'\n", expected_digest=digest)
            self.assertEqual(changed.old_digest, digest)
            self.assertEqual(read_project_file(root, "src/main.py")[1], changed.digest)
            with self.assertRaisesRegex(ContractError, "changed since it was read"):
                write_project_file(root, "src/main.py", b"stale", expected_digest=digest)
            self.assertIn("src/main.py", list_project_files(root))
            self.assertEqual(search_project(root, "SECOND")[0]["path"], "src/main.py")

    def test_symlink_write_and_rename_collision_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as parent, tempfile.TemporaryDirectory() as outside_name:
            root = self.create_project(parent)
            outside = Path(outside_name) / "secret.txt"
            outside.write_text("secret", encoding="utf-8")
            (root / "linked.txt").symlink_to(outside)
            with self.assertRaises(ContractError):
                write_project_file(root, "linked.txt", b"overwrite", expected_digest=sha256_digest(b"secret"))
            one = write_project_file(root, "one.txt", b"one", create_new=True)
            write_project_file(root, "two.txt", b"two", create_new=True)
            with self.assertRaisesRegex(ContractError, "destination already exists"):
                rename_project_file(root, "one.txt", "two.txt", one.digest)
            self.assertEqual(outside.read_text(encoding="utf-8"), "secret")

    def test_draft_recovery_preserves_concurrent_edits(self) -> None:
        with tempfile.TemporaryDirectory() as parent:
            root = self.create_project(parent)
            original = write_project_file(root, "src/task.txt", b"saved", create_new=True)
            saved = save_draft(root, "src/task.txt", b"unsaved draft")
            self.assertEqual(saved["base_digest"], original.digest)
            recovered = recover_draft(root, "src/task.txt")
            self.assertEqual(read_project_file(root, "src/task.txt")[0], b"unsaved draft")
            self.assertEqual(recovered.digest, sha256_digest(b"unsaved draft"))
            save_draft(root, "src/task.txt", b"stale draft")
            current = read_project_file(root, "src/task.txt")
            write_project_file(root, "src/task.txt", b"other writer", expected_digest=current[1])
            with self.assertRaisesRegex(ContractError, "current file has not changed|conflicts with the current file"):
                recover_draft(root, "src/task.txt")
            self.assertEqual(read_project_file(root, "src/task.txt")[0], b"other writer")

    def test_import_and_export_skip_local_secrets_without_running_source(self) -> None:
        with tempfile.TemporaryDirectory() as parent:
            source = Path(parent) / "external-repo"
            source.mkdir()
            (source / "README.md").write_text("review only", encoding="utf-8")
            (source / "LICENSE").write_text("MIT", encoding="utf-8")
            (source / "pyproject.toml").write_text("[project]\nname='external'\n", encoding="utf-8")
            (source / ".env").write_text("TOKEN=must-not-copy", encoding="utf-8")
            (source / "credentials.json").write_text('{"token":"fixture-only-marker"}', encoding="utf-8")
            (source / ".runtime").mkdir()
            (source / ".runtime" / "wallet.json").write_text("dev key material must not copy", encoding="utf-8")
            (source / "attack.py").write_text("from pathlib import Path\nPath('executed').touch()\n", encoding="utf-8")
            (source / ".git").mkdir()
            (source / ".git" / "config").write_text("not copied", encoding="utf-8")
            destination = Path(parent) / "managed-project"
            result = import_project(source, destination)
            self.assertFalse((destination / "executed").exists())
            self.assertFalse((destination / ".env").exists())
            self.assertFalse((destination / "credentials.json").exists())
            self.assertFalse((destination / ".runtime").exists())
            self.assertFalse((destination / ".git").exists())
            self.assertEqual(result["project"]["manifest"]["kind"], "component")
            self.assertEqual(result["report"]["execution_performed"], False)
            self.assertIn("LICENSE", result["report"]["license_files"])
            self.assertIn("pyproject.toml", result["report"]["dependency_files"])
            output = Path(parent) / "export.zip"
            archive_result = export_project(destination, output)
            self.assertEqual(archive_result["file_count"], 5)
            with ZipFile(output) as archive:
                names = set(archive.namelist())
                self.assertNotIn(".env", names)
                self.assertNotIn(".fettle/import-report.json", names)
                self.assertIn("fettle-export.json", names)
                self.assertIn("LICENSE", names)

    def test_test_runner_requires_consent_and_sandbox_blocks_host_loopback(self) -> None:
        with tempfile.TemporaryDirectory() as parent:
            root = self.create_project(parent)
            (root / ".env").write_text("OPENAI_API_KEY=fixture-only-marker", encoding="utf-8")
            (root / ".runtime").mkdir()
            (root / ".runtime" / "wallet.json").write_text("local test key fixture", encoding="utf-8")
            tests = root / "tests"
            (tests / "test_isolation.py").write_text(
                "import os\nimport socket\nimport unittest\nfrom pathlib import Path\n"
                "class Isolation(unittest.TestCase):\n"
                " def test_host_loopback_is_not_reachable(self):\n"
                "  with socket.socket() as sock:\n"
                "   sock.settimeout(0.2)\n"
                "   with self.assertRaises(OSError): sock.connect(('127.0.0.1', 9944))\n"
                " def test_project_secrets_and_host_environment_are_not_mounted(self):\n"
                "  self.assertFalse(Path('/workspace/.env').exists())\n"
                "  self.assertFalse(Path('/workspace/.runtime').exists())\n"
                "  with self.assertRaises(OSError): Path('/fettle-project/fettle.project.json').write_text('overwrite')\n"
                "  self.assertNotIn('OPENAI_API_KEY', os.environ)\n"
                "  self.assertTrue(all(p == '/fettle-base' or p.startswith('/fettle-base/') for p in os.environ.get('LD_LIBRARY_PATH', '').split(':') if p))\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ContractError, "review the files"):
                run_project_tests(root)
            try:
                result = run_project_tests(root, allow_project_code=True)
            except ContractError as exc:
                if "bubblewrap" in str(exc):
                    self.skipTest(str(exc))
                raise
            self.assertEqual(result.status, "passed", result.output)
            self.assertIn("test_host_loopback_is_not_reachable", result.output)
            self.assertIn("test_project_secrets_and_host_environment_are_not_mounted", result.output)
            self.assertIn("networkless", result.sandbox)

    def test_test_runner_kills_a_timed_out_process(self) -> None:
        with tempfile.TemporaryDirectory() as parent:
            root = self.create_project(parent)
            (root / "tests" / "test_timeout.py").write_text(
                "import unittest\n"
                "class TimeoutCase(unittest.TestCase):\n"
                " def test_spin(self):\n"
                "  while True: pass\n",
                encoding="utf-8",
            )
            try:
                result = run_project_tests(root, timeout_seconds=1, allow_project_code=True)
            except ContractError as exc:
                if "bubblewrap" in str(exc):
                    self.skipTest(str(exc))
                raise
            self.assertEqual(result.status, "timeout", result.output)
            self.assertIsNone(result.exit_code)
            self.assertLess(result.duration_seconds, 5)

    def test_test_runner_caps_output_without_oversized_capture(self) -> None:
        with tempfile.TemporaryDirectory() as parent:
            root = self.create_project(parent)
            (root / "tests" / "test_output.py").write_text(
                "import sys\nimport unittest\n"
                "class OutputCase(unittest.TestCase):\n"
                " def test_noisy_but_successful(self):\n"
                "  sys.stdout.write('x' * 300000)\n",
                encoding="utf-8",
            )
            try:
                result = run_project_tests(root, allow_project_code=True)
            except ContractError as exc:
                if "bubblewrap" in str(exc):
                    self.skipTest(str(exc))
                raise
            self.assertEqual(result.status, "passed", result.output)
            self.assertTrue(result.output_truncated)
            self.assertIn("[output truncated at 256 KiB]", result.output)
            self.assertLessEqual(len(result.output.encode("utf-8")), MAX_OUTPUT_BYTES + 128)


if __name__ == "__main__":
    unittest.main()
