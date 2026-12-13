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

    def test_relay_generate_creates_local_consumer_and_refuses_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as parent:
            destination = Path(parent) / "consumer"
            result = self.call("relay", "generate", "--destination", str(destination), "--json")
            self.assertEqual(result.returncode, 0, result.stderr)
            generated = json.loads(result.stdout)
            self.assertFalse(generated["credentials_created"])
            self.assertFalse(generated["native_discovery"])
            self.assertTrue((destination / "app.py").is_file())
            self.assertEqual(self.call("relay", "generate", "--destination", str(destination)).returncode, 2)

    def test_evaluation_and_weight_planning_cli_do_not_submit(self) -> None:
        evaluated = self.call(
            "evaluate", "compare", "--json",
            "--input", '{"expected":{"result":"ok"},"actual":{"result":"ok"}}',
        )
        self.assertEqual(evaluated.returncode, 0, evaluated.stderr)
        self.assertEqual(json.loads(evaluated.stdout)["score"], "1")

        planned = self.call(
            "weights", "plan", "--json",
            "--input", '{"scores":{"0":"1","1":"0.5","2":"0.5"},"max_weight":"0.4"}',
        )
        self.assertEqual(planned.returncode, 0, planned.stderr)
        plan = json.loads(planned.stdout)
        self.assertEqual(plan["dispatch"], "not-submitted")
        self.assertEqual([row["weight"] for row in plan["weights"]], [
            "0.400000000000000000", "0.300000000000000000", "0.300000000000000000",
        ])

        invalid = self.call("weights", "plan", "--input", '{"scores":{"0":"1"},"max_weight":"1","network":"mainnet"}')
        self.assertEqual(invalid.returncode, 2)
        self.assertIn("only scores and max_weight", invalid.stderr)

    def test_chain_weight_plan_requires_a_bound_project_identity(self) -> None:
        with tempfile.TemporaryDirectory() as parent:
            root = Path(parent) / "unbound"
            created = self.call("init", str(root), "--name", "Unbound", "--id", "unbound_local")
            self.assertEqual(created.returncode, 0, created.stderr)
            result = self.call(
                "weights", "chain-plan", "--project", str(root), "--netuid", "2",
                "--input", '{"scores":{"1":"1"}}',
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("bind this local project", result.stderr)

    def test_local_weight_dispatch_fails_closed_before_chain_binding(self) -> None:
        with tempfile.TemporaryDirectory() as parent:
            root = Path(parent) / "unbound"
            created = self.call("init", str(root), "--name", "Unbound", "--id", "unbound_local")
            self.assertEqual(created.returncode, 0, created.stderr)
            result = self.call(
                "weights", "apply-local", "--project", str(root), "--netuid", "2",
                "--input", '{"scores":{"1":"1"}}', "--wallet", "disposable",
                "--hotkey", "owner", "--wallet-path", str(Path(parent) / "wallets"), "--json",
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("bind this local project", result.stderr)
            self.assertFalse((Path(parent) / "wallets").exists())

    def test_expired_weight_approval_is_rejected_before_project_or_wallet_access(self) -> None:
        with tempfile.TemporaryDirectory() as parent:
            root = Path(parent) / "does-not-exist"
            wallet_path = Path(parent) / "wallets"
            result = self.call(
                "weights", "apply-local", "--project", str(root), "--netuid", "2",
                "--input", '{"scores":{"1":"1"}}', "--wallet", "disposable",
                "--hotkey", "owner", "--wallet-path", str(wallet_path),
                "--confirm-digest", "sha256:" + "a" * 64, "--confirm-expires-at", "1", "--json",
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("approval has expired", result.stderr)
            self.assertFalse(wallet_path.exists())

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
