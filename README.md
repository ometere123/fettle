# Fettle

Fettle is an open-source developer operating system for building and operating Bittensor software. Its shared core is a versioned project manifest, a provenance-aware Intelligence Graph, an allowlisted runner protocol, typed traces and portable evidence. The CLI and Studio are views over those same contracts.

The repository is at its shared-contract and feasibility milestone. An official pinned localnet has been started; a disposable subnet was registered and activated; separate local miner and validator identities were registered; local validator stake was exercised; a zero-cost native service was published and called through BTCLI; and a signed HTTP request crossed two processes and passed a deterministic evaluation. Permit/axon readiness, chain weights, public deployment, user feedback and independent reproduction remain unverified. See [PROGRESS.md](PROGRESS.md), [EVIDENCE.md](EVIDENCE.md) and [BLOCKERS.md](BLOCKERS.md) for exact status.

## Start

```bash
python3.12 -m venv .venv
. .venv/bin/activate
pip install -e .
fettle --help
fettle doctor --json
```

The deterministic project and evidence contracts do not require an AI provider, API key or wallet. Chain execution requires Docker and the pinned official localnet image. The unattended runner blocks mainnet writes.

To manage the pinned, loopback-only Subtensor localnet:

```bash
scripts/localnet.sh start
scripts/localnet.sh status
scripts/localnet.sh stop
```

The default uses official slow blocks. Fast blocks are an explicit disposable-chain option: `FETTLE_LOCALNET_FAST_BLOCKS=true scripts/localnet.sh start`. Reset requires the script's interactive confirmation.

## Development

```bash
pip install -e '.[test]'
python -m unittest discover -s tests -v
```

Network operations are network-scoped and evidence distinguishes observed, reproduced, fixture and simulated data. See [docs/architecture/first-milestone.md](docs/architecture/first-milestone.md) for current contract boundaries.

## Product scope

All three levels remain in scope. The full feature matrix is tracked in [PROGRESS.md](PROGRESS.md). Third-party SDK, localnet, wallet and service behavior remains conditional on verification against current official sources and a real runtime. Review the supplied product and implementation contracts before making product-scope changes.
