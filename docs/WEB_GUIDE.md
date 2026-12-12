# Local browser meeting workspace

## Start

From the repository root, using the existing virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-web.txt
.\devos.cmd web
```

Open the **private URL printed in the terminal in a new browser tab**. Its fragment is a single-use launch token, not your provider key. The page exchanges it for an HttpOnly SameSite browser session and removes the fragment. Reloads retain the session while that backend process is running. After restarting the web server, use its newly printed URL in a fresh tab. Do not share the URL. Only `127.0.0.1` is served; default port is 8765. Optional arguments: `--port 8766 --controller-state PATH`.

This starts/connects the existing persistent controller. Closing the browser or web server does not silently cancel controller-owned work. The old `devos.cmd tui`/explicit database interface is preserved; TUI development is deferred.

## Workflow

1. Save project name, an existing folder, description, optional attachment paths (one per line), and optional credential-free HTTPS repository URL. A browser cannot reveal arbitrary local file paths through a portable directory picker; explicit paths are used initially. Sensitive attachments are rejected. Saving does not start inference, clone a repository, initialize Git or push anything.
2. Select **Start meeting · uses API** explicitly. Native coding workers are not started. Status shows the current stage, waiting request, pending question or error; the transcript contains actual public contributions, not simulated activity.
3. Answer agent questions, or send a human question/insight/change. Interruption pauses the entire run; explicitly Resume after resolving questions. A request already admitted by the provider may still incur cost.
4. Review the five generated artifacts. Individually approve PRD, technical approach and design against their exact digests. Minutes and structural verification are supporting evidence, not proof that software has been implemented.
5. **Open in editor** uses the controller's configured VS Code command. External edits must be imported as proposals and regenerated/reviewed; they cannot retain old approval. Saved projects/runs are selectable after reload. Recovery never blindly replays uncertain provider submissions.

Keys remain backend-only in the ignored `.env`:

```dotenv
OPENROUTER_API_KEY=your-local-key
DEVOS_MEETING_MODEL=google/gemini-4-argon
DEVOS_MEETING_BASE_URL=https://openrouter.ai/api/v1
```

The web server has fixed typed routes, Host/Origin checks, browser authentication and CSRF protection. External text renders literally, not as executable HTML. It does not serve arbitrary files or expose provider/controller keys to JavaScript. A separate browser-generated command ID is passed to the controller's durable receipt store for mutations.

## Structure and scope

- `devos/api/`: FastAPI, Pydantic input contracts, session security and fixed HTTP routes.
- `devos/application/`: shared controller gateway; no second workflow/database authority.
- `devos/providers/`: external configuration and HTTP transport; old imports re-export compatibility names.
- `devos/meetings/`: Council-inspired stage contracts/rendering; old Council package imports remain compatible.
- `devos/web/static/`: vanilla HTML/CSS/JavaScript, no Node build step or CDN.

This is incremental restructuring, not a complete rewrite of storage/run-control/IPC. Existing databases, registry IDs and private state locations are unchanged. Detailed implementation planning, task files, native OpenCode coding, integration and publication are later milestones.

## Verification and limitations

Focused web tests: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_web.py -q`.
For tests, install `requirements-test-web.txt`. The current Starlette TestClient emits an upstream httpx deprecation warning; tests pass, and no production test dependency is needed to run the frontend.

A disposable real browser/FastAPI/named-pipe-controller walkthrough with the scripted provider reached individual artifact approval, persisted across reload, rendered HTML-looking contributions safely and worked at a 390px viewport. Delayed-poll and busy-selection defects were reproduced and corrected. This is not live-model acceptance: the earlier real meeting stopped after nine validated contributions and one uncertain provider submission; it was not replayed. No new paid call or whole-suite regression was run for this frontend increment. The earlier unrelated full-suite timeout remains unverified, not PASS.
