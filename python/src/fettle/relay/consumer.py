"""Generate a reviewable consumer for the local signed CPU starter protocol.

The generated client is an explicit local adapter; it does not claim native
service discovery or public network support. No credentials are generated.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from fettle.core.contracts import ContractError

PYTHON_CLIENT = '''"""Local Fettle starter consumer. Requires bittensor==11.3.11."""
import ipaddress
import json
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _base_url(url):
    parsed = urlsplit(url)
    try:
        loopback = ipaddress.ip_address(parsed.hostname).is_loopback
        port = parsed.port
    except (ValueError, TypeError):
        raise ValueError("endpoint must be a loopback HTTP URL") from None
    if (parsed.scheme != "http" or not loopback or parsed.username is not None or
            parsed.password is not None or parsed.path not in ("", "/") or
            parsed.query or parsed.fragment or port is None or port < 1):
        raise ValueError("endpoint must be a loopback HTTP URL with a port and no path")
    return url.rstrip("/")


def run(endpoint, receiver_hotkey, signer, payload, timeout=5):
    """Sign and send one request. signer is an SDK wallet or keypair."""
    import bittensor as bt
    if bt.__version__ != "11.3.11":
        raise RuntimeError("this adapter requires bittensor==11.3.11")
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    if not 0 < timeout <= 30:
        raise ValueError("timeout must be greater than zero and at most 30 seconds")
    endpoint = _base_url(endpoint)
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(body) > 16384:
        raise ValueError("request exceeds 16384 bytes")
    headers = bt.http_auth.sign(signer, method="POST", path="/v1/run", body=body, receiver_ss58=receiver_hotkey)
    request = Request(endpoint + "/v1/run", body, {"Content-Type": "application/json", **headers}, method="POST")
    with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
        raw = response.read(65537)
        if len(raw) > 65536:
            raise ValueError("response exceeds 65536 bytes")
        return json.loads(raw)
'''

APP = '''"""Run: python app.py --endpoint http://127.0.0.1:8765 --receiver HOTKEY --wallet NAME --hotkey NAME --wallet-path PATH --text TEXT"""
import argparse
import json
import bittensor as bt
from client import run

parser = argparse.ArgumentParser(description="Call a local signed Fettle transform starter")
parser.add_argument("--endpoint", required=True)
parser.add_argument("--receiver", required=True)
parser.add_argument("--wallet", required=True)
parser.add_argument("--hotkey", required=True)
parser.add_argument("--wallet-path", required=True)
parser.add_argument("--text", required=True)
args = parser.parse_args()
signer = bt.wallet(name=args.wallet, hotkey=args.hotkey, path=args.wallet_path)
print(json.dumps(run(args.endpoint, args.receiver, signer, {"text": args.text}), sort_keys=True))
'''

TS_CLIENT = '''/** Local Fettle starter consumer. The caller supplies a btauth/1 signing function. */
export type Signer = (request: {method: "POST"; path: string; body: Uint8Array; receiver: string}) => Promise<Record<string, string>>;
export async function run(endpoint: string, receiver: string, payload: Record<string, unknown>, sign: Signer): Promise<unknown> {
  const url = new URL(endpoint);
  if (url.protocol !== "http:" || !["127.0.0.1", "[::1]"].includes(url.hostname) || !url.port || url.username || url.password || !["", "/"].includes(url.pathname) || url.search || url.hash) {
    throw new Error("endpoint must be a loopback HTTP URL with a port and no path");
  }
  const body = new TextEncoder().encode(JSON.stringify(payload));
  if (body.byteLength > 16384) throw new Error("request exceeds 16384 bytes");
  const headers = await sign({method: "POST", path: "/v1/run", body, receiver});
  const response = await fetch(new URL("/v1/run", url), {method: "POST", headers: {...headers, "Content-Type": "application/json"}, body, redirect: "error", signal: AbortSignal.timeout(5000)});
  if (!response.ok) throw new Error(`service returned HTTP ${response.status}`);
  if (!response.body) throw new Error("service response has no body");
  const reader = response.body.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    for (;;) {
      const {done, value} = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > 65536) throw new Error("response exceeds 65536 bytes");
      chunks.push(value);
    }
  } finally {
    await reader.cancel();
  }
  const bytes = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
  return JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(bytes));
}
'''

README = '''# Local signed starter consumer

This generated adapter calls a Fettle CPU starter at `/v1/run` with the official
Bittensor SDK 11.3.11 `btauth/1` signature. Install `bittensor==11.3.11` in your
own environment. Run `python app.py --help`; provide an existing local wallet,
receiver hotkey and loopback service URL. No wallet or key is generated or copied.

`client.ts` accepts a caller-provided signing function: it does not implement or
ship a wallet. It requires a TypeScript runtime with fetch and AbortSignal.timeout.
These files use an explicit local adapter and do not discover a native service,
perform chain operations, charge Gamma, or support public network endpoints.
'''

FILES = {"client.py": PYTHON_CLIENT, "app.py": APP, "client.ts": TS_CLIENT, "README.md": README, "requirements.txt": "bittensor==11.3.11\n"}


def generate_local_consumer(destination: Path) -> dict[str, object]:
    """Create a new consumer directory without overwriting existing content."""
    destination = destination.expanduser().absolute()
    try:
        parent = destination.parent.resolve(strict=True)
    except OSError as exc:
        raise ContractError("consumer destination parent must exist") from exc
    if not parent.is_dir() or destination.name in ("", ".", ".."):
        raise ContractError("consumer destination must be a new directory")
    target = parent / destination.name
    try:
        target.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise ContractError("consumer destination already exists; refusing to overwrite") from exc
    digests: dict[str, str] = {}
    try:
        for name, source in FILES.items():
            data = source.encode("utf-8")
            descriptor = os.open(target / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
            digests[name] = "sha256:" + hashlib.sha256(data).hexdigest()
    except OSError as exc:
        raise ContractError("consumer generation failed; inspect the new directory before retrying") from exc
    return {"destination": str(target), "mode": "local-explicit-adapter", "files": digests,
            "credentials_created": False, "chain_write": False, "native_discovery": False}
