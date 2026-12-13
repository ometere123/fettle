"""Loopback-only, same-origin API for Fettle's local Studio."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fettle.core.contracts import ContractError
from fettle.academy import check_lesson, lesson_details, list_lessons
from fettle.runtime import jobs
from fettle.workspace import (
    list_project_files,
    project_summary,
    read_project_file,
    recover_draft,
    save_draft,
    search_project,
    write_project_file,
)

MAX_BODY_BYTES = 4 * 1024 * 1024 + 8192
SESSION_SECONDS = 60 * 60


class StudioServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, project_root: Path, port: int = 0):
        self.project_root = project_root.resolve(strict=True)
        self.bootstrap_token = secrets.token_urlsafe(32)
        self.bootstrap_expires = time.monotonic() + 300
        self.bootstrap_consumed = False
        self.bootstrap_failures = 0
        self.session_digest: bytes | None = None
        self.session_expires = 0.0
        self.state_lock = threading.Lock()
        super().__init__(("127.0.0.1", port), StudioRequestHandler)

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.server_port}"

    @property
    def host(self) -> str:
        return f"127.0.0.1:{self.server_port}"

    @property
    def launch_url(self) -> str:
        return f"{self.origin}/#token={self.bootstrap_token}"

    def issue_session(self, supplied: str) -> str | None:
        with self.state_lock:
            self.bootstrap_failures += 1
            if self.bootstrap_failures > 5 or self.bootstrap_consumed or time.monotonic() > self.bootstrap_expires:
                return None
            if not hmac.compare_digest(supplied, self.bootstrap_token):
                return None
            self.bootstrap_consumed = True
            token = secrets.token_urlsafe(32)
            self.session_digest = hashlib.sha256(token.encode("ascii")).digest()
            self.session_expires = time.monotonic() + SESSION_SECONDS
            return token

    def valid_session(self, cookie_header: str) -> bool:
        token = ""
        for field in cookie_header.split(";"):
            key, separator, value = field.strip().partition("=")
            if separator and key == "fettle_session":
                token = value
                break
        if not token:
            return False
        candidate = hashlib.sha256(token.encode("ascii", errors="ignore")).digest()
        with self.state_lock:
            return bool(self.session_digest and time.monotonic() <= self.session_expires and hmac.compare_digest(candidate, self.session_digest))


class StudioRequestHandler(BaseHTTPRequestHandler):
    server: StudioServer
    protocol_version = "HTTP/1.1"
    server_version = "FettleStudio"
    sys_version = ""

    def log_message(self, _format: str, *args: object) -> None:
        # Do not record request bodies, cookies, query values or bootstrap fragments.
        return

    def _headers(self, *, content_type: str, length: int) -> None:
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")

    def _reply(self, status: int, body: bytes, content_type: str = "application/json; charset=utf-8", headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self._headers(content_type=content_type, length=len(body))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, status: int, value: object, headers: dict[str, str] | None = None) -> None:
        self._reply(status, json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8"), headers=headers)

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"error": {"status": status, "message": message}})

    def _request_ok(self, *, mutation: bool = False) -> bool:
        if self.headers.get("Host", "") != self.server.host:
            self._error(HTTPStatus.MISDIRECTED_REQUEST, "Studio accepts requests only at its bound loopback origin")
            return False
        origin = self.headers.get("Origin")
        if mutation and origin != self.server.origin:
            self._error(HTTPStatus.FORBIDDEN, "A same-origin request is required for changes")
            return False
        if origin and origin != self.server.origin:
            self._error(HTTPStatus.FORBIDDEN, "Cross-origin requests are blocked")
            return False
        return True

    def _authorized(self) -> bool:
        if not self._request_ok():
            return False
        if not self.server.valid_session(self.headers.get("Cookie", "")):
            self._error(HTTPStatus.UNAUTHORIZED, "Studio session is missing or expired")
            return False
        return True

    def _body(self) -> dict[str, object] | None:
        raw_length = self.headers.get("Content-Length", "")
        if not raw_length.isdecimal():
            self._error(HTTPStatus.LENGTH_REQUIRED, "A valid Content-Length header is required")
            return None
        length = int(raw_length)
        if length > MAX_BODY_BYTES:
            self._error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Studio request body exceeds 4 MiB")
            return None
        if self.headers.get_content_type() != "application/json":
            self._error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Studio accepts application/json request bodies")
            return None
        try:
            body = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._error(HTTPStatus.BAD_REQUEST, "Request body must be valid JSON")
            return None
        if not isinstance(body, dict):
            self._error(HTTPStatus.BAD_REQUEST, "Request body must be a JSON object")
            return None
        return body

    def do_GET(self) -> None:  # noqa: N802 - stdlib request-handler API
        if not self._request_ok():
            return
        parsed = urlsplit(self.path)
        if parsed.path == "/":
            self._static("index.html", "text/html; charset=utf-8")
            return
        static = {"/assets/app.js": ("app.js", "text/javascript; charset=utf-8"), "/assets/studio.css": ("studio.css", "text/css; charset=utf-8")}
        if parsed.path in static:
            name, content_type = static[parsed.path]
            self._static(name, content_type)
            return
        if parsed.path == "/healthz":
            self._json(HTTPStatus.OK, {"status": "ready", "network": "local", "project": "loaded"})
            return
        if not self._authorized():
            return
        try:
            if parsed.path == "/v1/project":
                self._json(HTTPStatus.OK, project_summary(self.server.project_root))
                return
            if parsed.path == "/v1/academy":
                self._json(HTTPStatus.OK, {"lessons": list_lessons(), "lesson": lesson_details("first-transform")})
                return
            if parsed.path == "/v1/runner/job":
                job_id = parse_qs(parsed.query).get("id", [""])[0]
                job = jobs.inspect(job_id)
                if job["project_root"] != str(self.server.project_root):
                    self._error(HTTPStatus.NOT_FOUND, "Runner job not found for this project")
                    return
                self._json(HTTPStatus.OK, job)
                return
            if parsed.path == "/v1/files":
                self._json(HTTPStatus.OK, {"files": list_project_files(self.server.project_root)})
                return
            if parsed.path == "/v1/file":
                query = parse_qs(parsed.query, keep_blank_values=True)
                relative = query.get("path", [""])[0]
                payload, digest = read_project_file(self.server.project_root, relative)
                content = payload.decode("utf-8")
                self._json(HTTPStatus.OK, {"path": relative, "digest": digest, "content": content})
                return
            self._error(HTTPStatus.NOT_FOUND, "Studio API route was not found")
        except UnicodeDecodeError:
            self._error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "The selected file is not UTF-8 text")
        except (ContractError, OSError) as exc:
            self._error(HTTPStatus.BAD_REQUEST, str(exc))

    def do_POST(self) -> None:  # noqa: N802 - stdlib request-handler API
        if not self._request_ok(mutation=True):
            return
        parsed = urlsplit(self.path)
        if parsed.path == "/v1/session":
            body = self._body()
            if body is None:
                return
            token = body.get("token")
            if not isinstance(token, str) or len(token) > 256:
                self._error(HTTPStatus.UNAUTHORIZED, "Studio session bootstrap failed")
                return
            session = self.server.issue_session(token)
            if session is None:
                self._error(HTTPStatus.UNAUTHORIZED, "Studio session bootstrap failed or expired")
                return
            cookie = f"fettle_session={session}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_SECONDS}"
            self._json(HTTPStatus.OK, {"status": "connected"}, {"Set-Cookie": cookie})
            return
        if not self._authorized():
            return
        body = self._body()
        if body is None:
            return
        try:
            if parsed.path == "/v1/runner/start":
                if set(body) != {"allow_project_code", "timeout_seconds"} or body["allow_project_code"] is not True:
                    self._error(HTTPStatus.BAD_REQUEST, "Explicit project-code consent and timeout are required")
                    return
                self._json(HTTPStatus.ACCEPTED, jobs.start_test(self.server.project_root, timeout_seconds=body["timeout_seconds"], allow_project_code=True))
                return
            if parsed.path in {"/v1/runner/cancel", "/v1/runner/recover"}:
                allowed = {"id"} if parsed.path.endswith("/cancel") else {"id", "allow_project_code"}
                if set(body) != allowed or not isinstance(body["id"], str):
                    self._error(HTTPStatus.BAD_REQUEST, "Runner job ID is required")
                    return
                job = jobs.inspect(body["id"])
                if job["project_root"] != str(self.server.project_root):
                    self._error(HTTPStatus.NOT_FOUND, "Runner job not found for this project")
                    return
                if parsed.path.endswith("/recover"):
                    if body["allow_project_code"] is not True:
                        self._error(HTTPStatus.BAD_REQUEST, "Explicit project-code consent is required")
                        return
                    self._json(HTTPStatus.ACCEPTED, jobs.recover(body["id"], allow_project_code=True))
                else:
                    self._json(HTTPStatus.OK, jobs.cancel(body["id"]))
                return
            if parsed.path == "/v1/academy/check":
                if set(body) != {"lesson_id"} or not isinstance(body["lesson_id"], str):
                    self._error(HTTPStatus.BAD_REQUEST, "lesson_id is required")
                    return
                self._json(HTTPStatus.OK, check_lesson(self.server.project_root, body["lesson_id"]))
                return
            if parsed.path == "/v1/search":
                query = body.get("query")
                if not isinstance(query, str):
                    self._error(HTTPStatus.BAD_REQUEST, "query must be a string")
                    return
                self._json(HTTPStatus.OK, {"matches": search_project(self.server.project_root, query, case_sensitive=body.get("case_sensitive") is True)})
                return
            if parsed.path == "/v1/draft":
                relative = body.get("path")
                content = body.get("content")
                if not isinstance(relative, str) or not isinstance(content, str):
                    self._error(HTTPStatus.BAD_REQUEST, "path and content must be strings")
                    return
                result = save_draft(self.server.project_root, relative, content.encode("utf-8"))
                self._json(HTTPStatus.OK, result)
                return
            if parsed.path == "/v1/draft/recover":
                relative = body.get("path")
                if not isinstance(relative, str):
                    self._error(HTTPStatus.BAD_REQUEST, "path must be a string")
                    return
                result = recover_draft(self.server.project_root, relative)
                self._json(HTTPStatus.OK, {"path": result.path, "created": result.created, "digest": result.digest})
                return
            self._error(HTTPStatus.NOT_FOUND, "Studio API route was not found")
        except ContractError as exc:
            status = HTTPStatus.CONFLICT if "changed since" in str(exc) or "conflicts with" in str(exc) else HTTPStatus.BAD_REQUEST
            self._error(status, str(exc))

    def do_PUT(self) -> None:  # noqa: N802 - stdlib request-handler API
        if not self._request_ok(mutation=True):
            return
        if not self._authorized():
            return
        if urlsplit(self.path).path != "/v1/file":
            self._error(HTTPStatus.NOT_FOUND, "Studio API route was not found")
            return
        body = self._body()
        if body is None:
            return
        relative, content = body.get("path"), body.get("content")
        if not isinstance(relative, str) or not isinstance(content, str):
            self._error(HTTPStatus.BAD_REQUEST, "path and content must be strings")
            return
        create_new = self.headers.get("If-None-Match") == "*"
        expected = self.headers.get("If-Match")
        if create_new == bool(expected):
            self._error(HTTPStatus.PRECONDITION_REQUIRED, "Use If-None-Match: * to create or If-Match with the current digest to save")
            return
        if expected and expected.startswith('"') and expected.endswith('"'):
            expected = expected[1:-1]
        try:
            result = write_project_file(self.server.project_root, relative, content.encode("utf-8"), expected_digest=expected, create_new=create_new)
            self._json(HTTPStatus.CREATED if result.created else HTTPStatus.OK, {
                "path": result.path, "created": result.created, "old_digest": result.old_digest, "digest": result.digest,
            })
        except ContractError as exc:
            status = HTTPStatus.CONFLICT if "changed since" in str(exc) or "already exists" in str(exc) else HTTPStatus.BAD_REQUEST
            self._error(status, str(exc))

    def _static(self, filename: str, content_type: str) -> None:
        path = Path(__file__).with_name("studio_assets") / filename
        try:
            body = path.read_bytes()
        except OSError:
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "Studio assets are missing from this installation")
            return
        self._reply(HTTPStatus.OK, body, content_type)


def serve(project_root: Path, port: int = 0) -> None:
    server = StudioServer(project_root, port)
    print(f"Fettle Studio is loopback-only; network=local; project={server.project_root}", flush=True)
    print(f"Open once within 5 minutes: {server.launch_url}", flush=True)
    print("Press Ctrl-C to stop. Browser API access expires after one hour.", flush=True)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
