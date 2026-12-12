# DevOS FastAPI meetings milestone — proposed structure and delivery design

Status: proposed for review. Supersedes the stdlib HTTP-server proposal, not existing project data or historical evidence. All new plans/specifications stay under this repository's docs/plans/. No application refactor or dependency installation has been performed by writing this document.

## Agreed direction

Use a lightweight HTML/CSS/JavaScript frontend served by a FastAPI backend. Meetings use external-provider API agents and a dedicated LLM orchestrator, with Council meeting stages, schemas, validation and document rendering adapted into DevOS. Native OpenCode sessions are development workers, created only after approved artifacts, implementation planning and task contracts in later milestones. Preserve the TUI; defer its development.

Current evidence: requirements.txt pins only textual==8.2.8; pip check reports no broken installed requirements. Council's pyproject declares Pydantic, Textual and FastAPI together. No Pydantic-versus-Textual conflict is established. Pydantic is a data-validation library, not a UI replacement. Use Pydantic v2 for web/meeting contracts; keep Textual optional for the deferred TUI. Pin and validate compatible FastAPI/Pydantic/Uvicorn versions during implementation; do not uninstall working packages speculatively.

## Proposed target folders

```
DEVOS/
  devos/
    __main__.py                 # CLI entrypoints only
    api/                        # FastAPI routes, browser authentication, schemas
      app.py
      security.py
      schemas.py
      routes/                   # projects.py, runs.py, interactions.py, artifacts.py
    application/                # shared use cases; no UI or provider HTTP implementation
      projects.py
      runs.py
      artifacts.py
      interactions.py
    meetings/                   # Council-derived discussion engine
      schemas.py
      pipeline.py
      prompts.py
      discussion.py
      synthesis.py
      documents.py
      verification.py
    orchestration/              # dedicated LLM coordinator, context selection, action validation
      service.py
      actions.py
      context.py
    providers/                  # external API configuration, client, structured responses
      config.py
      openrouter.py
    storage/                    # SQLite repositories, migrations, history, call receipts
      projects.py
      runs.py
      artifacts.py
      calls.py
    infrastructure/             # IPC transport, controller startup, local security, Git helpers
    workers/                    # later: native OpenCode runtime/admission/workspaces
    delivery/                   # later: verification/review/integration/run guide
    web/static/                 # index.html, app.css, app.js; no Node build system
    tui/                        # existing TUI preserved; no new feature work
  tests/                        # existing tests retained; focused web/meeting tests added
  docs/plans/                   # every new design/implementation plan stays in this CWD
  docs/reference/               # source provenance and reference findings
  spikes/                       # explicitly opt-in experiments, not product entrypoints
  engineering-council-main/     # reference tree remains untouched
  requirements.txt              # reviewed/pinned web backend dependencies
  requirements-tui.txt          # optional deferred terminal interface dependencies
  .env.example                 # names/placeholders only
  .env                         # private, ignored; never served or sent to browser
```

Only create modules with real responsibilities in the current milestone; workers/delivery are the target placement of existing/future code, not empty scaffolding projects. Folder organization is not a claim of implementation completeness.

## Dependency and migration rules

Browser -> FastAPI -> application use cases -> existing persistent controller/services -> storage and external provider. The daemon retains job ownership and single-writer/receipt invariants; FastAPI must not create a competing meeting engine or database authority. Blocking IPC executes off the ASGI event loop. Both future UI clients use the same application boundary.

Separate the mixed responsibilities currently in run_control.py: run repositories, lifecycle/interactions, meeting stage execution and artifact approvals. Split ipc.py transport/security/dispatch/startup gradually, not by a mass rename. Adapt meeting_service.py as the facade while moving use cases. Preserve controller protocol names and old imports through compatibility exports until callers migrate. Directory moves do not authorize data migrations.

Relocate the existing Council-inspired pipeline beneath meetings/ and incrementally adapt the relevant Council schema/discussion/rendering logic with provenance. Do not import the entire reference root via sys.path, its mock frontend, six-developer defaults, paid retries or autoapproval modes. Do not label the current smaller implementation as the full reference package.

Existing runtime databases, registry identities and private state locations remain intact. Do not relocate them merely because plan files now live in this CWD. Preserve all uncommitted TUI work and the owner's root plan copy. No recursive cleanup, key access or source destruction.

## Current milestone and UI

Deliver: project form -> explicit Start meeting -> real status/public discussion -> human question/answer or insight -> whole-run pause/resume -> generated PRD/technical approach/design/minutes/report -> document viewing and individual version-bound approval. Support saved runs and errors. Poll status initially; show waiting versus failed/uncertain states accurately. Attachments start as explicitly entered local paths, with browser constraints explained.

Keep provider credentials on the backend. Localhost binding, browser session authentication, Host/Origin/CSRF checks, fixed route allowlists and text-safe rendering are necessary even for local development. No paid inference on page load. No frontend simulation of successful backend stages. No arbitrary filesystem-serving endpoint. Use a dedicated web launch command and preserve old CLI behavior during migration.

Later, not this milestone: detailed implementation-plan generation, task files, native OpenCode dispatch, code testing/review/integration and publication. The external orchestrator will connect those phases without replacing OpenCode's coding loop.

## Delivery sequence

1. Extract only the application/storage boundaries needed by meetings; preserve old imports and behavior. Add the FastAPI adapter and Pydantic request/response contracts.
2. Connect project/run/interaction/artifact routes to the existing persistent controller and add server-side authentication. Do not make duplicate model calls on reconnect/retry.
3. Build the lightweight real-data frontend with responsive project, transcript, question and artifact views.
4. Verify one browser-through-FastAPI-through-controller workflow using the scripted provider, then address the existing live provider uncertainty explicitly before another paid acceptance run.

## Proportionate verification

No huge test campaign during unfinished work. Use only focused checks needed for the changed boundaries: route/schema/auth rejection, explicit start and polling without duplicate inference, human pause/resume with stale-response fencing, and version-bound artifact approval. One browser walkthrough with a fake provider covers the connected milestone. Run broader regression only when the coherent increment is ready and its scope warrants it; the earlier full-suite timeout remains unresolved evidence, not PASS.

Live acceptance is a separate claim. The previous real meeting stopped after nine validated replies and an uncertain tenth submission; a frontend or refactor does not resolve that failure. Never silently replay that request or claim a scripted browser run proves real artifact generation.

## Review before implementation

Confirm this organization and milestone boundary. Then write the task-level implementation plan here in docs/plans/ and execute inline with targeted tests. No further architecture choice between a coded controller and LLM orchestrator is needed: the LLM proposes/coordinates; the controller enforces approvals and durable effects.
