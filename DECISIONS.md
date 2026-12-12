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
