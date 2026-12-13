#!/usr/bin/env python3
"""Reproduce local Studio's loopback, session, file and conflict checks."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def request(url: str, *, method: str = "GET", body: dict | None = None, headers: dict[str, str] | None = None):
    request_headers = dict(headers or {})
    data = None
    if body is not None:
        request_headers.setdefault("Content-Type", "application/json")
        data = json.dumps(body).encode("utf-8")
    try:
        response = urlopen(Request(url, data=data, headers=request_headers, method=method), timeout=3)
        return response.status, response.headers, response.read()
    except HTTPError as error:
        return error.code, error.headers, error.read()


def main() -> int:
    results: dict[str, object] = {}
    with tempfile.TemporaryDirectory(prefix="fettle-studio-check-") as temp_name:
        root = Path(temp_name) / "project"
        init = subprocess.run(
            [sys.executable, "-m", "fettle.cli", "init", str(root), "--name", "Studio API check", "--id", "studio_check"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if init.returncode:
            raise RuntimeError(f"fettle init failed: {init.stderr.strip()}")
        safe_home = str(Path(temp_name) / "home")
        Path(safe_home).mkdir()
        env = {"HOME": safe_home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONUNBUFFERED": "1"}
        server = subprocess.Popen(
            [sys.executable, "-m", "fettle.cli", "studio", "--project", str(root), "--port", "0"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        try:
            first = server.stdout.readline() if server.stdout else ""
            second = server.stdout.readline() if server.stdout else ""
            if not first.startswith("Fettle Studio is loopback-only;") or "Open once within 5 minutes: " not in second:
                raise RuntimeError("Studio server did not emit its loopback status and launch URL")
            launch_url = second.split("Open once within 5 minutes: ", 1)[1].strip()
            origin, fragment = launch_url.split("/#", 1)
            token = fragment.removeprefix("token=")
            if not origin.startswith("http://127.0.0.1:") or not token:
                raise RuntimeError("Studio launch URL was not bound to IPv4 loopback")

            status, static_headers, _ = request(origin + "/")
            assert status == 200
            assert static_headers.get("Cache-Control", "").startswith("no-store")
            assert "frame-ancestors 'none'" in static_headers.get("Content-Security-Policy", "")
            results["loopback_html_and_security_headers"] = status

            status, _, _ = request(origin + "/v1/project")
            assert status == 401
            results["unauthenticated_project_read"] = status

            status, _, _ = request(
                origin + "/v1/session",
                method="POST",
                headers={"Origin": "http://evil.example"},
                body={"token": token},
            )
            assert status == 403
            results["cross_origin_session_exchange"] = status

            status, session_headers, _ = request(
                origin + "/v1/session",
                method="POST",
                headers={"Origin": origin},
                body={"token": token},
            )
            assert status == 200
            cookie = session_headers.get("Set-Cookie", "").split(";", 1)[0]
            assert cookie.startswith("fettle_session=")
            results["one_time_session_exchange"] = status

            status, _, project_body = request(origin + "/v1/project", headers={"Cookie": cookie})
            project = json.loads(project_body)
            assert status == 200 and project["manifest"]["project_id"] == "studio_check"
            results["authenticated_project_read"] = status

            status, _, lesson_body = request(origin + "/v1/academy", headers={"Cookie": cookie})
            assert status == 200 and json.loads(lesson_body)["lesson"]["id"] == "first-transform"
            status, _, _ = request(
                origin + "/v1/file", method="PUT",
                headers={"Origin": origin, "Cookie": cookie, "If-None-Match": "*"},
                body={"path": "academy/first-transform.json", "content": json.dumps({"input": {"text": "hello"}, "expected": {"text": "HELLO"}})},
            )
            assert status == 201
            status, _, check_body = request(
                origin + "/v1/academy/check", method="POST",
                headers={"Origin": origin, "Cookie": cookie}, body={"lesson_id": "first-transform"},
            )
            assert status == 200 and json.loads(check_body)["status"] == "passed"
            results["academy_real_starter_check"] = "passed"

            status, _, _ = request(
                origin + "/v1/runner/start", method="POST", headers={"Origin": origin, "Cookie": cookie},
                body={"allow_project_code": False, "timeout_seconds": 10},
            )
            assert status == 400
            (root / "tests" / "test_example.py").write_text(
                "import unittest\nclass Example(unittest.TestCase):\n def test_true(self): self.assertTrue(True)\n"
            )
            status, _, job_body = request(
                origin + "/v1/runner/start", method="POST", headers={"Origin": origin, "Cookie": cookie},
                body={"allow_project_code": True, "timeout_seconds": 20},
            )
            assert status == 202
            job_id = json.loads(job_body)["id"]
            status, _, _ = request(
                origin + "/v1/runner/recover", method="POST", headers={"Origin": origin, "Cookie": cookie},
                body={"id": job_id, "allow_project_code": False},
            )
            assert status == 400
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline:
                status, _, job_body = request(origin + "/v1/runner/job?id=" + job_id, headers={"Cookie": cookie})
                job = json.loads(job_body)
                if job["status"] not in ("queued", "running"):
                    break
                time.sleep(0.1)
            assert status == 200 and job["status"] == "passed", job
            results["runner_sandboxed_job"] = job["status"]

            status, _, created_body = request(
                origin + "/v1/file",
                method="PUT",
                headers={"Origin": origin, "Cookie": cookie, "If-None-Match": "*"},
                body={"path": "src/task.txt", "content": "first"},
            )
            created = json.loads(created_body)
            assert status == 201 and created["created"]
            results["compare_and_swap_create"] = status

            status, _, conflict_body = request(
                origin + "/v1/file",
                method="PUT",
                headers={"Origin": origin, "Cookie": cookie, "If-Match": "sha256:" + "0" * 64},
                body={"path": "src/task.txt", "content": "stale"},
            )
            assert status == 409
            results["stale_edit_conflict"] = status

            status, _, _ = request(
                origin + "/v1/draft",
                method="POST",
                headers={"Origin": origin, "Cookie": cookie},
                body={"path": "src/task.txt", "content": "recovered"},
            )
            assert status == 200
            status, _, recovered_body = request(
                origin + "/v1/draft/recover",
                method="POST",
                headers={"Origin": origin, "Cookie": cookie},
                body={"path": "src/task.txt"},
            )
            assert status == 200
            status, _, file_body = request(origin + "/v1/file?path=src%2Ftask.txt", headers={"Cookie": cookie})
            assert status == 200 and json.loads(file_body)["content"] == "recovered"
            results["draft_save_and_recovery"] = "passed"

            status, _, _ = request(
                origin + "/v1/search",
                method="POST",
                headers={"Origin": origin, "Cookie": cookie},
                body={"query": "recovered"},
            )
            assert status == 200
            results["project_search"] = status

            status, _, _ = request(
                origin + "/v1/search",
                method="POST",
                headers={"Origin": "http://evil.example", "Cookie": cookie},
                body={"query": "recovered"},
            )
            assert status == 403
            results["cross_origin_mutation"] = status
        finally:
            server.terminate()
            try:
                server.wait(timeout=3)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=3)
        summary = {
            "verification": "local integration check against a real loopback Studio process",
            "network": "local project only; no chain operation",
            "results": results,
            "tokens_or_cookies_recorded": False,
        }
        print(json.dumps(summary, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
