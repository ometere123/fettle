#!/usr/bin/env python3
"""Loopback-only CPU transform service for localnet integration work.

This is a real HTTP process and uses the official Bittensor v11 signed-request
verifier. It is not a payment provider and does not publish or mutate chain state.
"""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import bittensor as bt


class Service:
    def __init__(self, netuid: int, owner_hotkey: str, allowed_callers: set[str]) -> None:
        self.netuid = netuid
        self.owner_hotkey = owner_hotkey
        self.allowed_callers = allowed_callers
        self.nonces = bt.http_auth.InMemoryNonceStore()
        self.document = {
            "version": 1,
            "name": "Fettle CPU Transform",
            "description": "Deterministic local CPU text transformation for end-to-end testing.",
            "publishers": [{"netuid": netuid, "hotkey": owner_hotkey}],
            "services": [{"type": "openapi", "endpoint": "http://127.0.0.1:8765/openapi.json"}],
            "payments": [],
        }
        self.openapi = {
            "openapi": "3.1.0",
            "info": {"title": "Fettle CPU Transform", "version": "1.0.0"},
            "servers": [{"url": "http://127.0.0.1:8765"}],
            "components": {
                "securitySchemes": {
                    "bittensorAuth": {"type": "apiKey", "in": "header", "name": "X-Bittensor-Signature"}
                },
                "schemas": {
                    "TransformRequest": {
                        "type": "object", "required": ["text"],
                        "properties": {"text": {"type": "string", "maxLength": 1024}},
                        "additionalProperties": False,
                    },
                    "TransformResponse": {
                        "type": "object", "required": ["text", "caller_hotkey"],
                        "properties": {"text": {"type": "string"}, "caller_hotkey": {"type": "string"}},
                    },
                },
            },
            "paths": {
                "/v1/transform": {
                    "post": {
                        "operationId": "transformText",
                        "summary": "Uppercase text deterministically",
                        "security": [{"bittensorAuth": []}],
                        "requestBody": {"required": True, "content": {"application/json": {"schema": {"$ref": "#/components/schemas/TransformRequest"}}}},
                        "responses": {
                            "200": {"description": "Transformed text", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/TransformResponse"}}}},
                            "400": {"description": "Invalid JSON or input"}, "401": {"description": "Missing, invalid, unauthorized, stale or replayed signature"},
                        },
                    }
                }
            },
        }


def build_handler(service: Service) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "FettleLocalService/0.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            # Do not log signed headers, request bodies, or secrets.
            print(f"http status={args[1] if len(args) > 1 else 'unknown'} path={self.path.split('?', 1)[0]}")

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path == "/health":
                self._send_json(200, {"status": "ready", "network": "local"})
            elif path == "/services.json":
                self._send_json(200, service.document)
            elif path == "/openapi.json":
                self._send_json(200, service.openapi)
            else:
                self._send_json(404, {"error": "not_found"})

        def do_POST(self) -> None:
            path = self.path.split("?", 1)[0]
            if path != "/v1/transform":
                self._send_json(404, {"error": "not_found"})
                return
            length = self.headers.get("Content-Length")
            try:
                size = int(length or "0")
            except ValueError:
                self._send_json(400, {"error": "invalid_content_length"})
                return
            if not 0 < size <= 16_384:
                self._send_json(413, {"error": "payload_too_large"})
                return
            body = self.rfile.read(size)
            try:
                caller = bt.http_auth.verify(
                    self.headers, body, method="POST", path=path,
                    self_hotkey_ss58=service.owner_hotkey, nonce_store=service.nonces,
                )
            except Exception:
                self._send_json(401, {"error": "signature_rejected"})
                return
            if caller.hotkey_ss58 not in service.allowed_callers:
                self._send_json(403, {"error": "caller_not_authorized"})
                return
            try:
                data = json.loads(body)
                text = data["text"]
                if not isinstance(text, str) or len(text) > 1024:
                    raise ValueError("text must be a string of at most 1024 characters")
            except (json.JSONDecodeError, KeyError, TypeError, ValueError):
                self._send_json(400, {"error": "invalid_request"})
                return
            self._send_json(200, {"text": text.upper(), "caller_hotkey": caller.hotkey_ss58})

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--netuid", type=int, required=True)
    parser.add_argument("--owner-hotkey", required=True)
    parser.add_argument("--allow-caller", action="append", default=[])
    parser.add_argument("--bind", default="127.0.0.1", choices=["127.0.0.1"])
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    service = Service(args.netuid, args.owner_hotkey, set(args.allow_caller))
    server = ThreadingHTTPServer((args.bind, args.port), build_handler(service))
    print(f"service ready bind={args.bind}:{args.port} netuid={args.netuid} auth=btauth/1 payments=none")
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("service stopping")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
