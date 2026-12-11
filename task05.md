# Task 05 — Prove one live OpenCode permission decision from the DevOS TUI

## Goal
Determine whether D1 can pause on an actual native tool request, receive Allow once or Deny from the operator, and continue the same session. Reopening the TUI while D1 waits must recover the outstanding decision. Finish with a transport recommendation supported by observations on the installed Windows binary.

## Scope
Expand task04.md step 4 only. One developer, one disposable Git project, one in-scope file edit per trial. Test allow, deny, and reconnect separately. A negative result is a useful outcome. Schedule meetings, artifact generation, parallel developers and terminal embedding after review of these results.

## Assumptions
Use the Windows v2.1.4 pin and only opencode/deepseek-v4.1-flash-free, including maintenance agents. Keep the CLI run available for earlier assignments. The operator starts each real trial and chooses the answer. Local Windows execution uses the operator's account. A native tool approval is limited to its request and the existing approved task.

## Relevant files
All source and test paths below already exist. task05.md is the only new file for this planning pass. No new source filename or server route is assumed.
- devos/__main__.py, devos/local_run.py, devos/store.py and devos/tui.py cover dispatch, native process management, SQLite state and the interface.
- tests/test_local_run.py, tests/test_controller.py and tests/test_delivery.py supply existing regression and Textual test patterns.
- spikes/opencode/probe.py and docs/feasibility.md record fixture and metadata observations. docs/IMPLEMENTATION_STATUS.md records subsequent real Windows CLI evidence. task03.md and task04.md track the preceding increments.

## File-by-file and function-by-function audit
- devos/__main__.py main opens the database, initializes the local schema, and routes local-start to prepare and turn. local-revise reuses turn. Use the explicit assignment entry point for the experiment.
- devos/local_run.py contract validates the input task. prepare reserves the Running task, captures its base, makes a clone and writes the configuration. binary checks the executable hash. policy directly allows approved edits. A genuine request needs one narrow ask rule for the fixture and a matching effective-policy check in turn.
- turn invokes run --standalone with JSON output. stdin and stderr go to DEVNULL. A 180-second timer terminates the process tree. activity checks session identity, logs a short event, and raises when the event type contains permission. turn catches the error and sets Blocked. Adding buttons alone cannot resume this process.
- log commits human-readable events. snapshot exposes history through store.status. capture computes the actual diff, turn checks the candidate and accept requires the reviewed SHA. Preserve these separate checks.
- devos/tui.py Dashboard.compose renders static text in Permissions. action_reload polls SQLite and filters by selected task. apply_review provides a background worker pattern. Keep new permission actions independent of revision and candidate acceptance. The current truncated activity summary cannot serve as the actionable request.
- LocalTests.test_scope_and_identity and test_exact_acceptance_from_dashboard cover identity and human review. ControllerTests.test_tui_reads_cli_state_on_refresh covers persisted UI updates. The Git publication recovery test exercises a different failure boundary than delivering a native permission reply.

## Backend dataflow
Today local-start passes the approved assignment to the CLI in a private clone. JSON stdout flows into activity, local_event, store.status and Dashboard. A permission event ends the turn.
For the experiment, start a controller-owned loopback server, establish session ownership and observe events before prompting. Persist the pending request, project it to the TUI, claim the operator response, send it to the native server and reconcile the outcome. Verify file effects separately. Closing the TUI should leave the controller, server and waiting tool available.

## Database impact
SQLite local_task identifies the task, workspace, native session and candidate. local_event holds ordered free text. Plan structured persistence for the server instance, session ID, native request ID, task, tool, resource, timestamps, choice and delivery state. Make repeated observation idempotent and conditionally claim a pending request in one transaction. Send outside the transaction. If a reply may already have arrived, reconcile before retrying. A vanished request alone does not establish allow or deny.
Keep local_task Running while the permission is pending. Its one_local_turn unique index only reserves Running. Check old databases without permission records. project_brief, offline attempt/event and delivery fixtures require no new semantics. No PostgreSQL, external cache or queue participates.

## Neo4j impact
The inspected path uses SQLite and Git. There are no Neo4j nodes, relationships or queries to change.

## Frontend impact
The Permissions tab should display developer, task, session, tool, exact target and current decision state. Offer Allow once and Deny for a live actionable request. Disable conflicting submissions in flight and stale controls after termination. Reopening the TUI should restore or reconcile pending state. Keep the candidate review action tied to its own SHA.

## API endpoints involved
The current DevOS path invokes a subprocess and has no HTTP permission route. Exact native methods, paths, event names and response schemas are unverified on the pinned build. Inventory server readiness and ownership, session creation, prompt, event subscription, outstanding request lookup, reply, session status and shutdown. Record observed method/path, request and response fields, errors, authentication and schema/version evidence. Record missing operations explicitly before deciding whether to use this transport.

## Implementation plan broken into small steps
1. Inspect the installed server and produce the operation inventory. Verify the executable pin, loopback access and clean teardown before prompting. Stop the transport experiment if no actionable request or correlated reply is possible and record the evidence.
2. Trigger a narrow ask rule for a named fixture file. Verify the tool is waiting, the session and resource match the assignment, and the file is unchanged while pending. Preserve the remaining denials and model pin.
3. Persist and project a structured pending request. Replay a duplicate and reopen SQLite. Verify one visible item, correct ownership and continued developer-slot reservation.
4. Deliver the selected decision. Test both outcomes, stale and wrong-session replies, two simultaneous operators and loss of acknowledgement. Verify at most one effective answer and an explicit unknown outcome when reconciliation cannot establish delivery.
5. Connect both controls to the controller using the background-worker pattern. Close and reopen only the TUI while the tool waits. Verify the same request appears, stale buttons disappear and a new request requires a new choice.
6. Execute the end-to-end trials and record a verdict. Publish redacted evidence, results and limitations for the owner discussion before planning the next feature.

## Test plan
- T1 backend: validate policy scope, identity, stale request rejection, deadline handling and continued slot ownership. Confirm a native permission cannot expand write scope or approve a candidate.
- T2 SQLite: exercise migration/open of an old run, duplicate events, restart, two clients and crashes on both sides of the reply send. Inspect durable states and count replies.
- T3 transport: compare observed payloads to the installed schema. Exercise allow, deny, invalid IDs, loss of connection and expired requests. Distinguish server acknowledgement from observed tool completion.
- T4 Textual: use the existing headless pattern to assert exact action/resource display, selected task, both buttons, disabled stale controls, rehydrated state and independent review behavior.
- T5 end to end: allow an edit and inspect its actual diff. Induce a second permission for the same operation to verify one-time scope. Deny in a fresh trial and confirm the requested edit did not happen. In a third trial close/reopen the TUI while pending, answer and verify the same native session continues. Run the controller and spike regression suites. Report native and synthetic evidence separately.

## Logging and debugging notes
Correlate task, checkout/base, server identity, session, request, redacted action, timestamps, native acknowledgement and resulting file evidence. Distinguish pending, sending, confirmed, expired and unknown. Capture sanitized server errors. Exclude credentials and private reasoning. Invalidate actionable requests when worker termination is confirmed.

## Tracker table
Dashes mark test categories outside that step. The remaining boxes include the operator-driven model trials.
| # | Step | Code | T1 | T2 | T3 | T4 | T5 | Done |
|---|---|---|---|---|---|---|---|---|
| 1 | Inspect transport | [x] | ? | ? | [x] | ? | ? | [x] |
| 2 | Trigger scoped request | [x] | [x] | ? | [x] | ? | ? | [ ] |
| 3 | Persist and reconcile | [x] | [x] | [x] | [ ] | ? | ? | [ ] |
| 4 | Deliver decision | [x] | [x] | [x] | [x] | ? | ? | [ ] |
| 5 | Wire TUI controls | [x] | ? | [x] | ? | [x] | ? | [ ] |
| 6 | Live acceptance and verdict | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |

## Open questions and risks
Can the installed server enumerate outstanding requests on reconnect? Can it distinguish an operator denial from expiry? Which process supervises it while the TUI is closed? How does the 180-second turn deadline interact with a waiting operator? Record actual answers before selecting a production lifecycle or retry policy.

## Implementation evidence and operator trial

Use the existing local-start command with the additional flag --ask-edits. Launch the dashboard in a second terminal with the same absolute database path. If watching a new database before dispatch, dismiss the project setup dialog with Escape. Each trial requires an approved task and a fresh database/base where the named file change can be observed. The foreground local-start process supervises the server even when the dashboard is closed.

The adapter starts the pinned executable on an ephemeral loopback port, reads its generated password privately, and uses HTTP Basic authentication. POST /api/session creates the scoped session. GET /api/session/{sessionID}/permission lists pending native requests. POST /api/session/{sessionID}/permission/{requestID}/reply accepts once or reject. DevOS polls the durable pending list before dispatch and while waiting. POST /api/session/{sessionID}/prompt admits input asynchronously. POST /api/experimental/session/{sessionID}/wait signals idle. GET /api/session/{sessionID} provides outcome. Closing the controller tears down its server on normal exit. A hard crash can leave a worker requiring manual inspection.

Observed on the installed binary: a session-level rule set was necessary to make the controlled edit permission trial ask. The controller supplies and checks that rule set, the workspace and the selected model. Native API-only fixtures produced two distinct requests, accepted once and reject replies, and exercised teardown without a model or file edit. These were synthetic calls to the native permission evaluator. They do not qualify tool resumption or a filesystem effect. The UI tests used scripted transport and SQLite. Fifteen controller tests and six spike tests passed. Full acceptance requires the operator to start a real model turn, choose the answer and check each outcome, including closing and reopening the TUI while pending.

For the allow trial check the candidate diff and file check after responding. For deny check the private checkout as well as the native outcome. The controller can legitimately block a resulting empty patch. For reconnect leave local-start running, quit/reopen the TUI before its 180-second deadline, and answer the same request. Record session, request ID, candidate or absence of edit, and observed outcome. A reply that loses acknowledgement is marked unknown and never resent automatically.
