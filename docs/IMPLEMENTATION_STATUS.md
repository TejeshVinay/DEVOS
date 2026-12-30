# DevOS implementation status

## Council to OpenCode

- The live Control Plane now opens on Overview with the execution graph, session inspector and recent discussion. Meetings reuses the GenUI cards and includes Call and replay. Documents owns version approvals. The gateway retains full new messages and can recover the last review from the event log when all three documents match. Chromium reopened the saved todo review with 80 cards at desktop and phone widths. The two-runtime filter was exercised with a simulated agent snapshot. Verification passed 25 Council tests, 208 frontend tests, TypeScript and the live build.

- DEVOS now approves active task edits automatically after checking the live session, approval and exact scope. Delivery opens the execution graph by default. GenUI preserves multiline messages and distinguishes messages from different meetings. Recovery verifies the saved worktree heads, completed checks and task contract before starting replacement sessions. A simulated interruption after a dependency merge recovered through integration and HTTP preview. Verification passed 24 Council tests, 208 frontend tests, 16 Chromium tests, TypeScript and the live build. The saved todo run was inspected without dispatching it.

- Task contracts now include the referenced PRD text and acceptance scenarios. Delivery displays these alongside advisory review notes. All 22 Council tests passed. Chromium displayed four review notes for the saved seven-task todo plan using a read-only snapshot and mock workspace at 390 and 1440 pixels.

- Delivery now shows expected results, task scope, checks and an optional dependency map. The planner requests observable outcomes and focused checks. The Standup call includes a full-message reader. Local verification passed 208 frontend tests, four offline delivery tests and six Chromium call tests. The browser used a mock workspace and sample plan at 390 and 1440 pixels.

- The private Council gateway now exposes a Delivery tab. The controller records exact artifact approvals and plan revisions, validates the task graph and scopes, and schedules the head of each domain worklist against completed task commits.
- The local delivery path creates one native session and detached worktree per domain. It checks changes and commands, pauses for integration approval, then combines domain heads in a fresh worktree and checks the preview. See `docs/COUNCIL_LIVE_GUIDE.md`.
- Offline evidence includes a three-developer Council meeting, checkpoint recovery, approval invalidation, four tasks across two domains, a separate integration worker and a real localhost HTTP preview with scripted model responses. The browser passed document and plan approval with the scripted provider. OpenCode 2.1.4 session creation and SSE connection were probed locally. Native coding and live command output require a separate operator-approved run.
- Live Council run `greeting-handoff-greeting-96443e3d` completed on 2026-12-28 with three developers. The PRD, technical approach and design passed 12 deterministic checks. One discussion reply failed JSON validation. The saved usage lists 27 validated calls, including one product and one technical synthesis call. No product questions were raised.

## FastAPI browser frontend increment

- New launch: `devos.cmd web`; see `docs/WEB_GUIDE.md`. FastAPI/Pydantic backend serves vanilla HTML/CSS/JavaScript and uses the existing persistent controller through a shared application gateway. Start/Resume are explicit paid-work actions; loading/saving/polling is not inference.
- Added `api/`, `application/`, `web/static/`; moved external client/config into `providers/` and stage contracts/rendering into `meetings/`, retaining compatibility exports. Storage/IPC/run-control extraction remains incremental; no runtime data migration or wholesale rewrite.
- Focused verification: 5 web tests PASS (0.833s); 3 provider tests PASS (0.016s); 2 Council validation tests PASS (0.001s); pip check reports no broken requirements. FastAPI/Pydantic coexist with the installed Textual package. TestClient emits an upstream httpx deprecation warning.
- Actual browser with disposable fake-provider controller: save -> explicit start -> question -> answer/resume -> 5 artifacts -> 3 individual approvals; reload preserved state; 390px layout had no horizontal overflow; HTML-looking text did not execute. After restarting the test server, fresh page reported zero console errors.
- One scoped review found 3 important issues: transient retry poisoning, stale polling overwriting accepted mutations, selectors changing while busy. Reproduced and fixed using focused HTTP/browser regressions. No additional live provider calls or full-suite campaign. Historical live artifact acceptance remains incomplete.
- Existing uncommitted compact-TUI fixes and owner plan copy are preserved, not included as completed web work.

## Hybrid orchestration M1 — connected implementation, live acceptance incomplete

Compact-terminal follow-up: reproduced an offscreen setup-submit button (bottom row 31 in an 80x24 terminal) and a zero-height meeting activity pane. Moved setup actions outside the scrolling fields, hid/collapsed empty artifact controls, reserved transcript space, added in-flight provider status and visible error placement, and kept participant inspection in the visible transcript. Added compact-layout regressions and a participant-filter assertion; final regression verification is in progress. No additional paid API call was made for this fix.

- Plan: `C:/Users/tejes/.opencode/plan/2026-12-12-devos-hybrid-orchestration-e2e.md`, scoped to tasks 1–9. Meetings now use external API participants and a dedicated LLM orchestrator; native OpenCode sessions are reserved for later task implementation. Direct Windows host coding is the owner's chosen future mode; Docker/WSL are not prerequisites for this architecture.
- Project-path crash fix committed as `0f40f18`; observed 124 application tests passing in 86.993 seconds after the fix.
- Added source-preserving project registry, explicit OpenRouter configuration, durable API admissions, Council-inspired typed stages/document checks, background meeting service, whole-run human interruption, individually approved artifact projections and editor import.
- New default `devos.cmd` opens the artifacts-first UI; explicit `--db` preserves the historical UI. See `docs/CONTROLLER_GUIDE.md` for startup and restart behavior.
- Connected headless TUI/real named-pipe fixture passed onboarding -> genuine pipeline with scripted provider -> question -> answer/resume -> artifacts awaiting approval. This is not live provider evidence.
- One independent review identified six important defects; all were reproduced RED and corrected: artifact-edit resume, stale approved bytes, Continue bypassing uncertain admission, JSON/YAML credential attachments, rejected-review revision, and capacity rejection leaving RUNNING state. Fresh post-fix command `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -q` passed **147 tests in 66.282s**, exit 0. Offline native feasibility: **6 tests passed in 1.197s**, exit 0. Textual slow-task diagnostics remain visible; they are not provider execution evidence.
- Actual live OpenRouter evidence: ten submissions, nine validated replies reporting 24,759 total tokens across completed calls. The tenth outcome was uncertain during D2 reconsideration; no replay was attempted and no artifacts were generated. Total usage/cost is not established from these partial observations. Live artifact acceptance remains **UNKNOWN/incomplete**, not PASS.
- Definite HTTP/output rejection is now distinguished from uncertain transport failure; only a definite rejection can be corrected and explicitly resumed without reconciliation. The old live probe remains preserved as uncertain.
- M2 detailed planning/tasks and M3/M4 coding/integration remain unimplemented in the new flow. No coding worker, dependency installation, clone, push or source-project edit occurred during M1 verification.

## Persistent controller / session binding increment

- Added opt-in `serve`, `tui --controller-state`, and `controller-stop` paths. The controller is a separate process; closing the terminal does not terminate it. Real Windows named-pipe, DPAPI, DACL, process-lifetime and reconnect tests run without model calls.
- Commands use authenticated bounded JSON, explicit method/project allowlists, shared owner-file exclusivity, durable mutation receipts and retained client intent IDs. Interrupted commands remain UNKNOWN instead of being automatically reissued.
- Session preparation now connects approved task context to durable identity/worktree bindings. It starts no inference. Stale context and lease fences are rejected; an uncertain runtime stop retains capacity.
- Fresh post-review full suite for this increment: **120 tests OK**, 79.253 seconds. Separate feasibility suite: **6 tests OK**, 1.175 seconds. Read the guide at `docs/CONTROLLER_GUIDE.md`; native model launch remains unavailable through the proxy.
- One fresh review's important findings were reproduced and fixed: uncertain receipt finalization, delayed intent cleanup, malformed packet containment, authoritative storage permissions, binding transition races and remote draft persistence during controller loss.
- **Live-launch blocker:** Docker CLI is absent; `wsl.exe --list --quiet` returned exit 1 and reports WSL is not installed. An approved sandbox runtime/image and bounded provider policy are required before native multi-session execution. No runtime installation, provider call or host-policy change was made.

## Session-first feature branch — verified offline increment

The repository is now initialized at the DEVOS root (`72755ac` baseline); work is on `feature/session-first`. The previous no-repository observation below is historical.

- Fresh post-review full-suite command: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -q` — **98 tests OK**, 52.652 seconds. Separate offline feasibility suite: **6 tests OK**, 1.810 seconds. Textual's asyncio debug mode emitted slow-task diagnostics; they are not live inference evidence.
- TUI: under-composer developer strip, bench add action, independent persisted drafts/carets, inline suggested/custom human answers, run-specific progress and task/memory/sprint inspection commands. New identities are not silently launched.
- Controller primitives: shared offline slot/resource owner; ambiguous-admission ledger; injected native-session API and meeting adapters; isolated session worktree provisioning; approved memory and context manifests; approved artifact-to-task context compilation; versioned Scrum records; combined-candidate evidence and CAS integration queue.
- Two-cycle **scripted** pilot: `tests/test_cycle_pilot.py`; combined-incompatibility test: `tests/test_integration.py`. Neither is a live generated-project demonstration.
- Fresh review fixed asynchronous cross-tab draft loss, native attempt/reply recovery, restart watermarks, same-transaction context revocation, missing decision constraints and historical-task misattribution. Focused regressions and the full suite are green. Default skills no longer scan private operator directories implicitly.
- **Not complete:** authenticated daemon/IPC, verified containment, native UI capability probe, automatic live native-meeting selection, native skills, production parallel dispatch and review/integration wiring. Existing live execution is still serial D1. Unconfigured meetings fail closed (`NATIVE_MEETING_UNAVAILABLE`) rather than silently using the old HTTP provider. See `docs/SESSION_FIRST_PROGRESS.md` and `docs/DEMO_REPORT.md` for precise boundaries and remaining gates.

## Session-first TUI implementation baseline

- P0 reference deliverable: `docs/reference/munder-difflin-architecture-review.md` records source-pinned routing, lifecycle, memory, UI adoption and verification limitations.
- Baseline command: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -q` — 52 tests, 156.033 seconds, OK. No new native-session or isolation capability established by this run.
- Source ownership check: `git rev-parse --show-toplevel` at the DEVOS root returned exit 1 (not a repository); `git -C tests ls-files` returned no tracked paths. The tests directory is not a versioned checkout of the application. Confirm the authoritative source baseline before creating linked development worktrees. Do not initialize the full directory or stage operator state, secrets or bundled reference projects implicitly.

## Prompt-driven project runs

The prompt bar saves a run and inspects the project's latest reviewed commit or HEAD, tracked paths, and artifact filenames before proposing an assignment. A narrowly worded fix with up to three named tracked files can open a scope review with the proposed paths prefilled. Confirm Start run to launch D1. Broad or ambiguous requests are recorded as needing planning. Meeting and artifact generation remain forthcoming.

The run records its baseline and proposed scope. The worker verifies both during dispatch and keeps its writes in a private checkout. Activity exposes the route, permission actions and candidate review. The manual New task form remains available for explicit assignments, including first files in empty projects.

## MVP v1 single-developer workflow

Verification passed with 30 application tests and six OpenCode feasibility tests. The redesigned Textual dashboard is the default entry point. Run `devos.cmd` from a project folder in the VS Code terminal. Save the project, submit a task with scoped files, observe the activity and permissions, then review or revise its candidate. The controller remains available when the dashboard closes. `snapshot --json` exposes the same project projection.

Real DeepSeek Flash Free trials verified allow, deny, separate approvals for two edits, reconnect while pending, confirmed interrupt, checks and exact-candidate publication. A separate recovery test simulated Git publishing before SQLite finalization. See the evidence and implementation adaptations in [MVP_v1.md](../MVP_v1.md).

Meeting and artifact generation are upcoming workflows. Unattended execution isolation and recovery after an abrupt controller loss remain separate work. The native session attachment was verified through client authentication and session identity. Interactive window placement was not exercised.


## Windows local experiment

On December 5 the owner approved a non-isolated Windows experiment with the configured model `opencode/deepseek-v4.1-flash-free`. The native executable matched the recorded Windows SHA-256. Two real turns used `run --standalone --agent build --format json --model opencode/deepseek-v4.1-flash-free`. The follow-up included the observed session ID. The project config pins build and maintenance models and denies subagent launches. Permission to run host-side acceptance checks comes from manually approving their argument arrays in the contract.

Create a task file with a JSON header and a Markdown assignment. Each entry in files is an exact Git-relative filename.

```markdown
---
{"id":"task01","files":["greeting.txt"],"depends":[],"checks":[["findstr.exe","/L","Hello","greeting.txt"]]}
---
Create greeting.txt with a one-line greeting containing Hello.
```

From the DevOS project directory, use a separate controller database per trusted disposable Git project. Start with a committed base. DevOS snapshots committed files. Keep project-specific OpenCode overrides out of this experiment.

```powershell
.\.venv\Scripts\python.exe -m devos --db .devos/local/state.db local-start C:\path\to\fixture C:\path\to\task01.md
.\.venv\Scripts\python.exe -m devos --db .devos/local/state.db tui
```

The dashboard refreshes during execution. Press V to request a revision. Press A and enter ACCEPT to publish the displayed SHA to the project's devos-reviewed branch. CLI alternatives are local-revise TASK FEEDBACK and local-accept TASK SHA. Each next task is manually started and must have accepted prerequisites. Windows processes and task-defined checks have host-user access. Abrupt controller termination during a native turn requires manual worker inspection. Live provider billing and unattended isolation are outside this evidence.

**Live result.** Session ses_dba4861b6ffehvVk76Oh4VOvoN wrote greeting.txt, then revised it to Hello DevOS from D1 in the same session. Both CLI turns and both fixture checks exited 0. Approval of the outdated SHA exited 1. The updated SHA f55c3cae9cd866f390d2371897c2d89941ca47a9 awaits owner review. Twelve controller and six spike tests passed, including TUI publication on a disposable test fixture. See [task03](../task03.md).


## Observable delivery increment (2026-12-05)

The owner approved the live-delivery milestone and conflict follow-up. The scripted acceptance workflows are runnable in this checkout. Live dispatch still requires the worker and provider conformance in [task02](../task02.md). The historical phase references below predate this increment.

From the DevOS project directory on Windows:

```powershell
.\.venv\Scripts\python.exe -m devos --db .devos/single/state.db demo --scenario single
.\.venv\Scripts\python.exe -m devos --db .devos/single/state.db tui
.\.venv\Scripts\python.exe -m devos --db .devos/conflict/state.db demo-step --scenario conflict
.\.venv\Scripts\python.exe -m devos --db .devos/conflict/state.db tui
```

Press N to advance the scripted fixture and R to refresh. Opening an existing database restores its history. Separate database paths select independent runs. Verification reads immutable Git blobs and renders a synthetic issue template. No application code runs on the host.

Validation: nine controller/delivery tests and six spike tests passed. The single scenario published 725d78069694e5d9e24ab88f6a064df486519217. The conflict scenario rejected the old UI assignment, integrated its replacement and left zero active slots. The automated test recovered after a simulated crash between Git publication and SQLite finalization. The provider-free worker preflight exited 1 on this host because no Docker CLI was found. No live model calls or real spending occurred.


Updated 2026-12-03 (Asia/Kolkata).

## Current handoff · Phase 1

The five offline steps in [task02](../task02.md) passed. The next package, [task03](../task03.md), adds a digest check to doctor. Its first two steps passed. The native adapter and real session conformance step is blocked. The host has no working WSL or container CLI. Sandbox target and bounded provider authorization remain outstanding. M0/M1 live criteria remain UNKNOWN.

The December 3 instruction to implement the task files was used as authorization for the proposed offline slice. No formal standup votes were recorded. Source is in devos/store.py, devos/__main__.py and devos/tui.py with Textual pinned in requirements.txt. SQLite persists fake sessions, slots and events. Deadlines reconcile on controller operations. The operator explicitly confirms simulated stops. The implemented usage field holds a synthetic final token total. A provider ledger and independent process supervisor remain outstanding.

From the DevOS root, use the local environment:

```powershell
.\.venv\Scripts\python -m devos init
.\.venv\Scripts\python -m devos tui
.\.venv\Scripts\python -B -m unittest discover -s tests -v
.\.venv\Scripts\python -B -m unittest discover -s spikes/opencode -v
```

Six controller tests and six spike tests passed, both suites exit 0. The actual Windows executable matched the v2.1.4 digest with doctor exit 0. The next live task needs the approved worker target, provider/model and run limits. No live inference ran.

## Historical Phase 0 handoff · December 2

**Phase 0 offline work complete.** D1-A inspection and D1-B fixture passed. The installed OpenCode V2 v2.1.4 passed metadata discovery. M0 live capability evidence is still pending, and D2 awaits the owner-led bootstrap standup. Phase 1 requires the production stack and initial work package to be ratified. D-01, D-02 and AC-07 remain UNKNOWN for live OpenCode. No product demo or release gate is claimed passed.

## Files added

- [discovery.md](discovery.md) records the workspace, tools, Git and legacy availability.
- [feasibility.md](feasibility.md) records real and fake probe results, blockers and the bootstrap decision cards.
- `docs/IMPLEMENTATION_STATUS.md` records this handoff.
- [probe.py](../spikes/opencode/probe.py) builds two independent Git fixtures, replays synthetic events and provides an opt-in metadata probe.
- [events.jsonl](../spikes/opencode/events.jsonl) is the synthetic response stream.
- [test_probe.py](../spikes/opencode/test_probe.py) exercises the fixture, Git independence and live gate.

## Actual commands and results

| Command | Exit | Result |
|---|---:|---|
| `git status --short --branch` | 128 | No Git repository at or above the workspace root. |
| `python -B -m unittest discover -s spikes/opencode -v` | 0 | Six tests passed on Python 3.12.6 and Git 2.51.1.windows.1. |
| `python -B spikes/opencode/probe.py` | 0 | Two separate Git repositories at the same base, 12 accepted fake events, one duplicate, one simulated follow-up, one confirmed fake stop and zero provider calls. |
| `python -B spikes/opencode/probe.py --live` | 2 | Expected live dispatch denial. |
| `python -B spikes/opencode/probe.py --real-metadata <absolute-native-binary>` | 0 | Version and four help commands each returned 0 for OpenCode V2 v2.1.4; no real sessions or paid calls. |

Earlier fixture and suite runs returned 1 because the Windows runner could not access Python's private temporary directory ACLs or remove some read-only Git objects and briefly locked directories. The final fixture uses inherited workspace permissions and bounded Windows cleanup. The temporary directories from failed runs were removed, and the final suite passed.

Reproduce from the workspace root in PowerShell.

```powershell
python -B -m unittest discover -s spikes/opencode -v
python -B spikes/opencode/probe.py
python -B spikes/opencode/probe.py --live  # Expected exit 2

# Optional. For this host's existing Windows npm installation.
$exe = Join-Path (Split-Path (Get-Command opencode).Source) 'node_modules/@opencode/cli/node_modules/@opencode/cli-windows-x64/bin/opencode.exe'
python -B spikes/opencode/probe.py --real-metadata $exe
```

The decision agenda SHA-256 is `bb4a40e67ca8bec63eea8ba79a10f0358792b88408dc2505c2f2f7c683e72cb9` for the current bytes of [feasibility.md](feasibility.md). The agenda incorporates the owner's first-version TUI request, the newly supplied legacy source and the configured OpenCode installation. The revised cards await ratification. The legacy inspection was static and no legacy tests or configured model calls ran.

## Next executable work

The root [task01.md](../task01.md) contains the Phase 0 audit, test plan, tracker and phase exit gate.

Record the owner's S0-M0 response for B0-03 (selective reuse), B0-04 (Python 3.12, SQLite and a first-version Textual TUI) and B0-05 (offline for K-01). On approval, implement **K-01** in the ratified source and test layout, proposed as `src/devos/` and `tests/`. Add a Textual shell, offline configuration and `doctor --json`. Smoke-test opening the TUI, help and doctor with an unavailable live configuration. Assert both entry points launch no provider and print no secret values. This starts the AC-07/AC-10/AC-15 evidence path.

Separately, identify an available Linux sandbox target under B0-02 and review the noninteractive V2 CLI proposal under B0-01. Once approved, validate isolation and teardown using local trusted fixtures before seeking authorization for one configured provider/model and its budget. Sandbox capabilities, native child denial, pinned CLI conformance, real usage and provider budget remain open. Keep K-04 and live dispatch gated on that evidence. B0-06 can be decided before work depends on review policy and the demo workload.

| Next packages | Dependencies and acceptance evidence | Proposed writable scope |
|---|---|---|
| K-02 → K-03 → K-05 | K-01. SQLite restart, duplicate events and transactions; fake lifecycle; slot cap, cancellation and unknown usage (AC-02/07/10/14). | Controller source and tests. |
| K-04 | K-03, M0. Pinned adapter conformance in a verified sandbox (D-01/02, AC-07). | Adapter and isolated fixture tests. |
| M-01–05 → C-01/02 | K-02/K-05 and K-04 for native delivery. Meeting expiry, digest and recovery, then fresh context delivery (D-03/04). | Meeting, memory and context modules and tests. |
| P-01–03 → W-01/02 → V-01/02 → I-01/02 | Approved contracts and verified executor. Exercise conflicts, scope capture, protected tests, review independence and recovery (D-05/06). | Scheduler, workspace, verification and integration modules and tests. |
| Skills → two-iteration demo → release evidence | Working integration, pinned native skill and second standup (D-07–09). Publish the complete D-01–09 and AC-01–19 matrix per PHASES. | Skill fixtures, demo application fixture and evidence docs. |
