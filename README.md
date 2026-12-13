# Fettle

Fettle is an open-source developer operating system for building and operating Bittensor software. Its shared core is a versioned project manifest, a provenance-aware Intelligence Graph, an allowlisted runner protocol, typed traces and portable evidence. The CLI and Studio are views over those same contracts.

The repository has shared contracts, a local project/editor slice, and real localnet feasibility evidence. The current pinned fast localnet has a created subnet, separate miner and validator identities, local stake and a validator permit; it has no registered axons. Its submitted timelocked weight commit has no pending or applied readback. Native service publication/call and a signed HTTP evaluation were verified on earlier disposable localnet genesis states and are labeled separately; neither is claimed as current-chain state. The rest of the product, public deployment, independent reproduction and developer feedback remain open. See [PROGRESS.md](PROGRESS.md), [EVIDENCE.md](EVIDENCE.md) and [BLOCKERS.md](BLOCKERS.md) for exact status.

## Start

```bash
python3.12 -m venv .venv
. .venv/bin/activate
pip install -e .
fettle --help
fettle doctor --json
```

Create and open a real local project, then start the local Studio:

```bash
fettle init ../my-subnet --name "My Subnet" --kind subnet
fettle project open ../my-subnet
fettle studio --project ../my-subnet
```

Studio binds to `127.0.0.1`, prints a one-time session URL, and does not open a browser. Its current file workspace supports browsing, UTF-8 editing, search, compare-and-swap saves, draft recovery, and local project facts. The UI reports the runner as not started and the chain identity as unselected until a real runner/network is attached. Its source uses a limestone and spruce palette, with copper for pending states; muted text and focus indicators are designed for contrast, and the layout supports system, light, dark and narrow-screen modes.

The CLI exposes the same project files and state:

```bash
fettle file list --project ../my-subnet
fettle file read schemas/task.json --project ../my-subnet --json
fettle file write schemas/task.json --project ../my-subnet --content '{"type":"object"}' --create
fettle file search "task" --project ../my-subnet
fettle file draft save schemas/task.json --project ../my-subnet --content '{"type":"object"}'
fettle project export ../my-subnet --output ../my-subnet.zip
```

Edits to existing files need the current `sha256:` value from `fettle file read` (`--if-match`); new files need `--create`. This prevents Fettle from silently overwriting a change made by another process. `fettle project import SOURCE --destination DEST` copies a local source tree for review, lists license/dependency manifest paths, and does not run it. Imports and exports omit known environment, wallet, key, VCS, runtime and dependency directories/files; they are bounded, but this is not a formal secret scanner.

Project tests run only after explicit consent and only inside Linux bubblewrap with the network namespace disabled, host environment cleared, a filtered read-only source snapshot, quota-limited scratch space, resource limits and bounded output:

```bash
fettle test --project ../my-subnet --allow-project-code --timeout 120
```

If bubblewrap is unavailable or its preflight fails, tests are blocked without an unsandboxed fallback. This runner currently supports Python `unittest` discovery; it does not run arbitrary shell commands.

The deterministic project and evidence contracts do not require an AI provider, API key or wallet. Chain execution requires Docker and the pinned official localnet image. The runner protocol blocks unattended mainnet writes; Fettle does not yet expose a chain mutation command.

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
