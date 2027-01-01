# DEVOS

DEVOS runs an Engineering Council meeting and records approvals for the PRD, technical approach and design. Council's API planner prepares the execution plan. OpenCode workers or Agent Runtime implement it. The React interface runs locally on Windows.

## First run

Install Python 3.12, Node.js 24, Git and the Windows OpenCode CLI. The local worker checks the executable against the OpenCode 2.1.4 Windows binary pinned in `devos/local_run.py`. Configure OpenCode for your user account and check `opencode models` for available models.

From the repository root in PowerShell, create the Python environment and build the frontend.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-council.txt
Push-Location engineering-council-main\frontend\agentic-scrum-control-plane
npm.cmd ci
if (-not (Test-Path .env.live)) { Copy-Item .env.live.example .env.live }
npm.cmd run build -- --mode live
Pop-Location
```

Create a local `.env` in the repository root from `.env.example` and set `OPENROUTER_API_KEY` for Council meetings. Keep this file private. The frontend build uses only the public settings in `.env.live`.

## Launch

```powershell
.\devos.cmd council
```

Open the private one-use URL printed in PowerShell. The gateway serves the built frontend at `127.0.0.1:8000`. Use **GenUI** from Kickoff through Ship. Approve the three artifacts in **PRD**, then select a model, review the plan, and start workers in **Build**. Control Plane provides the same controls under **Documents** and **Execution**. Rebuild the frontend after changing its source.

For a new project, leave the repository field blank. For an existing project, provide its absolute local Git repository path. DEVOS creates separate domain worktrees and runs the approved checks locally. Inspect the commands and edit requests before approving them. See the [Council guide](docs/COUNCIL_LIVE_GUIDE.md) for the workflow and local execution limits.

## Offline verification

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_council*.py" -q
```

The tests use scripted models and temporary repositories. The live runtime stores meeting documents, approvals, worktrees and session history under `.devos/`. These files stay local.
