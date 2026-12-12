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
- **Signed HTTP signatures:** `bt.http_auth.sign(wallet, *, method, path, body=b"", receiver_ss58=None, nonce_ns=None)` and `verify(headers, body, *, method, path, self_hotkey_ss58, expected_crypto_type=None, max_age=10.0, allowed_skew=2.0, require_receiver=True, nonce_store=None, now_ns=None)` are present. `verify` intentionally has no implicit SR25519 fallback: it needs `expected_crypto_type` or a trusted `configure_verifier(receiver, trusted_sender_schemes=...)` registry. A direct signed/verify probe without that trusted registry returned `BadSignature: no trusted signature scheme configured for sender`; the service config now loads signer scheme from explicit local trusted config, never request headers. The post-commit process-boundary result is recorded in E008.
- **Native service intent:** `bt.SetService(netuid: int, url: str, hotkey_ss58: Optional[str] = None)`. SDK catalog intent is coldkey-signed and requires `netuid` and `url`; its official catalog caps URL at 256 bytes and says the empty URL removes it. Native `services` read is available. Actual local runtime execution and an official-client service call are recorded in E009.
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
- **Registration:** official `btcli subnets create` returned success at block 3, extrinsic `3-0002`, block hash `0xc841bba1e12b4374b3b17324c25778cf3398c79377c5b3bbafd60a02f66e18f6`, fee 0.001731779 local TAO and registration price 1,000 local TAO. The correctly queried block-info lists `SubtensorModule.register_network`; see `localnet-register-subnet.json` and `localnet-block-3.json`.
- **Activation:** official CLI returned success at block 4, extrinsic `4-0002`, block hash `0xfd5c35b2f78f437d54cd96559529e7a044f0c3bcfaddbfe2487e0aa63ba5174a`, fee 0.000172344 local TAO. Block-info lists `SubtensorModule.start_call`; typed current state reports `started`, identifies the owner and reports 3 neurons. See `localnet-activate-subnet.json`, `localnet-block-4.json` and `localnet-netuid-2-state-current.json`.
- **Finality:** `chain_getFinalizedHead` returned block 122. `chain_getBlockHash(3)` and `(4)` match the two receipt hashes, so both operations are ancestors of the observed finalized head. The raw observation is `localnet-finalized-head.json`. BTCLI supplies module/function summaries rather than fully decoded extrinsics; this evidence supports finalized dispatch plus state readback, not decoded call arguments.
- **Result:** G0.4 verified-localnet for actual CLI registration, activation, finalized canonical block inclusion and current `started` state on this disposable chain.

## E005 — Independent local participants and signing prerequisites

- Two distinct localnet participant coldkeys/hotkeys were registered as validator and miner via owner-enabled CPU PoW on netuid 2. Their public addresses and current metagraph are in `evidence/preflight/localnet-metagraph-after-participants.json`; secret wallet files remain under ignored `.runtime/wallets`.
- Each participant coldkey received 2 disposable local TAO from the public localnet Alice development account. The validator then staked 0.1 local TAO through an explicit localnet-only unshielded CLI path; receipt `localnet-validator-stake.json` reports success, extrinsic `36-0002`, fee 0.000869285 local TAO. No public-network funds were involved.
- Latest metagraph shows both participants active and the validator has stake, but `validator_permit` is false for all three neurons, axon endpoints are unset, subnet tempo is 360, and the current head is below the next epoch. Thus G0.5 is in progress, not passed. There is no signed task/evaluation or chain weight receipt yet.

## E006 — Initial signed local service and official-client compatibility probe

- A loopback-only CPU transform HTTP process runs on `127.0.0.1:8765`. The first `GET /health` returned HTTP 200 and `{"status":"ready","network":"local"}`. It uses official SDK v11 `bt.http_auth.verify`; no public chain operation or paid request is claimed.
- Its current manifest advertised `payments: []`. `btcli service show --document ...` rejected it with `the document ... has no gamma payment signed with btauth/1`. This is a real compatibility failure for the current document/client combination, not evidence that SetService is unsupported.
- Official service docs describe Gamma as consumption credit, with `btauth/1` signed calls and a balance endpoint. Gamma must not be presented as creator cash. Research of the installed SDK parser confirmed `btcli service show` requires a Gamma `btauth/1` payment with a non-empty balance URL. After adding this metadata and an explicit $0.00 pricing record to the local free service, `btcli service show --document` exited successfully and parsed its OpenAPI operation. No Gamma was minted, deposited or spent. The actual native publication and chain-based call are recorded in E009.

## E007 — Shared core contract implementation

- **Commit:** `87c79ed0daf68a6f28da1bcb11159eba7ade48be`. Implemented dependency-free Python types for project/network manifest, canonical JSON and SHA-256, safe project-relative file resolution, provenance-aware typed graph and impact traversal, allowlisted runner command envelope, trace event, evidence checksums and qualification rules, JSON Schema contracts, and a minimal CLI capability probe.
- **Verified locally:** 11 Python `unittest` cases pass, including schema cross-validation; CLI version, actual Docker/SDK doctor and manifest validation commands pass. This remains contract-level coverage only.
- **Not verified at this commit:** signed-request end-to-end flow, runner isolation, tenant isolation, secure wallet approval UI, persistent storage, Studio/API integration or production release qualification. E008 and E010 record subsequent local work.
- **Next:** continue those features beyond their tested contract foundations; the matrix records the actual acceptance gap for each.

## E008 — Committed signed HTTP process round

- **Code revision:** `3adc002558693bfef7d6ad1609c38719fa50e9b4`. The loopback service was restarted from this committed source before the test. Validator client PID `63232` and service PID `63097` were separate processes.
- **Network and request:** pinned local Subtensor genesis `0xd8e07f1f2e7d154389b305d62cce0021491fbc2235614a6c81d282d6418ffa77`, netuid 2. SDK v11 `btauth/1` signed `POST /v1/transform` was verified by the service. The deterministic `uppercase_exact_match_v1` evaluation compared `FETTLE LOCALNET TASK` with the returned text and scored `1.000`.
- **Controlled negative cases:** replay, payload mutation, invalid signature and wrong receiver each returned 401; trusted but unauthorized miner hotkey returned 403; a signed malformed body returned 400. Every case matched the expected result while the valid request succeeded.
- **Trace:** the raw result contains three trace events for request, response and evaluation; their NDJSON digest is `sha256:5e4c1a9d079e42c5da582bfaedb02db1a14add0730ed047fd5b2b86be1242d13`.
- **Official client follow-up:** after the restart, BTCLI discovered the on-chain service record and returned HTTP 200 for a signed call, with the local validator hotkey as caller. `gamma-spent` remained `"0"`.
- **Artifacts:** `evidence/integration/local-signed-round.json`, `cli-native-service-show.json`, `cli-native-services-readback.json`, `cli-native-service-call.json`, `cli-gamma-spent-after-call.json`, `local-service-document-digests.json`, `services.json`, `openapi.json`, `pricing.json`, `balance-validator.json`.
- **Limit:** this proves the HTTP/signature/evaluation process boundary in localnet. The service process is not an activated miner neuron; validator permit, axon discovery, incentive scoring and weights remain open.

## E010 — Contract hardening and local verification

- **Code revision:** `3adc002558693bfef7d6ad1609c38719fa50e9b4`. Contracts now validate complete network identities, reject unsafe endpoint/path edges, align runner/trace JSON schemas with Python serialization, bind non-fixture chain execution to a matching plan digest, block unattended mainnet chain and service calls, open evidence artifacts without following symlinks, and require evidence references to point at bundled artifacts. A plan digest is explicitly not human consent.
- **Verification:** editable local install succeeded; 15 `unittest` cases passed; `fettle --version` returned `fettle 0.1.0.dev0`; `fettle project-validate fettle.project.json` reported a valid manifest; Python compile checks passed.
- **Bounded secret-marker scan:** a pattern scan over workspace files, excluding `.git`, `.runtime` and `.venv`, found no PEM private-key markers, AWS access-key markers, long `sk-` tokens or `mnemonic=` assignments. Disposable local wallet files remain ignored and were not inspected. This is a marker scan, not a dedicated secret scanner; no browser bundle exists to scan.
- **Artifacts:** `evidence/integration/contract-suite-3adc002.txt`, `cli-smoke-3adc002.txt`, `secret-marker-scan-3adc002.json`.
- **Limit:** runner commands and evidence bundles are contract code; there is no runner executor, real user approval controller, frontend or release passport yet.

## E011 — Clean GitHub Actions core CI

- **Commit and runner:** public `main` was pushed to `ometere123/fettle` at `a2aee986302c8a02b20da198a0c12d5571a92f95`. GitHub Actions run `49041284544` checked out that exact commit on a clean hosted `ubuntu-26.04` runner with Python 3.12.16.
- **Result:** run conclusion `success`; editable local package install, schema validator install, all 15 contract tests and both CLI smoke commands passed. The run started `2026-12-12T23:38:50Z` and completed `2026-12-12T23:39:04Z`.
- **Evidence:** `evidence/ci/49041284544-summary.json`; public [workflow run and logs](https://github.com/ometere123/fettle/actions/runs/49041284544).
- **Runner warning:** the pinned checkout/setup-python actions target Node 20 and GitHub forced Node 24, with a deprecation warning. The job still passed; action runtime refresh is open.
- **Limit:** this is core CI only. It did not start Docker, install Bittensor, register a subnet, run signed HTTP or dispatch chain weights. G0.9 remains open until a hosted runner reproduces the localnet lifecycle.

## E009 — Native service publication and official consumer call

- **Service document:** the loopback-only service advertises one `btauth/1` OpenAPI operation and a balance endpoint. The operation is free on localnet: its pricing JSON says `price_usd: "0.00"`, the operation summary says no Gamma is charged, and its balance endpoint returns zero credit/usage. The service URL is `http://127.0.0.1:8765/services.json`; it is not a public endpoint.
- **Document/spec digests:** after commit `3adc002`, the service document fetched over HTTP hashes to `sha256:8e857cc86e4b6bc55d0bf3b4bdd87e02eab9de079e10a1f31436d6ee36ea1b1f`; its OpenAPI document hashes to `sha256:a4670dfdcf03fa7ef11608a6207f7b4546d3554fcd43588dcec3c8e454aa84b8`. Raw response bytes, zero-price record and validator balance response are retained in E008's service-document artifacts.
- **SDK plan/dispatch:** official SDK v11 `bt.SetService(netuid=2, url=..., hotkey_ss58=owner)` planned as a coldkey-signed owner operation with local fee `τ0.000143878`, `spend=None`, no violations. `bt.Subtensor.execute` succeeded at extrinsic `199-0002`, block hash `0x66fe04766a04d00657128f9c47128330c040e41e0edfa161e5c2395cd80da0ca`; the emitted `SubtensorModule.ServiceSet` event named netuid 2, the owner hotkey and exact URL.
- **Finality/state:** block-info 199 lists `SubtensorModule.set_service`; its block hash matches the execution result and is an ancestor of finalized head 200. Both BTCLI `query services` and SDK `read("services", netuid=2)` return the URL with `owner: true`. `btcli service show --netuid 2` identifies publisher `owner`, document/spec URLs and the fetched input schema.
- **Official call:** `btcli service call` without `--document` used the on-chain service record and signed with the local validator hotkey; it returned HTTP 200 and `PUBLISHED NATIVE SERVICE`. A second signed BTCLI call after commit `3adc002` also returned HTTP 200 (E008). No chain operation was executed by the call. A finalized `gamma-spent` read for that caller at the service is `"0"`; subnet `gamma_enabled` is false. No Gamma mint, deposit or spend occurred.
- **Client limitation:** installed BTCLI reports `pricing: null` even though the service document contains a pricing URL; its output does display the explicit free/no-Gamma operation summary. This is recorded as a client presentation limitation, not as proof that the URL was rendered.
- **Artifacts:** `localnet-set-service-receipt-summary.json`, `localnet-block-199.json`, `localnet-set-service-finality.json`, `localnet-services-after-set-service.json`, `localnet-services-sdk-readback.json`, `localnet-service-show-after-publication.json`, `localnet-service-call-after-publication.json`, `localnet-gamma-spent-after-call.json`; committed-revision document/spec/pricing/balance responses are under `evidence/integration/`.
- **Result:** G0.8 verified-localnet for the pinned local Subtensor runtime, owner-authorized SetService dispatch, finalized state readback and official client call. This does not establish Gamma payment, service availability beyond this local container, or public-network support.
