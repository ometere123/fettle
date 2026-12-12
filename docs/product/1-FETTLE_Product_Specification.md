# FETTLE

## Product specification | Builder edition

**Version 1.0 | 12 December 2026 | Track 2: Developer Tools & Infrastructure**

**Product:** The operating system for decentralized intelligence.  
**Promise:** Discover, learn, design, build, execute, verify, compose, release, operate and distribute Bittensor intelligence from one coherent workspace.  
**Budget:** No mandatory incremental cash expenditure. Bring your own compute, credentials and funded wallet only where needed.  
**Status:** Approved product direction, not an implemented or validated system. Every example and acceptance target in this package is prospective until evidence exists.

### How to use this specification

This document defines product behavior and scope. Read it together with the Technical Handover, Implementation Requirements, Design and UX, and Master Builder Prompt. Those documents elaborate implementation contracts, tests and interaction standards. If they conflict, prioritize security, financial consent, truthful evidence and zero mandatory expenditure, then document the conflict and its resolution. Never silently narrow the approved scope. All Levels 1-3 are retained; only platform-funded resources and unverified production availability are conditional.

## 01 | Mission and competitive position

### The actual problem

Bittensor development spans multiple boundaries: commodity definition, protocol design, off-chain miner and validator software, on-chain state and economic incentives, service interfaces, consumer applications and operations. Developers must coordinate Python dependencies, identities, networking, local or public chains, runtime processes, tests, manifests, deployment infrastructure and observability. SDK v11 changes many historical API and networking patterns; obsolete examples and generated code can be wrong even when syntactically valid.

Existing tools solve valuable pieces. The official SDK and BTCLI are authoritative for chain operations; the official localnet is the reference execution environment. TaoWire addresses networking and migration; Assay focuses on incentive auditing; simnet models chain behavior; BTAUTH Lab tests signed HTTP; bt-ready analyzes compatibility; TensorSim models incentives; established explorers provide network data. Fettle must make their strengths accessible inside an integrated engineering lifecycle, not duplicate their best work or misrepresent them as inferior.

### DevStation as the quality benchmark

DevStation's public repository at the reviewed commit `6c78c0ad5632bcedece75202d1736637c75a45ad` demonstrates a browser console, LaunchKit, transaction inspection, explorer, coding agent, installable interactive CLI, app generation and preview, wallet approval, publishing, marketplace, docs and ecosystem participation. It uses existing explorer infrastructure, browser compilation, remote sandboxes, scoped AI budgets and capped publishing. The project registry explicitly distinguishes self-reported deployment records from independently verified fact. We have reviewed selected core implementations and the full file inventory, not independently audited all production features or operating expenses.

Fettle's competitive axis is not a larger menu or a cosmetic copy. It is a connected dependency and evidence model that coordinates distributed intelligence, including changes across code, processes, requests, evaluation, weight submissions, service interfaces, applications and releases. DevStation sets the bar for polish, CLI quality, ease of onboarding and breadth. Fettle should exceed it in Bittensor-specific lifecycle coherence, observability and reproducibility. Existing adoption, paid infrastructure and market maturity cannot be manufactured.

### Who uses Fettle

| Persona | Job to be done | Successful outcome |
|---|---|---|
| New Bittensor builder | Learn and build without getting lost in tooling | Runs a real localnet starter and can explain the result |
| Subnet architect | Define a commodity and incentive system | Editable, executable specification and qualified implementation |
| Miner engineer | Develop and diagnose production logic | Reproduce a task, fix a fault and verify a response |
| Validator engineer | Evaluate work and submit weights | Trace scores to a valid finalized chain operation |
| Application developer | Consume existing subnet intelligence | Test an operation, generate a client and deploy an app |
| Reviewer / operator | Assess and maintain a release | Inspect evidence, compare revisions, investigate incidents |
| Component author | Publish reusable software or service integrations | Versioned package, compatibility and verifiable release passport |

## 02 | Product contract and scope

### One product, eight capabilities

| Capability | Primary job | Shared artifact |
|---|---|---|
| Academy | Learn through executable exercises | Lesson-linked project and evidence |
| Foundry | Design and implement | Project specification, code, graph |
| Reactor | Execute and test | Environment, run, trace |
| Intelligence | Assist, repair and verify | Scoped agent plan, patch, test result |
| Relay | Discover and compose services | Service identity, schema, workflow |
| Launch | Package, qualify, deploy and publish | Release passport, deployment receipt |
| Sentinel | Monitor and operate | Health sample, incident, change plan |
| Commons | Share, collaborate and distribute | Component version, contribution, passport |

The Intelligence Graph, Trace Engine, Time Machine, wallet and network inspection, SDKs, CLI and MCP are cross-cutting capabilities. They must operate on the same authoritative project model; they are not parallel products. The public portal, local Studio, browser cloud workspace and terminal should use the same terminology, contracts and evidence. A project may start with a subnet or a consuming application; neither must require the other to exist first.

### Priority levels are delivery sequencing, not deletion

| Level | Required delivery |
|---|---|
| 1: Technical core | Foundry, Reactor, Intelligence Graph, Trace Engine, real localnet, native service integration, CLI, reproducibility, provider-to-consumer flow |
| 2: Developer OS | Native bounded agent, Time Machine, multi-service composition, application builder, release passports, publishing integrations, Academy |
| 3: Ecosystem | Sentinel, team workflows, Commons, profiles, verified achievements, reusable assets, native service commerce and portable execution |

All three levels are in scope. A level may contain conditional operations (e.g., funded public transactions, remote compute, paid API calls) that must be implemented as properly gated and testable pathways, not advertised as available without prerequisites. A missing component must be explicitly reported as a blocker or incomplete feature. Do not lower release standards to ship breadth.

### Financial boundaries

No platform-funded mainnet registration, gas sponsorship, faucet treasury, commercial API credits, always-on GPU/CPU cluster, unlimited public AI proxy, global archival indexer, or unlimited managed hosting/monitoring. No custom Fettle token. Use public data with bounded access, free-tier hosting within eligibility, local and user-owned runners, public CI, user-authorized provider credentials and existing native service payment mechanisms. Production commercial marketplace settlement and independently commissioned audits are conditional; no unreviewed funds-handling contract on mainnet. An unpaid local software feature is not equivalent to a free hosted service.

### Network contract

| Network | Intended experience | Required behavior |
|---|---|---|
| Localnet | Full real chain and isolated CPU reference systems | Default write/testing mode; prefunded disposable identities; exact pinned image and genesis; no real value |
| Public testnet | Public integration and deployment proof | Explicit network selection, funding and runtime capability checks; real public receipts only |
| Mainnet (Finney) | Production network discovery, service use and owner-authorized operations | Default public reads; no implicit mutations; explicit wallet approval, cost, network and policy checks |
| Devnet | Optional version/capability validation | Explicitly labeled; never infer a capability merely from the name |

Every project, address, receipt, run, service, balance and cache entry must be network-scoped. Use the actual genesis hash and runtime information, not just a label. Localnet is real Subtensor software but not public testnet. Offline fixture data and simulation are separate from all four. A mode switch cannot silently reuse a signer, pending transaction, cache, credential or evidence. Mainnet registration is user-funded; Fettle estimates and guides, never subsidizes or executes without authorization.

## 03 | The complete user experience

### Entry and first success

The landing page gives a clear choice: Start building, Learn Bittensor, Explore services, or Inspect a verified example. A signed-out visitor can read docs, browse public evidence and explore public data without creating a wallet. An accessible setup wizard detects whether a local runner, private Codespace or compatible external runner is available. Offer copyable installation, a guided doctor report and a path to public demo evidence if no compute is available. Never show a dead Run button or a disguised simulation.

First-run flow: choose a CPU starter, specify the task, inspect generated files, connect a runner, create a local environment, observe live processes and signed requests, evaluate responses, submit weights when runtime permits, verify the outcome, then open the generated consumer app. The user should understand what was run, where, at what cost and what remains unverified.

### Workspace mental model

A persistent workspace opens a project with a project switcher, network badge, runner status, revision and evidence status. Left navigation exposes files and system graph; main area switches between editor, design, runtime, service workflows, tests, deployments and monitoring. A bottom terminal/log area and a contextual agent/inspector panel are collapsible. Global commands work from the same project context. Mobile replaces dense multi-pane layout with accessible tabs and sheets, not horizontal clipping.

### Journey A: Build a new subnet

1. Define the commodity, task inputs/outputs, validation conditions, scoring policy, participant requirements, service contract and acceptance tests.
2. Generate an editable project with real implementation, dependencies, docs, test fixtures, configuration and deployment manifests. Review before writing; Git checkpoint.
3. Run preflight. Start pinned localnet, create disposable wallets, provision participants and activate subnet. Show chain lifecycle and role readiness rather than just spinner.
4. Run actual miner and validator processes, submit tasks, collect responses, calculate scores and weight vectors, then perform valid on-chain operations.
5. Introduce a controlled local fault. Inspect trace, explain the failure, edit or review an agent-proposed patch, rerun original experiment and compare.
6. Qualify a release, publish native service metadata where the runtime supports it, consume it through a generated client and working application, export evidence.
7. Optionally switch to funded public testnet or mainnet. Recalculate prerequisites and fees; require explicit local signer approval; never reuse local assumptions.

### Journey B: Import existing software

Import a Git URL, local path or project archive. Pin a revision, inspect license, manifests, dependencies, entrypoints and legacy SDK patterns without executing code. Explain supported and unsupported parts; offer an adapter/migration plan and reviewable diff. Ask for permission before installing dependencies or running code. Build a graph from actual configuration and code evidence, run supported tests, record adapter gaps, and preserve original repository history. Arbitrary repos are not guaranteed to work; do not fabricate adapters or data.

### Journey C: Build with Bittensor

Discover a native on-chain service at a particular block, or explicitly configure an external provider adapter. Inspect publisher, URL, schema, operation, auth and cost. Preview request and spend policy, run allowed operations, inspect real output and latency, export Python/TypeScript client, compose a typed workflow with multiple compatible services, preview and test a consumer app, then package and deploy via the user's hosting account. If payment/access is unavailable, disable the execution action with an actionable explanation; schema inspection remains useful. A replay is not a live response.

### Journey D: Operate and collaborate

Connect a developer-owned runner or service endpoint with scoped authorization. Inspect health, stale data, versions, release evidence and public chain state. Record an incident from observed facts. Link the last known good revision, inspect affected graph nodes, propose a change, run checks on a safe environment, approve deployment and verify outcome. Collaborators use Git review and role-scoped workspace access; approvals and sensitive mutations are auditable.

## 04 | Academy: executable onboarding

Beginner, subnet developer, miner, validator, app developer and operator learning paths. Each lesson has prerequisites, concise explanation, a guided real task, example code, glossary, completion conditions, troubleshooting and next action. Provide localnet starter exercises for wallet roles, registration, signed requests, evaluation, weights, service publication and consuming services. The beginner path must not require a paid API, GPU or funded mainnet wallet.

Progress is based on real tests where execution is required; reading a lesson is a separate status. Learners can start from fixtures clearly marked as such and repeat exercises safely. Provide current official doc links pinned to the installed SDK/runtime where possible. Explain coldkeys, hotkeys, TAO/alpha/gamma distinctions, localnet versus public networks and fee/permission limitations before financial operations. Offer searchable docs and command help in both web and CLI. Completion evidence may be shared through Commons, never claim a credential or security certification.

## 05 | Foundry: executable specifications and IDE

### Specification designer

Provide a guided form and editable structured manifest for commodity, task schemas, role interfaces, scoring rules, resource requirements, network, test scenarios, service operations and acceptance criteria. Support typed presets and explicit custom code extensions. Generate schemas, deterministic reference implementations, test skeletons, config and docs from supported definitions. Ambiguous economic or evaluation requirements require developer review; arbitrary natural-language statements are not automatically verified.

The specification is versioned with code. A change proposes a diff, identifies impacted graph nodes and invalidates stale release checks. Regeneration must protect custom code and preserve an explicit migration path. Unknown dependencies are shown as unknown rather than guessed. A generated project is not called a functioning subnet until the execution gates pass.

### Editor and project management

Real file tree, file creation/rename/delete with undo safeguards, search, tabs, Monaco or comparable accessible editor, Python/JSON/YAML/TypeScript syntax, diagnostics, terminal output, Git status/diff/checkpoints, formatter/linter/test commands, project metadata, secrets references and environment editor. No secrets in generated files or visible logs. Preserve unsaved changes and recover sessions. Workspace actions must be connected to actual files on the authorized runner or a bounded browser draft; export/import allows handoff. A browser draft is not a runtime filesystem.

Three CPU-only reference starters: structured transformation, document retrieval and text classification. Each includes meaningful honest and defective implementations or fault modes, transparent evaluation, real participant orchestration and a consumer interface. They are reference commodities for testing Fettle, not three hackathon entries or promises of economically sustainable mainnet subnets. An independently maintained external repo path is required to demonstrate that the product is not tailored only to its own fixtures.

## 06 | Reactor: the real execution laboratory

A project run has explicit state: queued, preparing, running, blocked, succeeded, failed, cancelled or interrupted. Preflight validates SDK, runtime, Docker, disk/memory, ports, dependency lock, signer availability and network. Give the user a concrete remediation, not a generic failure.

Start actual isolated Subtensor instances and separate miner/validator/service processes. Use the official SDK and signed HTTP primitives, framework-defined schemas and authorization policies. Provision development identities and local funds; register/activate subnet and participants; read actual metagraph and runtime capabilities; execute tasks; calculate scores and submit weights; track finality, dispatch result, and reveal when required. Do not interpret inclusion, commit, reveal, finalized state or emission as interchangeable. Capture actual chain observations with block references.

Runtime dashboard shows chain head, process readiness, topology, ports, resource usage where observed, task rounds, latency, logs, scores, weight plans and chain events. Stop, restart, cancel and reset only the selected environment; confirmation for destructive actions. Clean up owned resources. External environments attach via a scoped runner or supported read-only connection, not a general public remote shell.

Tests include unit, API/schema, SDK conformance, auth, application integration, network faults, process crashes, duplicate/stale requests, timeouts, evaluation regressions, invalid weight submission, service availability, source-change invalidation and clean reproducibility. Optional specialist adapters may run Assay, simnet, TaoWire or other licensed tools with exact versions and scope. Their reports remain separately attributed. Do not present an approximation as actual Yuma execution.

## 07 | Intelligence Graph and Trace Engine

### Intelligence Graph

The graph models typed, versioned entities: specification, source files/revision, schema, dependency, participant, task, evaluation, scoring policy, weight batch, chain extrinsic/block, service identity, operation, workflow, consumer app, test, release, deployment and incident. Each relationship records its basis (manifest, parsed source, observed event, manually declared, derived) and certainty. All views reference the same identifiers.

A schema change must identify dependent miner/validator interfaces, service operations, generated clients and tests. A scoring change invalidates relevant evaluations, weight evidence and release qualification. A dependency or runtime change invalidates relevant execution evidence. Unknown or externally managed components cannot be treated as confirmed dependencies. Deterministic rules provide the core; agent analysis may suggest additional edges subject to review.

### Trace Engine

Correlate actual service request, validator task, signed miner request, response, evaluation, weight batch, transaction plan, extrinsic and finalized chain state where instrumented. Use stable IDs, timestamps, sequence numbers and typed relationships. A request may feed multiple tasks or a later aggregate weight batch; never draw a false one-to-one causal link. Distinguish recorded facts, derived metrics, developer annotations and unknowns. Redact secrets and sensitive payloads; provide hashes and explicit provenance. Chain verification proves chain events, not the truth of arbitrary off-chain claims.

The inspector opens source location, logs, input/output schema, auth result, evaluation, chain record and graph context. Missing spans are explicit. For arbitrary mainnet transactions, provide chain facts only unless authorized instrumentation exists. No claim to inspect all private network activity. A trace must survive export and reproduction without requiring the original UI.

## 08 | Intelligence: native development agent and CLI

The agent is a first-class Bittensor engineering assistant, not a web chat wrapper. A native session supports plan, inspect, edit, test, run, compare and reviewed patch application. It reads current SDK reference, project manifest, graph, source and execution evidence; uses typed tools; preserves context and revision history; reports factual tool outputs and unresolved issues. It can explain, design, build and repair with permission, but cannot bypass the deterministic execution or financial policy.

Support local OpenAI-compatible/Ollama endpoints, opt-in external API providers using user-controlled credentials, and external Codex/Claude Code/Cursor MCP integrations. No required model account. Deterministic project generation, tests, graph and execution work with models off. Model availability, context limits, cost and privacy are displayed. Agent sessions have cancellation, bounded tool calls, logs, checkpoints, diff review, error recovery and redacted export. A proposed fix is not a successful fix until tests establish it.

### CLI quality bar

A genuine installable `fettle` command, documented installation and removal, doctor, interactive setup, project navigation, Studio launch, runtime management, inspect/test/compare, agent sessions, services/workflows, release/deploy, monitor and Commons. Include shell completions, descriptive help, structured JSON, plain-text/no-color support, deterministic exit codes, noninteractive CI mode, progress and cancellation, and a professional interactive terminal agent. Browser and CLI share project model, runtime operations and evidence. No key required for basic use. Do not claim published distribution until real clean-install verification.

### Permission principle

Routine local reads and scoped tests may run after user consent; file writes show diff; install, network, repository and execution changes require scoped permission. Never allow model text, imported docs, tool output or service descriptions to grant permission. Mainnet signing, spend, deployment, credential access, destructive changes or publication require explicit human action. Local secrets and coldkeys must never be sent to a model or the public control plane.

## 09 | Relay: native service discovery, API workspace and composition

Discover native services using official chain queries, preserving netuid, publisher hotkey, owner/permit information as observed, URL, network and finalized observation block. Fetch and validate the document and supported OpenAPI/MCP metadata with safe limits; show schema, actual auth, pricing/payment information and limitations. The publisher's own claims are not endorsements. A native listing is not equivalent to a tested operation. An external provider integration is labeled separately and cannot masquerade as native publication.

An API playground renders typed inputs, request preview, auth status and estimated/known charge, explicit consent, status, response, timings and provenance. Use the official SDK/service transport and supported signing behavior. A paid call may fail or be unavailable; do not fake results, spend automatically or switch provider silently. API keys stay in the user's runner/secret store. Export working Python and TypeScript clients with auth caveats, error handling, timeouts and runnable tests.

Visual composition supports typed DAGs, explicit mapping/transformation, branch/parallel execution, bounded concurrency, typed error routes and controlled fallbacks. Each node records exact provider identity and operation; each edge has schema compatibility. Preview worst-case known cost and refuse unknown paid actions unless explicitly approved. Do not retry non-idempotent or paid operations without a policy and consent. No arbitrary JavaScript evaluation inside public browser/Worker.

Target five meaningful distinct mainnet subnet integrations where available and affordable; record a capability matrix (discovered, schema inspected, credentials configured, executed, verified, blocked). The product remains functional with local services and available free live operations. Only executed and useful distinct subnet integrations count as executed. Official multiple-subnet bonus is listed under Track 3, not the Track 2 scorecard; do not count bonus points for Fettle without organizer confirmation.

## 10 | Launch: qualification, applications and publishing

### Release pipeline

Create release candidate from an exact revision, dependency lock, runtime image and config. Run scoped tests and qualification policy. Show passed, failed, skipped, blocked and stale checks; no green release if a required check is unresolved. Export a release passport, source archive/reference, artifact digests, run provenance, limitations and reproduction instructions. Preserve previous release records; rollback is a new authorized action, not erasure.

### Application builder

Provide app starters and a real file workspace, client generation, UI editing, preview and build/test output. A user can create a complete consumer app from a native or configured service, with safe secret handling and error/empty states. Include multiple-service example; a public preview must not expose credentials or local development ports. Static demo can use fixtures only if visibly labeled. Real dynamic apps require appropriate runtime and provider access.

Package for user-owned Vercel, Netlify, Cloudflare, GitHub Pages where suitable, or container/server. Provide authenticated deployment integrations where supported; review target project, credentials, environment and plan before execution. Show actual provider deployment status and verified URL, or explicit manual instructions with pending status. Fettle's own public portal is not a generic hosting service. No automatic paid upgrades or domain purchase. Public project showcase links to verified deployed apps or labeled local examples.

## 11 | Sentinel: ongoing operations

Monitor authorized runner, service and participant health, version drift, latency, error rates, available resource metrics and chain observations. Display freshness, sampling interval, provenance, coverage and unknowns. Use configurable polling and retention; no indiscriminate mainnet probes or claims of private miner access. Alerts are deduplicated and user configured; notification integrations are optional and tested if enabled. A disconnected or sleeping runner is unknown/stale, not healthy.

An incident links observed signals, run/trace, version, impacted graph components and remediation. Support investigation, local reproduction, approved change plan, previous-release comparison and guarded rollback with post-change verification. Automated remediation cannot mutate production or spend funds without human approval. Developer-owned agents may run continuously; Fettle does not subsidize unlimited telemetry or compute.

## 12 | Commons: the developer ecosystem

Publish versioned subnet kits, miner and validator implementations, scoring rules, service adapters, app starters, test scenarios, agent skills, workflow recipes and reproducible experiments. Each listing includes author, source, license, compatibility, dependencies, content digest, verification level, known limitations, release notes and import instructions. Provide search, filters, detail, version comparison, install/fork, report abuse and moderation. Installing untrusted software requires review and isolation. No default execute-on-import.

Profiles include owned projects, public contributions, releases and evidence-backed achievements. Distinguish repository/account identity, wallet ownership proof and claimed profile data; no invented reputation. Teams use role-based access, Git-backed reviews, invitations and scoped approvals. Public evidence is opt-in and redacted. Publish/withdraw requires ownership and auditable authorization. Do not build hackathon administration solely for parity; project sharing and collaboration serve Fettle's core workflow.

Support free listings now and paid listings/terms/access models as a properly gated feature. Native gamma is service consumption credit, not creator cash revenue; x402 is used only with compatible verified payment flows. Component purchase and creator payout require an independently validated non-custodial settlement mechanism and funded users. Local/testnet experiments must be clearly labeled, and production commercial settlement stays disabled if there is no secure supported mechanism. No fake purchase, revenue, withdrawal or entitlement.

## 13 | Time Machine, passports and evidence integrity

Time Machine captures source, inputs or hashes, configuration, dependency locks, image digest, runtime, initial state/seed, participants, timestamps and chain references. Three explicit actions: replay recorded inputs; reproduce environment and operations; counterfactual change one or more declared variables. Display uncontrollable factors, nondeterminism, missing inputs and invalidated comparisons. Preserve both outcomes. Compare correctness, latency, errors, evaluation, weights and integration results only when definitions and measurement conditions permit. Never imply that modelled emission equals actual chain payment.

A passport distinguishes author declaration, verified artifact digest, test execution, real localnet execution, public testnet execution, mainnet observation or transaction, and independent reproduction. Evidence includes method, runner identity, tool version, input/output digest, exit status and actual chain reference. Hashes verify integrity, not truth; public chain receipts verify chain facts, not the validity of an unobserved off-chain process. Independent reproduction means a distinct verifier executes specified steps, not the author running them twice. Revocation/staleness and limitations remain visible.

## 14 | Network explorer and wallet experience

Explorer is Bittensor-native: search supported netuids, SS58 identities, block references and extrinsics; show chain/runtime information, subnet overview, owner, metagraph, miner/validator details, weights, registration, balances/stake and public events when source supports them. Pin coherent snapshots to blocks where practical. Offer indexed data provider adapters and fallback links; do not run a full global archival indexer or invent unavailable history. Distinguish provider data, live RPC and recorded snapshots.

Wallet experience: read-only address inspection, local development wallet generation, connect a supported self-custody wallet/signer (validate chain compatibility), local SDK wallet path, participant identity inventory, transaction plan, fee/amount/units, signer role, destination, network, expiration and human confirmation. Local dev secrets stay in isolated runner storage. No server custody of real coldkeys. A wallet extension adapter is conditional on proven compatibility; provide local signer fallback. Never encourage importing personal recovery phrases into cloud environments. No automatic financial action upon connection.

## 15 | Accessibility, installation and delivery

Public browser portal plus local Studio, private cloud workspace, CLI/TUI, installable PWA where supported, public docs, examples, Python SDK, TypeScript client, MCP and CI integration. A shared UI and shared contracts are required. Use a consistent language, responsive layouts, keyboard navigation, readable typography, focus and contrast, structured errors, loading and empty states, network labels and explicit cost indicators. Use the DevStation-quality benchmark: a novice can begin without reading a giant README, an expert can drive the same operations in a terminal.

One-command installation target, with real doctor and step-by-step fallback. Linux/Codespaces and public CI are primary tested targets; macOS and Windows/WSL support claims require actual tests or clear unverified labels. Provide uninstall and safe cleanup without destroying user projects. Docs cover local, cloud and offline/fixture paths. Public landing/demo evidence works without sign-in, paid keys or wallet. All interactive run actions identify their required runner.

## 16 | Definition of a competition-ready product

The strongest demonstration is not a feature tour. It is a full continuous lifecycle: generate one project, run real registered participants, verify a signed task and chain operation, introduce a controlled fault, trace and fix it, compare baseline and candidate, publish a native service on a compatible runtime, discover and call it, build a consumer app, release, monitor and publish reusable evidence. Show the same project from CLI and Studio. Include a second and third reference commodity, an external repo case study, and a genuine multi-service workflow. Show actual status, not staged output; edit footage transparently and disclose run durations.

Success targets are zero paid core dependencies, no fabricated evidence, repeatable setup and real execution on clean CI, at least three CPU starters, at least three consumer examples, one multi-service workflow, at least three external repo assessments and five external developer tests if obtainable. Ten meaningful fault/recovery scenarios, tested security boundaries, release verification and mobile usability are required engineering targets. Actual benchmark results must be measured, not predetermined. Missing public testnet funding, provider access or external users must be reported with the real affected scope.

### Competition positioning

Track 2 official criteria: problem relevance 10%, practical utility 25%, execution/reliability 25%, originality 10%, developer experience 15%, interoperability 15%. Build proof for each criterion, with fair time/step/fault diagnosis comparisons against documented workflows and existing modern tools, not a deliberately poor baseline. Track 2 has a $3,000 pool, first place $1,500. No promise of placement. Only Track 1 has mandatory testnet NetUID. Registration remains open; proposal checkpoint has passed and organizer must confirm whether that matters. Prototype checkpoint closes 22 December; final submission 12 January 2027, 23:59 UTC+8 (16:59 WAT). Verify current dashboard and rules before submission.

### Long-term adoption and sustainability

Target subnet teams, infrastructure developers, application builders, reviewers and educational communities. Distribute through open source, docs, package registries, reference integrations, community walkthroughs and real developer feedback. Potential future revenue: optional managed runners, premium support, verified commercial distribution and opt-in hosted monitoring; no required payment during hackathon. Users retain their code, keys and ability to run Fettle independently. Publish actual usage only when measured. Do not market hypothetical demand as proven adoption.

## 17 | Primary references and research limits

Use these sources and re-check them at implementation time. Documentation may move or change; exact SDK/catalog/runtime behavior must be probed. No implementation results are claimed in this package.

- HackQuest competition and current rules: https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon
- Bittensor docs: https://www.bittensor.com/docs ; SDK migration: https://www.bittensor.com/docs/migration
- Local development: https://www.bittensor.com/docs/guides/local-development ; signed requests: https://www.bittensor.com/docs/guides/signed-requests
- Native services: https://www.bittensor.com/docs/guides/services ; gamma: https://www.bittensor.com/docs/guides/gamma
- SDK and chain source: https://github.com/RaoFoundation/subtensor ; archived starter: https://github.com/RaoFoundation/bittensor-subnet-template
- DevStation source: https://github.com/devstationlabs/dev-shipyard ; CLI: https://github.com/devstationlabs/dev-shipyard/blob/main/docs/CLI.md ; deployment: https://github.com/devstationlabs/dev-shipyard/blob/main/DEPLOYMENT.md
- Competitor projects: https://github.com/yu7dan/assay ; https://github.com/anindhabiswas25/TaoWire ; https://github.com/sontrh/simnet ; https://github.com/Goldcrypt01/btauth-lab ; https://github.com/naomi448/bt-ready ; https://github.com/hsdhdxhhx/tensorsim
- Free-tier limits: https://developers.cloudflare.com/workers/platform/limits/ ; https://docs.github.com/en/billing/managing-billing-for-your-products/managing-billing-for-github-codespaces ; https://vercel.com/docs/plans/hobby

Selected competing repositories and DevStation core files informed the direction; their test and adoption claims were not independently reproduced. Public services, runtime capabilities, wallet adapters, free account availability and exact resource consumption remain feasibility gates. Fettle is not a security audit, an investment product, a guarantee of rewards, or a managed compute provider.
