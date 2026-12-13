# Fettle

Fettle is an open-source developer operating system for building and operating Bittensor software. Its shared core is a versioned project manifest, a provenance-aware Intelligence Graph, an allowlisted runner protocol, typed traces and portable evidence. The CLI and Studio are views over those same contracts.

The repository has shared contracts, a local project/editor slice, deterministic CPU starters and real localnet feasibility evidence. A fast-block genesis has a real signed process round but no applied weight readback or registered axon. On a separate slow-block genesis, an authorized disposable validator set a weight that was verified at finality; native service publication and call were verified on another disposable localnet genesis. These chain states are labeled separately. Public deployment, independent reproduction and developer feedback remain open. See [PROGRESS.md](PROGRESS.md), [EVIDENCE.md](EVIDENCE.md) and [BLOCKERS.md](BLOCKERS.md) for exact status.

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

Fettle includes three deterministic CPU starters with runnable local HTTP processes and their own tests:

```bash
fettle starter list
fettle starter evaluate classify --input '{"text":"validator outage"}' --json
pip install -e '.[bittensor]'
fettle starter serve transform --help
```

The starters transform text, rank supplied documents by lexical overlap, or apply transparent classification rules. `starter serve` binds only to loopback, requires an explicit `btauth/1` caller allowlist, and reports that it is not chain-published; it does not spend Gamma or perform chain operations.

Project tests run only after explicit consent and only inside Linux bubblewrap with the network namespace disabled, host environment cleared, a filtered read-only source snapshot, quota-limited scratch space, resource limits and bounded output:

```bash
fettle test --project ../my-subnet --allow-project-code --timeout 120
```

If bubblewrap is unavailable or its preflight fails, tests are blocked without an unsandboxed fallback. This runner currently supports Python `unittest` discovery; it does not run arbitrary shell commands.

For a persistent test job, use `fettle runner start --project ../my-subnet --allow-project-code --json`, then `fettle runner status JOB_ID`, `fettle runner logs JOB_ID`, or `fettle runner cancel JOB_ID`. After a worker interruption, `fettle runner recover JOB_ID --allow-project-code` starts a fresh job with renewed consent. Studio offers the same test operation, status, output, cancellation and interrupted-job recovery. Results and job state persist locally; logs become available when the job finishes. The persistent runner currently executes only sandboxed Python tests and does not orchestrate the chain lifecycle.

Academy includes one executable local CPU lesson. `fettle academy show first-transform` explains how to create the exercise file, and `fettle academy check first-transform --project ../my-subnet` runs the real starter and compares its result. Studio provides the same check in the project context panel. A failed comparison is reported as failed; lesson progress is not yet persisted.

`fettle relay generate --destination ../my-consumer` creates a new signed local starter consumer without copying credentials. See [the local consumer guide](docs/relay/local-consumer.md). [Declared project graph documentation](docs/graph.md) describes evidence freshness and its current qualification limits.

The deterministic evaluator compares JSON responses without model calls. Weight planning normalizes positive scores and enforces the caller-supplied cap; the plan is unsigned and never submits a chain operation. The cap must come from current, official subnet hyperparameters before a human uses any plan for a chain operation:

```bash
fettle evaluate compare --input '{"expected":{"result":"ok"},"actual":{"result":"ok"}}' --json
fettle weights plan --input '{"scores":{"0":"1","1":"0.5","2":"0.5"},"max_weight":"0.4"}' --json
```

This current metric is exact JSON match (score 0 or 1); it is a reproducible baseline, not a semantic or model-quality score. The plan labels its network as unselected and its dispatch as not submitted.

For a local chain, bind a local project to the actual loopback Subtensor genesis. This reads the chain and updates only that project's manifest; it does not sign or submit an extrinsic. After binding, `chain-plan` reads the active subnet's weight limit and eligible UIDs at one finalized snapshot, then produces another unsigned plan:

```bash
pip install -e '.[bittensor]'
fettle network bind-local --project ../my-subnet --endpoint ws://127.0.0.1:9944 --json
fettle weights chain-plan --project ../my-subnet --netuid 2 --input '{"scores":{"1":"1"}}' --json
```

Local binding rejects non-loopback endpoints, non-local projects and a changed genesis. The chain plan records its finalized block/hash, parameter digest and project manifest digest. It does not access a wallet, spend Gamma or submit weights. Testnet and mainnet chain-plan reads are not enabled by this command yet.

`apply-local` adds a two-step, local-only path through the official SDK. The first invocation quotes the SDK operation under a 0-TAO policy, identifies the local chain and prints a review digest plus an expiry epoch without loading a private key. The approval expires after five minutes. After reviewing the chain, netuid, weights, signer names and fee quote, repeat the exact command with both `--confirm-digest sha256:...` and `--confirm-expires-at <epoch>`. The digest covers the expiry; stale or changed plans fail closed. Fettle submits once without retries, waits for finality, then reads the signing hotkey's applied weights and pending commits. If the process loses the RPC response, it reports an unknown outcome and instructs you to read chain state before retrying.

```bash
fettle weights apply-local --project ../my-subnet --netuid 2 \
  --input '{"scores":{"1":"1"}}' --wallet localnet-alice --hotkey owner \
  --wallet-path .runtime/wallets --json
# Review the approval_digest and operation details in the output, then:
fettle weights apply-local --project ../my-subnet --netuid 2 \
  --input '{"scores":{"1":"1"}}' --wallet localnet-alice --hotkey owner \
  --wallet-path .runtime/wallets --confirm-digest sha256:... \
  --confirm-expires-at <epoch> --json
```

The command accepts loopback localnet projects only, requires the pinned SDK and a zero-fee quote, and does not expose remote-network or Gamma operations. The wallet path is local and never included in the review output. This command does not support commit/reveal yet; the result is either applied direct weights, a pending on-chain commit, or an explicit unreconciled state.

The deterministic project and evidence contracts do not require an AI provider, API key or wallet. Chain execution requires Docker and the pinned official localnet image. The runner protocol blocks unattended mainnet writes; the only current mutation command is gated to a human-approved, zero-fee loopback localnet operation.

To manage the pinned, loopback-only Subtensor localnet:

```bash
scripts/localnet.sh start
scripts/localnet.sh status
scripts/localnet.sh stop
```

The default uses official slow blocks and the named `fettle-slowlocalnet-data` Docker volume. The launcher verifies the pinned image, block mode and selected volume before reusing a managed container. Set `FETTLE_LOCALNET_VOLUME` to choose another named local volume. Fast blocks are an explicit disposable-chain option; changing the mode requires a confirmed reset and a separate volume. The reset prompt removes only the selected Fettle container and volume.

## Development

```bash
pip install -e '.[test]'
python -m unittest discover -s tests -v
pip install -e '.[bittensor]'
python scripts/check-starters.py
```

Network operations are network-scoped and evidence distinguishes observed, reproduced, fixture and simulated data. See [docs/architecture/first-milestone.md](docs/architecture/first-milestone.md) for current contract boundaries.

## Product scope

All three levels remain in scope. The full feature matrix is tracked in [PROGRESS.md](PROGRESS.md). Third-party SDK, localnet, wallet and service behavior remains conditional on verification against current official sources and a real runtime. Review the supplied product and implementation contracts before making product-scope changes.

For the current engineering checkpoint and next executable task, see [CONTINUATION.md](CONTINUATION.md).
