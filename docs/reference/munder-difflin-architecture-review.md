# Munder Difflin: reference for the DevOS session harness

Source baseline: [HarnessMD/munder-difflin at d1026619](https://github.com/HarnessMD/munder-difflin/tree/d1026619c9126f93ebc72370a858542265fc0b65). This is a static source review. Paths below refer to that revision; runtime behavior was not independently exercised. Use this alongside `docs/PHASES.md`, not as a substitute for DevOS governance.

## Follow one message

1. A native agent writes an addressed envelope to its outbox. The hive router attributes it to the owning directory, resolves the recipient and files it in the recipient's mailbox (`src/main/hive.ts:2793–2986`). The file boundary supplies attribution only insofar as access to the directory is controlled.
2. A filed message may belong to a stopped or busy worker. The guarded delivery logic considers human prompts, pauses, timing and submission evidence; the per-terminal submitter serializes automated input (`src/main/workerWake.ts:291–346`, `src/main/ptySubmit.ts:340–391`). Storage does not prove admission or processing.
3. The older `HIVE.md` Stop-hook description differs from current `src/core/hookServer.ts:722–731`. Do not implement a forced continuation based on the architecture narrative.

**DevOS decision:** use the envelope and durable delivery record only during an open meeting. Bind sender to an admitted session/attempt, not claimed JSON. Deliver public turns through the OpenCode API at turn boundaries. During coding the only route for a blocker is to the board. A replay must not submit another paid turn.

## Follow one runtime

1. A lasting agent or orchestrator files a spawn request. Main validates capacity, objective, provider and work directory, then builds launch arguments (`src/main/index.ts:7136–7306`, `src/main/workerLaunch.ts:110–173`). Human-imported hire manifests are a separate review-before-launch path.
2. Main provisions the agent and starts a real native CLI in a PTY (`src/core/spawnAgent.ts:432–475`, `src/main/pty.ts:895–903`). OpenCode's initialization protocol can arrive separately from the actual job. Main records the worker and sends its objective through the ordinary inbox (`src/main/index.ts:7317–7403`). A processed spawn request does not establish successful assignment delivery.
3. Completion messages, resource limits and inactivity can trigger process cleanup (`src/main/index.ts:7491–7508,7546–7585`). Sleeping, stopped and archived identities are distinct. Operator controls and provider capabilities differ; an advisory steer does not revoke tool permissions.

**DevOS decision:** keep identity, UI tab, slot lease, workspace, task revision and native session as separate records. Provision an isolated worktree per session. Require confirmed stop before slot reuse. A `done` report submits a candidate; only controller verification and publication establish acceptance.

## Memory and context

The reference gives each agent an identity, private memory, inbox/outbox and cursor (`src/main/hive.ts`, workspace provisioning and runtime orientation). Shared board and task records permit continuity across agent lifetimes. Shared task mutations need care: a partial renderer model once risked dropping fields it did not recognize (`src/shared/taskLedger.ts:1–19`).

**DevOS decision:** keep public meeting events, approved decisions and verified outcomes distinct. Compile scoped, revision-pinned context from controller records; do not merge hidden histories. A fresh developer must be able to trace a task to approved decisions without seeing unrelated transcripts. UI updates should be commands with expected revisions rather than wholesale writes of displayed projections.

## UI adoption matrix

| Source | Terminal equivalent | Acceptance condition |
|---|---|---|
| `AgentStrip`, `AgentCard`, `AddAgentModal` | Under-composer identity strip with status, inspect and add | Switching changes focus and preserves drafts; creating a tab consumes no slot |
| `AgentControlStrip`, `AgentDetailPanel`, `SkillsTab` | Selected developer's purpose, skill versions, workspace and binding | A stop command shows pending until termination is confirmed |
| `AskMeTab` | Inline question, options and custom response | A recorded answer survives restart; it is not artifact approval |
| `TaskDetailOverlay`, `TasksKanban`, `GitTab` | `/progress`, dependency/blocker detail and exact candidate evidence | Accepted counts reflect finalized publication only |

The component mapping describes intended parity, not a pixel comparison. See `2026-12-07-playwright-results.md` for Council's observed timeline, task and meeting interactions. Its percentages, checkmarks and release labels were display observations, not verified operational events. Adopt the Council meeting service's persist-before-publish behavior. Use OpenCode for composer behavior and Munder for roster interaction; no additional meeting screen or pixel-art assets are needed.

## Limits of reuse

Do not transplant PTY typing, unchecked auto-mode defaults, shell launch freedom or the approximation of a budget when usage is unknown. Treat worktrees as file separation, not sandbox enforcement. The reference OpenCode telemetry plugin is marked live-unverified (`src/main/hive.ts:1790–1798`); verify the pinned DevOS runtime separately. Native sessions still depend on configured provider access. Standard network A2A is unnecessary for a controller-owned, meeting-only channel.
