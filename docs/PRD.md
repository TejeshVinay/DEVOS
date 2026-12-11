# Product requirements document (PRD)

**ID:** PRD-DEVOS · **Revision:** 0.2 implementation candidate · **Owner:** human product owner · **Approval:** pending bootstrap standup and human approval

## 1. Product vision

Enable a person to describe a software product and oversee a small autonomous engineering team that clarifies requirements, makes technical decisions in logged Agile meetings, divides work without destructive interference, acquires and validates skills, implements in parallel where safe, and delivers verifiable software increments. The core product is the collaboration harness; generated applications are workloads, not the product itself.

## 2. Problem statement

The earlier six-developer approach created high inference overhead, duplicated context and unclear ownership. Concurrent access to a mutable file can cause stale observations and lost updates; disjoint files can still conflict semantically through shared APIs, schemas and dependencies. Fixed frontend/backend/QA roles waste capacity and limit learning. Existing individual coding engines provide execution, not all project-wide coordination guarantees. A standup that only summarizes progress does not resolve design disagreements or create executable assignments.

## 3. Users and jobs to be done

| User | Job | Observable value |
|---|---|---|
| Product owner (student, individual builder, team lead) | Explain business intent, answer ambiguities, approve requirements and inspect increments | Can trace working functionality to agreed requirements and decide next sprint |
| Developer agent (D1, D2, D3) | Understand, research, design, code, test, review and learn as assigned | Receives a clear contract, safe workspace, relevant context and feedback |
| Harness operator | Control models, time, cost, permissions and failures | Can inspect live work, stop a run, recover and audit spending |
| Human reviewer/SME (optional) | Validate product fit or high-risk technical decisions | Sees evidence and unresolved issues, can reject or request changes |

One human may occupy all human roles. The Scrum Master is a deterministic facilitation service, not an additional developer. Agent facilitation, planning, research and review are temporary responsibilities of the same pool. No separate LLM-powered SME is required.

## 4. Scope

### Product direction and implementation sequence

The owner removed the calendar deadline and approved the complete project vision. Deliver in evidence-backed increments while preserving the full requirements below. The first live milestone connects a manually approved task to one OpenCode developer, streams activity and permission decisions in the TUI, captures the candidate and supports human review. Follow with three-developer planning meetings, reviewed artifacts, dependency-aware assignments, private workspaces and verified integration. A later requirement change must be handled using the recorded decisions and project memory.

The TUI is the main operator entry point in a VS Code terminal. The controller manages OpenCode directly and uses the owner's configured model for the current experiment. Local Windows runs are labeled non-isolated. A validated isolation boundary and protected verification remain requirements for unattended execution and the release gates below. `PHASES.md` describes dependency order rather than a calendar.

**Actor model:** Codex is the tool used to build DevOS itself. At runtime DevOS directly submits prompts to OpenCode; each OpenCode session embodies a developer. Do not add an LLM that talks to OpenCode on behalf of each developer or ask Codex to act as a permanent runtime agent. Developer identity and its durable experience are stored by DevOS, not equated with a model, process or session. Native coding tools are reused, and developer responsibilities rotate. Architecture and scope decisions occur only in actual bootstrap/daily/reconvened standups.


### P0 — essential first release

Local single-project CLI/TUI; 1–3 named developer identities; independent OpenCode sessions in isolated task workspaces; bootstrap requirements and design meeting; recurring decision-bearing daily standups with timestamped dialogue; PRD, technical approach, design, ADRs, backlog and task contracts; meeting approval and scope controls; dependency and conflict-aware scheduling; protected integration branch; acceptance tests and peer review for designated tasks; hard execution and cost limits or stop when they cannot be guaranteed; durable event log; checkpoint/recovery; operator stop and approvals. Support a small full-stack project and a subsequent requirement change.

### P1 — capability evolution

Versioned shared skill registry, retrieval and acquisition from official sources, candidate tests, approval and deprecation; individual experience summaries; selective dependency-change notifications; trace distillation; cross-sprint retrospective learning; replayable benchmark suite and cost analysis. An initial curated skill library is part of P0; automatic promotion is not.

### P2 — research extensions

Learned routing/scheduling, finer symbol-level footprints, native executor or fork if OpenCode is inadequate, advanced selective recovery, multi-project support, external issue trackers and optional web dashboard. Not dependencies of P0.

### Explicit non-goals

Training a foundation model; unlimited subagents; replacing OpenCode's editing/reasoning loop; implementing CRDTs or a distributed filesystem in v1; automatic production deployment; direct access to personal credentials or production databases; treating LLM consensus or successful compilation as proof of correctness; claiming strict Scrum conformance; full autonomous security assurance or guaranteed zero merge conflicts.

## 5. Product requirements

All MUSTs are release gates unless marked P1/P2. AC IDs link to the acceptance traceability matrix in ARCHITECTURE.md. A task may refine implementation details but cannot change these requirements outside meeting governance.

| ID | Priority | Requirement | Acceptance outcome |
|---|---|---|---|
| R-01 | P0 | Create/import project, record product goal, assumptions, user stories, AC and constraints | PRD version approved; unresolved critical questions block dependent tasks (AC-01) |
| R-02 | P0 | Persist maximum three general-purpose developer identities with dynamic roles | Same identity can plan, implement and review different tasks; no fourth active developer invocation including children (stored idle sessions allowed) (AC-02) |
| R-03 | P0 | Bootstrap and daily standups are the exclusive technical decision forum | ADR, plan and scope changes reference committed meeting decision; outside edits rejected (AC-03) |
| R-04 | P0 | Facilitate time-boxed structured discussions, retain timestamped messages and dissent | Timer/budget expiry leaves unresolved items deferred; restart cannot duplicate decisions (AC-03, AC-04) |
| R-05 | P0 | Publish technical approach/design and versioned interfaces before dependent concurrent work | Dependent tasks stay blocked until prerequisite or approved contract is ready (AC-05) |
| R-06 | P0 | Generate task contracts with objective, AC, read/write scopes, dependencies, budget, risks and verification | Invalid paths, overlapping write leases and cycles rejected (AC-05, AC-06) |
| R-07 | P0 | Run only compatible tasks under global concurrency and inference/resource limits | Two independent tasks execute concurrently; conflicting tasks serialize; 4th denied (AC-02, AC-06, AC-10) |
| R-08 | P0 | Execute each task via pinned OpenCode adapter and isolated workspace | Runtime logs session, base revision, model usage and result; native subagent spawning disabled and tested (AC-02, AC-07) |
| R-09 | P0 | Block or quarantine out-of-scope actions and route scope changes to standup | Unauthorized writes cannot enter authoritative state; sandbox protects host (AC-08) |
| R-10 | P0 | Detect potential stale dependencies before merging | Contract changes invalidate affected tasks/evidence; refresh or replan recorded (AC-09) |
| R-11 | P0 | Serialize integration against latest protected head; verify actual diff and merged candidate | Failed, missing or stale evidence prevents merge (AC-11, AC-12) |
| R-12 | P0 | Maintain separate acceptance/test authority and peer review policy | Non-author reviews high-risk changes; unavailable reviewer blocks rather than self-approves (AC-12) |
| R-13 | P0 | Enforce human approval for baseline product intent, consequential architecture and release/high-risk actions | Approval tied to exact version and evidence; old approval cannot authorize revised artifact (AC-03, AC-13) |
| R-14 | P0 | Persist append-only events, tasks, leases, budget, attempts, decisions, approvals and checkpoints | Restart reconstructs state, reconciles orphan sessions and avoids duplicate merge (AC-14) |
| R-15 | P0 | Show sprint goal, developer status, meeting, costs, blockers and evidence; allow stop/resume | Operator can inspect and halt from CLI/TUI without agent intervention (AC-10, AC-15) |
| R-16 | P0 | Record sprint review and retrospective; use actual integrated work rather than claims | Increment demo and report link to evidence; policy changes deferred to next standup (AC-16) |
| R-17 | P0 | Load relevant trusted, version-pinned skills and project context | Context includes only needed artifacts and skill versions; no automatic trust of repo instructions (AC-17) |
| R-18 | P1 | Acquire missing knowledge from approved sources and build candidate skill | Candidate has provenance, compatibility, examples and test suite; no automatic execution privileges (AC-17) |
| R-19 | P1 | Validate skill on unseen tasks, promote through standup and support rollback | Candidate compared with baseline; failure or insufficient evidence prevents promotion (AC-18) |
| R-20 | P1 | Extract reusable lessons from verified traces and share knowledge | Reused skill can improve a separate task; raw secrets and project-specific data excluded (AC-18) |
| R-21 | P1 | Measure agent collaboration and cost against baseline configurations | Reproducible reports include failures, per-task costs and test results (AC-19) |

## 6. Nonfunctional requirements and proposed defaults

| Dimension | Requirement / default |
|---|---|
| Capacity | 3 global active developer slots per project, including meetings, peer review and learning; P0 single project; one active session per identity |
| Safety | Fail closed for permissions, required verification, approval and untrusted usage accounting; sandbox deny-by-default; no agent-controlled protected branch |
| Meeting | Daily in configured project timezone (Asia/Kolkata suggested); manual/tick mode for tests; 15-minute wall-clock maximum; initial budget 6 developer invocations and operator-configured token ceiling; no artificial waiting |
| Budget | User supplies project/sprint/task limits; reserve before dispatch; include meeting, review, learning, retries, child calls (disabled); cancel/stop when usage unknown or exhausted; strict currency limit only with trustworthy pre-request gateway |
| Durability | Persist before acknowledgment; recover after controller crash; authoritative Git head reconciled with DB journal; no silent loss of accepted work |
| Performance | Scheduling and state operations should not consume LLM calls; proposed p95 controller operation under 1 s excluding Git/network/LLM, measured on declared hardware |
| Usability | Every blocker explains affected task, reason and next action; terminal UI keyboard navigable; no hidden auto approval |
| Observability | Correlate project/sprint/meeting/task/attempt/session/commit IDs; record public actions and evidence, not private model reasoning |
| Portability | Linux container execution; Windows host via WSL2/Docker if validated; no direct host execution of generated code |

## 7. Success measures

P0 acceptance is binary: no prohibited concurrent writes reach main, no unapproved architectural/scope changes, no fourth agent, no required gate bypass, restart recovers, and a tested increment is delivered. Research targets (not claimed outcomes): lower cost per verified requirement than the repaired legacy six-agent baseline, less discarded work than plain worktrees, and comparable or better hidden-test success. Track latency and absolute spend, not just ratios. Exact threshold for research success set before benchmark runs.

## 8. Key scenarios

- User requests a web app. Bootstrap standup clarifies requirements and approves minimal architecture; unresolved payment/identity decisions block related work, not unrelated UI.
- Three developers build distinct frontend features from shared approved contracts. Each can read shared code but only modify authorized paths. Shared routing is one separately assigned task.
- A developer discovers a missing shared type. It saves work, raises blocker/scope request, and awaits a reconvened standup; other compatible work may continue. A new task revision authorizes change.
- An agent proposes a new library. The daily standup weighs compatibility, security and alternatives; human approval if consequential. No unilateral dependency change.
- Sprint review detects an unmet requirement. The task is reopened with concrete evidence; existing code remains protected; the next standup decides a corrected plan.
- A skill candidate learned from migration failure is validated separately; a later standup promotes it. A subsequent regression triggers quarantine, with promotion/deprecation decision recorded.

## 9. Dependencies and open questions

OpenCode version/API/usage behavior, provider costs, sandbox enforcement on target OS, exact stack and license choices, task decomposition quality, desired project timezone/cadence, user-approved financial limits, and benchmark datasets remain to be decided/tested. See the bootstrap decision agenda in RULES.md. No actual deployment credentials or payment are assumed.

## 10. Definition of demo success and status labels

| Gate | Required evidence |
|---|---|
| D-01 Executor viable | Capability report from installed, pinned OpenCode; real session create/prompt/resume and native tool event. |
| D-02 Developer identity | Two real independent sessions, three-slot invariant test, no child agents, confirmed cancellation. |
| D-03 Meetings | Actual two-developer proposal/challenge/acknowledgment; accepted decision and epoch with human approval where required; expiry/defer test. |
| D-04 Memory/context | Restart and fresh task session receives approved artifact versions; old decision cannot authorize new writes. |
| D-05 Parallel work | Two tasks with stable contract and disjoint scope run concurrently; overlapping scope is deferred. |
| D-06 Safety/integration | Isolation probe passes; invalid candidate cannot enter protected head; tests against combined candidate PASS; unknown/fail rejected. |
| D-07 Iteration | User change ratified in second standup, affected task revised/revalidated, next verified increment. |
| D-08 Observability | Actual event log, usage status, elapsed time, evidence and stop/recovery; no synthetic values presented as real. |
| D-09 Skill baseline | At least one native approved skill loaded and version recorded; optional independently evaluated acquired skill. |

Report each D/AC as PASS, FAIL, UNKNOWN or NOT IMPLEMENTED with evidence. A fake-executor pass is not a real OpenCode pass. A demo can be reported as partial; never label missing P0 release criteria as passed.
