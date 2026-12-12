# Council frontend: live meetings only

Uses the existing React UI in `engineering-council-main/frontend/agentic-scrum-control-plane` and Council's actual meeting pipeline, not the lightweight DevOS page or mock transport.

## Run on Windows

Build the frontend in PowerShell (no credentials belong in these variables):

```powershell
cd engineering-council-main/frontend/agentic-scrum-control-plane
$env:VITE_TRANSPORT='http-sse'
$env:VITE_API_BASE_URL=''
$env:VITE_WORKSPACE_ID='workspace-demo'
$env:VITE_ENABLE_SIMULATION='false'
npm.cmd run build -- --mode live
```

Then from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-council.txt
.\.venv\Scripts\python.exe -m devos.council_live
```

Open the private launch URL printed by the server in a fresh browser tab. Frontend and backend share `http://127.0.0.1:8000`; an HttpOnly SameSite cookie authenticates snapshot, commands and SSE without changing the frontend's HTTP contract. Launch tokens are one-use and independent of the provider key. The server checks Host and Origin; mutation requests require same-origin JSON. Do not run Council's original `start.bat` for this milestone.

The backend loads the root `.env` without copying it. Required: `OPENROUTER_API_KEY`. Provider: OpenRouter, model `google/gemini-4-argon`, reasoning enabled. No default Gemini or GitHub credential discovery. No Docker/WSL required.

## Runtime scope

- Choose three developers in the project form. The Scrum Master remains separate.
- Blind thoughts, proposals and discussion contributions use real asynchronous API calls. Discussion rounds read the same completed history and publish in stable roster order; the next round can react to completed peer replies.
- Three requests may overlap. The orchestrator runs between developer rounds; this does not pretend unfinished replies are visible to peers.
- Minimum two contributions per developer now fit the team-sized safety budget. This launcher allows at most nine discussion turns for three developers.
- No automatic quota/network/malformed-output retries: one attempt per structured call. An uncertain failure is not silently replayed.
- Product questions wait for human input. No autopilot answers are enabled.
- The runner stops at `awaiting_artifact_review` after publishing artifacts. It never calls the coding harness or starts OpenCode workers. Remote repository cloning is rejected; local read-only repository inspection remains available.
- Memory/model enrichment is disabled. API agents run directly in the backend; A2A gRPC is not required for concurrent requests.
- Output: `.devos/council-output/`; gateway events: `.devos/council-gateway/`. Existing DevOS registry/database and previous live runs are not migrated or replayed.

## Known boundary

Council's existing UI is retained. Its historical labels include Build/Review/Ship, but coding is gated off. Per-document exact-version approvals, arbitrary human interruption/resume, and detailed implementation/task-file generation still need integration with the durable DevOS controller; do not interpret the Council meeting endpoint as having those guarantees already. The current milestone validates real meetings and generated artifacts before human review.

Focused check: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_council_live_integration.py -q`.

The Council reference tree was already ignored in this repository. Only deliberately changed integration files should be force-tracked; never add its `.env`, output, dependencies or build directory wholesale.

## Live validation outcome — 2026-12-12

**Partial acceptance, not artifact-generation success.** The actual browser used the live gateway and root backend credentials with three developers and a separate Scrum Master. Blind thinking, skills, proposals, three concurrent discussion rounds, question curation, reconsideration and decisions completed. The run stopped at `spec_technical` with malformed/incomplete JSON (`EOF while parsing a list`). No specification documents were published, no coding harness ran, and no application code was generated.

Saved main-meeting usage contains 24 validated calls and 206,876 reported input/output tokens. This is **not total billing**: rejected responses and the separate autopilot request are excluded. Two discussion contributions were rejected as invalid JSON; the remaining rounds still supplied at least two valid contributions per developer. The technical response's finish reason/raw completion was not retained, so token exhaustion versus other truncation is unproven. The successful product-spec subcall also was not checkpointed separately; recovering would need to regenerate it.

Audit correction: the old live process permitted SME autopilot activation through its UI and the recorded direct-HTML answer has `source: autopilot`. The owner subsequently explicitly chose to retain that answer after a conflicting chat selection. Preserve that provenance; do not describe it as an originally human-entered answer. New meetings-only guards reject autopilot activation and block its callback; focused offline tests cover both paths. Those hardening changes were made during the live run and were not loaded into the already-running process. No second paid validation was performed.

The owner declined further paid recovery attempts. The server was stopped. Checkpoints remain under `.devos/council-output/council-concurrent-greeting-validation/`; question provenance is in `.devos/council-gateway/workspace-demo/events.jsonl`. Nothing was replayed after the failure. Artifact generation and live acceptance of the final hardening remain incomplete.

Local verification: 14 focused integration tests; earlier 5 existing web tests and 3 provider tests; live-mode Vite build; `pip check`. Build warnings concern `__dirname` config loading and large chunks. TestClient has an upstream httpx deprecation warning. No full-suite run claimed.
