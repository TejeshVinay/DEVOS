# Start D1 from the DevOS dashboard

## Goal and scope
Allow the operator to enter an assignment, allowed files and optional acceptance checks directly from Textual. Start only after the operator presses Start run. Show progress, permission requests and review in the existing dashboard.

## Audit and dataflow
Dashboard currently saves the project folder and description only. local-start already routes an approved Markdown contract through local_run.contract, prepare and turn. Reuse that CLI as an independent child process so closing the dashboard does not own the live session. Reuse SQLite local_task/local_event/local_permission, the private checkout, the exact configured model and existing candidate approval. No HTTP, Neo4j or PostgreSQL changes.

## Implementation and tests
| Step | Verification | Done |
|---|---|---|
| Project and task form | Show launch folder, validate assignment, scoped paths and optional check argv | [x] |
| Explicit dispatch | Persist numbered contract, invoke local-start --ask-edits on exact DB and project | [x] |
| Operator feedback | Surface launch errors and pending decisions; preserve existing review and restart flows | [x] |

## Limits
One active assignment. Live operator acceptance trials in task05 remain outstanding. Meeting-generated assignments are a later phase.

Validation: 16 controller and TUI tests passed. The new form test exercises invalid scope, contract creation and explicit submission at a mocked dispatch boundary. The Windows launcher resolved DevOS from outside its source directory. An operator-run live task through the new form remains pending.
