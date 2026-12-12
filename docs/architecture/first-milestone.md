# First milestone: shared contracts

This milestone builds the shared model required before product surfaces multiply:

1. `packages/contracts/project-manifest.schema.json` defines project kind, network identity, revision and schema references.
2. `fettle.core.contracts.IntelligenceGraph` holds typed nodes and provenance-bearing edges with deterministic impact traversal.
3. `fettle.runtime.protocol.RunnerCommand` is an operation enum and bounded envelope, never an arbitrary shell string.
4. `fettle.trace.TraceEvent` requires a sequence, project revision, network, source and payload digest.
5. `fettle.evidence` records required/optional checks, prevents unresolved checks from qualifying and writes a checksum-verifiable export.

The base core uses standard-library types so inspection and project validation remain available without installing the Bittensor SDK. JSON Schemas in `packages/contracts` are the intended Python/TypeScript interchange contract; CI will add schema conformance tests before SDKs are generated.

The official localnet launcher defaults to its documented slow-block mode. Fast blocks are an explicit local-only override (`FETTLE_LOCALNET_FAST_BLOCKS=true`). The SDK CLI’s shielded burned-registration inner transaction expired under fast blocks in this environment; unshielded retry was correctly rejected by the SDK. Slow blocks preserve the default signed/shielded registration path.

## Security boundary

These types do not establish process isolation, tenant isolation, secure wallet signing, SSRF protection or safe arbitrary repository execution. Those remain explicit acceptance items. In particular, a digest is an integrity identifier, not proof that the described observation is true.
