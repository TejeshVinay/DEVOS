# Persistent local controller

The new controller can run independently of the terminal. It is opt-in; the existing default TUI path remains available. This increment does not enable native multi-session execution or bypass the sandbox gate.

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
