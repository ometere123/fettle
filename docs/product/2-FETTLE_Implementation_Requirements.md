# FETTLE | Implementation requirements and acceptance gates

Version 1.0 | 2026-12-12 | Builder QA contract

This is a release qualification document, not a list of completed features. All requirements are targets. Every claim must be traceable to implementation and observed evidence. Scope is all three approved levels; conditional financial/compute/provider operations are implemented safely and reported as blocked when prerequisites are absent. Never silently substitute fixtures for real integration. Do not claim production-readiness or security certification.

## 1. Owner setup and build order

### Owner inputs

Required to begin: new public GitHub repo (suggested `ometere123/fettle`), permission for coding agent to write branches/PRs, network access to dependencies, official docs and image registries. No mandatory secrets or paid accounts initially. Owner should register on HackQuest, verify Track 2 eligibility after proposal checkpoint, join Bittensor Discord and request testnet TAO through legitimate channels. No personal coldkey/private key in cloud. Hosting credentials only when deploy permission is needed; use existing Vercel and Cloudflare if available and eligible.

### Release governance

Maintain `PROGRESS.md` with feature ID, status, commit and next action; `EVIDENCE.md` with exact commands, actual outcomes, refs and limitations; `DECISIONS.md` for consequential architecture tradeoffs; `BLOCKERS.md` for prerequisites and owner actions. Status vocabulary: not started, in progress, implemented-unverified, verified-localnet, verified-public-testnet, verified-mainnet-read, verified-mainnet-execution, independently-reproduced, blocked, deferred-cost, failed. These are distinct states; tests passed on one network do not imply another. A conditional integration may be complete as an adapter but its execution remains blocked. Use feature flags/capability states with clear UI and docs. Never report a skip as a pass.

### Proposed schedule (subject to actual feasibility)

| Dates (WAT) | Milestone | Required proof |
|---|---|---|
| Dec 12-16 | Preflight and chain spike | Actual pinned localnet, SDK, roles, signed calls, weights, service compatibility |
| Dec 17-22 | Working prototype | Core Foundry/Reactor/Graph/Trace + CLI + provider-to-consumer thin slice; submit checkpoint |
| Dec 23-28 | Developer OS | Agent, experiments, Relay composition, app builder, launch, Academy |
| Dec 29-Jan 3 | Ecosystem layer | Sentinel, Commons, profiles/team, distribution, conditional payment paths |
| Jan 4-8 | Validation | External repos, benchmark, independent reproduction, security and UX tests |
| Jan 9-11 | Final freeze | Clean install, deployment verification, docs, demo, submission evidence |
| Jan 12, 2027 | Submit before 16:59 WAT | Final GitHub commit, prototype, video, short pitch, required forms |

Current HackQuest page lists proposal checkpoint ending Dec 9 (already passed; earlier schedule showed Dec 6), prototype checkpoint Dec 22 and final Jan 12. Confirm eligibility and exact deadlines with organizers; do not assume missing checkpoint is harmless. The published bonus table is under Track 3, not Track 2. Five meaningful subnet integrations are a product goal, not a guaranteed score bonus. Do not invent organizer approvals. Source: https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon

Parallelize separable contracts, UI and docs after shared schemas stabilize. Avoid huge unrelated refactors during final freeze. Each milestone must leave the core path reproducible. If impossible, identify actual incomplete scope and safe degraded behavior, not fabricated completion. Level 3 remains a build requirement, not permission to promise a perfect implementation under unknown constraints.

## 2. Gate G0: feasibility and environment (first, before polished UI)

| ID | Acceptance test | Evidence |
|---|---|---|
| G0.1 | Clean repo bootstrap on builder cloud, actual tool versions and permissions | Script, log, exit status, OS/arch |
| G0.2 | Docker daemon and loopback localnet available; official compatible image pinned by digest | Image ref, inspection, health, genesis/runtime, port binding |
| G0.3 | Current SDK v11 catalog, CLI and RPC verified; no legacy v10 code in new starter | Version lock, catalog/CLI outputs, documentation links |
| G0.4 | Actual local chain dev wallet provisioning and subnet registration/activation | Finalized extrinsic and state readback; no fixed fake NetUID |
| G0.5 | Register independent miner and validator identities; verify permit/stake/endpoint prerequisites | Role records and runtime checks |
| G0.6 | Valid signed task traverses real HTTP process boundary and yields evaluation | Instrumented trace and auth result |
| G0.7 | Submit actual weights and reconcile required commit/reveal/finality semantics | Chain operation receipt, status and verified readback or explicit remaining pending state |
| G0.8 | Probe native `SetService` support, publish authorized local manifest and call through official client | Manifest hash, native service query, live response; if unavailable test compatible image and record blocker |
| G0.9 | Repeat the minimal sequence on clean public CI runner without paid services | Workflow link, artifact, reproducible script |
| G0.10 | Confirm testnet RPC, current funding and service capabilities without spending real funds | Network identity, available/blocked matrix |

Do not proceed as though G0 passed when only the SDK imports or a mock responds. If builder Docker fails, move execution to GitHub Actions/Codespaces or approved local runner. If native service operation cannot be validated, clearly block that claim and pursue a compatible official runtime; do not invent native on-chain publication. A local provider adapter can still be demonstrated honestly, but is not equivalent to native service discovery. Publish the exact blockers.

## 3. Feature acceptance matrix

Each item needs implementation, automated coverage where practical, UX integration and docs. Evidence IDs are stable and map to release checks. In every feature, test the failure path as well as happy path. 'Working' requires real execution or a verified read, not buttons or component snapshots alone.

### L1 - Technical core

| ID | Feature | Acceptance condition |
|---|---|---|
| F01 | Project home | Create/import/list/open/export a real project; signed-out demo and no-runner state work |
| F02 | Executable designer | Change supported task schema/scoring config, generate real code and tests; diff is reviewable, custom files preserved |
| F03 | Editor | Create/edit/save/search/rename real project files, reopen persistence, detect conflicts and recover unsaved draft |
| F04 | Compatibility | Diagnose deliberately legacy SDK imports, dependency conflicts and unknown pins; official cited remediation; no automatic destructive patch |
| F05 | Three starters | Transform, retrieve and classify run with real local processes and their own tests; no GPU or paid model |
| F06 | Import external repo | Clone pinned external repo without execution; license and dependency report; supported adapter path demonstrated on at least one independent repo |
| F07 | Runner | Doctor, start/status/logs/stop/reset/cancel/recover; owned resources isolated; no unrelated process cleanup |
| F08 | Local chain | Real registration, activation, participants and valid chain operations with correct identity and state |
| F09 | Signed HTTP | Actual SDK primitives and negative conformance cases, role policy, replay check |
| F10 | Evaluation & weights | Transparent scores and normalized bounded weights, actual operation and state; pending commit/reveal correctly labeled |
| F11 | Graph | Typed dependency nodes/edges with provenance; schema/scoring change identifies affected tests/releases and invalidates qualification |
| F12 | Trace | Real spans across HTTP, evaluation and chain batch; inspect source, missing spans, aggregate lineage; exported trace matches UI |
| F13 | Test runner | Execute actual tests and bounded fault experiments; exit/result status; failures propagate to qualification |
| F14 | CLI core | Installable entry point, doctor/init/studio/run/inspect/test/export, meaningful help, JSON and cancellation |
| F15 | Native services | Discover/publish/test native service via official mechanisms on compatible runtime; show publisher and fetched schema provenance |
| F16 | Consumer integration | Generate runnable Python/TS clients and complete local app; verify an actual request end-to-end |
| F17 | Evidence | Manifest/digests/trace/receipts/checks export, independently readable and re-query/reproduce as applicable |
| F18 | Network separation | Localnet, testnet, mainnet and fixture mode clear; chain identity verification and no cross-network receipt/cache or signer reuse |
| F19 | Explorer/wallet | Live supported mainnet public reads with provenance; self-custody local signing path, plan/approve/execute on permitted networks, no implicit spend |

### L2 - Developer OS

| ID | Feature | Acceptance condition |
|---|---|---|
| F20 | Native agent | Real session with typed tools, scoped read/edit/test, context/provenance, diff/checkpoint, bounded plan and recovery; demonstrate actual provider only if available |
| F21 | Deterministic no-AI path | Core project creation, diagnosis rules, execution, tests, graph, docs, release all work with no model API key |
| F22 | MCP | Real client lists/calls tools; permission and input schema validation; read-only default, blocked unsafe writes |
| F23 | Interactive CLI | Usable TUI/agent session, history/resume, command suggestions, width/no-color, help, install/update/uninstall docs |
| F24 | Time Machine | Capture and reproduce real local run; replay separated; counterfactual one controlled change, comparable metrics and limitations |
| F25 | Relay playground | Native and explicit adapter modes, typed input, cost/auth preview, actual success/error, missing creds blocked |
| F26 | Composition | Validated multi-service DAG, transform, error/fallback policies, export executable code and test actual local calls |
| F27 | App builder | Generate/edit/preview/build/test complete consumer applications; preview isolation and redacted secret refs |
| F28 | Qualification | Required failed/stale/skipped check blocks green release; exact revision and passport signed/hashed as appropriate |
| F29 | Publishing | At least one real app deployment to authorized free host if owner provides access; correct URL and smoke test; export works offline; manual path labeled |
| F30 | Academy | Executable beginner path and role-based lessons; completion tied to actual check; troubleshooting and cross-links |
| F31 | SDKs | Python and TS client installation/build plus sample integration; consistent contracts and versioning |
| F32 | PWA/mobile | Install manifest and secure service-worker policy; responsive main journeys, no private API cache; verify on target browsers |

### L3 - Ecosystem and operations

| ID | Feature | Acceptance condition |
|---|---|---|
| F33 | Sentinel health | Authorized runtime probes, freshness and coverage; stop/restart participant creates real incident; stale runner shown correctly |
| F34 | Incident workflow | Link trace/release, reproduce fault, approved change/rollback plan, verify after change; no automatic production mutation |
| F35 | Commons library | Create/version/publish/search/inspect/import actual component with source, license, digest and evidence; verify imported content; opt-in public |
| F36 | Dependency passport | A reused component update invalidates affected project checks, preserves historical evidence and version pin |
| F37 | Profiles & contributions | Real verified identity and authorship semantics; show actual releases/activity/achievement checks; no fabricated adoption |
| F38 | Team workflow | Invite and accept, owner/editor/reviewer/viewer roles, review changes and evidence, revoke access; cross-tenant denial verified |
| F39 | Remote runner | Private Codespace or developer-owned runner tested; scoped pairing, authorization, job cancellation, revocation and no cloud secret exposure |
| F40 | Native commerce | Inspect real native payment requirements, plan gamma spend or supported x402 with limits, consent and reconciliation; funded execution conditional |
| F41 | Component commerce | Free listings fully working; paid listing/access terms and secure settlement adapter path; local/testnet purchase only if validated, production settlement disabled if unsafe/unfunded |
| F42 | Public community surface | Public docs, searchable catalog, evidence gallery and project showcase; privacy, moderation and ownership verified |
| F43 | Hosting/ops | Public portal + lightweight control API/D1 deployed with actual credentials or explicit owner blocker; quota benchmark and health check |
| F44 | Portability | Local, private cloud and CI use identical schema/runner commands and evidence; no lock-in to Fettle hosted API for core |

## 4. Required functional integration tests

The implementation must include a complete automated lifecycle script (e.g. `scripts/e2e-localnet`) that invokes the supported engine, not a bespoke test bypass. End-to-end records must include actual Git revision and tool versions. Use real chain and HTTP where claimed; do not fake chain RPC responses in integration suite. Test doubles are allowed in explicitly labeled unit/contract tests, never as a substitute for a real run. Avoid tests that simply assert pre-filled demo output.

Core sequence:

1. Install from fresh environment with locked dependencies. `fettle doctor --json` returns meaningful capability status.
2. Initialize each starter, inspect generated files, run tests before chain startup, verify project graph.
3. Start isolated official localnet; record genesis/runtime/image. Register and activate subnet, provision separate identities and validate prerequisites.
4. Launch miners/validator/service processes, send actual signed requests; score correct and flawed responses; verify actual weights/extrinsic lifecycle and state readback.
5. Capture graph and trace. Inject local fault, run same workload, diagnose, change code with reviewed diff, re-run and compare evidence.
6. Publish native service where supported; query from fresh client, validate manifest binding, call operation; exercise typed composition and generated consumer app.
7. Qualify release, verify exported hashes and source/chain refs, change dependency and show staleness; re-qualify only after relevant checks.
8. Stop/restart runner and process; confirm interrupted job and recovery; cancel job and cleanup scoped resources.
9. Start private Studio from CLI; perform equivalent user actions and confirm shared project/evidence state; use mobile view.
10. Import independent repository and show actual compatibility findings, adapter limitations and at least one valid external workflow. Do not execute unknown repo until approved and isolated.

### Fault and recovery minimum coverage (controlled local environments only)

| ID | Scenario | Required outcome |
|---|---|---|
| R01 | Miner returns incorrect or malformed response | Validator rejects/scores per policy; trace shows reason; no false success |
| R02 | Miner timeout or disconnected process | Deadline respected; no indefinite hang; health state and recovery observed |
| R03 | Invalid signature, receiver or raw payload changed | SDK/application rejects before commodity processing |
| R04 | Replayed/stale request | Nonce/freshness policy prevents duplicate processing; legitimate request still succeeds |
| R05 | Validator fails or exits mid-round | Job interrupted/fails with recoverable state; no invented scores |
| R06 | Chain dispatch fails or registration pending | Correct typed status, no green receipt; retry only after reconciliation |
| R07 | Weight policy/schema incompatible | Plan rejected or state correctly classified; required check blocks release |
| R08 | Service schema changes | Graph invalidates generated client and affected tests; old evidence retained |
| R09 | Provider unavailable/rate limited | Clear blocked/failure; configured free fallback only if permitted; no silent switch |
| R10 | Runner disconnect/restart | Durable job recovery, no duplicate chain mutation, stale telemetry visible |
| R11 | Dependency/runtime conflict | Preflight actionable diagnosis, no misleading successful launch |
| R12 | Failed app deployment or missing token | Actual provider failure or owner blocker, export remains available |

Choose realistic failure fixtures and document the cause. Run only within owned test systems; no adversarial traffic to public subnets. Evidence must identify controlled faults versus observed production incidents.

## 5. Security and finance acceptance

| ID | Requirement | Proof |
|---|---|---|
| S01 | No secret exposure | Secret scan, browser bundle scan, sanitized logs and fixture/evidence inspection; no private mnemonics |
| S02 | Local executor isolation | Loopback/private auth; unauthenticated request rejected; traversal/symlink/archive escape denied |
| S03 | Tenant isolation | Cross-user project/run/runner/listing/role access denied; CSRF/origin checks tested |
| S04 | Safe external manifests | SSRF/private host/redirect/rebinding limits, hostile schema and excessive payload tests; local exception scoped |
| S05 | Agent policy | Prompt injection via code/docs/service output cannot grant tools, leak secrets or authorize signing |
| S06 | Wallet approvals | Mutation binds network, signer, digest, amount/fee cap, expiry; expired, tampered or changed plan denied |
| S07 | Mainnet safety | Default read-only; no mainnet write from CI or automatic agent; user-owned explicit approval mandatory |
| S08 | Replay/idempotency | Nonce, duplicate runner command and transaction recovery tests; no double spend or duplicate execution |
| S09 | Resource bounds | Job timeout, cancellation, resource limits, bounded output and cleanup; no unrestricted shared shell |
| S10 | Artifact trust | Hash mismatch, wrong network, stale revision and missing receipt prevent qualification |
| S11 | Marketplace/preview | Untrusted package import requires approval, no autoexecute; preview can't access wallet/session; revoked listing behavior |
| S12 | Paid paths | Unknown price/credential/unsupported payment blocked; no automatic upgrade or sponsored spend; real test receipts only |
| S13 | Auth and pairing | Expired/replayed challenge, wrong tenant, token rotation/revocation; cloud cannot approve local financial op |
| S14 | Dependency and release integrity | Lockfile review, vulnerability scan with findings/limitations, SBOM and provenance; no false claim of formal audit |

Record threat model and known limitations. If a critical boundary is not independently established, disable the affected public/financial operation. Tests against malicious code belong in sealed local fixtures. No fake audit badge or 'secure by design' claim without evidence.

## 6. Network and evidence acceptance matrix

| Capability | Localnet | Public testnet | Mainnet | Evidence requirement |
|---|---|---|---|---|
| Chain read | Required | Probe | Required | Actual chain identity/block and observed data |
| Subnet registration | Required | Conditional funds | User-funded only | Finalized successful operation and state |
| Participants & weights | Required | Conditional | User-authorized, compatible roles | Valid signed operation, relevant chain readback |
| Native service publication | Required compatible runtime gate | Conditional | Owner-authorized | On-chain URL + publisher + manifest hash and readback |
| Service calls | Required | If available | Free/authorized only | Actual response, identity and status; no fixture claims |
| Payment | Test compatible mechanisms | Conditional test assets | Explicit user funds and validated provider | Actual supported spend/settlement receipt, not a fake sale |
| Explorer | Required | Supported data | Live read | Provider/block/time, freshness |
| Evidence export | Required | If executed | If executed | Network and execution mode labeled |

Localnet is a genuine private chain but not public network proof. A fresh reproduction has a different genesis or run identity and may yield different hashes; compare invariant outcomes, not copied receipts. Chain finality cannot validate all off-chain assertions. Attestations indicate who observed what, not universal truth. Evidence completeness is evaluated per claim. Report separately: authored, verified locally, verified on public chain, reproduced independently, blocked, skipped, simulated.

## 7. Benchmarks and independent proof

Do not tune a benchmark to guarantee a favorable result. Define comparison protocol before execution. Use the same machine class, tool versions, network/runtime, dataset, participant count, task definition and warm/cold cache state; disclose differences. Include official manual instructions, modern TaoWire starter where compatible, and relevant existing specialist tools for comparable tasks. Do not compare an unrelated simulator to a live chain and call latency difference superiority. Record failed attempts, prerequisite time, installation, downloads, actual wait and manual actions. Measure at least three repetitions per environment when feasible; report median, range, sample count and errors. Publish raw logs and methodology, not just charts.

| Benchmark | Start | Finish | Measures |
|---|---|---|---|
| Setup | Clean workspace, documented prerequisites | First valid response | Elapsed, manual steps, failures |
| Chain lifecycle | Same prepared runtime | Confirmed weight operation/readback | Elapsed, tool switches, status |
| Diagnosis | Same injected fault and baseline | Correct root cause and passing rerun | Time, actions, accuracy |
| Service integration | Same available service and schema | Successful generated consumer request | Time, setup, errors |
| Release reproduction | Fresh independent environment | Required checks pass | Success, time, limitations |
| Impact analysis | Same versioned breaking change | Affected dependency/test identified | Precision/recall on known fixture, time |

Targets (not results): substantial reduction in setup/manual steps, quicker fault diagnosis, high reproducibility, zero false success claims and no unauthorized financial operations. Use exact metrics only after testing. If Fettle loses a comparison, show it and explain. No adoption stats without actual users.

Evaluate at least three independently maintained repositories with consent to execute where needed, pin commit, identify legacy/current SDK, document supported/unsupported and evidence. At least one must run through an adapter or real integration beyond static scan. Obtain feedback from up to five real independent developers if accessible; record consent, anonymize, count actual participants only, include negative feedback. Do not claim independent reproduction merely because the same agent runs tests again. Ask a distinct verifier (Codex separate review, human or independent CI execution with explicit provenance) to reproduce; distinguish clean CI from independent human use.

## 8. Frontend, CLI and distribution quality gates

- Browser E2E through actual backend/runner for create/open project, editor save, run logs, failure detail, trace, compare, service call, release/export, Commons import and network switch. Include mobile (360/390px), tablet, desktop, keyboard, dark/light, reduced-motion and no-runner states. Check no overflow/clipping, readable contrast, no inaccessible controls. Screenshots are proof of UI state, not proof of chain execution.
- Test public portal signed-out, no wallet, no credentials, RPC unavailable, slow network, empty/loading/error/blocked/stale, account sign-in and role access, PWA cache behavior. Do not present disabled or placeholder routes as complete.
- CLI from wheel in clean environment: install, help/version, doctor, init, studio, run/status/logs, inspect, test, compare, release/export/verify, services, agent disabled and enabled path where available, MCP, uninstall/cleanup. TTY and non-TTY, narrow widths, JSON parse, exit codes, SIGINT, stale run resume. Publish actual package release if namespace and credentials allow; otherwise verified downloadable wheel/GitHub release and local install docs. No invented package URL or version availability.
- Documentation from beginner perspective: first success without reading all architecture, exact copy/paste commands tested, expected states, prerequisites, network/cost warning, troubleshooting and verification. Provide technical reference, API/CLI/MCP, design and operational security limits. Review docs against actual implementation; no obsolete command examples.
- Deployment: production frontend build, API and D1 migrations, health/status and smoke tests, public URLs confirmed and commit mapped, no secrets in client. If deployment access missing, provide actionable owner blocker and reproducible scripts; never claim deployed. Measure Worker CPU and request bounds within free plan; fail gracefully if quota exceeded. Monitor budget and no paid plan upgrades. Hosting commercial restrictions documented.

## 9. CI and release workflow

CI minimum: format/lint (Python + TS), strict typecheck, unit tests, cross-language schema contract tests, deterministic fixtures, integration tests against actual localnet image, auth/security negative suite, browser e2e with real local runner, package/wheel install smoke, docs/link checks, build, secret scan, artifact export and verification. Separate optional provider/public-testnet jobs requiring explicitly supplied test credentials; no mainnet writes in CI. Do not place secrets in PRs from forks. Use bounded job timeouts, pinned dependencies/images, cache carefully and record cache conditions. Do not mark required checks skipped. Flaky tests need root cause or explicitly tracked blocker; don't delete meaningful tests merely for green CI.

Release checklist:

1. Exact main commit and lock hashes recorded; no unexplained dirty tree.
2. Full feature matrix with actual statuses and links; known conditional operations disclosed.
3. Core localnet end-to-end on clean CI; correct chain evidence, failure and recovery proof.
4. Installable CLI and Studio package verified; portal deployment smoke, mobile screenshots, docs and accessible demo gallery.
5. External repo findings and benchmark methodology/raw data, results including losses; actual user feedback if obtained.
6. Security checklist and no critical unresolved issue in exposed paths; disable affected features when needed.
7. Reproducible release passports and independent verification instructions; checksums and actual artifact links.
8. Public testnet and mainnet claims match real receipts/access. No unknown subsidy or hidden recurring billing.
9. README with hackathon scope, license, reuse attribution, exact prerequisites, limitations, one-command start and troubleshooting.
10. Final submission package: project description, Track 2, public repo, actual live prototype URL or clear runnable path, video, short pitch, evidence links, roadmap and genuine commercialization plan; comply with current official submission form.

## 10. Demo, pitch and judging evidence

Suggested edited three-minute narrative (not promised runtime): show clean setup and Fettle CLI, generate retrieval subnet, show real localnet + participant identities, send task and inspect actual score/weight chain evidence, introduce failure, trace and repair, compare baseline/candidate, publish service and call through Relay, preview a real consumer app, qualify passport, reuse component in Commons and show Sentinel incident. Show source/revision and evidence links. Include Academy entry and mobile view as brief supporting footage; don't spend the demo on unrelated menus. If recording cuts long waits, disclose actual timings in evidence. Use public testnet proof only if executed. No staged wallet receipts, fake progress counters, demo-only success toggles or unexplained mock data.

| Judging criterion | Weight | Show |
|---|---:|---|
| Relevance | 10% | v11 changes, fragmented workflow, concrete external repository friction |
| Utility | 25% | Measured workflow and fault diagnosis improvements, real developer feedback |
| Execution | 25% | Actual chain/process/service integration, security/failure handling and reproducibility |
| Originality | 10% | Graph-based impact and correlated provider-to-consumer lifecycle, Time Machine/passports |
| Developer experience | 15% | Clean install, CLI/TUI, Academy, responsive Studio and understandable diagnostics |
| Interoperability | 15% | Official SDK, native services, real integration adapters, MCP, SDKs, CI and portable runner |

Pitch thesis: Fettle removes fragmentation between developing a Bittensor subnet, understanding how its intelligence is produced, publishing that intelligence and building/operating applications that consume it. The graph connects every lifecycle step and the evidence makes outcomes independently checkable. Target new and existing Bittensor teams. Open-source distribution is the initial acquisition strategy; optional managed compute/support/monitoring and verified commercial distribution are later revenue, not current claims. Distinguish from Assay, TaoWire, simnet, TensorSim, BTAUTH Lab, bt-ready by orchestration and lifecycle, not by asserting superiority on untested specialist metrics.

## 11. Final builder report format

At each milestone report: commit, changed files/architecture, actual commands and results, verified network mode, CI/deployment links, user-visible features, conditional or incomplete items, resource costs, known security limitations and next prioritized actions. Final report includes feature IDs F01-F44 and gates G0/R/S, all evidence paths, specific owner blockers, what is safe to demo, what cannot be claimed, and exact reproduction commands. State if any proposed feature remains unimplemented. Never say 'everything done' when an exposed feature is mocked, skipped, unavailable or unverified.
