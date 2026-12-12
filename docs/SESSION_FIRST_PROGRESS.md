# Execution ledger — session-first TUI plan

Plan: `C:/Users/tejes/.opencode/plan/devos-session-first-tui-implementation.md`

Implementation branch: `feature/session-first`; baseline `72755ac`. User authorized initialization and commits in this root checkout. No remote or publication requested.

## Rulings and interface checks

- P1 → P2: progress remains a run-scoped projection via ControllerAPI, with no direct TUI database access.
- P3 → P4: roster holds global inference capacity; a native session binding and its admission journal must not create a second independent capacity system.
- P5 → P7: base SHA, workspace identity and context digest must be pinned together; a worktree is not a security sandbox.
- P6 → P7: public meeting contributions can inform discussion; only ratified decisions can inform binding task instructions.
- P8 → P9: task submission is not acceptance. Existing serial execution remains until parallel isolation/admission gates are verified.
- Ruling: work in the root feature branch, as explicitly requested by the operator; do not move or discard unfinished edits.
- Ruling: native TUI hosting and live multi-session runtime remain capability gates. Build offline components and Textual improvements without asserting live authorization or equivalence.

## Observed baseline and partial work

- Initial existing suite: 52 tests OK before new slices.
- P0: pinned reference review created. Repo initialized and source committed.
- P1: two run-progress tests passed in the preceding execution; reverify before commit.
- Interrupted workers left roster, memory and worktree modules and tests. Roster: 4 tests OK on resumption. Context suite: missing `devos.context`, not a completed implementation. Worktrees: 3 pass; tampering test cannot truncate Windows hidden `.git` file. Preserve guard and correct the test setup, not permissions in production.

## Phase status

- [ ] P0 full capability baseline (reference review available)
- [ ] P1 truthful progress (partial)
- [ ] P2 TUI host / identity-strip interaction
- [ ] P3 roster and controller supervision (offline store partial)
- [ ] P4 durable executor / native adapter
- [ ] P5 isolated worktree bindings (offline provisioning partial)
- [ ] P6 native meetings / structured questions
- [ ] P7 memory / context (partial)
- [ ] P8 parallel scheduler / admission
- [ ] P9 verified integration
- [ ] P10 Scrum lifecycle / pilot

No phase is complete solely because its standalone fixtures pass. Record connected behavior and live gates separately.

## Implemented slices on resumption

- P1: `ControllerAPI.progress(run)` and `/progress` compute selected-run scope and accepted counts. Pending candidates are not accepted, and submission no longer renders as publication success.
- P2: Textual footer has three inspectable developer tabs and a bench add action; each draft/caret is restored independently and persists across reopen. New tabs explicitly say no live session exists. Draft-store contention preserves the in-memory draft instead of crashing the composer. Native-host parity is not established; keep Textual for this increment.
- P3: offline owner DB atomically enforces three slots globally across projects, one per identity, idempotent reservation IDs and fenced results. Scope reservations use the same transaction/slots. Controller has bench metadata and terminal preferences; private drafts are excluded from snapshot exports.
- P4: prompt-admission ledger persists sending/admitted/unknown/stopped, rejects changed payloads under reused IDs, and never auto-replays an ambiguous POST. `OpenCodeSession` wraps the existing pinned HTTP contract with binding checks and new-message accounting. It does not provision or sandbox native sessions.
- P5: isolated private clones with a session worktree, immutable workspace identity and guarded resume/cleanup. Offline tests preserve dirty work. This module is not wired into the legacy live D1 preparation path, and it does not enforce OS containment.
- P6: `SessionMeetingAdapter` accepts already-supervised native session transports, shares the roster pool and assigns drafting to a participant rather than a fourth caller. Meeting context has durable run/ordinal IDs. Structured question options, free-text answers and idempotent human replies work in the existing engine/TUI. Unconfigured Full Cycle now fails closed; it does not read direct-provider credentials or silently use the legacy HTTP adapter. Do not call it live native-session enabled.
- P7: append-only public memory, approved transitive dependencies, deterministic purpose-specific packs, replay and stale-input rejection. Approved artifact → task context and readable task projection are connected through ControllerAPI. `/memory` exports approved memory; `/why` shows the latest run's task/approval/base links. Cross-run automatic decision impact handling remains unfinished.
- P8: `reserve_task` checks current pinned context/evidence plan, rejects unresolved implementation dependencies, and atomically defers overlapping resources through the roster owner. It does not launch workers; live parallel dispatch remains disabled.
- P9: a separate controller-side integration queue builds a combined commit, requires exact-SHA/environment criterion evidence and exact approval, then CAS-publishes. A combined fixture failure blocks publication. Existing live D1 acceptance is unchanged; peer-review admission and production queue wiring remain unfinished.
- P10: controller-backed stories, bounded sprint planning, optimistic revisions, active-sprint exclusion, review/carryover and proposed retrospective actions. `/backlog` and `/sprints` inspect these records. The offline two-cycle pilot links meeting/worktree/context/sprint components and deliberately records no accepted coding work.

## Rulings made during implementation

- Ruling: the local TUI uses a sibling `.roster.sqlite` for offline metadata unless a shared owner DB is explicitly supplied. This prevents fixtures or browsing from mutating a user's global runtime state. A live multi-project service must supply one shared owner path before dispatch; local defaults alone do not enforce a cross-project live limit.
- Ruling (revised during safety review): retain legacy live D1 but disable the implicit meeting HTTP-provider fallback. Full Cycle without a configured native adapter reports `NATIVE_MEETING_UNAVAILABLE` before any provider access. Cost: legacy automatic meetings cannot run until supervised native sessions are configured; this is preferable to silently invoking a separate model provider against the requested architecture.
- Ruling: native-session API responses are validated using an injected contract fixture; no paid call or live process is justified by those tests. Cost: message schema and timeout behavior still require pinned-runtime conformance evidence.
- Ruling: scope reservation defers any unresolved implementation dependency rather than guessing that a stable interface implies the predecessor was delivered. Cost: less parallelism until integration outcomes are connected to the readiness engine.
- Ruling: a Windows Git `.git` file's hidden attribute prevented test truncation. The tampering fixture now replaces that disposable file before validation. Production workspace permissions were not relaxed.

## Remaining blocking work

Authenticated single-owner daemon and IPC; durable runtime provisioning/recovery; verified read-only/worker/test sandbox; native host/composer ownership probe; native meeting adapter selection and roster/quorum conversion; approved native skills; cross-run context invalidation at live submission; dependency-complete parallel dispatch; independent review and integration queue wiring; cadence and full sprint-scope editing; authorized live two-sprint application pilot. Do not mark P0–P10 complete from the primitives above.

## Whole-change review and fix pass

One fresh read-only reviewer inspected the implementation. Important findings were handled in one test-driven fix pass:

- Async dispatch: originating tab and submitted draft version are captured before background launch. Delayed success/failure can only clear/restore that unchanged draft, not the selected tab or a newer edit. Regression exercises tab switching and a locked preferences DB.
- Native retries: logical cursor and failed-attempt ordinal are distinct. Malformed output gets an explicitly authorized new attempt; synthesis's bounded repair works. Unknown admission is still not resent.
- Native result durability: exact result is recorded before stopping admission/releasing its slot. A recovered expired meeting lease reuses the paid intent/cap and can apply the stored reply without a second native call. Connected pilot injects a crash before meeting apply and tests recovery.
- Native watermark: restart without a persisted cursor refuses collection. With a cursor, previous assistant messages cannot be billed or attributed as the new turn. Binding identity is checked on reload.
- Source freshness: changing an approved task check or aborting its source meeting revokes compiled task memory in the same transaction. Reservation sees stale input even before a second compilation. Cross-run automated invalidation is still not delivered.
- Decision context: task packs now carry ratified meeting decisions and relevant interfaces as mandatory input, rather than reducing every architectural constraint to a link.
- Sprint acceptance: arbitrary historical task IDs no longer suffice. Every frozen story criterion needs matching controller verification for story revision, sprint/run, exact candidate and environment, plus finalized publication evidence.
- Hermetic fixtures: default skill selection no longer reads `~/.devos/skills`. A trusted caller must explicitly inject its validated selector; native skill governance remains unfinished.
- Integration recovery: an injected crash after Git ref update leaves a recoverable publishing record; replay finalizes without another merge. Environment/repository changes invalidate publication authority.

Ruling: the reviewer saw the old HTTP fallback during its read; this was independently removed in the same implementation pass. The actual default is now fail-closed native-session configuration, with a regression test asserting no direct-provider lookup occurs.

Deferred scope, not hidden completion: no live daemon, transport provisioning, native skill registry or sandbox gate is claimed complete. There were no separately graded minor review findings.

Final verification: `python -B -m unittest discover -s tests -q` → **98 tests OK**, 52.652 seconds; `python -B -m unittest discover -s spikes/opencode -q` → **6 tests OK**, 1.810 seconds. Invoked using the existing `.venv` interpreter. No test result is being used to enable a live feature gate.

## Next increment — persistent controller, then session bindings

Baseline: `467ebc2`. Continue in the user-authorized root feature branch.

- [x] Write/run failing IPC tests before implementation.
- [x] Implement authenticated local JSON service with Windows local-only named pipes, current-user DPAPI key protection, private-state DACL checks, exclusive state/owner-database locks, bounded requests, allowlisted methods and durable command receipts.
- [x] Verify real pipe connections, invalid authentication, project/method boundaries, client reconnect, process lifetime, restart receipt reuse, unknown command outcomes, confirmed rejection retry and private-state rejection. No model requests were made.
- [x] Connect opt-in TUI proxy and explicit CLI serve/stop commands. Verify private drafts and bench edits survive TUI close/reopen while the service stays alive.
- [x] Add durable approved-context/worktree bindings. Preparing a binding does not consume inference. Reservation revalidates context, uses shared scoped slots, and records stop/fence state atomically with capacity. Unconfirmed stop retains capacity and dirty worktrees are preserved.
- [ ] Complete live backend provisioning/resume, process-group monitoring and sandbox capabilities.
- [ ] Complete later work items against real native sessions after the live safety gate.

Ruling: use local-only named pipes on Windows (Unix sockets on other hosts) and authenticated JSON rather than TCP or pickle — avoids a network listener and unsafe deserialization — cost: CPython pipe/platform capability remains part of supported-host verification.

Ruling: controller mutation recovery is fail-closed across the command and project stores. A lost response can reuse a finished receipt; a process crash during a mutation remains UNKNOWN rather than guessing or reissuing it — cost: interrupted non-transactional commands need explicit reconciliation.

Ruling: keep native assignment launch unavailable through the new proxy until a verified isolated backend exists — prevents the persistent controller from accidentally making the non-isolated legacy runner an unattended service — cost: remote TUI currently operates metadata/approval workflows, not live coding launches.

**Observed blocker:** Docker CLI is absent. WSL is present only as a launcher and reports WSL is not installed (`wsl --list --quiet`, exit 1). Installing/configuring a system runtime or a worker image requires operator approval. No installation or host-policy change was attempted. See `docs/CONTROLLER_GUIDE.md`.

### Controller increment review / regression pass

One fresh reviewer found receipt, intent, parser, storage, transition and UI-disconnect issues. They were reproduced and corrected in one fix pass:

- A mutation result that cannot be serialized or durably receipted becomes COMMAND_UNCONFIRMED; the original pending ID is retained and cannot trigger a second effect.
- Pending-intent deletion matches both fingerprint and command ID, so a delayed completion cannot delete a newer matching intent.
- Deep unauthenticated JSON and disconnected peers are contained at the connection boundary; the service remains available.
- Both the authoritative owner database's parent directory and any existing owner database/sidecar files are validated for private ownership/access before opening. Endpoint credentials alone are not treated as protection for writable state.
- Final binding transitions compare expected stored state and current lease ownership inside the shared owner transaction. Reconciliation/reservation cannot overwrite a concurrent stop or reservation.
- Remote controller loss preserves the current in-memory terminal draft while marking persistence unavailable; typing, switching tabs and closing the TUI do not turn that failure into an application crash.

Tests include actual local Windows IPC/DPAPI and disposable ACL fixtures, plus controlled fault/race injection. No native model, container, Linux distribution or host installation was started. The Unix-socket branch is not validated on this Windows host. No separate minor findings were reported.

Post-review verification: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -q` → **120 tests OK**, 79.253 seconds. `.\.venv\Scripts\python.exe -B -m unittest discover -s spikes/opencode -q` → **6 tests OK**, 1.175 seconds. `devos serve --help` confirms the documented CLI arguments. Native launch remains blocked by the missing approved sandbox runtime/image and live authorization, not enabled by these tests.

Ruling: require private ownership/access for the owner registry and existing sidecars as well as the endpoint state; reject broad permissions rather than automatically rewriting them — keeps capacity/fence authority outside other users' reach — cost: existing shared registry paths need a reviewed move or permission correction before service startup.

## Remote TUI UNKNOWN_PROJECT regression

- [x] Trace the supplied crash to unhandled `dashboard_state()` failure in `/project`.
- [ ] Reproduce via disposable real IPC/TUI and Windows case-variant paths before fixes.
- [ ] Contain project setup errors, preserve remote error codes and explain allowlist mismatches.
- [ ] Verify focused and full offline suites; update restart instructions and commit locally.

Scope: keep the explicit allowlist, durable receipt identity, private storage checks and live-launch gates. Do not inspect/delete operator runtime state or register/switch a database automatically.

## Hybrid external-API meeting-team M1

Owner changed the architecture: a dedicated external-API orchestrator and API meeting participants perform discussions/planning; native OpenCode sessions begin after task contracts in later milestones. Future coding uses the owner's chosen non-isolated Windows mode; Docker/WSL are not prerequisites. Earlier native-meeting-only rules are historical.

Project crash fix: `0f40f18`, 124 application tests OK in 86.993s. New default onboarding/API meeting UI preserves explicit `--db` legacy launches. Standard-library Council-inspired contracts avoid unresolved copying rights and extra dependencies. API calls are serialized conservatively rather than silently enabling four concurrent model invocations. Editor process launch is controller-owned.

One fresh review's six important findings were reproduced and corrected: artifact-edit resume; approved-file rehashing; uncertain-call Continue bypass; JSON/YAML credential attachment rejection; rejected-review revision; capacity rollback. Offline named-pipe/TUI acceptance uses scripted responses and is not live evidence.

Live greeting attempt: ten submissions, nine validated replies, 24,759 observed completed-call total tokens, stopped at D2 reconsideration with one uncertain send. No replay, synthetic human answer, automatic approval, native worker, clone or push. Live artifact acceptance remains incomplete. Final fresh regression results are recorded separately.

Post-review verification: full application suite **147 tests OK, 66.282s, exit 0**; offline feasibility **6 tests OK, 1.197s, exit 0**. The earlier 139-test run failed the TUI boundary test because editor process launch lived in the view; it was moved behind the controller API, and the final full run passes. No claim of complete live M1 acceptance is made.
