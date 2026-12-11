# DevOS terminal workspace

From your project folder, launch in PowerShell:

```powershell
& 'C:\Users\tejes\OneDrive\Desktop\vinay\DEVOS\devos.cmd' tui
```

Open the project and enter its description. Type a requirement in the bottom composer. Enter submits; Alt+Enter adds a line. DevOS records repository reconnaissance, then presents a workflow choice. Direct Build opens a task form. Leave Allowed files blank to let D1 create or edit files in its private checkout. Enter one project-relative path per line to limit edits to specific files. Edit approvals and candidate review still apply. An optional acceptance check can be entered as `[["python", "hello.py"]]`. The configured OpenCode model is `opencode/deepseek-v4.1-flash-free`.

Full Cycle runs Product, Architect, and Critic against the reviewed Git baseline. Use **Answer** when the meeting asks a question, **Review artifacts** to inspect and verify the exact draft, and **Start D1** to confirm the bounded implementation task. DevOS saves each accepted turn and decision. If you close the TUI, reopen it and answer the pending question or use **Resume**. The meeting can pause at four rounds or when its completion budget runs out. Use **Stop meeting** to close it before starting a new request.

The meeting provider defaults to Groq's `openai/gpt-oss-20b` with temperature `0.2`. Edit `.env` next to `devos.cmd` and put your key after `GROQ_API_KEY=`. If the file is missing, copy `.env.example` to `.env`. `GROQ_MODEL` and `GROQ_TEMPERATURE` are optional overrides. Existing environment variables take precedence over the file.

For another OpenAI-compatible provider, set the meeting options in the PowerShell environment:

```powershell
$env:DEVOS_MEETING_BASE_URL = 'https://your-provider.example/v1'
$env:DEVOS_MEETING_MODEL = '<model-id>'
# Set DEVOS_MEETING_API_KEY through your existing environment or secret manager.
```

Use a Chat Completions endpoint that honors `max_completion_tokens` as the limit for visible output and reasoning together. Full Cycle sends the project request, selected reference excerpts, and relevant planning context to that endpoint. Optional curated skill guides are read from `~/.devos/skills/*.md`. A reference file is context, not permission to edit it.

Each meeting seat starts with an independent assessment. The discussion then shares those assessments, objections, and recorded decisions. Synthesis produces a canonical specification, and DevOS validates and renders it for artifact review. Use `/artifacts export` after verification to save the documents, specification, task plan, verification report, and minutes next to the project database.

The verified plan lists tasks and their dependencies. Select **Start D1** to review the confirmation for the next ready task. Accept its candidate before dispatching the next task. Acceptance criteria default to manual evidence. To attach a command yourself, enter `/plancheck TASK-001 AC-001 ["python", "-m", "unittest"]` and confirm the exact arguments. Approved commands use the existing candidate check path. Runtime evidence for manual criteria remains unknown.

## Navigation

- Click Orchestrator or D1 to select activity. Number keys switch when the composer does not have focus; numbers typed into the composer stay text.
- Ctrl+K opens searchable commands. Typing `/` shows suggestions. Ctrl+H or Run history opens persisted run history.
- `/context` edits attached reference paths; `@README.md` and `@"path with spaces.md"` also add references to a prompt.
- Session or `/session` opens the native OpenCode session for exact-file tasks. For workspace scope, use the D1 activity stream so edit approvals go through DevOS. Workspace or `/code` opens the private checkout in VS Code.
- Scroll upward to read without automatic jumping. Latest resumes following. Observed session output can be collapsed; the display includes its latest 200 recorded entries.

## Review and control

Permission cards use the exact pending server/session/request identity. Allow once and Deny become unavailable when a request is stale. Candidate review displays the actual diff and recorded check outcomes; no results means no results, not a passing test suite.

Publish (or `/publish`) requires typing `ACCEPT` for the displayed candidate. It updates `devos-reviewed`; it does not silently change the original working branch. `/revise <feedback>` requests another revision. Ctrl+X or Ctrl+C requests a stop confirmation, including while typing; a stop request is not reported as confirmed before the backend confirms it.

Other commands: `/project`, `/runs`, `/agent 0`, `/agent 1`, `/new`, `/diff`, `/allow`, `/deny`, `/doctor`, `/refresh`, `/export`, `/help`. Existing `/init`, `/accept`, `/opencode`, `/task` and `/run` names remain supported. Ctrl+Q exits the interface; stopping execution is a separate action.

## Validation and limitations

Automated tests exercise real SQLite state, Git candidate acceptance, permission controls, scoped dispatch validation, restart history, typing, commands and scroll position. Terminal screenshots use disposable seeded fixtures; they do not demonstrate a fresh live model run. Execution remains local Windows and non-isolated.

The interface respects the terminal's `NO_COLOR` setting. Its dark blue/gray theme and semantic accents appear when color is enabled.
