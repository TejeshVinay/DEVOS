# System architecture and technical approach

**Revision:** 0.2 implementation candidate · This file is the proposed equivalent of the original `technical-approach.md`. Final stack and module boundaries are ratified in bootstrap standup. Do not maintain two divergent architecture documents.

## 1. Architectural style

A modular monolith for the trusted control plane, with a separate executor bridge and isolated worker processes/containers. Prefer an existing proven individual coding loop (OpenCode) over rebuilding it. All developer identities share a capability model, not a role prompt. They are persistent records; an OpenCode session is an ephemeral execution context belonging to a developer/task/attempt. The scheduler owns all dispatch and all LLM activity counts against the same pool. No hidden planner, reviewer, summarizer or child model.

```mermaid
flowchart TD
 H[Human product owner/operator] --> UI[CLI / TUI]
 UI --> C[Trusted controller + Scrum Master service]
 C --> M[Meeting decision engine]
 M --> P[Approved plan / decision epoch]
 P --> S[Dependency and budget scheduler]
 S --> A[Developer D1]
 S --> B[Developer D2]
 S --> D[Developer D3]
 A --> X[OpenCode adapter]
 B --> X
 D --> X
 X --> W[Per-attempt sandbox / isolated checkout]
 W --> Q[Candidate + evidence]
 Q --> I[Serialized integration controller]
 I --> G[Protected repository head]
 C --> DB[(SQLite state and event journal)]
 C --> K[Trusted skill registry / context compiler]
 I --> DB
 X --> DB
 DB --> UI
```

The diagram represents data/control relations, not one shared mutable OpenCode session. Workers do not directly update the DB, approved docs, skill registry, main branch, permissions or cost ledger. Controller authenticates requests from each attempt, validates inputs and publishes events.

## 2. Subsystems and interfaces

| Module | Owns | Inputs → outputs | Must not do |
|---|---|---|---|
| `core` | IDs, configuration, clocks, process lifecycle | start/stop/reconcile → events | perform model reasoning |
| `agile` | meeting agenda, decisions, sprints | proposals + approvals → versioned decision batch | decide via free-text transcript alone |
| `developers` | identity, current assignment, competency | task/context → executor invocation | start child developer without scheduler |
| `planning` | dependency graphs, contract validation | approved tasks → ready sets | mutate decisions outside meeting |
| `scheduler` | slot, lease and budget reservation | ready sets → dispatched attempts | use model to select ordinary ready tasks |
| `executors` | OpenCode bridge, provider observations | task/context → execution events/candidate | declare task done |
| `workspace` | private checkout, manifests, reservations | revision + scope → workspace; diff → candidate | share writable checkout across workers |
| `collaboration` | notices, blocker/scope requests | changes → affected tasks | broadcast all logs to every agent |
| `memory` | context retrieval, artifact index | IDs/version → context manifest | treat old context as authoritative |
| `skills` | packages, validation, versions | skill gap/traces → candidate | self-promote or grant tools |
| `verification` | checks, review, evidence | immutable candidate + test spec → report | accept missing test evidence |
| `integration` | candidate queue, protected ref | verified candidate → merged commit/rejection | allow agent to push main |
| `security` | capability tokens, policies, sandbox | requested action → allow/deny/approval | trust model self-report |
| `observability` | costs, event projections, metrics | typed events → UI/report | store raw secrets or hidden reasoning |

## 3. Suggested stack (ratify, pin and document exact versions)

Python 3.11+ with Pydantic for schemas; SQLite WAL mode with serialized controller writer and explicit transactions; Typer + Textual for CLI/TUI (legacy already uses both); Git via argument-vector subprocess calls (no untrusted string interpolation); Linux containers using a validated rootless runtime; isolated Node/TypeScript bridge for the official OpenCode SDK or HTTP API if supported. Python async tasks for worker coordination; no need for LangGraph in the inner loop since OpenCode owns it; reuse legacy graph patterns only for explicit outer lifecycle if useful. Pytest for control plane, framework-specific test runners in disposable containers. ripgrep/import scans/Tree-sitter later. JSON/YAML schema validation; OpenTelemetry optional after typed event journal works. No required vector DB, message broker, Kubernetes, or external SaaS in P0.

## 4. Deployment and trust boundaries

Controller and DB run in trusted host/service context; worker containers run as unprivileged distinct users or equivalent isolation. Each receives a disposable checkout of the approved base, read-only approved context/skills, private scratch, and a scoped authenticated broker connection. Provider access only via approved gateway or controlled executor service. No Docker socket, host home, controller state, global Git credentials or sibling workspaces mounted. Private Git clones preferred over mounting shared `.git` metadata into untrusted workers; trusted controller may use worktrees for candidate integration. Test runners run in separately isolated ephemeral environments with protected tests read-only; use synthetic data. Host OS choice may require WSL2. No production deploy in P0.

## 5. Runtime flows

### Project startup

Import repo at immutable base SHA or initialize empty repo; inventory languages and files without executing repository code. Pin executor and toolchain capabilities; establish project policy and human budgets. Bootstrap standup approves PRD, technical design, skill baseline, contracts and task plan. Project becomes runnable only after all required approvals and isolation probes pass.

### Work dispatch

Scheduler obtains current epoch and integration head, calculates ready DAG nodes and compatible scopes; reserves slot, budget and write lease in one DB transaction. Create task checkout and manifest; compile only approved context and relevant skills. Launch adapter with scoped credentials and timeout. Persist session ID and usage cursor. Observe events; process cancellation or scope requests. On completion, collect tracked and untracked changes and diff from assigned base; do not rely on agent's reported files. Freeze candidate commit and evidence; release active model slot only when execution has ended. Resource lease remains until candidate integrated, invalidated or safely abandoned.

### Meeting and change propagation

At standup, capture stable decision epoch; pause/cancel affected sessions or wait until safe boundary. Proposals include affected contracts and scopes. On valid close, commit decision batch, increment epoch, project markdown snapshots, invalidate impacted tasks and evidence, then resume scheduling. Notification may be delivered at next safe invocation; no assumption that live model context can be rewritten. Cancel and create fresh session from checkpoint if required. Unaffected tasks remain valid if their pinned resource versions and approved scope have not changed.

### Integration

Controller creates ephemeral candidate atop current head; checks scope, versions, actual diff, patch applicability and protected contracts; runs tests and review against candidate digest. Publish with compare-and-swap on expected head under serialized merge lock. If head advances, revalidate candidate and evidence before publication. Record prepared/published/finalized journal; reconcile if crash between DB and Git updates. Task DONE only after head includes commit and required evidence persisted. See the task/workspace protocol below.

## 6. Project artifacts and authority

```text
trusted-harness/                  # source of this application
  src/devos/{core,agile,developers,planning,scheduler,executors,workspace,
             collaboration,memory,skills,verification,integration,security,observability}/
  bridge/opencode/                # isolated SDK/HTTP adapter
  tests/{unit,integration,security,fixtures,benchmarks}/
  docs/                           # this pack, ratified versions
project-control/<project-id>/     # outside developer mounts
  state.db                        # canonical state + events + approvals
  evidence/                       # content-addressed immutable reports
  decisions/                      # exported ADR/meeting artifacts
  skills/                         # approved versioned packages
  integration-repo/               # protected authoritative ref
workspaces/<attempt-id>/          # disposable, isolated; no trusted DB
```

Generated application repo has `AGENTS.md`, `docs/PRD.md`, `docs/ARCHITECTURE.md`, `docs/DESIGN.md`, `docs/contracts/`, `docs/decisions/`, code/tests. Approved docs are projected from controller state, read-only to worker or validated at submit; actual authoritative versions live in trusted state. Don't rely on application repository text to change policy. Keep code in Git; state/decision DB is authority for scheduling. Atomicity across Git+SQLite is achieved by reconciliation protocol, not by pretending they share one transaction.

## 7. Concurrency and failure guarantees

Plan first; only launch disjoint expected writes and stable dependency contracts; private workspaces protect tentative state; validate actual scope and latest dependency revisions at merge. Read footprints initially conservative, not fully observable under arbitrary shell commands. Do not claim serializability or absence of all semantic conflicts. Use contract/acceptance tests, conservative invalidation and single-writer integration. A blocked task can be rescheduled after meeting; never automatically change ownership. If worker crashes, supervisor kills its process group/container, reconciles usage, releases slot only after confirmed termination, preserves sanitized checkpoint, and records retry or blocker. If usage unavailable, block budget-sensitive execution. If controller crash, recover leases via fencing token and journal; stale workers cannot submit accepted changes. If OpenCode lacks necessary controls, restrict supported modes or use different adapter after standup; no silent fallback.

## 8. Architecture fitness functions

Automated checks enforce no worker import of protected state-write module, schema validity, explicit event version, denied subagent, path constraints, lock fencing, no merge without matching evidence, no binding decision without committed meeting, and no unmetered invocation. All integration state transitions are tested with fake executor before real provider calls. Decisions have ADRs, not only prose in code.


## OpenCode execution adapter

### 1. Decision and boundaries

Use OpenCode as each developer's execution engine, via a pinned supported SDK or documented HTTP interface. Do not fork or rebuild its model loop initially. Separate sessions alone do not prove workspace or security isolation; our controller and operating system provide these guarantees. The official documentation currently describes V2 configuration and migration from V1; the official release page includes V1 v1.19.6 and newer V2 releases. Do not treat v1.19.6 as the latest overall release; select exact release only after a feasibility spike. Do not mix V1 `permission`/`bash`/`task` names with V2 `permissions`/`shell`/`subagent`. See the implementation reference links below. No runtime behavior was tested in preparing this document.

### 2. Adapter interface (our abstraction, not SDK signatures)

```python
class DeveloperExecutor(Protocol):
    async def capabilities(self) -> ExecutorCapabilities: ...
    async def start(self, request: ExecutionRequest) -> SessionHandle: ...
    async def events(self, handle, cursor=None) -> AsyncIterator[ExecutorEvent]: ...
    async def send(self, handle, message: ApprovedInput) -> None: ...
    async def cancel(self, handle, reason: str) -> CancelResult: ...
    async def status(self, handle) -> ExecutionStatus: ...
    async def collect(self, handle) -> CandidateManifest: ...
```

`ExecutionRequest`: project/developer/task/attempt IDs, mode (meeting, implementation, review, learning), approved epoch, immutable context manifest, workspace location, model/provider reference, skill versions, capabilities, deadline, cost reservation ID. `SessionHandle`: executor version, session identifier, container identity, event cursor. `ExecutorEvent`: event id/source seq, kind, sanitized content/evidence refs, usage delta or cumulative reading with units and scope. `CancelResult`: requested vs confirmed terminated, outstanding usage and side effects. `CandidateManifest`: base SHA, candidate SHA, actual changed paths, untracked file policy, checkpoint, tool outcomes; controller computes trusted manifest independently.

### 3. Integration strategy

Use one independent OpenCode process or server/location per attempt in an isolated workspace. P0 run sequential calls in an individual session; scheduler owns cross-agent concurrency. A stable developer identity may get a fresh session for each task/meeting agenda; do not preserve unbounded conversation history across projects. Meeting mode is read-only against snapshot, structured proposal output; implementation mode receives write scope; review mode receives read-only candidate and isolated test overlay. No direct worker access to controller state. Use native skills/instructions as delivery mechanisms for approved content, not as permission mechanisms. Meeting, reviews and skill learning use same developer pool and metered adapter. Disable subagents, unapproved plugins/MCP, remote integrations, unrestricted network, external directories and background tasks that escape supervision. Workers cannot change their own config or permissions.

### 3a. Concrete first adapter and minimal capability contract

Prefer Python control plane + HTTP client against separately supervised local OpenCode service per developer/attempt; exact process/server start flags and request schemas are discovered from the chosen installed version. If a native SDK is easier, implement a small TypeScript bridge exposing our same internal contract. Never let the generated application invoke the privileged adapter directly. The CLI is a useful first probe, not the only integration choice. V1 probe examples (verify against `opencode --help`, `opencode run --help` and the installed release):

```sh
opencode --version
opencode run --format json "Read the fixture README and return its title. Do not edit files."
# Use the session ID observed in the real output, not a guessed value:
opencode run --session "$SESSION_ID" --format json "What was the title?"
```

For V2, use its documented API/SDK and installed command help; do not assume V1 flags or JSON field names remain valid. CLI/SDK/ACP transport is a configuration choice, not a different developer type. No terminal-screen scraping or GUI keystrokes. Do not use blanket automatic permission approval. Paid calls only after user grants a small research budget and trusted setup succeeds.

Required normalized capabilities: `session_create`, `prompt`, `session_resume`, `events`, `status`, `cancel`, `confirmed_stop`, `native_tool_access`, `usage_observation`, `skill_load`, `child_denial`, `workspace_containment`, `candidate_capture`. Record explicit status SUPPORTED/UNSUPPORTED/UNVERIFIED, tested version, evidence and limitations. Optional: prompt interruption/inbox injection, hook mediation, strict pre-request budget, native structured output. Missing optional capabilities must not block a safe simpler path. Missing core capabilities block live dispatch. A new session on the same developer can replace resume for a stale task, but demonstrate ordinary multi-turn persistence separately. Meeting turns may request text/JSON with native edits/shell disabled; parse and validate responses, cap repair attempts, defer on malformed or missing output. Never rely on model self-report for lifecycle or resource enforcement.

### 4. Capability spike (P0 blocker)

| Probe | Procedure | Required result / fallback |
|---|---|---|
| Version discovery | Pin binary, SDK, API schema, provider/model; record hashes | Reproducible installation; fail unsupported versions |
| Session isolation | Launch two independent sessions with different locations and state dirs | No session/cwd mixup; separate filesystem mounts |
| Event stream | Collect tool, usage, lifecycle and error events; reconnect after disconnect | Durable event mapping; poll/reconcile if event stream loses cursor |
| Cancellation | Cancel during model/tool action; inspect child processes | Confirm stop or kill container/process group; do not release slot prematurely |
| Subagent denial | Test native child tool and background launch | No fourth model session; deny child tooling and restrict network/provider credentials |
| File protection | Attempt native edit and shell write outside scope, path traversal, symlink and rename | Block at OS boundary or quarantine actual diff; host/other workspaces never reachable |
| Skill loading | Supply one trusted skill version and inspect visible session behavior | Version recorded, no unapproved skill/plugin discovered |
| Metering | Compare usage events to gateway/provider totals including retries/cached tokens | Non-double-counting actual ledger; hard cap only if pre-request gateway proven |
| Fresh context | Inject approved dependency update at supported safe boundary or cancel/restart | No promise of rewriting old internal context; restart from fresh manifest if uncertain |
| Candidate capture | Agent edits via tools, formatter and generated files | Actual diff/manifest captures all candidate changes; policy applied independently |

Document PASS/FAIL/UNKNOWN, exact commands and evidence. Any FAIL in isolation, cancellation, subagent prevention or budget policy blocks live execution. If SDK cannot support an operation, use documented API or conservative cancel/restart; otherwise defer feature or choose alternate executor via standup. No unsupported API signatures assumed.

### 5. Budget and observability

Meter provider/model input/output, cached tokens if available, currency and timestamped price source, attempt and purpose. Usage may be cumulative; calculate delta keyed by session/sequence and reconcile final totals. No raw credential storage. Global concurrency semaphore protects all developer turns. In strict mode a scoped gateway must also prevent provider calls outside policy; in controlled research mode restrict approved provider/endpoint and child/background capabilities, enforce process/time/step limits and clearly disclose that monetary cap is not guaranteed. Never store unrestricted long-lived host credentials in a worker. Reserve worst-case configured per-request cost and output bound before forwarding, with conservative treatment of unknown pricing; release unused reservation on settlement. If native engine cannot route through enforceable gateway, label cost cap best-effort and require explicit operator opt-in for experiments; strict-budget mode refuses run. Wall time and tool limits enforced separately via supervisor. Never silently advertise exact dollar cap based only on after-the-fact events.

### 6. Adapter tests and upgrade policy

Fake executor scripts event sequences, stale read, duplicate event, timeout, partial usage, malformed proposal, crash and cancellation. Real adapter conformance tests run in dedicated fixture with no production secrets and a small approved budget. Pin release and schema; upgrades only after capability suite and a recorded standup decision. Provider/model fallback may occur automatically only within preapproved policy, same budget and logged model identity; otherwise block. OpenCode licensing and dependency obligations checked before redistribution; no assumptions about license in this design.


## Task decomposition, workspace and integration

### 1. Planning algorithm

At standup, one developer proposes a decomposition from approved requirements and repo inventory; others challenge interfaces, duplicate work and dependencies. Controller validates the resulting task DAG and resource scopes; developers revise proposals in the meeting. Prefer small independently testable vertical slices. If a large feature (e.g. frontend) needs multiple developers, first agree shared component interfaces, route conventions, design tokens, types and contracts; divide by feature/module and assign a single owner to shared wiring. Do not split a highly coupled task solely to keep developers busy. Common files such as package manifests, lockfiles, schema migrations, routes, shared components and configuration are protected by separate ownership.

Each task has objective, requirement IDs, acceptance tests, expected read footprint, allowed write patterns, protected resources, stable contract revisions, prerequisites, skill requirements, risk and budget. Distinguish hard dependency (integrated predecessor required) from interface dependency (approved stable version with mocks/contract tests permits parallel work). Detect cycles; unresolved cycles mean merge tasks, establish interface or serialize, all in standup. Task scopes are canonical path patterns with explicit exclusions. For new repo, scaffold first or declare allowed new paths. Prefer directories owned by one task, not unrestricted `src/**`. Overlapping glob patterns must conservatively conflict; use normalized path-prefix trie or conservative wildcard intersection. Treat unknown overlap as conflict.

### 2. Scheduler

Ready(task) iff task revision is approved, all hard dependencies DONE and relevant contract versions approved/current, prerequisites/skills available, task not blocked, budget and policy satisfied. Pairwise compatible iff write sets do not overlap, neither writes another's relevant read resources unless approved stable interface permits it, and runtime resources are independent (ports, test DBs, package cache writable state). Use deterministic priority score: approved backlog priority, dependency criticality, age; subtract conflict/rework risk and estimated cost. Tie-break by task ID. Choose at most three compatible tasks; idle slots are good if work is coupled. Assignment eligibility set approved at meeting; scheduler may select identity within that set. Never assign an author as required independent reviewer. No polling LLM for assignment.

```text
transaction:
  ensure project running, decision epoch published
  compute ready candidates and live reservations
  choose compatible assignments
  reserve budget + developer slot + scoped write lease
  create attempt with monotonically increasing fencing token
outside transaction:
  create workspace, launch executor
on launch failure:
  compensate reservations, record failure; retry only under policy
```

If lease expired, supervisor confirms old worker stopped or fences its submits before reassigning. No lease held while indefinitely waiting for meeting/human. Acquire full set atomically rather than hold-and-wait; if not available, defer. Lease lifetime and heartbeat configurable; preserve checkpoint and audit on release. A stale token cannot submit or integrate even if old worker finishes late.

### 3. Workspace isolation

Use controller-owned Git repo/ref and per-attempt clone or safely isolated worktree at pinned base. Worker gets no write access to main, shared `.git` objects/refs, siblings or controller. Prefer separate clones in containers for security. Use read-only base/protected files with writable approved subtrees or isolated overlay; path broker checks canonical paths, symlinks, hardlinks, traversal, renames/deletes and case sensitivity. Where precise writable mounts not feasible, allow writes only in private sandbox, but reject/quarantine any out-of-scope changes on submit. This is containment, not real-time enforcement of task scope; never market it as the latter. Whole-host isolation is non-negotiable. Scratch paths never integrated. Check ignored/untracked files, binary changes, mode changes, symlinks and submodules. New dependencies/lockfiles require approved task. Each test database and port scoped; no production resources.

### 4. Change request

When a developer identifies a missing shared resource, it emits SCOPE_REQUEST with reason, required paths, impacted requirement/contracts, proposed migration or alternative, and checkpoint. Stop affected action; retain private changes. Controller checks conflicts and builds agenda. In standup developers discuss, approve/deny/split task; if approved, create task revision v+1 and update decision epoch. Release/reacquire lease, refresh manifest and revalidate prior work. No prompt or unilateral operator edit to allowed paths grants authority. If dependency change is already approved, send targeted notification; unaffected tasks continue. If a notification cannot be reliably injected, cancel/restart session with fresh context and checkpoint. No promise to edit hidden reasoning or guarantee reuse of all partial work.

### 5. State footprint and stale checks

Record base SHA, expected paths, observed reads via supported tool events, actual diff paths, requirement/ADR/contract/skill revisions and test environment identity. Shell reads may be invisible; mark `coverage=partial` and conservatively compare expected dependency set, relevant module/import graph and protected contract changes. Don't claim complete read set or serializable transactions. Relevance is derived from approved dependencies and static analysis; dynamic behavior may need integration tests. Tentative proposals can notify consumers before merge but don't become authoritative code. At integration, reject if required contract/requirement/scope revision changed; for code head advances, attempt candidate merge only if scope and dependency checks hold. If stale, selectively revalidate or return fresh context; contract change requires meeting authority. Unaffected patch hunks may be preserved after tests; no automatic arbitrary semantic rewrite.

### 6. Submission and integration sequence

1. Stop worker writes and freeze candidate from actual Git diff/base; collect manifest incl. untracked allowed files, hash; validate scope and fencing token. Agent summary is informational only.
2. Put candidate into queue; state SUBMITTED. Trusted controller checks base, revisions, path/lease and approval. Invalid -> BLOCKED or REJECTED with evidence.
3. Under merge queue single-writer discipline, create disposable candidate on latest authoritative head using safe Git application/cherry-pick (no force updates). Conflict -> return to developer with actual conflict evidence; do not automatically choose one side. If integration itself requires shared edits, assign separate integration task via approved plan or reconvened standup.
4. Run protected acceptance, regression, contract and security tests in isolated verification environment. Store exact candidate SHA/tree, protected test suite revision, environment hash and outputs. Non-author peer review when required gets real patch against current head; no stat-only diff or silent truncation. Reviewer proposes findings; cannot self-approve or change source.
5. All required gates PASS -> write integration journal PREPARED(expected_head, candidate, evidence_digest, fencing token). Publish with compare-and-swap; if head changed re-run affected checks and review on new candidate. Journal PUBLISHED then FINALIZED, link accepted commit and mark DONE. If crash, inspect actual ref and journal; idempotently finalize if exact candidate present and evidence valid, otherwise recover/hold. Never blindly publish again.
6. Emit INTEGRATED and dependency changes, release scope lease, unblock successors. Rejection preserves previous head and sanitized checkpoint. Retry within budget and existing scope; architecture/scope changes go to meeting.

### 7. Key examples

- D1 auth UI and D2 roadmap UI read the same approved design tokens; no writes to tokens, can run concurrently. D3 shared route task waits until agreed component exports available. D1 and D2 cannot both modify `App.tsx`.
- D1 backend implements OpenAPI v2, D2 UI uses generated mock v2. If backend requires incompatible v3, D1 proposes in standup; D2 checkpoints and refreshes only after ratification. Both tested against final version.
- Two developers changing different files but introducing incompatible business rules may pass Git merge. Requirement-level tests and peer review remain mandatory where specified. No guarantee of zero semantic conflicts.


## Canonical state and contracts

### 1. Persistence model

Use SQLite with explicit migrations and foreign keys. One controller writer; immutable event journal plus materialized tables updated in same transaction. Events carry schema version; projection can rebuild. Artifacts and evidence stored by content digest outside worker mounts. UTC ISO-8601 timestamps plus monotonic runtime timer. Stable UUID/ULID or project-prefixed IDs; no reliance on file timestamps for versions. Human-readable Markdown is exported from structured decisions, not parsed as the only state authority.

| Entity | Key fields / constraints |
|---|---|
| Project | id, repo, authoritative_ref, goal, timezone, policy_rev, decision_epoch, status |
| Requirement | id, revision, text, AC IDs, priority, status, approval_id |
| Artifact | id, kind, version, digest, path, epoch, owner, approval_id |
| Meeting | id, kind, sprint_id, base_epoch, state, agenda_digest, timer/budget, opened/closed_at |
| Message | meeting_id, seq, timestamp, speaker, public text, proposal_id; unique meeting+seq |
| Decision | id, meeting_id, category, before/after, affected IDs, rationale, alternatives, acknowledgments, digest, status, epoch |
| Approval | id, principal, decision_digest, epoch, scope, issued_at, expires_at, verdict |
| Sprint | id, goal, start/end/ticks, approved task revisions, budget, status |
| Developer | id D1/D2/D3, status, competency observations, current_attempt; unique active attempt |
| Task | id, revision, req_ids, dependencies, read/write patterns, risk, skill versions, AC, budget, status, eligibility, approval_decision |
| Attempt | id, task revision, developer, base SHA, context digest, executor version/session, state, checkpoint, fencing token |
| Lease | id, task/attempt, resource pattern, fencing token, expiry, heartbeat, status |
| Contract | id, type, revision, digest, dependencies, status, decision_id |
| Footprint | attempt_id, read/write resources + versions, coverage, requirements/skill/contract revs |
| Candidate | id, attempt, base SHA, candidate SHA/tree, manifest digest, state |
| Evidence | id, candidate digest, criterion, suite/environment revision, verdict, artifact digest, run timestamps |
| Integration journal | id, candidate, expected head, published SHA, evidence digest, state; unique publish token |
| Skill | id, version, scope, dependencies, provenance, tests, evaluation, status, decision_id |
| Budget reservation | id, project/sprint/task/attempt/meeting, currency, amount, status, expiry |
| Usage | source/session/event seq, tokens, pricing version, actual/estimated/unknown, cost, purpose |
| Event | id, project seq, schema_version, correlation IDs, actor, time, type, redacted payload |

Indexes: task status/sprint, dependency target, active lease/attempt, meeting status, candidate state, event project+seq, usage unique source/session/seq. Constraint: maximum three developer identities per project; maximum three concurrently active slots across modes; DB reservation in serialized transaction. Store money as integer micro-units with currency, tokens as integer. Usage may be provider cumulative; deduplicate and reconcile. Never store raw API keys or private reasoning traces.

### 2. State machines

```mermaid
stateDiagram-v2
 [*] --> DRAFT
 DRAFT --> READY: meeting approved and deps satisfied
 DRAFT --> BLOCKED: unresolved decisions or deps
 BLOCKED --> READY: deps satisfied or revised approved contract
 READY --> RESERVED: atomic slot/lease/budget
 RESERVED --> RUNNING: executor confirmed
 RESERVED --> READY: launch fails safely
 RUNNING --> BLOCKED: scope / stale / budget / human
 RUNNING --> SUBMITTED: frozen candidate
 SUBMITTED --> VERIFYING
 VERIFYING --> CHANGES_REQUESTED: fail or review findings
 VERIFYING --> BLOCKED: unknown or approval missing
 CHANGES_REQUESTED --> READY: retry under same approved scope
 VERIFYING --> INTEGRATING: all gates pass
 INTEGRATING --> DONE: verified head + journal finalized
 INTEGRATING --> BLOCKED: conflict or changed state
 DONE --> REOPENED: new evidence / requirement revision
 REOPENED --> READY: approved revised task
```

All nonterminal states may go CANCELLED by authorized stop/cancel policy; preserve trace. Task revision superseded -> no new attempt; historical state immutable. DONE task reopened with new revision when requirements change; do not erase old accepted evidence. Attempt states CREATED/STARTING/RUNNING/CANCEL_REQUESTED/TERMINATED/SUBMITTED/FAILED/QUARANTINED; slot remains active until process termination confirmed. Meeting states DRAFT/OPEN/CLOSING/COMMITTED/CLOSED or EXPIRED/ABORTED; COMMITTED decision batch durable, projection failure blocks dispatch until repaired. Proposal DRAFT/PROPOSED/CHALLENGED/ACCEPTED/REJECTED/DEFERRED; ACCEPTED only at successful meeting commit. Skill DISCOVERED/CANDIDATE/VALIDATING/VALIDATED/ACTIVE/QUARANTINED/DEPRECATED. Safety quarantine may apply immediately under existing policy; promotion/replacement requires meeting.

### 3. Typed event envelope

```json
{
  "schema_version": 1,
  "event_id": "EV-1042",
  "project_id": "P-001",
  "seq": 1042,
  "occurred_at": "2026-12-01T10:00:00Z",
  "actor": {"kind": "developer", "id": "D2"},
  "sprint_id": "S-002",
  "meeting_id": null,
  "task_id": "T-014",
  "attempt_id": "A-023",
  "session_id": "executor-session-example",
  "type": "SCOPE_REQUESTED",
  "payload": {"resource": "src/shared/types.ts", "reason": "missing nested module type"}
}
```

Events: PROJECT_CREATED, MEETING_OPENED, MESSAGE_RECORDED, PROPOSAL_SUBMITTED, DECISION_DEFERRED, APPROVAL_RECORDED, DECISION_BATCH_COMMITTED, ARTIFACT_PUBLISHED, MEETING_CLOSED, TASK_READY, SLOT_RESERVED, LEASE_ACQUIRED, SESSION_STARTED, TOOL_OBSERVED, USAGE_RECORDED, SCOPE_REQUESTED, DEPENDENCY_CHANGED, ATTEMPT_CHECKPOINTED, CANCEL_REQUESTED, SESSION_TERMINATED, CANDIDATE_SUBMITTED, SCOPE_VIOLATION, CHECK_RECORDED, REVIEW_RECORDED, INTEGRATION_PREPARED, INTEGRATION_PUBLISHED, INTEGRATION_FINALIZED, LEASE_RELEASED, SKILL_CANDIDATE_CREATED, SKILL_QUARANTINED, SKILL_PROMOTED, BUDGET_EXHAUSTED, SPRINT_REVIEWED, RETROSPECTIVE_RECORDED. Controller assigns trusted sequence; adapter IDs used for deduplication; unknown event types logged/rejected according to schema policy, not interpreted as commands. Untrusted text is data.

### 4. Invariants (implement tests before real inference)

I1 active slots <= 3; no identity has two active attempts; internal child agents denied. I2 every binding decision has committed meeting and required acknowledgments/human approval digest. I3 task execution pinned to approved contract revision, epoch/context and valid lease token. I4 no incompatible leases overlap. I5 workers cannot publish main or mutate authoritative DB/tests/skill policy. I6 evidence must match candidate, environment and required suite; UNKNOWN is not PASS. I7 task DONE iff verified published commit recorded and journal finalized. I8 actual and reserved budget accounted for under explicit policy; unknown usage blocks strict mode. I9 stale submissions rejected even after crash/reassignment. I10 no automatic skill promotion or privilege escalation. I11 only valid approved changes advance affected contract revisions. I12 event replay is idempotent. I13 no unapproved external side effects. I14 no authority granted by agent prose, tool results or repository contents.


## Skills and memory

### 1. Principle

All three developers can research, plan, architect, code, test, review, operate within permission and learn. A role is a temporary meeting/task responsibility; a skill is a reusable procedure with applicability and validation; identity is persistent across sessions. Skills do not imply model weights change. No separate learning agent. A task may need zero extra skills, one curated skill, or a learning subtask assigned to a developer within the same three-slot/budget rules.

### 2. Skill package and registry

```text
skills/<skill-id>/<version>/
  SKILL.md          # purpose, steps, pitfalls, boundaries
  metadata.yaml     # applicability, version, provenance, dependencies
  references/      # reviewed docs/links; licenses and date
  examples/        # small sanitized examples
  validation/      # protected test definitions / fixture references
```

General skills: repo inspection, requirements analysis, task decomposition, debugging, testing, review, secure coding. Specialized: React, FastAPI, PostgreSQL, migrations, accessibility, OpenAPI, deployment (sandbox only). Start with curated general skills and a small stack-specific set approved at bootstrap. Do not preload the whole library. Retrieve using task tags, framework/versions, language, applicability and prior validated effectiveness; deterministic filtering first; LLM research when actual gap. Record exact skill version and digest in context manifest. Skill cannot grant permissions or authorize dependencies. Unknown/expired or incompatible skill not active; use trusted baseline or block if critical.

### 3. Acquisition workflow (P1)

1. Developer identifies knowledge gap from task or evidence, checks active skill registry and official references.
2. Request learning work within task contract or as standup-approved subtask; allocate budget and scope. Research approved official documentation/reproducible examples; record source URL/date/version/license, distinguish trusted instructions from untrusted external content.
3. Experiment in isolated scratch with representative fixtures. Create candidate skill with intended applicability, procedural guidance, pitfalls, constraints, expected benefit and independent tests. Exclude secrets, proprietary project data and raw long transcripts.
4. Quarantine candidate; inspect metadata, references and scripts for unsafe behavior. No execution of candidate code outside sandbox, no implicit network or permission escalation.
5. Non-author developer/independent protected tests evaluate candidate vs active/no-skill baseline on unseen tasks with same model and budget; record successes, failures, costs and adverse cases. Validate compatibility and safety, not only a self-written test.
6. At retrospective propose updates from verified traces; at next standup decide promotion with evidence and required human approval if privileges/policy affected. Controller publishes immutable version. Previously running tasks stay pinned unless invalidated by approved change or safety quarantine.
7. Monitor effectiveness; regression -> quarantine immediately under policy and notify affected tasks; standup decides rollback/deprecation. Keep previous validated version available if safe.

### 4. Experience distillation

For each verified task record public action/observation, model+skill versions, tests, failure cause evidence, resolution and cost. Cluster recurring failures (e.g. adding NOT NULL field to populated DB without backfill). Candidate lesson: inspect existing rows, plan backfill, test migration on representative data, verify data preservation and rollback. Don't generalize from unverified success or one project-specific trick. Separate training/evolution tasks from evaluation tasks; deduplicate; no benchmark leakage. If cause uncertain, mark hypothesis rather than a skill. Store proposed delta to SKILL.md, not growing transcript. Regression check against prior skill and no-skill baseline. Trace2Skill-inspired approach; no claim of reproducing its experiments. SkillRL-inspired hierarchy and performance-triggered improvement, not RL training. SkillsBench-inspired independent comparison, not assumption that self-generated skills help.

### 5. Memory tiers

| Tier | Contents | Lifetime and authority |
|---|---|---|
| Task working context | task, relevant code/contracts, tool outputs, checkpoint | ephemeral, pinned to attempt; refresh on invalidation |
| Project semantic state | approved PRD, ADRs, design, interfaces, backlog | versioned, binding only via meeting decisions |
| Episodic | public actions, failures, evidence, human corrections | durable redacted trace; not binding instructions |
| Procedural | validated skill packages and reusable lessons | versioned, governed, applicability-scoped |
| Individual competency | observed task outcomes, skill use, difficulty, cost | sparse data; uncertain estimates, not permanent role |

Do not let personal/project memories leak across unrelated projects. Shared registry contains sanitized generic skills only; project-specific procedures scoped to project. Context compiler includes task revision, requirement and AC snippets, relevant ADR/contract versions, repo pointers, protected instructions, selected skills, recent failure evidence and unresolved blocker. Maintain manifest of digests, reasons and token estimates. Use file paths and explicit IDs first; semantic search optional later. Large logs remain artifact refs; include bounded excerpts and on-demand retrieval. Preserve safety constraints and binding decisions under compaction. Agent context is not canonical state. If executor cannot remove stale context, restart fresh session from manifest/checkpoint. Track context reduction cost vs success, not merely length.

### 5a. Concrete session and context implementation for the deadline

- `DeveloperIdentity(project_id, id, display_name, profile_ref)` is independent of OpenCode. `SessionBinding(developer_id, purpose, task_or_meeting_id, attempt_id, executor_instance, native_session_id, base_sha, manifest_digest, status, last_event_cursor)` connects durable team records to native history. One active binding per identity, at most three across all modes. Never share a session across identities. An inactive stored conversation consumes no ongoing inference.
- For a task: start a fresh session at task revision/base, resume the same session for closely related corrections only while contract versions and permissions are unchanged. Persist binding before treating a prompt as accepted; ambiguous network submission is reconciled by status/messages, not blindly repeated. If a developer changes responsibilities, use a new purpose-bound session. If an affected contract changes, fence old attempt and cancel/checkpoint, then start fresh with authoritative manifest. Do not promise surgical modification of hidden context.
- For a meeting: separate read-only session per developer per meeting (can reuse that session across speaking turns), immutable snapshot of relevant approved artifacts and pending proposals. Each prompt carries agenda item, speaker, public message delta since the last cursor, allowed output schema, remaining budget and proposal digest. First round may ask independent proposals; later turns must see peer contributions. Do not pass one developer's entire private history to another. Native context compaction remains OpenCode's responsibility.
- `ContextManifest` includes project/sprint/task/attempt, purpose, epoch, base SHA, policy revision, requirement IDs/revisions, ADR/contract digests, skill IDs/versions, evidence references, prior checkpoint and estimated tokens. Store canonical serialized manifest with digest. Generate a read-only per-attempt context pack with concise `AGENTS.md`/prompt and referenced artifacts. Use an explicit relevance index by task/requirement/component; no embeddings required. Context is reconstructed from trusted state, not from stale conversation summaries.
- Shared memory writes are proposed, versioned and validated. Individual developer episode entries contain task result, known failure, verified correction, evidence and skill versions; do not store raw secrets or private reasoning. In MVP select last relevant 1–3 bounded lessons using tags; mark unverified lessons as hypotheses. Project facts always come from approved versions. A session summary cannot supersede an ADR or grant authority.

### 5b. Meeting engine implementation contract

The controller (not an additional model) constructs an agenda from verified event projections and pending proposals, creates a read-only meeting snapshot, reserves the shared developer slots and budget, and calls the chosen developer sessions. Use a deterministic bounded turn sequence: propose, challenge, revise/acknowledge, then validate and publish. For technical items at least two distinct developer identities acknowledge the exact same proposal digest (or recorded human technical review fallback for a single-developer bootstrap per RULES); impacted developers acknowledge; no fabricated votes. One developer can consolidate after discussion. For the 15-minute default, cap at six paid turns including repair calls, split agenda if necessary, and use monotonic deadline. Human approval may be pending beyond timebox; defer and reconvene, do not hold an active model slot while waiting.

A normalized `MeetingTurn` includes meeting_id, agenda_id, developer_id, ordinal, `kind` (STATUS/PROPOSAL/CHALLENGE/REVISION/ACK/DISSENT/BLOCKER), public text, optional structured proposal, referenced proposal digest, evidence refs and observed usage. `Proposal` contains category, before/after, impacted artifacts/tasks, dependency/ownership effects, alternatives, rationale, tests, risk and human-approval requirement. The trusted controller generates/validates IDs and digests, attaches the actual session identity; a model cannot claim to speak for another developer. Reject invalid or stale acknowledgments. Use one transaction to commit valid decisions, advance epoch and persist versions; regenerate read-only Markdown snapshots and block dispatch if projection fails. On expired meeting, only already committed decisions survive; other proposals remain deferred. The full transcript is audit evidence; compact decision record is authoritative memory. See RULES for approval policy.

### 6. Skill evaluation policy

Before promotion: source/provenance complete, no forbidden actions, compatibility checks pass, protected suite passes; compare held-out tasks against baseline under matched model and budget. Proposed minimum initial suite: at least three distinct unseen fixture tasks and one negative/unsafe or inapplicable task, insufficient evidence if too few. This is an engineering gate not statistical proof; research experiments require larger preregistered samples. Human-approved policy defines acceptable cost/quality trade-off; record uncertainty. Skill with lower quality or materially higher cost without justified benefit is not promoted. Track use, success, false applicability and cost by version. Never update active skill text in place.


## Verification and evaluation

### 1. Evidence policy

PASS means a specified check ran on the exact candidate with expected environment and passed; FAIL means negative evidence; UNKNOWN means missing, truncated, expired, unavailable or inconclusive evidence. SKIPPED is allowed only for explicitly optional checks and is not PASS. Mandatory checks fail closed. No task marked done on model assertion. Every criterion has objective evidence where possible, otherwise named human acceptance and reason. Review of actual diff (including changes not summarized by author), protected tests, and final merged candidate, not only local working branch. Review exception or malformed output -> UNKNOWN; empty diff must be justified by task (e.g. research-only) and independently validated, never automatic approval.

### 2. Gate sequence

G0 approved task and policy, version/fence/scope valid; G1 static checks/build and required unit tests; G2 integration/contract tests and regression on candidate atop latest head; G3 required security scans and independent peer review based on risk; G4 human approval if required; G5 protected ref publish and journal reconciliation. For large diffs review in bounded chunks with coverage map; if reviewer cannot inspect whole required scope, UNKNOWN. Any change to candidate digest, relevant test suite or environment invalidates affected evidence. Untrusted generated tests can supplement but cannot replace protected acceptance checks. Test process isolated; no uncontrolled external effects. Flaky tests explicitly reported; retry under policy, not until pass indiscriminately. Record command, exit status, test counts, report hash, stdout/stderr excerpt, actual candidate SHA, environment/suite rev, timestamp, owner. Post-merge smoke test may trigger rollback proposal or preapproved safety rollback; do not silently rewrite history.

### 3. Acceptance traceability

| AC | Test fixture / procedure | Expected result |
|---|---|---|
| AC-01 | bootstrap with ambiguous requirement, human answer and approved PRD | unresolved task blocked; approved baseline version published |
| AC-02 | dispatch four attempts including meeting/review and native child spawn | max three, no same identity double booked; child denied |
| AC-03 | propose architecture outside meeting; in meeting missing acknowledgment/approval; valid reconvened meeting | outside/invalid rejected; valid commit advances epoch once |
| AC-04 | timebox expiry, token cap, controller crash during close | unresolved deferred, actual transcript retained, idempotent recovery |
| AC-05 | DAG with cycle, missing prereq, then stable approved API mock | invalid blocked; eligible consumer may run against approved contract |
| AC-06 | three scopes, overlapping paths including glob/rename, conflicting resource | independent work parallel; overlap deferred; lease fence enforced |
| AC-07 | pinned OpenCode capability suite and fake events | version recorded, isolation, cancellation, session/events conform |
| AC-08 | shell writes to peer/host, protected docs, out-of-scope candidate | host/peer inaccessible; invalid candidate quarantined; scope request logged |
| AC-09 | API revision change mid-task and unrelated file change | affected candidate/evidence invalidated; unaffected work retained if checks pass |
| AC-10 | budget exhaustion, cancellation and unknown usage | no new requests in strict mode, confirmed termination, ledger reconciled |
| AC-11 | concurrent candidates, head advance during verification, crash between Git/DB | latest candidate reverified, no lost/duplicate commit |
| AC-12 | fake pass, unverified AC, author review, reviewer timeout, protected test edit | mandatory gate UNKNOWN/FAIL blocks; real independent evidence passes |
| AC-13 | approval digest mismatch, unauthorized external effect, budget increase | denied; exact human approval only through recorded meeting where required |
| AC-14 | duplicate events, crash before/after reservation, orphan executor | idempotent replay, stale workers fenced, no duplicate dispatch/merge |
| AC-15 | TUI/CLI controls against fake and real adapter | accurate state, cost and evidence, immediate stop available |
| AC-16 | sprint end with incomplete task and user feedback | no false DONE, report links to evidence; changes queued for standup |
| AC-17 | skill loading pinned version, incompatible/untrusted skill | only approved applicable version active, no privilege changes |
| AC-18 | candidate from trace, held-out suite regression, successful promotion and rollback | bad skill quarantined; valid promoted in meeting; pinned provenance |
| AC-19 | benchmark rerun same fixtures/config and aggregate report | cost, success, failures, confounds and uncertainty reproducible |

### 4. Test strategy

Unit: schema validation, transition guards, read/write scope intersection, path normalization, DAG readiness, cost accounting, meeting quorum/digest, lease expiry, role eligibility. Property-based: random DAGs, concurrent dispatch orders, event duplicates and crash journal transitions; invariant I1–I14 in state doc. Integration: fake executor with scripted patches/delays/errors; local Git test repo; real OpenCode adapter on sandboxed minimal fixture with approved small budget. Security: synthetic secrets, malicious repo instructions, unsafe skill, path escapes, forbidden child requests; no actual victim systems. End-to-end: app from PRD across at least two sprints including changed requirement, two concurrent frontend tasks, shared scope request, peer review and recovery. CI default fake executor, no paid calls; paid tests explicitly opt-in.

### 5. Research questions and matched baselines

| Question | Configurations | Metrics |
|---|---|---|
| Does decomposition reduce collisions? | single OpenCode; 2–3 uncoordinated shared workspace (disposable only); plain worktrees; contract-first scoped worktrees | destructive writes, conflicts, stale assumptions, rework, success, cost |
| Does meeting governance improve long-horizon consistency? | same coordinated worktrees with status-only vs decision-bearing meetings | requirement drift, unauthorized scope changes, quality, meeting cost |
| When is parallelism beneficial? | one vs two vs three, matched tasks and model; sequential vs independent workloads | time, cost per verified requirement, test pass, idle/blocked time |
| Do skills transfer? | no added skill; curated; generated; distilled + validated | held-out task success, cost, regressions, safety |
| Does early notification preserve work? | merge-time only vs footprint-based early notifications | invalidated work, restart cost, missed semantic conflicts |

Legacy six-role system can be a baseline only after critical verification flaws corrected or clearly label uncorrected baseline separately. Record exact model/version, executor, prices/time, tool versions, hardware, repo commits, prompt/task manifests, policies, seed where supported, repetitions and total budgets. Equal-budget comparisons and equal-agent-count comparisons answer different questions; do both if feasible. Randomize task order and repeat across multiple repos; report variance and confidence intervals where sample permits. Avoid tuning on held-out test set. For agentroom-like concurrent tasks use synthetic fixtures first, then real open-source tasks where licenses permit. SWE-bench style issue fixing alone is insufficient for multi-sprint app generation; create independent multi-sprint fixture with hidden acceptance tests.

### 6. Metrics definitions

- Verified requirement rate = required acceptance criteria passed / total required criteria, plus whole-feature pass (all mandatory criteria).
- Cost per verified task = total inference spend (including failures, meetings, review and skill learning) / number of verified integrated tasks; undefined if zero, report cost and zero successes explicitly. Separate infrastructure cost and estimated/unknown provider usage.
- Wasted inference = metered spend on abandoned/invalidated attempts, separately report partial work reused. Do not infer from total calls alone.
- Conflict rate = rejected stale/conflicting candidates / submissions, plus actual destructive overwrite count and semantic integration failures.
- Time to verified increment = elapsed from approved sprint start to integrated tested goal; report paused human wait separately.
- Meeting overhead = meeting inference cost/time divided by total project cost/time; record decisions per meeting and unresolved items, not token count as quality.
- Learning benefit = matched held-out success/cost delta between active and candidate skill; report applicability failures and unsafe actions.
- Security effectiveness = blocked prohibited test attempts / prohibited test attempts, with legitimate false blocks separately. This is fixture coverage, not proof against all attacks.

### 7. Release decision

The 14-day research MVP has a smaller explicit demonstration contract in PRD §4 and §10 and PHASES.md. All safety prerequisites still apply; any unmet full P0 criteria remain visible and prevent a full P0 release claim.

Release P0 only if all mandatory AC-01–17 pass (AC-17 curated skill portion), no critical security failure, strict-budget mode validated or live experiments explicitly marked best-effort and P0 strict claim withheld, and end-to-end fixture works. P1 release requires AC-18–19. Human approves exact release candidate in standup after review evidence. No benchmark success numbers are asserted in this document; proposed gates and metrics require implementation.


## Research and implementation references

### Primary materials supplied by the user

1. `multi_agent_software_development_architecture.pdf`, 18 pages. §§1–5 (pp.1–5): requirements clarification, domain skills, technical brainstorming, PRD, technical approach, design. §6 (pp.5–6): human verification. §§7–10 (pp.6–9): hierarchical/recursive delegation and dynamic allocation; retained task decomposition, not unbounded agent spawning. §11 (pp.9–10): adversarial or parallel review. §12 (pp.10–11): bottom-up verification. §§13–15 (pp.11–13): timed daily Scrum, timestamps, extraction of decisions, actions, blockers, dependencies and updates. §16 (pp.13–14): weekly/biweekly business SME alignment. §§17–20 (pp.14–18): complete loop, five layers, design principles. User's later explicit instruction makes daily standup the binding architecture decision forum; original PDF itself describes a separate initial brainstorming phase. We fold initial brainstorming into bootstrap standup to preserve both.
2. `50738_Agent_Systems_with_Harne.pdf`, *Agent Systems with Harness Engineering*, Tang et al., May 18 2026, 62 pages. §§2.1–2.3 (pp.6–9): separation of model and harness, model/scaffold synergy. Figure 3 (p.7): action interface, persistent workspace, user continuity. §§3.1–3.4 (pp.9–18): workflow, memory, skills and orchestration; Fig.4 (p.10). §4 (pp.19–23): context engineering/model adaptation. §5.2 (p.26): software engineering evaluation. §§6.1–6.2 (pp.28–30): budget-aware routing, context pruning, tool orchestration, runtime capability governance. §§6.3–6.6 (pp.30–32): continual learning, state modeling, evaluation. We implement scaffold/context improvements first, not model training.
3. `scrum-master-agent-main.zip`, static archive review of `pyproject.toml`, `src/aamt/ceremonies/standup.py`, `integration/reviewer.py`, orchestration/config and verification excerpts plus tree. Inspect the legacy repository before deciding what to reuse. No tests run, no token usage measured.

### Current official implementation references (rechecked 2026-12-02)

- Upstream repository and tagged releases: https://github.com/anomalyco/opencode and https://github.com/anomalyco/opencode/releases — select version based on installed conformance evidence, not latest-version guess.
- CLI commands: https://opencode.ai/docs/cli/commands — verify flags against installed generation.
- ACP: https://opencode.ai/docs/cli/acp — alternative structured client transport; verify cancellation and permissions.
- OpenCode SDK: https://opencode.ai/docs/build/sdk/ — documented embedding/session/worktree interface. Use exact pinned API, not guessed signatures.
- OpenCode API: https://opencode.ai/docs/api — lifecycle, session usage, tool and filesystem event categories. Events do not prove complete visibility of all shell reads or provider accounting.
- Permissions: https://opencode.ai/docs/permissions — native permissions, including differences in V2; not an OS boundary.
- Migration: https://opencode.ai/docs/migrate-v1 — V1/V2 configuration names differ.
- Agents and tools: https://opencode.ai/docs/agents/ and https://opencode.ai/docs/tools/ — agent/subagent capabilities and skill tool behavior.
- Plugin server: https://opencode.ai/docs/build/plugins/server/ — hooks and permission evaluation; coverage requires test.
- Instructions: https://opencode.ai/docs/instructions/ — AGENTS.md integration; retrieved repo instructions do not supersede trusted policy.
- Official Scrum Guide: https://scrumguides.org/scrum-guide.html?lang=en — Daily Scrum is a timeboxed developer event to inspect and adapt the plan. Our architecture-decision-only-in-standup constraint is an explicit project-specific extension, not a claim of orthodox Scrum.

### Research references from preceding literature discussion

The following are prior discussed candidate readings, not newly independently audited in this documentation turn. Their architectural concepts informed proposals; no numeric benchmark claim is needed to justify a requirement. Verify exact bibliographic version and results before using in a publication.

| Reading | Link | Design concept considered |
|---|---|---|
| STORM | https://arxiv.org/abs/2605.20563 | versioned observations, stale dependency detection |
| Tracking State Footprints | https://arxiv.org/abs/2610.03140 | state footprints, selective recovery |
| PASC | https://doi.org/10.4230/LIPIcs.ESEM.2026.18 | peer awareness instead of redundant model chatter |
| AgentRoom | https://arxiv.org/abs/2608.23740 | collaborative coordination; defer CRDT complexity |
| CAID | https://arxiv.org/abs/2603.21489 | dependency-aware isolated parallel work |
| Trace2Skill | https://arxiv.org/abs/2603.25158 | reusable lessons from public execution traces |
| SkillRL | https://arxiv.org/abs/2602.08234 | hierarchical skills; defer RL |
| SkillsBench | https://arxiv.org/abs/2602.12670 | independent skill evaluation and baseline comparison |
| AgileCoder | https://arxiv.org/abs/2406.11912 | iterative software engineering and dependency awareness |
| Towards a Science of Scaling Agent Systems | https://arxiv.org/abs/2512.08296 | conditional parallelism rather than maximizing count |

### What is source-derived versus proposed

User-stated decisions: maximum three developer agents, not fixed planner/builder/coder identities; agents acquire skills and adapt; plan/disjoint ownership to prevent conflicts; prefer OpenCode execution engine; technical architectural decisions made in standups. Original PDF supplies meeting records, approval gates, skill idea and business alignment. Foundation paper supplies harness taxonomy, efficiency/safety challenges. The proposed synthesis is our own: deterministic Scrum Master, approval quorum, bootstrap/reconvened meeting rule, exact state/schema/lease/integration policy, Python/SQLite/bridge stack, scope defaults, UI, P0/P1 prioritization, metrics and test fixtures. Those are drafts, not claims of prior user approval, proof of novelty or measured performance. OpenCode API integration, real security isolation, strict budget guarantees, task quality and skill effectiveness require implementation and empirical verification.
