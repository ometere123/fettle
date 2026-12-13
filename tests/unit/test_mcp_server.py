from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from fettle.workspace import initialize_project


@unittest.skipUnless(importlib.util.find_spec("mcp"), "optional MCP SDK is not installed")
class MCPIntegrationTests(unittest.TestCase):
    def test_real_stdio_client_discovers_scoped_read_only_tools_and_rejects_unsafe_calls(self) -> None:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            initialize_project(root, project_id="mcp_test", name="MCP Test")
            (root / "src" / "example.py").write_text("print('hello')\n", encoding="utf-8")
            (root / ".env").write_text("SECRET=private\n", encoding="utf-8")
            (root / "wallets").mkdir()
            (root / "wallets" / "coldkey").write_text("private\n", encoding="utf-8")
            outside = Path(temp) / "outside.txt"
            outside.write_text("outside private data\n", encoding="utf-8")
            (root / "src" / "link.txt").symlink_to(outside)
            os.link(outside, root / "src" / "hardlink.txt")
            before = (root / "src" / "example.py").read_bytes()

            async def exercise() -> None:
                env = dict(os.environ)
                source = str(Path(__file__).resolve().parents[2] / "python" / "src")
                env["PYTHONPATH"] = source + os.pathsep + env.get("PYTHONPATH", "")
                params = StdioServerParameters(command=sys.executable,
                    args=["-m", "fettle.mcp.server", "--project", str(root)], env=env)
                async with stdio_client(params) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        listed = await session.list_tools()
                        names = {item.name for item in listed.tools}
                        self.assertEqual(names, {"project_info", "project_files", "project_read"})
                        self.assertTrue(all(t.annotations and t.annotations.readOnlyHint for t in listed.tools))
                        result = await session.call_tool("project_info", {})
                        self.assertFalse(result.isError)
                        self.assertEqual(result.structuredContent["project_id"], "mcp_test")
                        self.assertEqual(result.structuredContent["access"], "read-only")
                        result = await session.call_tool("project_files", {})
                        self.assertIn("src/example.py", result.structuredContent["files"])
                        self.assertFalse(any("coldkey" in f or ".env" in f or "link.txt" in f for f in result.structuredContent["files"]))
                        result = await session.call_tool("project_read", {"path": "src/example.py"})
                        self.assertFalse(result.isError)
                        self.assertEqual(result.structuredContent["content"], "print('hello')\n")
                        for path in ("../outside.txt", ".env", "wallets/coldkey", "src/link.txt", "src/hardlink.txt"):
                            with self.subTest(path=path):
                                denied = await session.call_tool("project_read", {"path": path})
                                self.assertTrue(denied.isError)
                        for args in ({"path": 3}, {"path": "src/example.py", "extra": True}, {}):
                            with self.subTest(args=args):
                                invalid = await session.call_tool("project_read", args)
                                self.assertTrue(invalid.isError)
                        invalid = await session.call_tool("project_info", {"command": "shell"})
                        self.assertTrue(invalid.isError)
                        denied = await session.call_tool("project_write", {"path": "src/example.py", "content": "bad"})
                        self.assertTrue(denied.isError)
            asyncio.run(exercise())
            self.assertEqual((root / "src" / "example.py").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
