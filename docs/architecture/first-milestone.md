# First milestone: shared contracts

This milestone builds the shared model required before product surfaces multiply:

1. `packages/contracts/project-manifest.schema.json` defines project kind, network identity, revision and schema references.
2. `fettle.core.contracts.IntelligenceGraph` holds typed nodes and provenance-bearing edges with deterministic impact traversal.
3. `fettle.runtime.protocol.RunnerCommand` is an operation enum and bounded envelope, never an arbitrary shell string. It binds chain work to a typed network identity and reviewed plan digest.
4. `fettle.trace.TraceEvent` requires a sequence, project revision, network, source and payload digest.
5. `fettle.evidence` records required/optional checks, prevents unresolved checks from qualifying and writes a checksum-verifiable export.

The base core uses standard-library types so inspection and project validation remain available without installing the Bittensor SDK. JSON Schemas in `packages/contracts` are the intended Python/TypeScript interchange contract; CI will add schema conformance tests before SDKs are generated.

The official localnet launcher defaults to its documented slow-block mode. Fast blocks are an explicit local-only override (`FETTLE_LOCALNET_FAST_BLOCKS=true`). The SDK CLI’s shielded burned-registration inner transaction expired under fast blocks in this environment; unshielded retry was correctly rejected by the SDK. Slow blocks preserve the default signed/shielded registration path.

The first local product slice adds one project workspace used by the CLI and loopback Studio. File writes use digest compare-and-swap, drafts preserve conflict state, source imports do not execute code, and exports include per-file digests. Project tests require explicit consent and run against a read-only filtered snapshot with a networkless PID namespace and quota-limited scratch. This remains a short-lived test command, not a managed runner service.

## Security boundary

These types do not establish process isolation, tenant isolation, secure wallet signing, SSRF protection or safe arbitrary repository execution. Those remain explicit acceptance items. A reviewed plan digest is only an input-binding value, not proof of human approval. The unattended runner rejects mainnet chain execution and mainnet service calls; a local signer controller must verify a real user approval before any future executor dispatches financial or other sensitive operations. A digest is an integrity identifier, not proof that the described observation is true.
