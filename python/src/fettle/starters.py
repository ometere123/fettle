"""Deterministic CPU starter workloads and a signed local HTTP runner."""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from fettle.core.contracts import ContractError


STARTERS: dict[str, str] = {
    "transform": "Uppercase text with a deterministic CPU transform.",
    "retrieve": "Rank supplied documents by deterministic lexical overlap.",
    "classify": "Classify text with transparent incident and technical rules.",
}
MAX_TEXT_CHARS = 4096
MAX_DOCUMENTS = 100
MAX_REQUEST_BYTES = 16_384
TOKEN_RE = re.compile(r"[a-z0-9]+")
INCIDENT_TERMS = ("broken", "crash", "critical", "down", "outage", "unavailable")
TECHNICAL_TERMS = ("api", "axon", "rpc", "signature", "subnet", "validator", "wallet", "weights")


def list_starters() -> list[dict[str, str]]:
    return [{"name": name, "description": STARTERS[name], "runtime": "CPU", "payment": "none"} for name in STARTERS]


def _text(value: object, field: str, *, max_chars: int = MAX_TEXT_CHARS, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or len(value) > max_chars or (not allow_empty and not value.strip()):
        raise ValueError(f"{field} must be a {'possibly empty ' if allow_empty else ''}string of at most {max_chars} characters")
    return value


def _only_fields(payload: dict[str, Any], allowed: set[str]) -> None:
    extra = sorted(set(payload) - allowed)
    if extra:
        raise ValueError(f"unknown input fields: {', '.join(extra[:8])}")


def evaluate_starter(name: str, payload: object) -> dict[str, Any]:
    if name not in STARTERS:
        raise ValueError(f"unknown starter: {name}")
    if not isinstance(payload, dict):
        raise ValueError("request body must be a JSON object")

    if name == "transform":
        _only_fields(payload, {"text"})
        text = _text(payload.get("text"), "text", allow_empty=True)
        return {"text": text.upper()}

    if name == "retrieve":
        _only_fields(payload, {"query", "documents", "top_k"})
        query = _text(payload.get("query"), "query")
        documents = payload.get("documents")
        if not isinstance(documents, list) or not 1 <= len(documents) <= MAX_DOCUMENTS:
            raise ValueError(f"documents must contain between 1 and {MAX_DOCUMENTS} items")
        top_k = payload.get("top_k", 5)
        if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 10:
            raise ValueError("top_k must be an integer from 1 to 10")
        query_counts = Counter(TOKEN_RE.findall(query.casefold()))
        seen_ids: set[str] = set()
        matches: list[dict[str, Any]] = []
        for index, document in enumerate(documents):
            if not isinstance(document, dict):
                raise ValueError(f"documents[{index}] must be an object")
            _only_fields(document, {"id", "text"})
            identifier = document.get("id")
            if not isinstance(identifier, str) or not identifier or len(identifier) > 64:
                raise ValueError(f"documents[{index}].id must be a non-empty string of at most 64 characters")
            if identifier in seen_ids:
                raise ValueError("document ids must be unique")
            seen_ids.add(identifier)
            document_text = _text(document.get("text"), f"documents[{index}].text", max_chars=MAX_TEXT_CHARS)
            words = Counter(TOKEN_RE.findall(document_text.casefold()))
            score = sum(min(count, words.get(token, 0)) for token, count in query_counts.items())
            if score:
                matches.append({"id": identifier, "score": score, "text": document_text})
        matches.sort(key=lambda match: (-match["score"], match["id"]))
        return {"query": query, "matches": matches[:top_k], "scoring": "query-token-overlap-v1"}

    _only_fields(payload, {"text"})
    text = _text(payload.get("text"), "text")
    words = set(TOKEN_RE.findall(text.casefold()))
    incidents = [term for term in INCIDENT_TERMS if term in words]
    technical = [term for term in TECHNICAL_TERMS if term in words]
    label = "incident" if incidents else "technical" if technical else "general"
    return {"label": label, "matched_terms": incidents or technical, "policy": "fettle-rule-classifier-v1"}


def serve_starter(
    name: str,
    *,
    owner_hotkey: str,
    trusted_callers: dict[str, int],
    allowed_callers: set[str],
    port: int = 8765,
    bind: str = "127.0.0.1",
) -> None:
    if name not in STARTERS:
        raise ContractError(f"unknown starter: {name}")
    if bind != "127.0.0.1":
        raise ContractError("starter services may bind only to 127.0.0.1")
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise ContractError("port must be between 0 and 65535")
    if not trusted_callers or not allowed_callers or not allowed_callers.issubset(trusted_callers):
        raise ContractError("each allowed caller must have a trusted btauth signature scheme")
    try:
        import bittensor as bt
    except ImportError as exc:
        raise ContractError("signed starters require the optional Bittensor SDK 11 extra") from exc

    bt.http_auth.configure_verifier(owner_hotkey, trusted_sender_schemes=trusted_callers)
    nonce_store = bt.http_auth.InMemoryNonceStore()

    class Handler(BaseHTTPRequestHandler):
        server_version = "FettleStarter/0.1"

        def version_string(self) -> str:
            return self.server_version

        def log_message(self, fmt: str, *args: Any) -> None:
            route = self.path.split("?", 1)[0]
            print(f"starter={name} status={args[1] if len(args) > 1 else 'unknown'} path={route}", flush=True)

        def _send_json(self, status: int, value: dict[str, Any]) -> None:
            body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/health":
                self._send_json(200, {"status": "ready", "starter": name, "runtime": "CPU", "published": False})
            elif self.path == "/starter.json":
                self._send_json(200, {"name": name, "description": STARTERS[name], "published": False, "network_operations": False})
            else:
                self._send_json(404, {"error": "not_found"})

        def do_POST(self) -> None:
            if self.path != "/v1/run":
                self._send_json(404, {"error": "not_found"})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"error": "invalid_content_length"})
                return
            if not 0 < size <= MAX_REQUEST_BYTES:
                self._send_json(413, {"error": "payload_too_large"})
                return
            body = self.rfile.read(size)
            try:
                caller = bt.http_auth.verify(
                    self.headers,
                    body,
                    method="POST",
                    path="/v1/run",
                    self_hotkey_ss58=owner_hotkey,
                    nonce_store=nonce_store,
                )
            except Exception:
                self._send_json(401, {"error": "signature_rejected"})
                return
            if caller.hotkey_ss58 not in allowed_callers:
                self._send_json(403, {"error": "caller_not_authorized"})
                return
            try:
                result = evaluate_starter(name, json.loads(body))
            except (json.JSONDecodeError, UnicodeError, ValueError) as exc:
                self._send_json(400, {"error": "invalid_request", "detail": str(exc)[:200]})
                return
            self._send_json(200, {
                "starter": name,
                "output": result,
                "caller_hotkey": caller.hotkey_ss58,
                "server_process_id": os.getpid(),
            })

    server = ThreadingHTTPServer((bind, port), Handler)
    server.daemon_threads = True
    print(
        f"Fettle starter ready: {name} at {bind}:{server.server_port}; btauth/1; "
        "local process only; not chain-published; no Gamma",
        flush=True,
    )
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def parse_trusted_callers(values: list[str], *, parse_scheme: Any) -> dict[str, int]:
    trusted: dict[str, int] = {}
    for value in values:
        if "=" not in value:
            raise ContractError("trusted caller must use HOTKEY=SCHEME")
        address, scheme = value.rsplit("=", 1)
        if not address:
            raise ContractError("trusted caller hotkey is empty")
        try:
            trusted[address] = parse_scheme(scheme)
        except ValueError as exc:
            raise ContractError(f"unsupported trusted caller signature scheme: {scheme}") from exc
    return trusted
