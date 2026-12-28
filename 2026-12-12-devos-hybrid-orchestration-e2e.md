# DevOS Hybrid Orchestration E2E Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans for inline implementation, or superpowers:subagent-driven-development only if the owner explicitly chooses delegated execution. Implement task-by-task; steps use checkboxes. This document does not authorize model calls, dependency installation, repository cloning, or implementation while the session remains in Plan mode.

**Goal:** Deliver a TUI-driven project lifecycle using an external-API meeting team and dedicated LLM orchestrator, followed by native OpenCode coding workers, with durable human interaction and verified delivery.

**Architecture:** The LLM orchestrator coordinates two separate execution subsystems: API-backed meeting participants and native OpenCode development sessions. The deterministic controller owns storage, permissions, approvals, process lifecycle and publication, not engineering judgment. Versioned project knowledge and task contracts bridge the subsystems; task Markdown is a projection, not independent authority.

**Tech Stack:** Existing Python 3.12 environment, Textual 8.2.8, SQLite, Git, Windows local authenticated IPC, external OpenAI-compatible provider interface, and the pinned native OpenCode interface for later coding. Adapt selected Council meeting modules; do not install Council's entire application dependency graph.

**Spec:** The approved-direction conversation culminating in the owner's request for this plan. The consolidated design below travels with the implementation tasks. This is a reviewable implementation proposal, not fabricated standup minutes or a claim that unresolved defaults have been approved.

## Global constraints

- TUI first; no separate meeting dashboard. Retain the under-composer developer strip and add explicit orchestrator/meeting activity.
- Dedicated LLM orchestrator, separate from workers. Meeting participants are external-API agents, not OpenCode sessions. No OpenCode coding session is created before approved planning has produced its task contract.
- Start with three developer identities; permit bench additions. Staffing is proposed by the orchestrator from project complexity and available skills, not six permanently specialized Council agents.
- Native OpenCode owns the coding/tool loop. Do not build a replacement coding engine or grant developer-native child spawning.
- Windows host execution is explicitly non-isolated. Docker/WSL are not prerequisites. Worktrees and native permissions are not an OS sandbox.
- Human may interrupt with questions, insights or changes at any phase. Any agent may ask questions. Both pause the whole run, not just the affected task.
- Individual artifacts open in an editor and are approved separately against exact versions. Detailed implementation planning precedes task-file generation; approved artifacts precede executable task contracts.
- Dispatch can be autonomous after required approvals; every assignment, event, blocker and result remains visible and interruptible.
- Meetings recur when requirements or blockers demand them. Do not erase accepted work or regenerate every task after a change.
- No user-requested monetary or whole-run time ceiling initially. Record observed usage; unknown is not zero. Retain stop controls and explicit per-request failure handling; no claim of a strict currency cap.
- Preserve existing databases, drafts, worktrees and user files. No automatic destructive migrations, credential logging, blanket permission approval or remote Git push.
- Offline tests never call real providers. Live checks require explicit authorization/configuration; no API keys in chat, task files, artifacts or transcripts.
- Continue in the user-authorized root feature branch. Plan location is outside the repository as requested by Plan mode; do not move the session or create a worktree implicitly.

## Review focus

1. An interrupt arrives during an API response or worker write: pause must fence late outputs, and must not display PAUSED while work is still unconfirmed (Tasks 4, 7, 12).
2. An approved artifact is edited externally: old approval and all affected downstream authorization become stale, even if the filename is unchanged (Tasks 8, 10).
3. A controller dies after sending a paid API request but before checkpointing its answer: no automatic replay or false exactly-once claim (Tasks 4, 9).
4. A user selects an existing dirty repository or supplies a URL containing credentials: preserve local changes, reject credential-bearing URLs, and do not clone/push implicitly (Tasks 1, 2, 14).
5. A task is reported complete but its diff/checks are missing, or review has no votes: UNKNOWN/failed evidence must not become accepted work (Tasks 5, 13, 14).

---

## 1. Consolidated design and approval boundaries

### 1.1 Two teams and one dedicated orchestrator

- **Meeting participants:** role-addressed external API conversations with distinct bounded histories, temporary skill lenses, and shared public messages. No permanent Product/Architect/Critic identity requirement.
- **Orchestrator:** a separate external API identity handling staffing proposals, facilitation, synthesis, memory proposals, detailed planning, task routing, blocker assessment and integration planning. It does not self-approve artifacts or bypass verification.
- **Development workers:** separate native OpenCode coding sessions with private workspaces, scoped context and actual native event/session IDs. Meeting history is compiled into approved context, not falsely represented as native session continuity.
- **Controller:** validates orchestrator action envelopes and owns their effects. Do not expose arbitrary Python methods, shell execution or authoritative database writes to an LLM.

Use application-level A2A messages initially: `{id, project_id, run_id, epoch, sender, recipient, kind, reply_to, subject_refs, body}`. Persist sender identity from the controller binding, not model text. This is A2A-style routing, not a claim of conformance with the external A2A protocol. gRPC/A2A SDK transport is deferred unless interoperability requires it; it does not remove model latency.

### 1.2 Defaults proposed for review, not silently approved

1. One operator-visible launch starts/connects a persistent local controller; existing explicit `serve` remains supported.
2. New project state lives in private controller-managed storage, indexed by UUID; selected source folder and state database are different fields. Existing databases can be explicitly imported without rewriting their identities.
3. Developer inference capacity remains three. Orchestrator is a distinct identity with its own one-call lease, but the provisional total concurrency ceiling remains three until the owner confirms whether four simultaneous calls are allowed. Staffing/rounds do not require four concurrent calls.
4. Use the same configured external provider/model for meeting participants and orchestrator initially, with an optional orchestrator-model override. Worker model configuration is independent. Verify actual model IDs; do not invent an OpenRouter identifier for the user's natural-language model name.
5. The detailed implementation plan is an individually reviewable artifact requiring approval before task materialization. No second approval per unchanged task file is necessary if it faithfully projects an approved plan; scope/check changes require a new plan/contract revision.
6. A higher-risk candidate requires a different developer's review; author tests plus orchestrator interpretation alone are not independent review. Owner must confirm any intended departure from the existing review policy.
7. Integration changes are performed by an assigned native worker when code edits are needed; orchestrator plans and assesses, controller executes guarded Git transitions.
8. Editor default is VS Code via argument-vector invocation; provide read-only in-TUI viewing when unavailable. Session attachment is enabled only after pinned native capability verification.

These defaults must be reviewed with the plan. Provider credentials, model ID, permission policy and any external Git actions require confirmation before corresponding live execution. None blocks implementing offline fixtures or first-milestone UI/state.

### 1.3 State and ownership

`run_control` is the lifecycle authority: CREATED, DISCOVERY, MEETING, AWAITING_ARTIFACT_APPROVAL, PLANNING, AWAITING_PLAN_APPROVAL, CODING, VALIDATING, INTEGRATING, DELIVERED; orthogonal execution status RUNNING, PAUSING, PAUSED, STOP_UNCONFIRMED, NEEDS_RECONCILIATION, FAILED.

Use a monotonic run epoch for human interventions, edits and approved replans. Every submitted model/worker action carries its origin epoch and input digest. A late response from an older epoch may be recorded as history but cannot advance current state.

Authority layers:

- append-only public messages and human inputs;
- versioned proposed/approved artifacts and decisions;
- factual execution records: assignments, attempts, leases, candidates, evidence;
- derived summaries/context manifests with explicit provenance.

Orchestrator memory is not a second project database. Summaries reference original events/artifacts and never override approved facts. Council file checkpoints become projections/cache; SQLite owns stage completion and approval state.

### 1.4 Human interruption semantics

On any question/insight/change: atomically set PAUSING, prevent new submissions, invalidate continuation permits and request cancellation/checkpoint of active operations. Wait for confirmed idle/termination; unknown operations keep capacity and show STOP_UNCONFIRMED. Persist the human exchange immediately. Do not wait for an orchestrator call before accepting Stop or Pause.

Deliver the answer to its requesting agent and make it available in shared meeting context. After a clarification, show Resume explicitly; answering alone does not silently restart a changed run. Insight may trigger impact assessment; changes to approved meaning require renewed approval. Provider cancellation cannot retract tokens already billed, and terminating a host process cannot undo arbitrary external side effects.

### 1.5 Milestones

- **M1 — immediate acceptance:** startup form -> real API-backed meeting/orchestration -> two-way interruption -> generated artifacts -> editor viewing -> individual approval requests -> durable reconnect/resume. No native worker required.
- **M2 — executable planning:** approved detailed plan -> versioned task contracts -> impact-aware replanning and compiled worker context.
- **M3 — native development:** controller-supervised Windows OpenCode workers, visible dispatch, host permissions, cancellation and task results.
- **M4 — delivery:** combined-candidate testing/review, integration branch, approved main publication and a verified run guide.

M1's scripted acceptance test is not a live pass. A real authorized provider meeting ending in artifact approval requests is required to claim M1 live acceptance.

## 2. Existing code audit and reuse map

Observed baseline: branch `feature/session-first`; latest committed controller increment `b3b24ac`. Existing uncommitted changes are `tests/test_ipc.py`, `tests/test_remote_tui.py`, `docs/SESSION_FIRST_PROGRESS.md`; preserve and complete those regressions. Last committed evidence was 120 application tests and 6 feasibility tests passing. New project regressions were observed failing, so do not claim the current checkout is fully passing.

| Existing area | Action |
|---|---|
| `devos/__main__.py`, `devos/ipc.py`, `devos/ipc_security.py` | Keep local authentication, receipts and exclusive ownership. Add controller bootstrap, explicit project registration and non-blocking long jobs. Fix code-preserving errors and `/project` mismatch. |
| `devos/controller.py` | Keep a facade; delegate new domains to focused modules. Avoid adding another monolithic workflow to this file. Replace new-run native-only meeting gate with explicit external-API configuration; retain legacy behavior for historical runs. |
| `devos/tui/app.py`, `devos/tui/components.py` | Keep composer/drafts/tabs. Add onboarding, artifact list, whole-run pause/human channel, new meeting/run projection and session links. Long work belongs to the service, not Textual workers. |
| `devos/meeting.py`, `devos/meeting_transport.py` | Preserve historical run reader and native adapter tests. New Council-derived runs use a versioned engine; do not route both engines over one run or revive an implicit HTTP fallback. |
| `devos/meeting_llm.py` | Retain scripted fixture and old adapter compatibility. Remove Groq default selection from the new path; use explicit new configuration with no hidden provider fallback. |
| `devos/planner.py`, `devos/specification.py` | Keep validators/read projections where valid. Separate approved artifact synthesis from task creation; existing legacy verification/planner handoff is bundle-based and sequential D1. |
| `devos/memory.py`, `devos/context.py`, `devos/journal.py` | Extend provenance, per-artifact approvals, plan/task revisions and invalidation; reuse canonical digests/context checks. |
| `devos/roster.py`, `devos/executor.py`, `devos/supervisor.py`, `devos/scheduler.py` | Keep developer lease/admission/workspace guards. Add orchestrator admission separately and real dependency-aware readiness; current `reserve_task` rejects any non-empty `depends_on`. |
| `devos/opencode_executor.py`, `devos/local_run.py` | Reuse pinned native capabilities and existing permission/event knowledge. Do not expose unattended legacy local-start as the new supervisor. |
| `devos/workspaces.py`, `devos/verification.py`, `devos/integration.py` | Keep private clones/worktrees, actual evidence and CAS publication. Integrate live outcomes; existing target ref is `refs/heads/devos-reviewed`, not main. |
| `engineering-council-main/meetings/` | Adapt schemas/prompts, debate/disputes, synthesis, rendering, validation. Do not import the repo root onto `sys.path`, its CLI/TUI, six-agent defaults, entire `team/` subsystem or SDK dependency stack. |

Dependency evidence: current `requirements.txt` contains only `textual==8.2.8`; read-only installed-metadata check found Pydantic, httpx and python-dotenv absent. Council uses Pydantic and broad absolute imports (`meetings`, `llm`, `runlog`). Exact additional dependency pins must be selected and verified before copying dependent code; do not claim an uninstalled version is tested. Prefer stdlib HTTP and the existing literal env reader for the provider boundary; request approval for a narrowly pinned Pydantic v2 dependency if retaining Council schemas.

No top-level Council LICENSE was found by the targeted search. `THIRD_PARTY_NOTICES.md` covers an unrelated frontend adaptation, not blanket licensing of meeting code. Record owner permission/provenance before copying source; otherwise reuse behavior with an independent implementation and report reduced direct reuse.

## 3. File structure and shared contracts

New focused modules (final names fixed here; avoid duplicate implementations):

```
devos/projects.py                 # registry, source location, attachment manifests
devos/run_control.py              # lifecycle, epochs, interrupts/resume and jobs
devos/provider_config.py          # explicit .env/environment configuration, redacted views
devos/orchestration/
  __init__.py
  models.py                      # typed messages/actions, stage input/output contracts
  provider.py                    # external structured-call boundary
  calls.py                       # durable request/response admission and usage
  bus.py                         # authenticated local A2A envelopes and histories
  service.py                     # dedicated LLM orchestrator, restricted actions
  context.py                     # source snapshots, summaries, message deltas
devos/council/
  __init__.py
  models.py, prompts.py           # adapted Council schemas/prompts
  conversation.py, questions.py   # debate/disputes/question extraction
  synthesis.py, documents.py      # proposed spec and deterministic rendering
  verification.py, mermaid.py     # cross-reference/coverage/diagram checks
  pipeline.py                     # resumable stage machine; no CLI/global runtime
devos/artifacts.py                # revisions, approval and external-edit import
devos/task_contracts.py           # approved detailed plan -> immutable task projections
devos/windows_runtime.py          # native OpenCode process supervision, later milestone
devos/host_policy.py              # explicit non-isolated permissions/check command policy
devos/dispatch.py                 # ready task -> workspace/context/native turn
devos/change_control.py           # impact proposals, revision/invalidation
devos/delivery_report.py          # evidence-backed run guide and completion report
devos/tui/project_setup.py        # centered onboarding screen
devos/tui/artifact_screen.py      # list/view/editor/approval UI
devos/tui/run_view.py             # new engine projections and human interaction UI helpers
```

Shared interfaces below are new proposed interfaces, not existing callable APIs. Public operations are exposed through `ControllerAPI` and explicitly allowlisted IPC commands. New state types use strict validation (dataclasses plus validators, or reviewed Pydantic models); model schema compatibility must not depend on an endpoint accepting JSON-schema mode.

- `ProjectRecord`: id, name, source_root, state_db, description, repo_url, attachment_manifest.
- `RunSnapshot`: project_id, run_id, phase, status, epoch, active_calls, active_workers, pending_questions, artifacts, last_event.
- `ActionEnvelope`: action_id, project_id, run_id, epoch, kind, subject_refs, payload; no arbitrary method/command execution field.
- `CallRequest`: call_id, run_id, epoch, agent_id, stage, input_digest, system, public_context, output_schema.
- `StructuredResult`: call_id, output, observed_usage, provider_request_id, input_digest; schema validation before stage advancement.
- `ArtifactRevision`: artifact_id, revision, digest, kind, content_ref, source_refs, depends_on, status.
- `TaskContract`: task_id, revision, plan_digest, requirement_refs, objective, acceptance, allowed_files, dependency_refs, checks, risk, base_sha, eligible_developers.

## 4. Execution and test policy

For every task: RED focused behavior, minimal implementation, GREEN focused/related integration tests, then a narrow commit. Run the entire offline suite at milestone boundaries and before declaring/committing a completed increment, not after each line. Successful output is compact; retain failure logs outside Git and inspect relevant traces. Reuse existing offline fixtures. No seven-agent diagnostics, repeated broad document reloads or model-based tests for routine changes.

PowerShell test command pattern (from repository root):

` .\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_<area>.py -q `

Full regression: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -q`.

Offline feasibility: `.\.venv\Scripts\python.exe -B -m unittest discover -s spikes/opencode -q`.

Focused commands below must exit 0 after implementation; RED must fail for the specified missing behavior, not a fixture/cleanup defect. Each code block names representative acceptance assertions; extend them with the explicitly listed cases. Tests own temporary services and stop them using their exact registered identity, including when an assertion fails.

---

## M1 — reliable startup, external meetings, artifact approval

### Task 1: Fix the reproduced remote-project crash without weakening the allowlist

**Files:** modify `devos/ipc.py`, `devos/tui/app.py`, existing uncommitted `tests/test_ipc.py`, `tests/test_remote_tui.py`; update `docs/CONTROLLER_GUIDE.md`.

**Interfaces:** preserve `LocalClient.call(...)` and `ControllerAPI.connect(...)`; expose parsed IPC error `code` and `detail`; `action_project()` must contain controller failures and not open a misleading setup form.

- [ ] Write/complete tests `test_project_command_keeps_unknown_project_terminal_open`, `test_unknown_project_preserves_code_and_explains_database_mismatch`, and Windows case/separator identity regression. Assert requested/registered databases and next action appear; unknown paths create no DB; original state remains unchanged. Fix fixture cleanup to use the registered uppercase spelling before testing normalization.
- [ ] Run `test_ipc.py` and `test_remote_tui.py`; confirm the specified failures before modifying production code (earlier failures are historical evidence; recheck the actual checkout).
- [ ] Normalize lookup identity consistently for Windows registration/request comparison, reject ambiguous alias collisions, preserve original receipt payload identity and pending IDs. Send diagnostics only after authentication; do not disclose state through an unauthenticated endpoint. Catch setup errors inline; preserve UNKNOWN_PROJECT rather than wrapping every error as CONTROLLER_UNAVAILABLE.
- [ ] Run both focused files and existing replay/authentication/reconnect tests. Add registered-project happy-path setup regression.
- [ ] Commit only these fixes/tests/docs: `fix: keep remote project errors actionable and nonfatal`.

### Task 2: Add explicit project registry and one-command onboarding

**Files:** create `devos/projects.py`, `devos/tui/project_setup.py`, `tests/test_projects.py`, `tests/test_project_setup.py`; modify `devos/__main__.py`, `devos/controller.py`, `devos/ipc.py`, `devos/tui/app.py`.

**Interfaces:** `ProjectRegistry.register(name: str, location: Path, description: str, attachments: list[Path], repo_url: str | None) -> ProjectRecord`; `ControllerAPI.register_project(...) -> dict`; `ControllerAPI.list_projects() -> list[dict]`; `ensure_controller(state_dir: Path) -> LocalClient` in IPC bootstrap. Registry is controller-owned; only an explicit authenticated human action registers a project, never model output.

- [ ] Write tests for the centered form's five inputs, required name/location/description, reopen existing project, duplicate case-equivalent location, attachments, legacy explicit DB, and two simultaneous launches. Representative: `assert reopened.id == registered.id; assert dirty_file.read_text() == 'unfinished'`.
- [ ] Run the two new test files and observe RED.
- [ ] Implement UUID-indexed private state, source-folder normalization, bounded attachment manifests with content hashes, secret-file exclusion and explicit supported text formats. Unsupported files remain reference metadata with a visible explanation; do not claim they were read. Existing user-selected `.env`/keys are never model attachments. Supplying a Git URL records intent only; offer separate Import/Clone vs use-local choices and reject credential-bearing/unsafe protocols. No automatic origin replacement, Git initialization, clone or push.
- [ ] Make default TUI launch connect/start a single controller without detached-process races, preserving explicit serve/stop compatibility. Existing `.devos` databases require explicit selection/import, not silent remapping. Registering an owner-selected location extends the allowlist through a dedicated operator command, not by accepting arbitrary request DB paths.
- [ ] Run project/TUI and real IPC lifetime tests. Verify an empty non-Git folder can reach meetings/artifacts without requiring a fake code commit. Commit: `feat: add registered project onboarding and controller bootstrap`.

### Task 3: Define explicit external provider configuration and typed model boundary

**Files:** create `devos/provider_config.py`, `devos/orchestration/{__init__,models,provider}.py`, `tests/test_provider_config.py`, `tests/test_orchestration_provider.py`; modify `.env.example`, optionally reviewed/pinned `requirements.txt`; retain legacy `devos/meeting_llm.py` behavior for old runs.

**Interfaces:** `load_provider_config(env_file: Path, environment: dict[str,str]) -> ProviderConfig`; `async StructuredProvider.generate(request: CallRequest) -> StructuredResult`. Same interface supports a scripted fake; no implicit provider selection.

- [ ] Write tests asserting missing explicit model/key returns CONFIGURATION_REQUIRED with zero outbound calls; environment overrides literal .env values; redacted config contains no key; malformed/schema-incompatible/truncated replies do not become valid proposals; no redirect leaks authorization.
- [ ] Run the two test files and observe RED.
- [ ] Implement `DEVOS_MEETING_BASE_URL`, `DEVOS_MEETING_MODEL`, `DEVOS_MEETING_API_KEY`; optional `DEVOS_ORCHESTRATOR_MODEL` defaults to meeting model. Later `DEVOS_WORKER_MODEL` is a native OpenCode provider/model identifier, not assumed equal to an external API model slug. Keep key loading controller-local and never interpolate secrets into prompts. HTTPS unless explicitly approved loopback; no Groq/Gemini fallback. Refuse live operation until exact endpoint/model configured. Do not read the operator's real .env during tests.
- [ ] Review Council source reuse permission and minimal Pydantic-v2 dependency need. Select exact compatible pin and obtain install authorization before importing copied schemas; document provenance and retained notices. Do not install `engineering-council` wholesale, Google SDK, gRPC or frontend dependencies. If reuse rights are unresolved, independently implement agreed contracts, not unlicensed copying.
- [ ] Run focused tests using an injected/loopback fake transport only; record actual package compatibility if installation was approved. Commit: `feat: add explicit external meeting provider boundary`.

### Task 4: Durable API-call admission, message routing and capacity accounting

**Files:** create `devos/orchestration/{calls,bus,context}.py`, `tests/test_orchestration_calls.py`, `tests/test_agent_bus.py`; extend `devos/roster.py`, `devos/journal.py` where needed without changing historical identity keys.

**Interfaces:** `CallLedger.begin(request: CallRequest) -> CallRecord`; `CallLedger.complete(call_id: str, result: StructuredResult) -> None`; `AgentBus.publish(envelope: MessageEnvelope) -> EventRef`; `AgentBus.history(run_id: str, agent_id: str, after: int = 0) -> list[MessageEnvelope]`; `build_meeting_context(run_id: str, agent_id: str, epoch: int) -> ContextManifest`.

- [ ] Write tests for caller-identity binding, separate participant histories/shared public messages, duplicate IDs with changed payload, foreign-project refs, crash after submission, completed-result reuse and changed epoch. Representative: `assert replay.state == 'NEEDS_RECONCILIATION'; assert fake_provider.calls == 1` after a simulated lost completion, not a fabricated recovery result.
- [ ] Run new files and observe RED.
- [ ] Persist exact input/config digest, provider/model, REQUESTED/SENDING/COMPLETED/UNKNOWN states and observed usage before acknowledging progress. Reuse stored results only for matching input/epoch; do not resend ambiguous SENDING/UNKNOWN requests. Track API logical agents separately from native session IDs. Reserve developer/orchestrator inference capacity in the shared owner authority; enforce one outstanding turn per identity and provisional total limit three until changed explicitly.
- [ ] Save public history once; supply bounded relevant snapshots/deltas and source refs, not all private histories to every agent. No orchestrator polling calls while idle. Redact secrets before logs/UI. Late/aborted results remain historical and cannot authorize new actions.
- [ ] Run new files plus existing admission/roster tests. Commit: `feat: persist API agent turns and routed meeting histories`.

### Task 5: Adapt Council's meeting stages and repair verified failure modes

**Files:** create `devos/council/` modules from the file map and `tests/test_council_pipeline.py`, `tests/test_council_validation.py`; adapt selected behavior from `engineering-council-main/meetings/{models,prompts,conversation,questions,synthesis,documents,verification,mermaid}.py`. Do not modify the reference tree.

**Interfaces:** `CouncilPipeline.next_action(snapshot: MeetingSnapshot) -> StageAction`; `CouncilPipeline.apply_result(action_id: str, result: StructuredResult) -> MeetingSnapshot`; `render_documents(spec: CouncilSpec) -> dict[str,str]`; `verify_documents(spec: CouncilSpec, docs: dict[str,str]) -> VerificationReport`. All calls use Task 3/4 boundaries; no internal ad-hoc provider clients.

- [ ] Write tests for 1/2/3 participant staffing; independent opening proposals; challenge prompts containing actual peer messages; formal unresolved dispute coverage; malformed output repair; and no OpenCode spawn before task generation.
- [ ] Add explicit regressions: total-turn cap cannot prevent configured per-participant minimum; all vote failures leave review UNKNOWN/not agreed; recommended option remains within displayed options; no-dependency Mermaid fallback passes its own linter; revised spec regenerates minutes and invalidates/repeats required review. Test arbitrary human questions outside Council's stage-5 gate through Task 7 later.
- [ ] Run new files and observe RED. Verify failures against adapted contracts, not console text.
- [ ] Implement ten recognizable checkpointed stages, controller-assigned IDs, explicit unresolved outcomes and fail-closed coverage. Technical schema/content repairs cannot silently drop requirements, settle dissent or restore approval. At most one schema/content repair per logical malformed result by default; exhaustion pauses visibly. Successful rounds are bounded by a configurable participation-aware policy, not the inherited two-turn cap. Show operational bounds; they are not hidden spend limits.
- [ ] Keep temporary skills from an approved local catalog with version/digest, not arbitrary downloaded/executed skills. Reporter produces persisted real events; no mock stage timer or auto approval.
- [ ] Run new files and existing specification/meeting fixtures. Commit: `feat: adapt Council discussions and artifact validation for DevOS`.

### Task 6: Dedicated LLM orchestrator and controller-owned background run driver

**Files:** create `devos/orchestration/service.py`, `devos/run_control.py`, `tests/test_orchestrator.py`, `tests/test_run_control.py`; modify `devos/controller.py`, `devos/ipc.py`, `devos/store.py` with versioned additive migrations.

**Interfaces:** `Orchestrator.propose(snapshot: RunSnapshot) -> ActionEnvelope`; `RunDriver.tick(run_id: str) -> RunSnapshot`; `ControllerAPI.start_project_run(project_id: str) -> dict`; `ControllerAPI.run_state(run_id: str) -> dict`. `tick` initiates bounded controller-owned jobs and does not hold DB transactions across network/Git work.

- [ ] Write tests where orchestrator selects two participants and later requests three, proposes an invalid action, fabricates an agent approval, or attempts to skip human approval. Assert rejected effects are absent. Assert a meeting continues after TUI disconnect while a second terminal can read state and request pause.
- [ ] Run new files and observe RED.
- [ ] Implement an explicit action allowlist: staff, request_contribution, ask_human, propose_memory, propose_artifacts, propose_plan, propose_assignments, request_meeting, propose_integration. Controller supplies authenticated sender/run/epoch and validates all subject refs. No arbitrary `eval`, method names or shell actions from model JSON.
- [ ] Trigger orchestration on stage batches, human answers, approvals, blockers and completed checks. Event history can be read without inference. M1 new runs use external transport explicitly; historical native-only/default-gate tests remain valid for old run versions. Avoid a single synchronous IPC read loop being blocked by a whole meeting; return durable job IDs and use event reads for progress.
- [ ] Run new tests, real IPC responsiveness and migration tests; confirm no cross-project concurrent drivers or duplicate jobs. Commit: `feat: add dedicated orchestrator and durable background run driver`.

### Task 7: Two-way human interaction and whole-run pause/resume

**Files:** extend `devos/run_control.py`, `devos/orchestration/bus.py`, `devos/tui/app.py`; create `devos/tui/run_view.py`, `tests/test_human_interaction.py`, `tests/test_run_pause.py`; extend IPC allowlist.

**Interfaces:** `ControllerAPI.interrupt_run(run_id: str, kind: str, text: str, target: str | None, expected_epoch: int) -> dict`; `ControllerAPI.answer_run_question(run_id: str, question_id: str, text: str, expected_epoch: int) -> dict`; `ControllerAPI.resume_run(run_id: str, expected_epoch: int) -> dict`. Kinds: question, insight, change, stop.

- [ ] Write tests for a human question during proposal generation, agent question during synthesis, multiple pending questions, arbitrary custom input, interrupted provider response, repeated answer receipt and stale epoch. Assert `status != 'PAUSED'` while termination is unknown; assert late result cannot advance the phase.
- [ ] Run new files and observe RED.
- [ ] Implement immediate controller pause independent of LLM availability, new epoch, no new submissions, cancellation requests and explicit confirmed/unknown state. Reconcile provider completion/cancellation without pretending billed work vanished. Keep pending question source identity and source refs; deliver answers to the target and shared discussion context. Native cancellation hooks are attached in Task 12.
- [ ] Add always-available TUI interaction action/composer mode, inline options plus custom text, visible PAUSING/PAUSED reasons and explicit Resume. Preserve per-tab drafts; no periodic reload overwrites new input. Do not discard a human message when an LLM output arrives simultaneously.
- [ ] Run new files, draft/tab regressions and remote disconnect tests. Commit: `feat: support bidirectional whole-run human interruption`.

### Task 8: Versioned artifacts, individual approval and editor integration

**Files:** create `devos/artifacts.py`, `devos/tui/artifact_screen.py`, `tests/test_artifacts.py`, `tests/test_artifact_tui.py`; extend `devos/memory.py`, `devos/context.py`, `devos/controller.py`, `devos/tui/app.py`, migration code.

**Interfaces:** `ArtifactStore.propose(run_id: str, kind: str, content: str, source_refs: list[str], dependency_refs: list[str], epoch: int) -> ArtifactRevision`; `ArtifactStore.approve(artifact_id: str, revision: int, digest: str, principal: str) -> ArtifactRevision`; `ControllerAPI.open_artifact(artifact_id: str, revision: int) -> dict`; `ControllerAPI.import_artifact_edit(artifact_id: str, expected_digest: str) -> dict`.

- [ ] Write tests for independently approved PRD/technical/design entries, source digests, stale approval clicks, revision after external editor changes, symlink/path traversal on import, unknown verification and derived artifact invalidation. Representative: `assert revised.status == 'PROPOSED'; assert old_approval.cannot_authorize(revised)` using the final public approval/read interface, not test-only methods.
- [ ] Run new files and observe RED.
- [ ] Implement immutable revision storage and provenance-linked Markdown projections. Use deterministic verification before making artifacts approvable. Opening in editor uses a controller-created safe path and argument vector; no shell command from model content. Do not trust a successful editor launch as approval. Import is explicit; approval re-hashes the edited file, registers a new revision and revalidates affected content before accepting it.
- [ ] Gate progression on all required individually approved artifacts with matching dependency versions; minutes/report are viewable evidence, not substitutes for approving PRD/design. Expose exact validation failure and next action.
- [ ] Run new files and memory/context stale tests. Commit: `feat: add individual artifact review and version-bound approval`.

### Task 9: M1 reconnect/recovery and real artifacts-first acceptance

**Files:** create `tests/test_meetings_e2e.py`, `tests/test_meeting_recovery.py`, `spikes/meetings/live_artifacts.py`; update `docs/CONTROLLER_GUIDE.md`, `docs/IMPLEMENTATION_STATUS.md`, `docs/SESSION_FIRST_PROGRESS.md`, `docs/DEMO_REPORT.md`, `.env.example` during implementation only.

**Interfaces:** `ControllerAPI.recover_run(run_id: str, choice: str) -> dict`, choice continue/new; new preserves prior run/history and does not silently abandon unconfirmed operations. Live probe requires explicit `--live` and configured project/provider; importing/discovering it performs no network call.

- [ ] Write offline TUI-through-real-controller test: onboard an empty folder -> fake external orchestrator/participants -> interrupt/question -> resume -> generate PRD/technical/design -> open/list -> approve separately. Assert no OpenCode worker or dependency installer was invoked and no artifact required native-session configuration.
- [ ] Write crash tests at request-send/result-save/stage-commit/artifact-export boundaries, edited attachments on resume and terminal reconnect. Recorded completed results are reused; uncertain requests require reconciliation. Display new/continue choice after restart; changing brief/config invalidates incompatible stage checkpoints.
- [ ] Run new tests and observe RED; implement recovery projection and missing glue. No LLM work resumes before the operator chooses Continue.
- [ ] Run the complete offline suite plus feasibility tests once M1 is coherent. Record counts, time, exit code and failures; do not reuse the historical 120 count as new evidence. Commit milestone with docs: `feat: complete artifacts-first meeting workflow and recovery`.
- [ ] Only after explicit provider/model/key and live-run authorization, execute the live meeting probe through the same service/TUI path. Measure actual per-call and total latency, call count and observed usage without claiming A2A eliminates inference. Verify a real human question/insight and artifacts awaiting approval. No synthetic replies in this pass. Record M1 LIVE PASS/FAIL/UNKNOWN and stop here for owner review before M2 execution.

---

## M2 — detailed planning, task contracts and change loop

### Task 10: Approved implementation plans and impact-aware task generation

**Files:** create `devos/task_contracts.py`, `devos/change_control.py`, `tests/test_task_contracts.py`, `tests/test_change_control.py`; extend `devos/planner.py`, `devos/context.py`, `devos/memory.py`, `devos/artifacts.py`, `devos/orchestration/service.py`, facade/TUI projections.

**Interfaces:** `TaskContractStore.materialize(run_id: str, plan_digest: str, expected_epoch: int) -> list[TaskContract]`; `ChangeControl.propose_impact(run_id: str, change_ref: str) -> ImpactProposal`; `ChangeControl.apply_approved(proposal_id: str, approval_digest: str) -> dict`; reuse `ControllerAPI.task_context(...)` through a new-version contract adapter.

- [ ] Write tests that task files do not exist before plan approval; approved plan produces deterministic IDs/revisions and replay creates no duplicate tasks; cycles, escaped paths, missing criteria and altered task files fail. Assert completed historical tasks remain completed after unrelated requirement changes and affected completed behavior receives a follow-up task.
- [ ] Run new files and observe RED.
- [ ] Have orchestrator produce a detailed plan with ordered milestones, dependency graph, shared interface ownership, eligible workers, scopes, explicit acceptance evidence and risks. Store as artifact kind implementation_plan, individually approve, then generate immutable task records plus Markdown handoffs. Detect edited projections; never treat them as authority. Preserve manual acceptance where appropriate but do not claim it is an automated test.
- [ ] Implement impact proposal linking changed requirements/artifacts to tasks and manifests; pause run, invalidate only affected authorizations, preserve accepted evidence/history, and obtain renewed approvals for changed meaning. Do not automatically regenerate every task or silently retarget old attempt IDs.
- [ ] Run tests plus legacy planner/context/contract tests. Commit: `feat: generate approved task contracts and impact-aware replans`.

## M3 — native Windows development workers

### Task 11: Host permission policy and dependency-complete readiness

**Files:** create `devos/host_policy.py`, `tests/test_host_policy.py`; extend `devos/scheduler.py`, `devos/roster.py`, add `tests/test_dispatch_readiness.py`; expose configured model in doctor without secrets.

**Interfaces:** `HostPolicy.authorize(action: HostAction, contract: TaskContract) -> PolicyDecision`; `ready_tasks(run_id: str) -> list[TaskContract]`; `reserve_ready_task(run_id: str, task_id: str, developer: str, invocation: str) -> LeaseRecord`.

- [ ] Write tests for completed-vs-pending prerequisites, disjoint/conflicting scopes, fourth developer denial, expired/stale contract, source symlink escapes, shell metacharacters in argument vectors, dependency installation and network access requiring explicit approval. Assert a CWD within the worktree is not treated as proof of containment.
- [ ] Run new files and observe RED.
- [ ] Replace blanket `depends_on` rejection only when every exact required predecessor has finalized accepted evidence and current interface versions. Reuse one owner authority, not a second semaphore. Label host execution NON_ISOLATED in TUI and reports. Scoped native edits can be policy-approved; arbitrary shell commands are not certified safe by text/regex. Keep approved check argument arrays and explicit escalation for unreviewed commands/installations.
- [ ] Run scheduler/roster/workspace/admission tests. Commit: `feat: add host execution policy and dependency-aware admission`.

### Task 12: Real Windows OpenCode runtime supervisor

**Files:** create `devos/windows_runtime.py`, `tests/test_windows_runtime.py`; extend `devos/supervisor.py`, `devos/opencode_executor.py`, `devos/executor.py`, `devos/run_control.py`; extend `spikes/opencode` capability probes.

**Interfaces:** `WindowsRuntime.provision(binding: dict, model: str, policy: HostPolicy) -> RuntimeHandle`; `WindowsRuntime.submit(handle: RuntimeHandle, contract: TaskContract, context: ContextManifest, invocation: str) -> AdmissionRecord`; `WindowsRuntime.events(handle: RuntimeHandle, cursor: str | None) -> list[RuntimeEvent]`; `WindowsRuntime.stop(handle: RuntimeHandle) -> StopResult`; `WindowsRuntime.reconcile(binding_id: str) -> RuntimeStatus`.

- [ ] Write tests with a disposable fake executable for process-tree stop, failed launch compensation, lost acknowledgment, persisted session watermark, restart identity mismatch and children denial. Assert unknown stop retains capacity and dirty files survive; no orphan PID is killed solely because its numeric PID matches an old record.
- [ ] Run test file and observe RED.
- [ ] Inspect installed pinned native version/help/API and reuse supported generation only. Implement explicit session creation, per-workspace configuration and credential policy, durable actual session IDs, native permissions and event mapping. Use verified Windows process-tree ownership (Job Object or a tested equivalent) and lifecycle records; request required capability approval if native behavior is unverified. Do not send meeting-provider secrets into workers by inherited environment. Configure worker credentials through an explicit native provider setup, never task text.
- [ ] Connect whole-run pause to confirmed worker cancellation/checkpoint. Fresh coding session per task by default; reuse for corrections only while contract/context/permissions remain valid. No native subagents or unrestricted worker MCP integrations. No Docker/WSL dependency or claim of sandbox protection.
- [ ] Run fake lifecycle/full native feasibility tests; only then authorize a bounded disposable real native tool/stop/child-denial probe. Commit verified capability boundaries: `feat: supervise native OpenCode workers on Windows`.

### Task 13: Visible autonomous dispatch, worker return and review routing

**Files:** create `devos/dispatch.py`, `tests/test_dispatch.py`, `tests/test_worker_tui.py`; extend `devos/controller.py`, `devos/ipc.py`, `devos/tui/app.py`, `devos/tui/run_view.py`, `devos/orchestration/service.py`.

**Interfaces:** `Dispatcher.start_ready(run_id: str) -> list[AssignmentRecord]`; `Dispatcher.collect(assignment_id: str) -> CandidateRecord`; `ControllerAPI.worker_view(assignment_id: str) -> dict`; `ControllerAPI.attach_worker(assignment_id: str) -> dict`. Assignment record links exact task revision, worker, native session, workspace, base and manifest.

- [ ] Write tests for two compatible assignments, conflicting scope deferral, user interruption during dispatch, worker blocker routing, duplicate completion, task checkbox without diff, failed checks and session navigation. Native attachment unavailable must give an actionable fallback, not simulated success.
- [ ] Run new files and observe RED.
- [ ] Execute approved ready tasks autonomously through Task 11/12. Record before acknowledgment; stream actual public tool/status events to tabs. Worker result includes exact candidate/base, changed paths, checks and unresolved issues. Author success is SUBMITTED, not accepted. Orchestrator receives results/event batches, not every private token. High-risk review is assigned to a different eligible native worker with read-only candidate context and shared capacity accounting.
- [ ] Route architectural/scope blockers back to external meeting team with whole-run pause; no worker private peer chat. Verify supported native attach route rather than typing into a terminal or guessing SDK APIs.
- [ ] Run dispatch/TUI/admission tests and offline connected meeting-to-worker fixture. Commit: `feat: dispatch approved tasks to visible native worker sessions`.

## M4 — verified integration and deliverable application

### Task 14: Integration worker, combined verification and guarded main publication

**Files:** extend `devos/integration.py`, `devos/verification.py`, `devos/delivery.py`; create `tests/test_live_integration_flow.py`; extend orchestrator/dispatch/controller/TUI review actions.

**Interfaces:** `ControllerAPI.prepare_integration(run_id: str, candidate_refs: list[str]) -> dict`; `ControllerAPI.publish_main(run_id: str, expected_head: str, candidate: str, approval_digest: str) -> dict`. Preserve/reconcile existing `IntegrationQueue` operations/ref; do not silently rename historical refs.

- [ ] Write tests for combined incompatibility despite passing worker tests, stale base, actual out-of-scope diff, missing review/evidence, crash after Git update before DB finalize, dirty source tree and main advancing after approval. Assert no unauthorized remote push and no overwrite of the selected working tree.
- [ ] Run new file and observe RED.
- [ ] Orchestrator proposes integration order; assign a native integration task if conflict resolution/code edits are needed. Use a dedicated integration worktree/ref; require checks and review on the actual combined candidate and current environment. Any changed candidate invalidates its evidence. Keep guarded CAS publication and journal reconciliation; never interpret an LLM verdict as executed tests.
- [ ] Show the exact main update for human confirmation after verification. Local main ref publication and remote `git push` are separate actions; remote URL supplied at onboarding does not authorize network publication. Ref updates cannot force-reset an operator checkout or discard dirty files. Ask before remote push.
- [ ] Run related integration/verification/recovery tests. Commit: `feat: connect verified integration and approved publication`.

### Task 15: Evidence-backed run guide and full host E2E acceptance

**Files:** create `devos/delivery_report.py`, `tests/test_delivery_report.py`, `tests/test_full_run_e2e.py`; update controller guide, implementation ledger, demo report and opt-in live probes.

**Interfaces:** `build_delivery_report(run_id: str) -> DeliveryReport` containing exact published commit, approved requirements, checks, known gaps, prerequisites, environment-variable names without values, install/build/start/test commands and referenced evidence. Orchestrator drafts explanations; controller links facts.

- [ ] Write a scripted end-to-end test through the real controller/TUI: project -> API meeting -> human interruption -> individual approval -> detailed plan approval -> tasks -> fake native workers -> integration checks -> publication approval -> guide. Assert no missing evidence is described as PASS and restart preserves all approvals/history.
- [ ] Run new files and observe RED; implement report/projection glue. Generated run commands are not executed just because a model wrote them; approve host commands before a smoke run.
- [ ] Run the full offline and feasibility suites once the connected slice is stable. Record fresh counts/exit codes and untested capabilities. Commit: `feat: deliver evidence-backed project run reports`.
- [ ] With explicit live provider/native/host-command authorization, repeat the same path on a new disposable small application. Include one real clarification/insight, artifacts individually approved, at least two coding tasks, actual tests/integration and a run guide. Verify guide commands and optionally launch the app with approval. Mark failures/unknowns honestly. A previous M1 pass cannot stand in for this M4 pass.

## 5. Coverage and implementation sequence

| Owner requirement | Tasks |
|---|---|
| Centered startup form, project details/attachments/Git URL | 1, 2 |
| External-API meeting team, dedicated LLM orchestrator | 3, 4, 5, 6 |
| Genuine discussions, temporary skills, staffing by complexity | 4, 5, 6 |
| Bidirectional human interaction and whole-run pause | 7, 9, 12, 13 |
| Durable memory/context and return-to-meeting changes | 4, 8, 9, 10, 13 |
| Artifact list/editor/individual approval | 8, 9 |
| Detailed implementation plan before task files | 10 |
| Autonomous visible task allocation and worker-session links | 11, 12, 13 |
| Native OpenCode coding, separate workspaces, host-only mode | 11, 12, 13 |
| Model/provider .env configuration without secret leakage | 3, 12 |
| Testing/review/integration branch/main and final guide | 13, 14, 15 |
| Restart new/continue choice and no blind mutation replay | 4, 7, 9, 12, 14 |
| First acceptance can stop at artifacts awaiting approval | M1, Tasks 1-9 |

Implementation order is 1 -> 2 -> 3 -> 4 -> 5 -> 6 -> 7 -> 8 -> 9, then owner review of real M1 before 10 -> 11 -> 12 -> 13 -> 14 -> 15. Do not delay artifacts-first acceptance to implement full coding supervision. Internal work may be reordered only where interfaces/tests demonstrate independence; avoid extra agents solely to appear parallel.

## 6. Plan self-review and next action

- [x] Cover both execution teams without reintroducing native meetings or direct-provider coding loops.
- [x] Preserve controller invariants while adding LLM orchestration proposals.
- [x] Include dynamic two-way human interaction, not just Council's fixed question stage.
- [x] Include independent artifact approvals and stale editor-change handling.
- [x] Include immutable task contracts, context freshness and incremental replanning.
- [x] Separate historical committed test evidence from current failing regressions and future acceptance.
- [x] Cover all five review-focus failure classes in named task tests.
- [x] Mark concurrency, plan-approval and review-policy defaults as proposals, not approvals.
- [x] Avoid live calls, dependency installs, source modification and repeated broad testing during planning.

**Next action:** Owner reviews this plan, especially the proposed defaults in 1.2. Switch out of Plan mode before implementation. Recommended execution is inline by the current agent, with focused tests and one milestone review, to limit repeated context/agent cost. If independent agent review is desired, obtain explicit permission and scope it to a completed increment rather than spawning a new reviewer for every small edit. Begin with Task 1 and preserve the existing uncommitted regression work.
