# Local signed starter consumer

Fettle can generate a reviewable local consumer for the CPU starter's `/v1/run`
protocol. This is an explicit local adapter, not native on-chain service discovery.

```python
from pathlib import Path
from fettle.relay.consumer import generate_local_consumer

report = generate_local_consumer(Path("./my-consumer"))
print(report)
```

The parent directory must already exist and the destination must be new. The
report contains SHA-256 digests of each generated file; existing content is never
overwritten. The generated application accepts an existing wallet path and hotkey
at runtime. It does not create or copy credentials. Install the generated pinned
SDK requirement and run `python app.py --help` in the generated directory.
The receiver is the starter's public owner hotkey, and the signer must be in its
trusted caller allowlist. Calls are restricted to numeric loopback HTTP addresses and refuse redirects; hostnames are rejected to avoid name resolution ambiguity.

The generated TypeScript module takes a caller-provided signing function. It
contains no wallet or secret. The generated TypeScript client was type-checked with TypeScript 5.9.3 and called the real local starter through Node 24 with a signature produced by the pinned Python SDK. A standalone TypeScript signer, native discovery and a complete consumer app workflow remain unverified.

To verify the Python adapter against a real signed service process, install the
optional Bittensor SDK and run:

```bash
python -m unittest tests.unit.test_relay_consumer -v
```

Without the SDK, the signed-process test is explicitly skipped; generation and
endpoint checks still run. The TypeScript process subtest requires Node 23 or newer and is reported skipped when unavailable. This test does not publish a native service or use a chain.
