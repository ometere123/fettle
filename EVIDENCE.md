# Evidence register

Evidence records observations and their limits; artifacts are not claims of independent verification. No generated wallet, private key, provider credential or raw secret is included in this repository.

## E000 — Workspace, host and network preflight

- **Recorded:** 2026-12-12 UTC, this workspace, Debian GNU/Linux 13.7, x86_64, kernel `6.18.64`.
- **Workspace:** `/workspace` contained no checkout or files beyond empty environment folders. GitHub API identified `ometere123/fettle` as public, empty (`size=0`, no branches or contents). GitHub reports push/admin permission in its repository API response. `main` and `origin` were initialized locally; the first local commit is `87c79ed0daf68a6f28da1bcb11159eba7ade48be`; no remote push has been tested.
- **Resources observed:** 5 CPUs; 17 GiB RAM; 32 GiB filesystem, 28 GiB currently available after the localnet image pull; no swap. `nvidia-smi` is not installed, so GPU availability was not established.
- **Tools:** Python 3.12.14; Node 24.22.3; Docker CLI/server 29.9.2; Compose 2.40.3; Docker storage driver `vfs`; cgroup v2. The daemon is reachable.
- **Git identity:** effective local user config resolves to `Convert Your Bets <convertyourcodes@gmail.com>`; this is configuration observed in the environment, not an independently verified identity.
- **Outbound access:** GitHub API, official Bittensor docs, Python package index and GHCR all returned successfully. Dockerized Subtensor logged failed Drand endpoint requests; RPC continued producing blocks. The local container’s network access is therefore not assumed to match host access.
- **Artifacts:** `evidence/preflight/host.txt`, `evidence/preflight/repository.txt`, `evidence/preflight/localnet-rpc.json`, `evidence/preflight/public-rpc.txt`, `evidence/preflight/bittensor-v11.txt`, `evidence/preflight/btcli-tools.json`.

## E001 — Official localnet image and actual chain

- **Official source:** [Bittensor local development guide](https://www.bittensor.com/docs/guides/local-development) currently documents `ghcr.io/raofoundation/subtensor-localnet:devnet`, the local endpoint, precreated netuids 0 and 1, and a genesis-funded Alice development account. It explicitly says the known Alice seed is for localnet only.
- **Pulled reference:** `ghcr.io/raofoundation/subtensor-localnet:devnet` resolved on pull to immutable digest `sha256:6199daa887c28a3fcbc6524ba4e34a714ab9c0c9e181d1da90eca97c2f27cd9e`. The repo’s localnet script uses the digest, not the mutable tag.
- **Container:** `scripts/localnet.sh start` ran the digest-pinned image with Fettle ownership labels and port `127.0.0.1:9944 -> 9944`; Docker reported running/healthy. The node emitted actual imported blocks. `system_chain` returned `Bittensor`; `system_version` returned `4.0.0-dev-91ecc5cc1ee`; `state_getRuntimeVersion` reported `specVersion=502`, `transactionVersion=3`; `system_health` returned `isSyncing=false`.
- **Current chain identity:** after a deliberate local reset, genesis hash `0xd8e07f1f2e7d154389b305d62cce0021491fbc2235614a6c81d282d6418ffa77`; the current observation is head block 72. The SDK’s typed `read("subnets")` observed image-provided netuids 0 `started` and 1 `registered`; neither is counted as a Fettle-created subnet. The earlier genesis `0x1a70…` was a separate disposable run and is not the chain used by the current registration evidence.
- **Local economics:** `btcli subnets create-cost --network local --json` returned a current localnet quote of `τ1,000.000000000`. Official docs say the Alice development account is funded with 1,000,000 local TAO. This is disposable local-chain value and does not establish any public-network balance or funding.
- **Limitations:** `nvidia-smi` is unavailable. A prior fast-block experiment produced blocks while Drand HTTP requests timed out and exposed a shielded burned-registration expiry; it was reset and is not the chain used by current evidence. Commit/reveal semantics remain untested.
- **Current G0.2:** verified-localnet for immutable image pull, reachable daemon, managed container, loopback binding, RPC, genesis, runtime and health. See `evidence/preflight/localnet-rpc.json`.

## E002 — SDK v11, BTCLI, signed HTTP and service interfaces

- **Installed in untracked local `.venv`:** official `bittensor==11.3.11`; BTCLI reports `11.3.11`. The package index catalog currently lists 11.3.11 as the highest version observed on 2026-12-12. `pyproject.toml` pins this exact version in the optional `bittensor` extra. No legacy `bittensor-cli`/`bittensor_wallet` package was installed.
- **BTCLI catalog:** `btcli tools` returned 110 operations in `evidence/preflight/btcli-tools.json`. The current CLI exposes `btcli subnets create/register` and `btcli service list/show/call`; the generated catalog includes `set_service`, `set_weights`, `commit_weights` and `reveal_weights`.
- **Observed v11 API:** `bt.Subtensor(network=...)` exposes `.read`, `.plan` and `.execute`; `.get_current_block()` is absent. `client.read("timestamp")` returned a real local block/time; `client.read("subnets")` returned the current local subnet state. The official read registry includes typed `services`, `metagraph`, `subnet_state` and `weights` reads.
- **Signed HTTP signatures:** `bt.http_auth.sign(wallet, *, method, path, body=b"", receiver_ss58=None, nonce_ns=None)` and `verify(headers, body, *, method, path, self_hotkey_ss58, expected_crypto_type=None, max_age=10.0, allowed_skew=2.0, require_receiver=True, nonce_store=None, now_ns=None)` are present. Signature inspection is not signed-request end-to-end verification.
- **Native service intent:** `bt.SetService(netuid: int, url: str, hotkey_ss58: Optional[str] = None)`. SDK catalog intent is coldkey-signed and requires `netuid` and `url`; its official catalog caps URL at 256 bytes and says the empty URL removes it. Native `services` read is available. Runtime execution and an official-client service call are still pending.
- **Weight semantics:** v11 catalog offers `set_weights`, `commit_weights` and `reveal_weights`; catalog notes current subnets may use timelocked commit/reveal, and read `weights` reflects revealed state. An observed commit cannot be reported as applied/final weights.
- **Authoritative references:** [SDK docs and migration](https://www.bittensor.com/docs/migration), [local development](https://www.bittensor.com/docs/guides/local-development), [signed requests](https://www.bittensor.com/docs/guides/signed-requests), [services](https://www.bittensor.com/docs/guides/services), [Gamma](https://www.bittensor.com/docs/guides/gamma), [SetService transaction](https://www.bittensor.com/docs/tx/set-service). The official docs expose raw Markdown through the `.md` URLs; dated URLs and observed behavior are recorded here rather than redistributing their text.

## E003 — Public RPC read probes

- `btcli query timestamp --network finney --json` succeeded at block 9,709,045 on 2026-12-12; this is one live read, not a complete mainnet explorer integration.
- `btcli query timestamp --network test --json` succeeded at block 8,647,386 on 2026-12-12; this is one testnet read, not write funding or service-capability verification.
- `btcli subnets list --network test --json` returned public subnet data. `btcli subnets create-cost --network test --json` returned a 1.0 TAO registration quote. No owner-funded testnet wallet is available; no write was attempted.
- No public transaction, payment or deployment was attempted.
- This verifies public RPC connectivity and a current read only. A testnet signer/balance was not supplied, and no testnet write or service publication was attempted. Public funding and service capability remain blocked/unverified.

## E004 — Real local subnet registration and activation

- **Network:** pinned localnet image at current genesis `0xd8e07f1f2e7d154389b305d62cce0021491fbc2235614a6c81d282d6418ffa77`; actual dynamic netuid 2.
- **Signer:** official development Alice coldkey (public test key, localnet only) and a generated owner hotkey under ignored `.runtime/wallets`. No user-owned wallet or key was used.
- **Registration:** official `btcli subnets create` returned success at block 3, extrinsic `3-0002`, block hash `0xc841bba1e12b4374b3b17324c25778cf3398c79377c5b3bbafd60a02f66e18f6`, fee 0.001731779 local TAO and registration price 1,000 local TAO. Raw result: `evidence/preflight/localnet-register-subnet.json`.
- **Activation:** official CLI returned success at block 4, extrinsic `4-0002`, block hash `0xfd5c35b2f78f437d54cd96559529e7a044f0c3bcfaddbfe2487e0aa63ba5174a`, fee 0.000172344 local TAO. Follow-up official typed reads report `started`; current subnet state identifies owner and reports 3 neurons. Raw result: `evidence/preflight/localnet-activate-subnet.json`, `localnet-netuid-2-state-current.json`.
- **Verification limit:** BTCLI `block-info` does not take a positional block argument; an attempted read with that syntax failed before querying. The success receipts and current typed state are evidence, but historical extrinsic decoding/finality proof remains incomplete. Correctly query historical blocks with `--block` before stronger finality claims.
- **Result:** local subnet registration and activation were actually exercised and current state is `started`; `verified-localnet` is limited to CLI success plus live state readback.

## E005 — Independent local participants and signing prerequisites

- Two distinct localnet participant coldkeys/hotkeys were registered as validator and miner via owner-enabled CPU PoW on netuid 2. Their public addresses and current metagraph are in `evidence/preflight/localnet-metagraph-after-participants.json`; secret wallet files remain under ignored `.runtime/wallets`.
- Each participant coldkey received 2 disposable local TAO from the public localnet Alice development account. The validator then staked 0.1 local TAO through an explicit localnet-only unshielded CLI path; receipt `localnet-validator-stake.json` reports success, extrinsic `36-0002`, fee 0.000869285 local TAO. No public-network funds were involved.
- Latest metagraph shows both participants active and the validator has stake, but `validator_permit` is false for all three neurons, axon endpoints are unset, subnet tempo is 360, and the current head is below the next epoch. Thus G0.5 is in progress, not passed. There is no signed task/evaluation or chain weight receipt yet.

## E006 — Initial signed local service and official-client compatibility probe

- A loopback-only CPU transform HTTP process is running on `127.0.0.1:8765`. `GET /health` returned HTTP 200 and `{"status":"ready","network":"local"}`. It uses official SDK v11 `bt.http_auth.verify`; no chain publication or paid request is claimed.
- Its current manifest advertised `payments: []`. `btcli service show --document ...` rejected it with `the document ... has no gamma payment signed with btauth/1`. This is a real compatibility failure for the current document/client combination, not evidence that SetService is unsupported.
- Official service docs describe Gamma as consumption credit, with `btauth/1` signed calls and a balance endpoint. Gamma must not be presented as creator cash. No Gamma was minted, deposited, or spent in this probe.

## E007 — Shared core contract implementation

- **Commit:** `87c79ed0daf68a6f28da1bcb11159eba7ade48be`. Implemented dependency-free Python types for project/network manifest, canonical JSON and SHA-256, safe project-relative file resolution, provenance-aware typed graph and impact traversal, allowlisted runner command envelope, trace event, evidence checksums and qualification rules, JSON Schema contracts, and a minimal CLI capability probe.
- **Verified locally:** 11 Python `unittest` cases pass, including schema cross-validation; CLI version, actual Docker/SDK doctor and manifest validation commands pass. This remains contract-level coverage only.
- **Not verified yet:** signed-request end-to-end flow, runner isolation, tenant isolation, secure wallet approval UI, persistent storage, Studio/API integration or production release qualification.
- **Next:** continue those features beyond their tested contract foundations; the matrix records the actual acceptance gap for each.
