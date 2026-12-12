# FETTLE | Design and UX specification

Version 1.0 | 2026-12-12 | Product experience authority

## 1. Design ambition

DevStation is the minimum reference for a cohesive developer experience, not a visual asset source. Fettle must feel like a finished professional tool: approachable to a newcomer, fast for an experienced engineer, and sufficiently transparent for a security reviewer. The portal, local Studio, cloud workspace, CLI/TUI, docs and exported reports use the same naming and status semantics. Design a distinct brand rather than copying DevStation's screens, illustrations, marks or colors. Color palette is intentionally left to the builder; justify the choices and ensure accessibility. Use restrained semantic status colors, neutral surfaces, strong type hierarchy and meaningful diagrams. Avoid generic AI-dashboard styling, excessive gradients, arbitrary card grids, decorative charts, oversized marketing slogans, tiny text and unreadable glass effects.

**Core principle:** show a user what they can do, what they need, what is running, what was actually proven and what remains blocked. Beautiful screens cannot substitute for working actions. Design primarily for real tasks, not screenshot aesthetics.

## 2. Brand, visual system and layout

Create a recognizably Fettle wordmark and simple scalable symbol; no external copyrighted logos beyond authorized provider brand references. Use consistent sans-serif for interface and legible monospace for code, hashes and CLI. System fonts or redistributable open fonts only. Design tokens: surface/elevation, text primary/secondary, borders, status, focus, spacing (4/8 scale), radius, type/line-height, shadow and motion. Dark and light mode with persistent preference and system default. Contrast target WCAG 2.2 AA, visible keyboard focus, reduced-motion, meaningful accessible names and screen-reader announcements. Never encode a status by color alone.

Desktop Studio: compact left project/navigation rail (collapsible); header with project, revision, network, runner, quick actions; center work area with tabs; optional right context panel (agent, properties, evidence); collapsible bottom terminal/logs. Do not force all panels visible at once. Split panes resize with keyboard-accessible handles. Mobile: bottom or compact navigation, project/network header, one primary workspace at a time, sheets for inspector/actions, sticky primary actions only where helpful. No horizontal page scrolling; code and tables may scroll inside labeled containers. Test at 360, 390, 768, 1024 and 1440 CSS pixels; avoid hover-only actions. Preserve state across refresh, orientation change and network reconnect.

Public portal is clean, substantive and fast. Hero statement: "Build decentralized intelligence." Show an actual end-to-end evidence journey, a documented demo and a CTA to start. Avoid claims such as "first", "most secure", "all subnets" or invented metrics. Use actual observed screenshots and status, not staged success. Public docs, evidence and service exploration accessible without login. Account required only for actions needing ownership/sync, never for core local operation.

## 3. Information architecture

| Surface | Primary content | Primary action |
|---|---|---|
| Home | Value, paths, actual examples, network/runner explanation | Start building |
| Learn / Academy | Role-based paths, prerequisites, exercises, progress | Run next lesson |
| Workspace home | Recent projects, status, starters, import | Create/open project |
| Foundry | Design, files, code, dependencies, tests, graph | Generate/edit project |
| Reactor | Environment, topology, jobs, logs, tasks, weights | Start environment |
| Intelligence | Session, plan, tool calls, diff, approvals, observations | Ask/execute approved task |
| Relay | Service catalog, schema, request, workflow, clients | Inspect/call/build |
| Launch | Builds, release gates, passports, target hosting | Qualify/deploy |
| Sentinel | Health, incidents, versions, coverage | Investigate |
| Commons | Catalog, versions, authors, evidence, imports | Inspect/reuse |
| Explorer | Search, chain, subnets, metagraphs, accounts, extrinsics | Inspect live data |
| Wallet | Identity, signer connection, balance, transaction plan | Review operation |
| Evidence | Run comparison, checks, provenance, export | Reproduce/verify |
| Settings | Networks, runners, provider keys references, permissions, limits | Configure |
| Profile/team | Real identity, projects, contribution, role access | Invite/review/share |
| Docs/status | Reference, install, troubleshooting, service status | Copy command/diagnose |

In Studio, these are views over a project, not a row of disconnected dashboards. Use contextual links: trace -> source -> graph -> test -> release -> service -> consumer app; incident -> trace -> correction -> verification; Commons -> import -> project -> reproduce. All views reflect the actual active network and revision. App URLs support deep links into evidence and docs where privacy permits. Browser-only drafts clearly show "Draft - not connected to runner".

## 4. Onboarding: zero friction without hiding prerequisites

First visit has four choices: Learn, New subnet, Import repository, Build with a subnet. For each, state what runs in browser and what needs compute. The initial workflow should not force wallet creation, API keys, AI, paid plan or login. Offer sample verified evidence and an interactive local exercise. The wizard asks only for meaningful inputs and gives recommended defaults: CPU starter, localnet, generated disposable identities and no external model. Preflight has actionable status per item (installed version, Docker daemon, runtime image, port, RPC, storage, role readiness). Distinguish missing dependency from missing permission and unsupported environment. Each failed item has exact remediation and retry, not a blanket "setup failed".

If no runner: provide copyable local install, private Codespaces launch instructions, CI reproduction link, and read-only exploration. Do not pretend a public website can run Docker. Browser connection uses explicit private runner authentication; never train users to disable browser security or expose arbitrary public ports. Persist wizard progress and let advanced users skip explanation. Show first meaningful local success with actual task result, chain operation and next action, not just a generated file.

## 5. Critical screen behavior

### Foundry

Project designer: left step list (commodity, protocol, participants, evaluation, service, acceptance), central structured controls, contextual explanation and manifest preview. Advanced raw editor accessible. Generate shows summary of files, modifications and dependencies; review diff before write, protect user files, clear conflict handling. Files view: standard tree, tabs, search, editor, diagnostics, format/save, Git changes and keyboard shortcuts. Present unsaved marker and recovery, no hidden destructive regenerate. Editor status (runner, revision, language) and inline diagnostics with links to official migration reference. On mobile support browse/read/edit without insisting on desktop density.

### Reactor

Environment card shows network/genesis (short ID with copy/full detail), image/SDK, lifecycle and prerequisites. Primary Start/Stop/Resume actions reflect actual job state; show real event stream and progress stages instead of invented percentages. Topology diagram from observed participants/configuration, role, readiness and unknown/stale badges; selecting node opens process/logs/identity detail. Timeline shows tasks, evaluation, weight planning, submission/commit/reveal/finality separately. Provide cancel, retry, reset confirmation, cleanup outcome and error detail. Logs support filtering, search, pause, copy, downloadable sanitized log. A failed job retains trace and evidence. No endless loading or auto-clearing failure.

### Intelligence and Trace

Agent panel has composer, model/provider availability and limits, context and network, session history, stop/resume. Each tool action shows actual input summary, permission verdict, running/result, expandable sanitized output. Show "proposed" patch with diff, affected graph and tests; approve or reject, checkpoint, rerun, observed comparison. Do not mark steps done on model text alone. If provider unavailable show explicit setup or deterministic workflow. Trace inspector: overview timeline, tree/graph with typed edges, source/log details, actual observed vs inferred and missing span labels. Weight batch expands to contributing evaluations; no false per-request reward. Click through to exact chain receipt or local verification. Copy stable refs, export redacted trace.

### Time Machine and Graph

Graph canvas plus accessible list/table alternative, filter by component/relationship/verification. Highlight selected impacted nodes, explain why, source of relationship, confidence and required reruns. Compare screen identifies immutable baseline/candidate, mode (replay/reproduce/counterfactual), changed variables, metric definitions, actual values, units, sample counts, variance/limitations. Empty before measurement; no seeded performance claims. Show "not comparable" where conditions differ. Allow reproduce both, export and link to evidence. Old release passport shows historical status and current stale status distinctly.

### Relay and app builder

Catalog search by netuid, publisher, service type, capability and execution status. Card shows native vs configured adapter, source block, latest observation, auth/payment requirements, schema status. Detail has operation list, input form derived from schema, raw preview, code snippets, credential references, estimated/unknown cost, execute controls and actual response/status/latency. Never render service-provided HTML as trusted markup. Keep output inert. Paid operations open explicit approval; insufficient credit/missing credentials explain next step. Unsupported operations remain visible but not actionable. Composition editor supports adding service nodes, connecting fields, validation of incompatible schemas, bounded budget, run per-node result and runnable export; provide form/list alternative on mobile. App builder includes real files, preview, build output and deployed URL only after actual success. Preview runs in restricted origin/frame and cannot access wallet/session tokens.

### Launch and Sentinel

Release candidate screen: exact source/revision, environment, checks with evidence refs and required/optional indicators, failures/stale, action to rerun; qualification refuses unresolved required checks. Passport readable without account if published, includes scope and limitations; verify/download/reproduce links. Deploy form names provider/account/project/network, cost limits, secrets references, review/confirm, real logs and final status. Missing hosting access -> export and exact manual instructions. Sentinel shows last observation age, authorized coverage, runner connected/stale, metrics with source/sample count. Alerts link to actual incident; triage uses timeline, affected graph, last known release, reproduce, approved remediation and post-change check. No green health if data stale. Rollback is a new reviewable operation.

### Commons, profiles, team and commerce

Catalog includes useful metadata (license, source, supported version, verification level, dependency/size, author, version notes, last updated). Distinguish verified identity from user claim, test result from independent reproduction. Preview and verify package before import; explicit opt-in execution. Publish wizard selects revision, license, artifacts and redaction, review public visibility. Free listings usable without payment. Paid listings show genuine price, mechanism, restrictions and settlement status; disable purchase if unsupported, never fake revenue or entitlements. User profile shows actual projects, releases and contributions only. Team roles and invitation/revocation have clear permissions; distinguish review from authorization to sign. No social metrics seeded for aesthetic reasons.

### Explorer and wallet

Global search for supported chain IDs, netuids, SS58 and extrinsic/block refs; clarify result type and network. Live reads carry block, timestamp and source. Use paginated tables and readable identifier abbreviations with copy/full reveal. Do not label missing data as zero. Read-only address mode available. Dev wallets separate from actual signer; no seed input in cloud UI. Transaction review shows network, signer/role, exact intent, amount/asset/netuid, fee/max, warnings, expiry and approval. Human review is separate from execution. If plan changes, show diff and require renewed approval. Financial success requires actual finalized/verified state; pending and failed states explicit.

## 6. Status language and interaction contract

Use short, precise text. Every action answers: what happens, which environment, what it costs, whether it needs approval, what result occurred. Reserve positive status for observed success. Standard terms: Not run, Preparing, Running, Awaiting approval, Pending chain, Finalized/dispatch succeeded, Failed, Blocked, Cancelled, Interrupted, Stale, Unsupported, Fixture, Simulated, Observed, Reproduced. Verification badges have tooltips with scope/method and links to proof; not generic trust labels. Localnet, public testnet and mainnet color-coded plus written network name. Fixture mode banner persistent. Public pages distinguish live reads from recorded example.

| State | UI behavior |
|---|---|
| Empty | Explain why empty and what to do next |
| Loading | Skeleton for reads; actual stages for jobs; cancel where possible |
| Partial | Show available data and missing fields; never replace missing with invented values |
| Error | Plain explanation, code, remediation, retry only where safe, details/logs |
| Blocked | Missing prerequisite or permission, exact action, preserve work |
| Stale | Last valid observation/time; refresh action; invalidate relevant qualification |
| Offline | Browser draft/read-only cached public view, no execution claim |
| Success | Actual observed result, scope and evidence link, next useful step |

Use confirmations proportionate to risk. Destructive local reset, package installation, external calls, publication and financial operations require clearly scoped review; no modal spam for routine reads. Prevent duplicate submissions, handle network reconnection, preserve form input. Toasts supplement inline status, never sole source of critical information. No notification promises without configured delivery.

## 7. CLI/TUI experience (equal priority to web)

CLI is a real product. `fettle` opens interactive home on TTY; plain help on non-TTY. Welcome shows version, project/network, runner and shortcuts; no giant ASCII art that consumes a narrow terminal. Use polished concise progress, meaningful icons with ASCII fallback, consistent tables and helpful remediation. A first-time user can `fettle init`, pick starter, `fettle doctor`, `fettle studio` or `fettle run start` without reading long docs. CLI and Studio use identical state. Output includes actual evidence path and command to verify. Never require signing for help or read-only queries.

Interactive agent: visible provider, current context, permission prompts, diff, tool progress, cancellation and session resume. Support `/help`, `/status`, `/diff`, `/undo` (scoped checkpoint, explicit impact), `/model`, `/exit` or equivalent documented commands. Prompts use safe defaults and explicit confirmation; no silent mutation. TUI supports keyboard-only, 80/100/120 columns, color/no-color, narrow truncation with full detail command, piped output and CI JSON. Do not mix spinner control chars with JSON. Errors include clear command and remediation. Package install/update/uninstall tested; shell completions and examples. Document alternative for unsupported OS. CLI must not depend on paid AI or hosted control plane for core operations.

## 8. Documentation and quality review

Docs portal: Quickstart; choose environment; Learn paths; project spec; CLI command reference; SDK/MCP; networks and wallets; signed requests; services and costs; runtime/trace; release/evidence; Sentinel and Commons; security, privacy and troubleshooting. Every copy button copies tested commands; version docs with software. Public release page and GitHub README link to install artifact and actual demo. Include screenshot walkthroughs from working app and exact reproduction.

Review with real tasks, not visual opinions alone: first-time user starts local reference; professional imports and diagnoses; app developer discovers and calls service; reviewer validates passport; operator investigates failure; mobile user browses and controls authorized cloud runner; CLI user installs and reproduces. Test keyboard/focus, contrast, screen-reader labels, reduced motion, responsive layout and slow/error paths. Record actual feedback, task completion, time, confusion and fixes. Remove dead navigation, placeholder actions, fake metrics, lorem ipsum and copied brand assets. Verify every CTA and link. Preserve consistent language between web, CLI and docs.

The target is a coherent, serious, beautiful and friendly developer operating system. A user should leave each screen with a clear understanding of what they did, what happened and what to do next.
