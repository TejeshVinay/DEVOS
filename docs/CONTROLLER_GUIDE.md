# Persistent local controller

## Browser interface (current development entry point)

Use `.\devos.cmd web` and open its private printed URL in a fresh tab. The FastAPI/Pydantic backend connects to this same controller; meetings, questions, artifact approvals and recovery are shared application operations, not a second model loop. See [WEB_GUIDE.md](WEB_GUIDE.md) for installation, security, workflow and test evidence. TUI feature work is deferred; the historical terminal instructions below remain available.

## Artifacts-first meeting workflow (new default entry point)

From the DevOS repository, run:

```powershell
.\devos.cmd
# Or choose a dedicated controller directory:
.\devos.cmd tui --controller-state "$env:LOCALAPPDATA\DevOS\controller"
```

The default entry point now connects to or starts the persistent controller and opens project onboarding. Supply a project name, an existing source folder, description, optional text attachments (`|` separated paths) and optional credential-free HTTPS Git URL. The Git URL is metadata: DevOS does not automatically clone, initialize Git, replace remotes or push. Private meeting state is separate from the source folder. Empty/non-Git source folders are supported for meetings.

**Save & start meeting starts real external-provider API calls.** Configure the local, Git-ignored `.env`:

```dotenv
OPENROUTER_API_KEY=your-local-key
DEVOS_MEETING_BASE_URL=https://openrouter.ai/api/v1
DEVOS_MEETING_MODEL=google/gemini-4-argon
# Optional; defaults to the same model:
# DEVOS_ORCHESTRATOR_MODEL=google/gemini-4-argon
```

Never paste a key into the TUI, artifacts, task descriptions or source control. No API call is made merely by opening the terminal. API-backed developer identities and a distinct orchestrator produce independent understanding, skill-lens proposals, peer discussion, questions, reconsideration, decisions, specifications and individual review. Validated documents appear as PRD.md, Technical_Approach.md, Design.md, minutes.md and verification_report.md. This is a Council-inspired implementation using the existing Python standard library; the reference package is not imported and no extra dependency installation is needed.

In compact terminals, the project fields scroll but **Save & start meeting** stays visible beneath them. After submission, the meeting transcript takes the available space; an in-flight provider call has an explicit waiting message. Errors appear at the top. **Meeting** shows the shared transcript; Orchestrator/D1/D2/D3 filter it by participant. Artifact controls stay collapsed until documents exist: expand **Artifacts** to view/edit/approve them.

Use **Send / answer** to answer the first pending agent question, or to introduce a human insight/question when none is pending. This pauses the whole run. Answers do not silently resume work: press **Resume** explicitly. While a provider request is in flight, the UI says PAUSING until its outcome settles; it cannot retract tokens already billed. Stale results cannot advance the newer run epoch.

Select an artifact to preview it; **Open in editor** opens VS Code if `code` is available. **Approve selected artifact** binds approval to its exact bytes. If you edit a file externally, **Import edited artifact** records the edit as a proposal and returns to discussion/review. An old approval cannot authorize changed bytes. Approve each of the three required specification documents separately. Minutes and structural verification are supporting evidence, not proof that software was implemented or tested.

Closing the TUI does not stop the meeting. Reopening restores the last project/run without automatically resuming inference. **Continue saved run** reconciles recoverable state, then requires Resume. **New meeting** archives the earlier run without deleting its history. Ambiguous provider submissions are not automatically resent; they require reconciliation. API calls are currently serialized across meetings as a conservative capacity policy; no latency advantage over native sessions is claimed.

**Scope boundary:** the new entry point ends at approved artifacts. It does not yet generate detailed implementation plans/task files, start native coding sessions, integrate code or publish to main. Those are M2–M4. Windows coding mode remains planned as non-isolated host execution, not sandboxed execution.

### Existing controller needs a restart after an update

If a running older controller rejects the new registry interface, return to its `serve` terminal and stop it with Ctrl+C, then launch the updated default TUI. Do not delete controller directories, owner databases or project state. Existing explicit `--db` launches still open the historical UI, as documented below; use the default command above for the new meeting workflow.

### Verification

Offline tests never use the operator's `.env`. The live probe is separate and explicitly opt-in:

```powershell
.\.venv\Scripts\python.exe -B spikes/meetings/live_artifacts.py --live
```

It creates a disposable greeting specification fixture under ignored `.superpowers/live-meetings`, makes actual model calls and stops at human questions or artifacts awaiting approval. It never fabricates human answers, approves artifacts, launches coding workers or changes your application source.

The initial live attempt received nine validated contributions but stopped on an uncertain tenth submission before artifact generation. It was not replayed. Successful live artifact generation is therefore not yet established. Definite provider rejection/schema failure is displayed separately from an uncertain send; only the former can be corrected and explicitly resumed without reconciliation.

## Historical explicit-database interface

The explicit `--db` interface below preserves the earlier UI and serial D1 path. It is separate from the new default meeting entry point above. These historical controller instructions do not enable native multi-session coding.

## Start and connect

Use the existing environment. In the first PowerShell terminal:

```powershell
$projectDb = 'C:\path\to\project\.devos\state.db'
$controller = "$env:LOCALAPPDATA\DevOS\controller"
.\devos.cmd --db $projectDb serve --controller-state $controller --owner-db "$controller\owner.sqlite"
```

In another terminal, with the same variables:

```powershell
.\devos.cmd --db $projectDb tui --controller-state $controller
```

Closing that TUI does not stop the controller. To stop it explicitly:

```powershell
.\devos.cmd --db $projectDb controller-stop --controller-state $controller
```

These are example paths, not directories created by implementation. Choose a dedicated private controller directory. The service validates ownership/access rather than silently weakening or rewriting existing permissions. A single owner database must be shared by every project managed by the service. The current CLI registers its `--db` project; the service constructor supports an explicit project allowlist.

Existing per-project `.roster.sqlite` stores are not automatically merged into a newly chosen shared owner database. Keep the old stores. If preserving an existing roster, select that authoritative owner store explicitly or perform a reviewed migration; changing the owner path selects a different registry.

## Protocol and recovery

`UNKNOWN_PROJECT` means the authenticated controller does not serve the requested database. Its diagnostic lists the requested and registered paths. Use the same absolute `--db` path for `serve` and `tui`; example paths such as `C:\path\to\project` must be replaced. Windows case/separator variants are matched, but other databases are never registered automatically. `/project` reports connection failures without closing the terminal.

- Windows uses a local-only named pipe, HMAC-SHA256 authenticated JSON requests/responses, and a current-user DPAPI-protected random service key. The state directory DACL must limit access to the operator, OWNER RIGHTS, SYSTEM and administrators. The service rejects broadly accessible state directories. No pickle or native server password crosses this interface.
- State and owner-database OS locks prevent duplicate controllers, even when a second endpoint is requested. Authentication is generation-bound; reconnecting clients read the new endpoint descriptor after a restart.
- The shared owner database directory, existing database and sidecars must also be private. A publicly readable/writable registry is rejected even when the endpoint itself is protected. The Unix transport path has not been validated on this Windows host.
- Every mutating command has a durable request fingerprint and receipt. Identical retries retrieve the original result; changed arguments under the same ID are rejected. An interrupted in-progress command becomes UNKNOWN, not automatically replayed. Inspect actual state before deciding how to reconcile it.
- The terminal proxy persists outstanding command IDs across reconnect. A confirmed rejection can be retried after preconditions change. An ambiguous response retains the original ID, preventing a second run from being silently created.
- Terminal draft writes remain best-effort during a disconnect: the draft stays in memory, persistence is marked unavailable, and reconnect can resume normal writes. Retrying an uncertain business mutation must still use its retained original ID.
- Requests and responses have finite size/read limits. Only an explicit allowlist of ControllerAPI methods is exposed. Wrong keys, stale generations, unknown projects, and arbitrary method names fail closed.
- The protocol authenticates the local operator, not developer sessions. Worker sandboxes must not receive controller-state mounts or controller keys.

## Current functional boundary

Remote snapshots, journal events, progress, roster edits, drafts, artifact/task metadata and Scrum records are supported. `ControllerAPI.prepare_task_session()` creates a durable approved-context binding and isolated worktree without starting inference. `session_bindings()` excludes private lease fences. A trusted executor can reserve and reconcile bindings through `SessionBindings`; stop confirmation is not a user/worker command.

Native assignment/revision launch, runtime monitoring and native meeting provisioning are still gated. The proxy reports these unavailable instead of falling back to terminal typing, direct provider calls or unisolated worker execution. The controller process is persistent; a fully configured native session supervisor is not yet delivered.

## Observed live-launch blocker

On this host, `Get-Command docker` did not find Docker. `wsl.exe --list --quiet` returned exit 1 and reported that Windows Subsystem for Linux is not installed. No runtime, distribution or image was installed. A verified isolation backend, pinned worker image/binary, and approved bounded provider policy are needed before exercising native multi-session launch.
