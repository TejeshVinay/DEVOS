# Full Cycle front-half pipeline

SQLite and the ControllerAPI own meeting and task state. The TUI consumes projections and retains its import boundary. D1 is the sole worker.

| Increment | Implemented |
|---|---|
| Durable meeting | Independent proposals, discussion and decisions, synthesis, and verification/approval. Existing lease, cursor, budget and digest gates remain. |
| Canonical specification | Python-owned IDs and associations, validated paths and dependencies, supported Mermaid lint, deterministic Markdown and minutes, and one automatic repair. |
| Task planning | Persisted per-component tasks, dependency and scope validation, ready overlap warnings, manual evidence, and explicitly approved executable checks. |
| Serial handoff | Approval and digest gates, exact launch contract, verified first baseline, and an accepted candidate chain for subsequent D1 tasks. |

Existing older meeting records keep their original handoff format. Concurrent D2/D3 execution, merge queue, full evidence runner, and React control plane are outside this increment.
