# Deliver an observable assignment through Git integration

## Goal and scope
Implement a repeatable offline acceptance workload alongside the existing controller. Demonstrate a real Git base, private clone, submitted diff, controller-owned check, atomic branch update and restart. Live OpenCode conformance remains separately gated.

## Assumptions
The owner approved the one-developer milestone and two-developer conflict follow-up. Use a synthetic issue record and a display template. Fixture actions and approvals must be visibly synthetic.

## Relevant files and function audit
Existing devos/store.py owns database, start, transition and status. Its event rows only describe fake worker lifecycle. devos/__main__.py dispatches commands. devos/tui.py Dashboard.action_reload shows attempt state. tests/test_controller.py covers lifecycle, restart and Textual. spikes/opencode/probe.py exercises JSONL and isolated synthetic workspaces. docs/feasibility.md records live gates. Create devos/delivery.py and tests/test_delivery.py for staged delivery. Legacy merge logic has no authority over this controller.

## Backend dataflow
A CLI demo command reserves existing developer identities, persists stages, captures Git objects and checks the exact candidate. The TUI and status command read persisted evidence. Only the controller updates the fixture integration ref.

## Database, Neo4j, frontend and API impact
Add SQLite delivery state and ordered evidence. Preserve old databases. No Neo4j, PostgreSQL, queue or HTTP endpoints. Refresh the Textual view automatically and display historical evidence.

## Implementation plan and tests
1. Journal fixture assignments and revisions with private checkouts. Verify persistence and branch separation.
2. Capture candidate and enforce write scope and protected acceptance against Git blobs. Check bad input and actual published SHA.
3. Stage a conflicting frontend assignment, reject its stale revision, then reassign and validate rendered output on integrated data.
4. Surface ordered evidence in CLI and TUI and verify recovery after publication before SQLite commit.
5. Run live worker conformance after sandbox, model and spending authorization exist.

## Logging and debugging
Record developer, session, task, base, candidate, file list, check result and published commit. Run demo-step repeatedly to inspect intermediate states.

## Tracker
T1 controller, T2 persistence, T3 Git/check, T4 interface, T5 end-to-end. Dash indicates outside that step.
| # | Step | Code | T1 | T2 | T3 | T4 | T5 | Done |
|---|---|---|---|---|---|---|---|---|
|1|Assignments|[x]|[x]|[x]|–|–|[x]|[x]|
|2|Verification and integration|[x]|[x]|[x]|[x]|–|[x]|[x]|
|3|Conflict and recovery|[x]|[x]|[x]|[x]|–|[x]|[x]|
|4|Observability|[x]|–|[x]|–|[x]|[x]|[x]|
|5|Live conformance|[ ]|[ ]|[ ]|[ ]|[ ]|[ ]|[ ]|

## Open questions and risks
Which verified worker, model and provider budget can be used? Native cancellation, descendant teardown, event replay coverage, scoped provider access and live usage remain unknown. Fixture blob checks execute no project code and cannot qualify a live verifier.
