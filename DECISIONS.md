# Decisions

## D001 — Shared deterministic contracts first

**Decision:** Establish the project manifest, graph types, runner command envelope, trace event and evidence check contract before building product surfaces.

**Reason:** The product contract requires one project model, execution protocol and evidence model across CLI, Studio, portal, CI and later SDK/MCP integrations.

**Trade-off:** This initial implementation is intentionally smaller than the full product. It has no chain execution side effects yet.

## D002 — Keep base runtime dependency-free

**Decision:** The Fettle core and CLI use the Python standard library. Bittensor v11 is an optional, exact-pinned extra during feasibility work.

**Reason:** Deterministic local capabilities must work without AI, paid services, credentials or heavyweight chain dependencies. Pin SDK separately after API and runtime conformance are checked.

## D003 — Fail closed for mainnet mutations

**Decision:** The runner contract rejects mainnet chain execution and mainnet service calls. Allowed non-mainnet chain execution carries a reviewed-plan digest equal to its input digest; this is an integrity binding only, not human authorization.

**Reason:** Mainnet reads and user-authorized signer flows are distinct from unattended execution. This contract is an early guard, not a complete wallet approval system; no chain executor may treat the digest as consent.

## D004 — Slow-block localnet is the safe registration default

**Decision:** Start the official Subtensor localnet with its documented `False --no-purge` options unless `FETTLE_LOCALNET_FAST_BLOCKS=true` is explicitly set for disposable local development.

**Evidence:** The first shielded burned-registration attempt on the fast runtime returned `ShieldInnerExpired`; state reconciliation confirmed no participant registration. SDK v11 rejects unshielded burned registration. The official local-development guide documents 12-second blocks with `False`.

**Trade-off:** Shielded chain operations take longer. Keeping the default shield path avoids weakening the transaction policy to accommodate an unsuitable fast-block runtime.

## D005 — Keep local economic experiments explicitly isolated

**Decision:** The one unshielded validator stake used during the preflight was limited to the disposable localnet, with official CLI output and chain readback. Mainnet writes remain blocked by the runner policy; no public stake, registration or payment was attempted.

**Reason:** The official local signer path must be exercised without presenting local disposable value as public economics or quietly weakening mainnet policy.

**Trade-off:** This is only a local feasibility probe. Wallet approval UX, exact fee/amount binding, Gamma flows and replay-safe recovery remain unimplemented.

## D006 — Local Studio and editor share the project workspace

**Decision:** Use one filesystem-backed workspace service for CLI and loopback Studio. Writes are digest compare-and-swap operations; imports copy source for review without executing it; exports include file digests and omit known secret/runtime/dependency paths.

**Reason:** F01/F03 require the terminal and Studio to edit the same real project state, with conflicts and drafts handled explicitly.

**Trade-off:** This is a local single-user project store. It does not provide remote persistence, tenant isolation, a public portal, or a comprehensive secret classifier.

## D007 — Restrict project tests to read-only source and bounded scratch

**Decision:** Require explicit project-code consent and Linux bubblewrap. Run a filtered snapshot with no network, read-only source, 16/64/128 MiB tmpfs caps for home/workspace/tmp, process and address-space limits, wall deadline, output-file cap and cleanup.

**Reason:** Testing an imported repository executes untrusted code. A shell allowlist alone does not constrain file, network or resource effects.

**Trade-off:** Projects needing writes must use `/workspace` or `/tmp`, which are disposable and quota-limited. Missing bubblewrap blocks execution with no unsandboxed fallback.

## D008 — Keep fastnet failures visible

**Decision:** Preserve the fast-block localnet results as a separate genesis, report the accepted-but-unapplied weight commit as failed, and keep endpoint publication blocked after the runtime rejects loopback IP.

**Reason:** Transaction inclusion and local HTTP success do not establish weight application or provider discovery. The Drand clock and address constraints are part of the observed runtime behavior.

**Trade-off:** G0.5/G0.7 stay open until a routable runner and compatible reveal schedule are reproduced. No fake public endpoint or weight state is introduced.

## D009 — Keep the three CPU starters deterministic and local

**Decision:** Provide transform, lexical retrieval and rule-based classification through one loopback-only `btauth/1` process protocol. Label these as unpublished, local services with no Gamma use.

**Reason:** The starter acceptance needs useful real CPU workloads and runnable service processes without paid models, GPU access or invented chain/payment claims.

**Trade-off:** Retrieval is lexical rather than embedding-based, and classification rules are intentionally inspectable. These starters do not establish provider discovery or native chain publication.

## D010 — Isolate fast and slow localnet data

**Decision:** Default the official pinned localnet launcher to a named slow-block volume. Refuse to start, stop or reset a container if the requested image, block mode or data volume does not match.

**Reason:** The fast localnet's 10-block admin freeze window prevented parameter changes and its weight reveal was not applied. Preserving that state while opening a separate slow-block path retains the failure evidence and protects the alternate chain volume.

**Trade-off:** Switching a managed container's runtime mode requires explicit confirmation and a selected volume; concurrent block modes require separate container/port configuration.

## D011 — Bound sandbox processes relative to the shared host UID

**Decision:** Count the host UID's current tasks before launching a bounded test worker, then set its `RLIMIT_NPROC` to that baseline plus a fixed 128-task worker allowance. Pass that same cap into the isolated test environment so nested Fettle runner checks do not lower it based on the PID namespace's incomplete `/proc` view.

**Reason:** The Cloud workspace runs multiple services under a shared UID. A fixed 128-process RLIMIT was below the existing per-UID task count and caused bubblewrap's PID namespace to fail with `EAGAIN`, despite the worker itself needing only bounded subprocess capacity.

**Trade-off:** This is a per-UID ceiling, not a cgroup quota; the worker is allowed up to 128 additional tasks beyond the measured baseline. The worker still has a wall timeout, CPU/address-space/file limits, bounded output and isolated PID/network namespaces.

## D012 — Start evaluation with exact JSON and unsigned bounded plans

**Decision:** Use a transparent exact-JSON-match score with digested expected/actual values, then normalize positive scores proportionally under an explicit maximum weight. Keep score and weight values in exact Decimal/string form, and mark every generated plan `not-submitted` with no network selected.

**Reason:** A reproducible non-AI baseline can be exercised against real starter processes without inventing semantic quality, chain state or Gamma use.

**Trade-off:** Exact match does not measure semantic correctness. The generic planner's cap is caller-supplied; only the local chain planner binds its cap to a finalized SDK snapshot. F10 remains incomplete until an actual authorized chain operation is reconciled to state.

## D013 — Bind local projects to verified chain genesis before planning

**Decision:** Local chain planning is available only to a project explicitly in local mode, bound to a loopback Subtensor endpoint and its genesis hash. Planning rechecks that identity, reads hyperparameters and active neurons at one finalized block through the pinned Bittensor v11 SDK, uses the on-chain weight limit, and emits a digested unsigned plan. Binding changes only the project manifest using compare-and-swap; neither command accesses a wallet or submits a chain operation.

**Reason:** A score plan must be scoped to the exact chain identity and state it was derived from. Re-reading one finalized snapshot and rejecting genesis changes avoids silently applying stale limits to a different local chain.

**Trade-off:** The command is intentionally local-only; testnet/mainnet reads and weight dispatch require separate reviewed flows. The pinned Subtensor node prunes genesis state, so genesis is read through standard `chain_getBlockHash(0)` JSON-RPC; all finalized block and subnet data use the official typed SDK API.

## D014 — Isolate clean hosted localnet preflight from mutation jobs

**Decision:** Run the pinned official Subtensor image in its own hosted CI job, verify its genesis/finalized-head read through the pinned SDK, and upload that result as a separate artifact. Keep this preflight job read-only and separate from CPU starter integration.

**Reason:** A clean CI environment can prove that its Docker daemon can start the exact runtime and that its RPC identity is reachable without introducing disposable signer material or reporting a successful container start as a completed chain lifecycle.

**Trade-off:** This is only an infrastructure smoke. G0.9 remains open until hosted automation performs and reconciles subnet, participant, service and weight operations using isolated development identities.
