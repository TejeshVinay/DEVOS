# Full Cycle MVP

## Goal and scope
Add read-only repository reconnaissance, a durable three-seat meeting, human decisions, verified planning artifacts, and one exact-scope D1 handoff. Direct Build stays available on its existing path.

## Assumptions and risks
The TUI hosts meeting work while open. A configured endpoint must honor the Chat Completions max_completion_tokens field, including reasoning. The approved artifact bundle lives in controller state and includes a human-readable acceptance checklist.

## Relevant files and audit
- Existing controller.py plan_run persists the request and Git baseline. launch_assignment starts the existing local worker.
- Existing local_run.py prepare checks run identity, baseline and one assignment per run.
- Existing store.py owns SQLite connections and migrations. journal.py owns typed activity.
- Existing tui/app.py has the Full Cycle workflow gate and the project activity display.
- New meeting.py owns lifecycle, decisions, proposal and bundle verification. New meeting_llm.py supplies HTTP and scripted adapters.

## Dataflow and impact
TUI → ControllerAPI → SQLite meeting/turn state and journal → HTTP adapter → structured response validation → TUI decision and artifact review → verified bundle → existing D1 contract. No new HTTP routes, PostgreSQL, or Neo4j.

## Implementation and test plan
| # | Step | Code | Tests | Done |
|---|---|---|---|---|
| 1 | Persist meetings and cap provider calls | [x] | [x] | [x] |
| 2 | Implement decisions, digest consensus, artifact verification and handoff | [x] | [x] | [x] |
| 3 | Wire TUI and exercise restart, verification and D1 dispatch | [x] | [x] | [x] |

Test the real SQLite and Git paths with a deterministic adapter. Check duplicate answers, stale digests, invalid scope, reasoning-inclusive cap and no dispatch before verification. Log public dialogue, state changes and usage; keep provider credentials and reasoning traces out of state and logs.

46 tests passed. The acceptance test reopens the TUI at the saved question, resumes with the next seat, reviews the Git-based artifact diff, verifies the bundle and prepares the exact D1 checkout. The planning adapter and model launch use test doubles in this run. The HTTP request and provider accounting are verified with a simulated response.
