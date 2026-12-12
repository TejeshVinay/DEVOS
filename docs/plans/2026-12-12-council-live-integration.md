# Council live meetings integration ledger

Scope: use the existing Council React frontend and meeting pipeline. Root `.env` stays backend-only. Three developers contribute concurrently to each round using the same completed transcript; the Scrum Master coordinates between rounds. Stop at generated artifacts for human review; never invoke Council coding or GitHub credentials in meetings-only mode.

- [x] Inspect gateway, frontend transport, provider and concurrency controls; install missing runtime dependencies. Gateway/meeting imports now succeed without provider calls.
- [x] Add and verify meetings-only gate, including no GitHub credential loading or remote repository cloning.
- [x] Concurrent discussion rounds with deterministic publication and completed-peer context; team-sized participation limits.
- [x] Backend OpenRouter registration, root-env launcher and authenticated same-origin loopback frontend transport. Strict retry and autopilot guards verified offline after review.
- [x] Focused checks and actual browser/live-provider attempt; preserve the failure and question provenance. See outcome below.
- [ ] Successful real artifact generation and live acceptance of final hardening — BLOCKED by malformed technical-spec JSON; owner explicitly declined further paid recovery.

Ruling: continue on the owner's existing `feature/session-first` workspace, preserving unfinished TUI edits and ignored Council source. Track integration source changes explicitly before committing; never force-add the entire reference tree or dependencies. No push or coding worker authorized.

Pre-flight: runner gate must govern both startup credentials and post-meeting build transition; frontend must not silently use mock mode. Concurrent responses cannot react to unfinished peer replies: round N+1 sees round N, never invented in-flight context.

Review: one independent read-only review found hidden transport fallback retries, proposal-level replay, a separate autopilot switch, unpinned developer count and child-cancellation misclassification. Regression tests reproduced these paths; fixed by strict retry policy, two autopilot guards, pinned three-developer launcher and explicit exception re-raise. Additional focused checks cover live agent activity without revealing reasoning, empty-vote rejection and artifact-review phase transition.

Live outcome: 24 validated main-meeting calls, 206,876 reported tokens (not total billing; excludes rejected responses and separate autopilot call). Three rounds and later decisions completed. Two developer turns had malformed JSON. Technical synthesis stopped with incomplete JSON; no artifacts were generated or approved. Product subcall was validated but not independently checkpointed. Finish-reason diagnostics were absent, so the cause of truncation is not established.

Provenance correction: live event log records autopilot_enabled and clarification_answered source=autopilot. The old process did not load hardening written while it was running. The owner later explicitly confirmed retaining the direct-HTML answer. Do not relabel it as originally human-entered or claim final human-only guards were accepted live.

Owner decision: stop paid requests here. Stopped the owned gateway process after the run failed; no restart or recovery calls. Persisted inputs, discussions, answers, decisions, usage and errors remain ignored/private. Existing TUI changes are untouched. Integration source changes are explicitly tracked, not a wholesale import of the ignored reference tree.
