# Phase 0 discovery

Inventory recorded on 2026-12-02 for D1-A. The working directory was `C:\Users\tejes\OneDrive\Desktop\vinay\DEVOS`.

| Check | Observed result |
|---|---|
| `Get-ChildItem -Force -Name` and `rg --files --hidden` | The initial workspace contained only `docs/` and seven Markdown specifications. No code, tests, package manifests or build commands were present. |
| `git status --short --branch` | Exit 128. The workspace has no enclosing Git repository. Git dirtiness could not be assessed. The spike writes Git metadata only inside generated fixture directories. |
| Host and shell | Windows NT 10.0.26300.0, Windows PowerShell 5.1.26100.10068. |
| `git --version`, `python --version`, `node --version` | Git 2.51.1.windows.1, Python 3.12.6 and Node v24.20.0. |
| `Get-Command docker,podman,nerdctl`, `wsl --list --quiet` | No named container runtime resolved on PATH. WSL returned exit 1 and reported that WSL is not installed. A usable sandbox target remains unidentified. |
| Legacy Scrum Master source | Absent during the initial inventory. The owner later supplied `scrum-master-agent-main/`, including source, tests, screenshots, `pyproject.toml` and `uv.lock`. The source findings below supersede the initial availability result. |

The initial `opencode --version` and `opencode --help` launches reached the Windows npm shim but reported EPERM opening the normal profile log. Both commands succeeded with workspace-local `XDG_{DATA,CONFIG,CACHE,STATE}_HOME` paths and updates disabled. The opt-in probe independently checked the native Windows x64 binary with a temporary profile.

Installed executable: **OpenCode v2.1.4, V2 CLI and API generation**. Native binary SHA-256: `b12b0613e9b4a491e5b12d90a5e9bbae6d261fe9688c82bf73125a036963d399`. Upstream tag `v2.1.4` points to `68bc26b` as shown in the release. The tag README identifies the V2 CLI package and documentation. Installed help identifies `serve` as the V2 API server and exposes noninteractive CLI and ACP entry points. [Tagged release](https://github.com/anomalyco/opencode/releases/tag/v2.1.4) · [Tagged README](https://raw.githubusercontent.com/anomalyco/opencode/v2.1.4/README.md)

The official V2 API reference describes the `/api/*` surface, including the volatile event feed. It can guide the transport proposal. The installed version's exact request schemas, event envelopes and reconciliation paths still require verification against the pinned server/schema. [V2 API reference](https://opencode.ai/docs/api) · [V1-to-V2 migration guide](https://opencode.ai/docs/migrate-v1)

## Legacy source and host follow-up

| Area | Static finding and proposed treatment |
|---|---|
| Textual TUI | `src/aamt/tui/widgets.py` contains reusable keyboard menu, log and panel components. `tests/test_tui_smoke.py` shows how to test keyboard navigation without starting workers. The app's build action constructs the legacy orchestrator, so adapt the view and wire it to the DevOS controller. |
| State and events | `src/aamt/state/store.py` and `src/aamt/events/bus.py` already use SQLite WAL. The store commits per document and the event bus opens its own connection. Use their persistence and event-query patterns as reference and implement a shared transaction for journal events and state changes. |
| Worker and verification | The agent manager assigns fixed roles, the reviewer can approve a missing or failed review and truncate the diff, and the workspace code uses worktrees and shell controls. Replace these paths for DevOS, which requires OpenCode execution, independent workers and fail-closed review. |
| Dependencies | The lock records Textual 8.2.8, Typer 0.27.2, pytest 9.1.1 and Pydantic 2.13.5. The local Python reports SQLite 3.45.3 and cannot import Textual. These are discovery results. The legacy app and tests were not executed and no dependency was installed. |
| Configured OpenCode | The owner reports that their OpenCode profile already has models configured. The v2.1.4 help confirms a noninteractive CLI with JSON output, explicit model selection and session continuation. Provider/profile availability in an isolated DevOS worker is unverified. No configured account or credential was inspected or used. |

Python standard library and Git were selected for the disposable work package because both were available locally. Production dependency pins, adapter, source reuse and isolation remain bootstrap decisions. See [feasibility.md](feasibility.md) for the updated proposals.
