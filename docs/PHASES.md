# Implementation phases

The owner removed the 14-day deadline. Phases express dependencies and evidence, with no fixed delivery date. Use the current implementation status and numbered task files to distinguish implemented behavior from planned work. The TUI is the primary interface in a VS Code terminal.

## 1. Scope and critical path

The product flow is project setup and brief ? three-developer planning meeting and human decisions ? reviewed PRD, design, architecture and task contracts ? dependency-aware assignments ? observable OpenCode sessions in private workspaces ? verified, serialized integration ? follow-up work with durable context. One real developer and a permission round trip form the first vertical slice. Continue through all phases without reducing the product scope to meet a calendar.

| Milestone | Evidence |
|---|---|
| M0 | Real session, permission round trip, stop and observed workspace behavior |
| M1 | Durable identity and session lifecycle, native event handling and TUI recovery |
| M2 | Three-developer discussion, human decisions and approved artifacts |
| M3 | Task planning, scoped execution and verified integration |
| M4 | Multi-developer delivery, changed requirement, recovery and release evidence |

## 2. Phase 0 — discovery, feasibility and bootstrap

### Repository and toolchain inventory ? repository and toolchain inventory (read-only)
- Inspect `git status`, repository layout, existing AGENTS.md and docs, build/test commands, OS/container runtime, Python/Node availability, Git, installed OpenCode version and help. Do not overwrite existing user files or silently choose between greenfield and migration.
- If previous Scrum Master archive/repo is available, inspect its actual source, tests and dependency pins. Classify reusable event/state/TUI components and rewrite candidates. Check actual diff delivery to reviewer, fail-open exception paths, UNKNOWN criteria, slot limits and workspace behavior. Run only safe local tests after checking scripts/dependencies; record actual commands/exit codes. No claim of test success based on source.
- Create `docs/discovery.md` with inspected paths, versions, dirty files preserved, existing failures and unknowns. Record required decisions and cite upstream versioned source/official docs.

### OpenCode feasibility ? real OpenCode feasibility (bounded test fixture)
- Obtain installed executable/version or report absent. Pin release after bootstrap decision; don't auto-upgrade or install without permission. Check official API generation and local command help, not mixed V1/V2 interfaces.
- Build a tiny disposable Git repo (two independent modules and a shared API contract), a safe subprocess/event probe and an offline fake response fixture. Capture session ID from actual output, send follow-up to same session, inspect history/events. Prefer HTTP/SDK if supported; CLI probe first is allowed. Do not automate terminal keystrokes.
- Check native read/edit/test/skill loading; use synthetic data, no host secrets. Before paid calls require a user-authorized budget/provider and sandbox. Test child denial, independent dirs/config/state, cancellation and process termination, event/status reconciliation, usage visibility and scoped candidate capture. The complete matrix is in ARCHITECTURE, OpenCode execution adapter §4.
- Run adversarial fixture checks: sibling/host access attempts, shell writing protected path, symlink/rename/ignored file, native child tool, cancelled worker. Test only in isolated fixtures under explicit authorization. A native permission prompt is not an isolation guarantee.

### Bootstrap ? bootstrap standup and go/no-go
- Produce `docs/feasibility.md`: probe ID, version, command, expected/actual result, PASS/FAIL/UNKNOWN, evidence path, cost and limitations. Do not label a mock result as live success.
- Discuss actual bootstrap ADR proposals from RULES: exact version and integration transport, reuse/greenfield, Python/SQLite/CLI, sandbox, budget mode, review policy and fixture product. Before runtime exists, human-facilitated meeting record with actual responses is valid; no invented developer messages. User's explicit three-developer/standup/skill/OpenCode constraints are not optional.
- Ratify exact version and approved work package; record decisions/digest and pending approvals. Create executable backlog with dependency order, allowed write scope, tests, required skills, AC/D IDs and risk per task. If no owner response, only reversible offline discovery/tests may proceed; block consequential decisions.

**Phase exit:** real capability evidence or explicit live blocker and safe fallback plan. Continue building deterministic control plane if runtime unavailable, but keep LIVE disabled. Do not spend the next 12 days writing a new coding agent.

## 3. Phase 1 — control plane and OpenCode adapter

| Work package | Depends on | Deliverable / tests |
|---|---|---|
| K-01 | bootstrap | package/CLI skeleton, config, doctor, documented offline defaults; test absent binary and missing secrets |
| K-02 | K-01 | SQLite migrations, typed event journal, project/developer identities, stable IDs and state transitions; test persistence, duplicate events and transactions |
| K-03 | K-02 | `DeveloperExecutor` protocol and deterministic fake executor; test cancellation, failed/malformed events, unknown usage |
| K-04 | K-03, M0 | one pinned OpenCode adapter with create/prompt/resume/status/events/cancel/collect; test real native tool and two independent sessions in disposable environment |
| K-05 | K-02/K-03 | scheduler slot reservation, one active turn per developer, global cap three, no hidden child caller, deadline and usage ledger; test attempted fourth and cancel/late event |

Use `src/devos/` (or ratified equivalent); keep executor backend types outside core. No paid model invocations in ordinary unit tests. Distinguish session-created, prompt-admitted, running, terminal and process-confirmed-stopped. Never release active slot on an unconfirmed cancellation. Store actual session IDs, runtime version, purpose, workspace and cursor; never share conversation between developers. Start with a single trusted controller process.

**Exit:** D-01/D-02 portions, AC-02/07/10/14 relevant tests; actual and fake evidence separate. A CLI command can prompt a developer, observe public events and stop it. Real execution denied unless isolation/permissions/budget policy validated.

## 4. Phase 2 — Agile meeting and project memory

| Work package | Depends on | Deliverable / tests |
|---|---|---|
| M-01 | K-02/K-05 | meeting agenda, monotonic deadline, public message log, per-item state, configurable turn cap; test expiry and restart |
| M-02 | M-01/K-03 | meeting mode with read-only snapshot; distinct developer sessions; propose/challenge/revise/ack; test peer contribution is actually supplied to next speaker |
| M-03 | M-02 | structured proposal schema, digest/ack, human approvals, epoch publish; reject false identities, stale approvals, missing dissent resolution and out-of-meeting changes |
| M-04 | M-03 | durable approved artifact index, Markdown projection, project memory; test failure during publish and recovery |
| M-05 | M-04 | CLI meeting start/show/approve/close, status and export; test real transcript and decision references |

Meeting loop: assemble verified facts; reserve same developer slots; independent first proposal when needed; challenge using public prior contributions; revise; obtain acknowledgments for exact digest; human approves where required; commit versioned decisions; regenerate approved docs; close and free slots. Default six paid turns/15-minute maximum, split unresolved agenda rather than autoapprove. One meeting does not need to fill the timebox. Implement read-only meeting execution (no native writes or unapproved shell/network), separate task sessions, structured output validation and bounded repairs. Keep one general developer prompt and temporary responsibility metadata, not permanent personas.

**Week 1 demo:** run a real two-developer meeting (third optional). The user describes issue tracker; the participants discuss options, record technical decision and approve plan. Restart controller and show actual transcript and approved epoch. D-03 plus AC-03/04/13/14. Do not fake an agreement if no valid acknowledgment/approval exists.

## 5. Phase 3 — context and planning

| Work package | Depends on | Deliverable / tests |
|---|---|---|
| C-01 | M-04 | `ContextManifest` builder: task revision, relevant requirements/ADRs/contracts/skills, base SHA and checkpoints; test stable digest, relevance and version invalidation |
| C-02 | C-01/K-04 | context delivery into native session, purpose-bound fresh session for new task or changed contract; test resume versus new session; no hidden-history rewriting |
| P-01 | M-03 | schema for approved task contracts; DAG validation, read/write patterns, hard and interface dependency types, AC/risk/budget; test cycles and path overlaps |
| P-02 | P-01/K-05 | deterministic ready queue and compatible reservations; test overlapping task deferral, independent tasks, no fourth developer |
| P-03 | P-01/C-01 | scope-change request, affected task invalidation and standup agenda; test changed revision and preserved unaffected work |

Start with file/path and requirement/tag index, approved Markdown snapshots and SQLite; no vector database. Context budget configurable; bound excerpts and retain safety/acceptance requirements. Approved contracts and versions are authority, not model summaries. In the first planner, one developer proposes task split in a meeting, another challenges overlapping paths and dependencies, controller checks mechanically. Shared routing/package/lockfile/schema owned by one task at a time. On unknown overlaps serialize. See ARCHITECTURE for complete task contract fields and scheduling invariants.

**Exit:** D-04, D-05 scheduling portion; AC-01/05/06/09/17 portions. Test actual new session receives latest approved contract and previous attempt cannot submit under superseded revision.

## 6. Phase 4 — parallel execution and verified integration

| Work package | Depends on | Deliverable / tests |
|---|---|---|
| W-01 | P-02/K-04 | isolated per-attempt checkout and sandbox, per-task runtime resources; verify no sibling/host/protected state access |
| W-02 | W-01 | actual diff manifest including untracked/ignored policy, modes and symlinks; reject out-of-scope candidates, fence stale attempts |
| V-01 | W-02 | trusted test runner with protected acceptance fixtures, evidence bound to candidate SHA/environment; fail closed on missing output |
| V-02 | V-01 | temporary independent review via same developer pool where risk requires; actual patch, not diff stats; no self-approval |
| I-01 | V-01/V-02 | serialized integration against latest head, compare-and-swap ref, prepared/published/finalized journal; reverify on changed head |
| I-02 | I-01 | safe retry, stop/restart reconciliation and two-task integration test |

Use separate clones for untrusted workers (worktrees within a trusted boundary only). Base SHA pinned; worker cannot write controller Git ref. Sandbox protects host and other attempts; if granular writes cannot be blocked live, private containment plus reject/quarantine on submission is acceptable and disclosed. Verify combined candidate against independent tests. Never merge on test/reviewer timeout. Concurrency conflicts/semantic incompatibilities create blockers and meeting proposals, not an agent improvising a shared contract. Recover safely between Git ref update and DB finalize.

**Exit:** two real independent tasks in parallel and one deliberately conflicting/invalid candidate rejected. D-05/D-06; AC-06/08/09/11/12/14. If safety test fails, disable live mode immediately; if only concurrency fails, show sequential safe execution and record unmet D-05.

## 7. Phase 5 — native skills, evidence and bounded learning

- Deliver curated, versioned skill package, activate via OpenCode native skill mechanism with recorded exact version. Verify disallowed/incompatible candidate skill is not active. This is required D-09 baseline.
- Persist small evidence-linked task lessons and retrieve relevant lesson for subsequent task. No unverified lesson may change policy or instructions. Demonstrate identity changes responsibility between iterations.
- Validate one actual skill gap → official reference → candidate skill in quarantine → independent fixture evaluation → standup promotion if evidence sufficient. If insufficient, leave CANDIDATE/QUARANTINED. Do not automatically promote or call a new fourth agent.
- Add export with usage counts, model/engine versions, actual elapsed times, task states and redacted evidence. Do not assert cost savings from one demonstration. AC-17 required; AC-18/19 full evaluation is later.

## 8. Phase 6 — end-to-end demo, regression and handoff

### Reference workload
Use a small local issue tracker (no live email/payments/production credentials). Product goal: create/list issues and update status; provide a simple browser UI or minimal API/client per ratified design. Bootstrap establishes issue shape, API contract, shared schema/wiring, acceptance tests. Scaffold shared contract first. Sprint 1 splits independent feature components; concurrent tasks consume stable mocks if needed. Protected tests verify combined behavior. Sprint 2 requests a status or validation change; standup updates the contract, invalidates affected work and runs regression tests. Keep workload small enough to demonstrate harness rather than UI complexity.

### End-to-end demonstration
Run full loop on clean fixture with actual OpenCode if authorized and viable: product input → requirements/architecture standup → scoped task plan → independent work → test/review → integrated commit → second standup for change → new context and verified increment. Record all decisions and actual execution artifacts. Show scope violation, overlap deferral and restart. Demonstrate one curated skill. Preserve baseline and final commit hashes.

### Release evidence
- Re-run deterministic suite and real smoke where approved; test controller crash/restart, malformed response, meeting timeout, invalid scope, unknown usage, failed tests, fourth invocation and child denial.
- Produce `docs/DEMO_REPORT.md` with D-01–09 and AC-01–19 matrix, exact command, environment, outcome, evidence, actual usage and known limitations. Mark NOT IMPLEMENTED explicitly. Add quickstart, clean reproducible installation steps, `.env.example` without secrets and pinned dependency file. Include offline demo command and separate real-run instructions/approval gates.
- Record sprint review and retrospective; unresolved improvements go to a later standup. No last-day architecture changes without decision record. Preserve working partial implementation and tests.

## 9. Sequencing and capability gates

Implement coherent, verifiable increments and retain the full agreed scope. A failed dependency remains visible and receives a follow-up task. Fake execution supports regression tests and is labeled separately from live evidence. Isolation, integration, permission handling, project memory, TUI observability and multi-developer collaboration each require their own evidence.

## 10. Per-task definition and status handoff

Each work package must become a concrete task after bootstrap: ID, requirement/AC/D IDs, owner eligibility, predecessor IDs, approved read/write paths, stable contracts, expected behavior, tests, budget, risk and evidence. Do not implement the entire repository in one prompt. Use small coherent changes; run relevant tests after each change; update `docs/IMPLEMENTATION_STATUS.md` (phase, completed tasks, commands/exit results, blockers, decisions and next action). Keep original foundation docs intact except approved revisions; record all changes with rationale. Never fabricate test results or approval. Codex should implement sequentially or use only explicitly approved scoped concurrency, with no extra runtime agent hierarchy.
