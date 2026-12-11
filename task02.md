# Qualify a live OpenCode worker

## Goal
Run a task in a real OpenCode session with a bounded provider configuration, verify the exact candidate in a separate environment and reconcile the integrated commit after restart.

## Scope and assumptions
Use the owner's chosen worker, model and approved spending policy. The existing Windows binary pin does not identify a Linux executable. The Docker preflight is one worker option. Its success alone cannot authorize live dispatch.

## Relevant files and function audit
Existing devos/worker_probe.py probe validates immutable image and executable identifiers, requests a restricted provider-free container, observes the binary and confirms removal. devos/__main__.py exposes worker-probe and doctor. spikes/opencode/probe.py records offline metadata. devos/store.py currently allocates fake sessions in reserve. devos/delivery.py step and verify are scripted exercises with in-process checks against trusted fixture data. devos/tui.py renders persisted events. tests/test_delivery.py covers Git scope and recovery. These modules require live-specific lifecycle, candidate transport and evidence handling before use with an untrusted worker.

## Backend dataflow
Reserve identity and budget, start isolated worker, bind actual session ID to attempt, send approved task, persist sanitized activity, capture candidate externally, verify separately, publish and reconcile. Workspaces and provider gateway remain outside the TUI process.

## Database impact
Extend attempt and event storage for native session IDs, redacted events with source identity, confirmed cleanup, usage state, verification receipts and recovery. The present offline-only project mode must not silently admit live workers.

## Neo4j impact
None. SQLite remains controller storage.

## Frontend impact
Show native session ID, most recent public activity, gaps, permission requests, scope decisions and verified delivery evidence.

## API endpoints involved
Transport remains to be proven on the pinned Linux build. Resolve prompt, resume, stream and cancel operations directly against its CLI or schema.

## Implementation and test plan
1. Verify the provider-free worker image and sandbox, including independent worker filesystems, egress and cleanup.
2. Confirm approved model routing and bounded credentials. Open two real sessions. Prompt one twice and verify the observed session ID and context.
3. Collect native public events and usage. Disconnect, resume and show any unrecoverable interval. Cancel during a tool action and confirm all descendants stopped.
4. Exercise one task, externally capture its exact diff, run protected checks separately and publish using the expected base. Restart and check the TUI.
5. Exercise a real two-developer shared contract change through approved decision, fresh context and passing integration.

## Logging and debugging
Log tool versions, environment IDs, redacted events and candidate hashes. Keep provider credentials and private model history out of the evidence.

## Tracker
T1 worker, T2 storage/restart, T3 native transport, T4 TUI, T5 end-to-end.
| # | Step | Code | T1 | T2 | T3 | T4 | T5 | Done |
|---|---|---|---|---|---|---|---|---|
|1|Worker conformance (offline preflight command exists)|[ ]|[ ]|–|–|–|[ ]|[ ]|
|2|Model and sessions|[ ]|[ ]|[ ]|[ ]|–|[ ]|[ ]|
|3|Activity and stop|[ ]|[ ]|[ ]|[ ]|[ ]|[ ]|[ ]|
|4|Protected one-developer delivery|[ ]|[ ]|[ ]|[ ]|[ ]|[ ]|[ ]|
|5|Two-developer recovery|[ ]|[ ]|[ ]|[ ]|[ ]|[ ]|[ ]|

## Open questions and risks
A suitable worker, Linux binary pin, approved model and provider budget remain outstanding. On the development Windows host worker-probe currently exits 1 because Docker is unavailable. A remote worker can be used after its access and configuration are supplied.
