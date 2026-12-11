# Local Windows OpenCode experiment

## Goal and scope
Use a manually approved Markdown contract and one real D1 session. Constrain model selection to opencode/deepseek-v4.1-flash-free. Run in a disposable private clone with human review.

## Existing files and audit
devos/store.py owns SQLite and offline lifecycle. devos/delivery.py handles scripted workflows and Git commands. devos/__main__.py dispatches commands. Dashboard.action_reload in devos/tui.py reads persisted evidence. The existing Linux worker probe remains a separate isolation milestone. Create devos/local_run.py and regression tests.

## Dataflow, database, UI and API
CLI reads approved contract, records digest and base, creates private clone and invokes the pinned native OpenCode executable. Record public activity and session identity in local SQLite tables. Capture and inspect the resulting Git tree, run approved checks, then expose candidate and diff for review in the TUI. Accept into a dedicated review ref with expected base. Native CLI JSON is the transport. No HTTP endpoint, PostgreSQL or Neo4j dependency.

## Assumptions and risks
Trusted disposable input repository only. Windows runs under the user's identity. Host isolation and arbitrary project configuration are outside this experiment. A stopped controller may leave a native session requiring operator inspection.

## Implementation and verification
| # | Step | Code | T1 | T2 | T3 | T4 | T5 | Done |
|---|---|---|---|---|---|---|---|---|
|1|Parse manual task, check dependencies, reserve clone|[x]|[x]|[x]|–|–|–|[x]|
|2|Run exact model, persist public events and resume|[x]|[x]|[x]|[x]|–|[x]|[x]|
|3|Check actual changes, bind review to candidate, display evidence|[x]|[x]|[x]|–|[x]|[x]|[x]|

## Test plan and debugging
T1 automated checks, T2 persistence, T3 live CLI, T4 TUI, T5 end-to-end. Exercise new files, disallowed changes, missing dependencies, first prompt and same-session follow-up. Inspect persisted events, CLI exit, check exits, exact diff and accepted ref. Never log private reasoning.
  
## Result
Two real turns used the exact configured model and session ses_dba4861b6ffehvVk76Oh4VOvoN. The revised candidate is f55c3cae9cd866f390d2371897c2d89941ca47a9. The initial candidate was rejected when submitted for approval after revision. The current live patch awaits the owner. A disposable automated TUI test verified publication after explicit acceptance.
