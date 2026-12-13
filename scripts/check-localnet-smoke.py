#!/usr/bin/env python3
"""Record a read-only check of the pinned localnet from a clean CI runner."""

from __future__ import annotations

import json
import os
import platform
from datetime import datetime, timezone
from pathlib import Path

from fettle.network import inspect_local_endpoint


ROOT = Path(__file__).resolve().parents[1]
IMAGE = "ghcr.io/raofoundation/subtensor-localnet@sha256:6199daa887c28a3fcbc6524ba4e34a714ab9c0c9e181d1da90eca97c2f27cd9e"
ENDPOINT = "ws://127.0.0.1:9944"


def main() -> int:
    facts = inspect_local_endpoint(ENDPOINT)
    if facts["network"] != "local" or facts["chain_write"]:
        raise RuntimeError("localnet inspection was not read-only")
    result = {
        "status": "passed",
        "observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "runner": "github-actions-ubuntu-latest" if os.environ.get("GITHUB_ACTIONS") == "true" else platform.platform(),
        "image": IMAGE,
        "endpoint": ENDPOINT,
        "sdk": facts["sdk"],
        "network": facts["network"],
        "genesis_hash": facts["genesis_hash"],
        "finalized_block": facts["finalized_block"],
        "finalized_hash": facts["finalized_hash"],
        "chain_write": False,
        "wallet_accessed": False,
    }
    output = Path(os.environ.get("FETTLE_EVIDENCE_OUTPUT", ROOT / "evidence" / "integration" / "localnet-ci-smoke.json"))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
