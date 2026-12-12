# Session-first implementation evidence (offline)

## Hybrid external-API meeting-team increment

The new default TUI uses an API-backed orchestrator and API meeting participants. A real-controller/headless-TUI fixture verifies project intake, public discussion, human question/answer/resume, artifact listing and separate approval state using scripted responses. Coding remains a later milestone.

An opt-in real OpenRouter greeting meeting submitted ten calls; nine returned validated contributions reporting 24,759 total tokens across completed calls. The tenth outcome was uncertain at D2 reconsideration; it was not replayed and no artifacts were generated. Live artifact acceptance is **UNKNOWN/incomplete**. These observations do not establish total spend, successful synthesis or live coding/integration. The older offline-only statements below describe previous increments.

This report covers the feature branch, not a production release. All native-looking replies in `test_cycle_pilot.py` are explicitly scripted fixtures. No live model call, sandbox escape probe, production operation or package installation was performed for this increment.

## Runtime inventory

The installed executable reports `opencode v2.1.4`; SHA-256: `B12B0613E9B4A491E5B12D90A5E9BBAE6D261FE9688C82BF73125A036963D399`. Version/hash inspection is not an execution/isolation test. The native TUI plugin and installed message schema still need a bounded capability probe. The production renderer in this increment remains Textual.

## Reproduce

From repository root with the existing environment:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_cycle_pilot.py -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_integration.py -v
```

Tests use disposable source repositories, worktrees and databases. Fixture verification inspects file contents with trusted Python code; it does not execute generated code on the host. Test output is evidence only for the named offline behavior.

Latest post-review full suite, including the persistent controller increment: **120 tests, 79.253 seconds, OK**. Separate offline feasibility suite: **6 tests, 1.175 seconds, OK**. Asyncio/Textual slow-task diagnostics remain visible in verbose output; no provider calls were made by the fixture suite.

| Gate | Offline evidence | Live status |
|---|---|---|
| D-01 executor | Binding mismatch prevents POST; only newly observed assistant text/usage returned; ambiguous admission is not resent | UNKNOWN: adapter conformance beyond existing D1 |
| D-02 identities | Concurrent pool race across two projects; one identity cannot hold two purposes; uncertain stop retains its slot | UNKNOWN: native pool supervision not enabled |
| D-03 meetings | Scripted per-session transports run proposal/challenge/approval/drafting through existing persisted meeting engine; inline question choices and custom answers | UNKNOWN: genuine multi-session deliberation not run |
| D-04 context | Approved artifacts compile to exact replayable task input; stale transitive consumers rejected; private histories/drafts not exported | UNKNOWN: fresh native coding session not run |
| D-05 parallel work | Disjoint resource reservations succeed; overlapping tasks defer without consuming a slot; session worktrees are distinct | NOT IMPLEMENTED: live parallel dispatch |
| D-06 verification | Independently compatible fixture branches fail together; reviewed ref is unchanged; stale environment evidence cannot publish | UNKNOWN: protected verifier and sandbox not proved live |
| D-07 next cycle | Offline two-cycle fixture preserves carryover and a retrospective proposal | NOT IMPLEMENTED: live changed-requirement delivery |
| D-08 observability | Run-specific acceptance counts; reconnect restores drafts; draft DB contention does not lose the in-memory text; unknown usage remains unknown | Partial: no live multi-session event/usage stream |
| D-09 skills | No implicit private-home skill reads; explicit trusted skill selector supported | NOT IMPLEMENTED: curated native skill selection/validation |

## What an operator can use now

Launch the existing `devos.cmd tui`. Developer tabs sit below the composer. `[+]` adds a dormant identity, not a paid session. D2/D3 and new tabs are inspectable but explicitly have no native execution binding; the live execution backend is still D1. Drafts belong to individual tabs. `/progress` reports the latest run (or accepts an explicit run ID); `/why TASK-001` inspects a verified plan; `/memory`, `/backlog` and `/sprints` expose the new controller projections. Story/sprint mutation APIs are available through ControllerAPI but are not yet a complete terminal authoring flow.

**Important:** Full Cycle without a configured adapter now reports `NATIVE_MEETING_UNAVAILABLE`; the automatic direct-provider fallback is disabled. `SessionMeetingAdapter` is available for supervised transports and the offline pilot; it is not automatically configured against a live server. This limitation is not hidden by the new tabs. The old HTTP adapter remains for historical compatibility/tests, not implicit execution.

## Operational limits

Worktrees are not a sandbox. Private Git data alone does not prevent sibling/host access. Do not enable unattended or parallel live work before OS containment, child-process stop and budget mode are verified. The current local roster metadata file is not the future global live supervisor. Unknown admission or stop must be reconciled, never automatically freed/retried. Integration's injected checker must be controller-trusted; never turn arbitrary candidate text into a host command.

The original serial runner remains usable; no existing database history was rewritten and no legacy active-task constraint was removed. New memory/agile records are additive. Back up project state before live migration; retaining an older application with new table history is not a substitute for a tested downgrade procedure.

## Recovery and review regressions

The added tests cover a reply recorded before a simulated crash but not yet applied to its meeting, malformed native reply repair, persisted native message watermarks, asynchronous dispatch after switching tabs, same-transaction context revocation after a check change/meeting abort, story criterion attribution, and a Git publication completed before SQLite finalization. One fresh reviewer supplied the important cases; each fix was checked with focused tests before the full suite. These checks do not replace native-process crash/containment probes.

## Persistent controller increment

`docs/CONTROLLER_GUIDE.md` describes the opt-in controller process and remote terminal. Added real Windows named-pipe/DPAPI tests show the service outliving client disconnect, durable receipt reuse across restart, private-state/owner-store access checks, and safe malformed-peer handling. Session bindings now connect approved task contexts to independent worktrees, with conditional/fenced reservation and stop transitions. A second fresh increment review supplied fault/race regressions; all are included in the 120-test run above.

Live native workers are still not provisioned. Docker CLI was not found, and WSL reports it is not installed. No automatic installation or unisolated substitute was attempted. An operator-approved isolation backend and pinned worker image/binary are required for the next live gate.
