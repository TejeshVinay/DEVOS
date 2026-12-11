# TUI: iterative run workspace

## Goal
Implement the supplied persistent chrome, agent navigation, contextual activity cards, composer, history and workflow gate using real controller state.

## Scope
Direct Build for one developer; expose Full Cycle as unavailable. No simulated meetings, skills, artifacts or multi-worker execution.

## Assumptions
Python/Textual remain the stack. OpenCode model and execution policy remain controller-owned. Publication means updating devos-reviewed.

## Relevant files / file-by-file audit
- Existing devos/tui/app.py: DevOSApp.dispatch_direct generates an invalid wildcard contract; worker bar is static; polling always scrolls to bottom; journal text hides most payload details; stop acknowledgement is premature for STOPPING.
- Existing devos/tui/prompt.py: parse_prompt handles commands and reference mentions; preserve this parsing.
- Existing devos/controller.py: plan_run persists reconnaissance; launch_assignment validates contracts and starts the controller; accept_task and answer_permission own mutations. Add read-only history projection here.
- Existing devos/readmodel.py: build_snapshot reports D2/D3 idle despite execution being unavailable; correct availability.
- New devos/tui/components.py: reusable composer and scoped assignment, history, context and command dialogs.
- Existing tests/test_controller.py and tests/test_permissions.py reference removed widgets; update integration checks with the actual replacement components.
- New tests/test_tui_workspace.py: navigation, draft preservation, workflow gating, history and scroll behavior.

## Backend dataflow
Composer -> ControllerAPI.plan_run -> persisted project_run + reconnaissance journal -> operator workflow/scope confirmation -> validated assignment -> existing OpenCode controller -> journal/permissions/candidate -> TUI -> exact candidate review -> devos-reviewed. TUI never accesses the database or process APIs directly.

## Database impact
Reuse project_run, local_task and journal. History derives task association from contract.run and state from task state. No speculative schema migration.

## Neo4j impact
None; no Neo4j integration exists in this execution path.

## Frontend impact
Persistent navigation and composer, contextual inline gates, scoped dispatch dialog, history viewer, command suggestions, available/unavailable worker states and preserved reading position.

## API endpoints involved
No new HTTP endpoints. Use ControllerAPI methods and existing OpenCode transport.

## Implementation plan
1. Add controller history projection and accurate unavailable worker states; verify empty and persisted history.
2. Add reusable input/dialog components and style shell; verify keyboard, narrow layout and input retention.
3. Wire reconnaissance/triage to scoped assignment; verify invalid scope never launches and full cycle never dispatches.
4. Add worker/history navigation, commands, accurate stop feedback and non-disruptive stream refresh; verify permissions/review still use controller.
5. Run regression tests and inspect rendered screenshots; record limitations honestly.

## Test plan
T1: controller/unit validation. T2: SQLite persistence and history. T3: controller-boundary tests (no frontend database/process imports). T4: Textual integration tests. T5: rendered layout inspection. Live model execution is not required for UI changes; use explicit fixtures, not production sessions.

## Logging / debugging notes
Reuse typed journal; show observed tool metadata and state. Preserve controller errors and pending drafts. Do not display fabricated tests, tokens or stop confirmations.

## Tracker table
| # | Step | Code | T1 | T2 | T3 | T4 | T5 | Done |
|---|---|---|---|---|---|---|---|---|
| 1 | History and availability | [x] | [x] | [x] | [x] | [x] | [x] | [x] |
| 2 | Components and shell | [x] | [x] | N/A | [x] | [x] | [x] | [x] |
| 3 | Workflow and assignment | [x] | [x] | [x] | [x] | [x] | [x] | [x] |
| 4 | Commands and activity | [x] | [x] | [x] | [x] | [x] | [x] | [x] |
| 5 | Regression and visual review | [x] | [x] | [x] | [x] | [x] | [x] | [x] |

## Open questions / risks
Meetings, generated artifacts, skills and multi-developer integration remain backend work. Full Cycle must explain its unavailable state. Repository is a source folder without Git metadata; preserve a local source backup before edits. Historical runs predating project_run are labeled legacy tasks, not invented runs.


## Implementation evidence
- Full regression suite: 37 tests passed on 2026-12-06. After the final dialog sizing adjustment, all 5 workspace integration tests passed again.
- Microsoft terminal test harness completed nine screenshots: project setup, workspace, command center, history, assignment, workflow gate, permissions, review and diff. Rendered screenshots were inspected, and clipping of review/task controls was fixed.
- New history projection associates real tasks through contract.run, records workflow choices in the journal and restores pending workflow selection after restart. Old databases remain readable.
- Preserved backend-only ownership of execution, Git acceptance and permissions. No model execution was started for visual validation.
- Added TUI_GUIDE.md with launch instructions, commands, controls and remaining backend limitations.
- N/A in the component-only persistence cell means those UI components do not own database storage; persistence is covered by steps 1 and 3.
- Evidence directory: C:/Users/tejes/Documents/Codex/2026-12-03/now-start-implementing-the-task-files/devos-workspace-tui.
