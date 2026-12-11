# DevOS TUI v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the tabbed, direct-SQLite TUI with a borderless, stream-first operator console that is a pure client of a `ControllerAPI` + typed SQLite journal, and make every operator action a real controller command.

**Architecture:** A supervised controller process outlives the TUI during an active run. The TUI reconnects through authenticated local IPC, or an equivalent single-owner mechanism validated on Windows. `ControllerAPI` is the only module allowed to touch SQLite and the existing controller modules (`store`, `local_run`, `permissions`, `delivery`). SQLite mutations and their corresponding typed journal rows are committed together. `readmodel` projects state plus journal into `ProjectSnapshot` and `StreamEvent` objects. The Textual app imports only `controller` and `readmodel`; it renders the snapshot as a single scrolling stream with a persistent prompt bar, worker tabs, and inline cards. CLI and TUI call the same API.

**Tech Stack:** Python 3.11+ (3.12.6 on this host), Textual 8.2.8, SQLite WAL, stdlib `unittest`, Git.

**Spec:** `docs/PRD.md` (R-13, R-14, R-15, R-11), `docs/ARCHITECTURE.md` (§2, §5, §7, §8, canonical state, adapter), `docs/DESIGN.md` (§1–§7), and the stream-first layout agreed in conversation on 2026-12-05.

## Scope

This plan updates the **TUI and its controller boundary**. It does not build the meeting engine or artifact generator.

- **Phase 1 Init:** fully functional over real state.
- **Phase 2 Meeting:** surface only; every action returns `BLOCKED_NOT_IMPLEMENTED` until the meeting backend lands.
- **Phase 3 Artifacts:** surface only; same rule.
- **Phase 4 Build:** fully functional over `local_run` (one worker at a time, worker tabs 0–3, dispatch, permission, cancel).
- **Phase 5 Merge:** fully functional over `local_run.accept` / `revise` and the scripted `delivery` fixture.

The TUI must never invent a meeting message, a consensus, an artifact, or a progress percentage to make a phase look complete.

## Global Constraints

- Python 3.11+; Textual exactly `8.2.8`; SQLite WAL; stdlib `unittest`; no new runtime dependency.
- `devos/tui/**` may import `textual`, `rich`, the standard library, `devos.controller`, and `devos.readmodel`. It must not import `sqlite3`, `subprocess`, `devos.store`, `devos.local_run`, `devos.permissions`, or `devos.delivery` — directly, via `from devos import store`, or through a relative import. `devos/tui_legacy.py` is the temporary exception until Task 9.
- Each SQLite state transition and its journal event commit in the same transaction. Refactor existing internal commits where necessary. Record an intent before external work and reconcile its result afterward. Git, native server replies and process termination cannot participate in SQLite transactions. Persist pending and unknown outcomes and recover idempotently after a crash.
- The TUI never invents data. Missing usage or budget renders `UNKNOWN`; an absent backend renders `NOT IMPLEMENTED`; a failed command renders an error block with its code.
- No raw secret, token, API key, or environment value may be written to `journal` or rendered. `journal.append` rejects any payload key matching `(api_?key|token|secret|password|authorization)` before encoding; `readmodel.redact()` is a second pass on every payload before rendering.
- One controller owns each project run independently of the TUI process. It supervises the OpenCode server and task until completion or confirmed stop. The TUI connects, disconnects and reconnects through the same authenticated local controller channel. Preserve and verify the current separate local-start process behavior until replacement is proven. Do not launch two controllers for the same run.
- Existing test suite stays green after every task. Each legacy TUI integration test migrates in the task that builds its replacement screen. `from devos.tui import Dashboard` keeps working throughout; at the Task 9 cutover `Dashboard = DevOSApp`.
- Windows commands use `.\.venv\Scripts\python.exe -B`.

## Review Focus

1. **Stop during a running tool.** The slot must stay occupied and the UI must show `STOPPING` / `CANCELLED_UNCONFIRMED` until the correct worker tree is confirmed terminated; a late candidate must be rejected.
2. **Restart after journal cursor N.** Replay exactly once, no duplicate or missing blocks; unknown event types render as generic blocks instead of crashing.
3. **Permission answered twice or after expiry.** The second decision fails, the card shows stale, and the worker stays blocked.
4. **Candidate changes while the accept modal is open.** Accept fails with “displayed candidate changed” and nothing is published.
5. **Usage or budget missing.** Render `UNKNOWN`, never `0` or `PASS`. A missing required check blocks acceptance. Apply budget gating according to the explicitly selected policy. Unknown usage alone does not block the approved local best-effort experiment, and strict budget compliance remains unverified.

## MVP v1 acceptance gate

Use the owner's configured `opencode/deepseek-v4.1-flash-free` model for every native model call. From a VS Code terminal, open the project and enter a manually approved task in the TUI. Start D1, observe an actual edit permission request, allow it once, observe the native tool result and resulting diff, run any explicitly required checks, and review and accept the exact candidate. In separate disposable trials, deny an edit and verify the actual file outcome, then close and reopen the TUI while a request is pending and answer that same request. Confirm the controller stays alive, the session ID remains associated with D1, and a second request needs a fresh decision. A synthetic API request or a fake executor test does not satisfy this gate. Record the session, request, result, check evidence and integration commit. The current local Windows execution is non-isolated and must be labeled accordingly. Meeting and artifact screens remain forthcoming features.

**Git and journal recovery:** test failure before and after external publication, before and after journal commit, duplicate responses and ambiguous network replies. Never report integration or permission confirmation based only on intent. Verify the actual Git ref or native acknowledgement and record unknown where evidence is unavailable.

**TUI design validation:** test a narrow VS Code terminal and keyboard navigation. Provide visible Open session and Open checkout actions that target the selected task. Validate paths and availability, surface failures, and keep developer activity, permissions, diffs and check results accessible.

## Implementation record

The Windows single-developer workflow has been implemented through the TUI and exercised with the configured DeepSeek Flash Free model. This record maps the delivered behavior to the tasks below. Where an original code sketch differs, the implementation and its evidence below describe the delivered behavior.

| Task | Delivered behavior |
|---|---|
| 0 | Workspace inspected. No source repository initialization or baseline commit was needed. |
| 1 | Typed journal, SQLite v3 migration, per-connection busy timeout and rollback coverage. |
| 2 | Controller boundary for project setup, dispatch, revision, permissions, stop, review, restart reconciliation and export. The existing local-start and local-revise subprocesses provide per-run supervision independently of the TUI. They use the existing SQLite command/state channel and authenticate to the private native OpenCode server. |
| 3 | Project and worker snapshot, current phase, unknown usage, permission state and CLI parity. A busy read preserves the activity display. |
| 4?5 | Textual package cutover, activity stream, durable replay and workflow navigation. The TUI retains dedicated Candidate, Session activity and Permissions tabs for detailed views. |
| 6?7 | Project brief form, fixed configured model, task description and allowed paths, optional check commands, prompt shortcuts and worker status. Reference-file mentions are passed as project context in the task text. |
| 8 | Live edit permissions, reconnect, and stop while waiting. The active owner issues an authenticated native interrupt and waits for idle and server teardown. Stale owners cannot be signalled by PID from the dashboard. |
| 9 | Candidate, full diff, per-command verdict, typed approval, revision command and Git publication recovery. |
| 10 | Planning and Artifacts views report that their workflows are forthcoming. |
| 11 | Import-boundary tests and snapshot CLI. |

Verification passed with 30 application tests and six OpenCode feasibility tests. The live checks used the pinned Windows OpenCode build.

- A task launched from the 80?26 Textual dashboard created a scoped permission request. A second dashboard found that same request after closing the first. Allow once resumed the edit, the Python contents check passed, and typed acceptance published commit `3194c91a20af29e7afa62a7e69ef79ef500c96a3` in the disposable project.
- A separate denial trial left the file absent. A two-edit trial generated distinct requests in one session and only the approved file was created.
- An interrupt while awaiting permission was confirmed. The requested file remained absent.
- The native client authenticated to the selected session using the same connection parameters as Open OpenCode session. Native window placement and the VS Code checkout button have not been exercised interactively.

The non-isolated Windows experiment is the acceptance environment for this MVP. After an abrupt controller loss, DevOS keeps an unresolved run occupied instead of guessing which process to terminate. Automated recovery for such losses and the full product planning engine remain future work.

## Target Layout

```text
◆ devos  v0.1.0   LOCAL-WINDOWS   1/3 active   usage UNKNOWN   head 82a39d1
[1 Init] [2 Meeting: N/I] [3 Artifacts: N/I] [●4 Build] [5 Merge]
──────────────────────────────────────────────────────────────────────────────
● project opened  C:\work\app
│ D1  task01  /api/parser/*  session ses_...  model opencode/...
▸ tool  write api/parser/routes.py (+64)
● permission required  pip install docling   [Y] once  [N] deny
✓ candidate f55c3cae  base 82a39d1  checks PASS
──────────────────────────────────────────────────────────────────────────────
> _
[0-3] workers  [F1-F5] phases  [/] commands  [@] files  [Ctrl+C] stop  [?] help
```

## File Structure

```text
devos/
  journal.py            # NEW: typed event envelope, schema, append/read
  controller.py         # NEW: ControllerAPI, the only public command surface
  readmodel.py          # NEW: ProjectSnapshot, StreamEvent, redaction, phase
  tui/
    __init__.py         # NEW: exports DevOSApp; transitional legacy Dashboard until Task 9
    app.py              # NEW: app shell, bindings, poller, command dispatch
    widgets.py          # NEW: header, phase rail, worker bar, prompt bar
    stream.py           # NEW: StreamView and block widgets
    prompt.py           # NEW: /command and @file parser
    styles.tcss         # NEW: borderless theme
    screens/
      __init__.py       # NEW
      init.py           # NEW: Phase 1
      build.py          # NEW: Phase 4
      permissions.py    # NEW: permission card
      stop.py           # NEW: stop confirmation
      merge.py          # NEW: Phase 5
      meeting.py        # NEW: Phase 2 surface (N/I)
      artifacts.py      # NEW: Phase 3 surface (N/I)
  tui.py                # OLD module: renamed to tui_legacy.py in Task 4, so it no longer exists
  tui_legacy.py         # LEGACY (temporary): old tabbed Dashboard, deleted at Task 9 cutover
  __main__.py           # MODIFY: tui + snapshot commands
tests/
  test_journal.py       # NEW
  test_controller_api.py# NEW
  test_readmodel.py     # NEW
  test_tui_shell.py     # NEW
  test_tui_stream.py    # NEW
  test_tui_init.py      # NEW
  test_tui_build.py     # NEW
  test_tui_prompt.py    # NEW
  test_tui_permissions.py # NEW
  test_tui_stop.py      # NEW
  test_tui_merge.py     # NEW
  test_tui_not_implemented.py # NEW
  test_boundary.py      # NEW
  tui_helpers.py        # NEW: stream text, seed helpers
```

---

### Task 0: Inspect the existing workspace

- [x] Record the existing project location, Git status if available, existing files, test command and Python/OpenCode versions without changing them.
- [x] If the source folder is not a Git repository, record that fact. Do not initialize a repository, write an ignore file, stage files or create a baseline commit as an implementation prerequisite.
- [x] Preserve user files and use disposable fixture repositories for tests. A separate, reviewed source-control decision can be made if needed.

---

### Task 1: Typed journal and schema migration

**Files:**
- Create: `devos/journal.py`
- Create: `tests/test_journal.py`
- Modify: `devos/store.py` (migration to `user_version=3`)

**Interfaces:**
- Consumes: `devos.store.database`
- Produces:
  - `devos.journal.SCHEMA_VERSION = 1`
  - `devos.journal.SCHEMA` (SQL for `journal`)
  - `JournalEvent(seq, schema_version, occurred, actor_kind, actor_id, type, task, attempt, session, payload)`
  - `append(db, *, actor_kind, actor_id, type, task=None, attempt=None, session=None, payload=None, now=None) -> JournalEvent`
  - `read_since(db, cursor=0, limit=500) -> list[JournalEvent]`
  - `latest_seq(db) -> int`

- [x] **Step 1: Write the failing tests**

```python
# tests/test_journal.py
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from devos.journal import append, latest_seq, read_since
from devos.store import SCHEMA, database

class JournalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "state.db"

    def test_append_read_and_cursor(self):
        with database(self.path, initialize=True) as db:
            first = append(db, actor_kind="operator", actor_id="human",
                           type="PROJECT_OPENED", payload={"folder": "C:/x"})
            db.commit()
            second = append(db, actor_kind="controller", actor_id="devos",
                            type="TASK_DISPATCHED", task="task01", payload={})
            db.commit()
            self.assertEqual((first.seq, second.seq), (1, 2))
            self.assertEqual([e.seq for e in read_since(db, 0)], [1, 2])
            self.assertEqual([e.seq for e in read_since(db, 1)], [2])
            self.assertEqual(latest_seq(db), 2)

    def test_v2_database_migrates_to_v3(self):
        from devos.delivery import SCHEMA as DELIVERY
        conn = sqlite3.connect(self.path)
        conn.executescript(SCHEMA)
        conn.executescript("BEGIN IMMEDIATE;\n" + DELIVERY + "\nPRAGMA user_version=2; COMMIT;")
        conn.close()
        with database(self.path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
            self.assertEqual(db.execute("SELECT count(*) FROM journal").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM project_setting").fetchone()[0], 0)

    def test_unknown_actor_rejected(self):
        with database(self.path, initialize=True) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                append(db, actor_kind="model", actor_id="x", type="X")

    def test_secret_payload_rejected(self):
        with database(self.path, initialize=True) as db:
            with self.assertRaises(ValueError):
                append(db, actor_kind="operator", actor_id="human",
                       type="X", payload={"api_key": "sk-live"})

    def test_every_connection_sets_busy_timeout(self):
        with database(self.path, initialize=True) as db:
            self.assertEqual(db.execute("PRAGMA busy_timeout").fetchone()[0], 5000)
        with database(self.path) as db:
            self.assertEqual(db.execute("PRAGMA busy_timeout").fetchone()[0], 5000)
```

- [x] **Step 2: Run to verify failure**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_journal.py" -v`
Expected: FAIL with `ModuleNotFoundError: devos.journal`.

- [x] **Step 3: Implement `devos/journal.py`**

```python
from dataclasses import dataclass
import json
import time

SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE IF NOT EXISTS journal(
    seq INTEGER PRIMARY KEY,
    schema_version INTEGER NOT NULL,
    occurred INTEGER NOT NULL,
    actor_kind TEXT NOT NULL CHECK(actor_kind IN ('controller','developer','operator','executor')),
    actor_id TEXT NOT NULL,
    type TEXT NOT NULL,
    task TEXT,
    attempt TEXT,
    session TEXT,
    payload TEXT NOT NULL
);
"""

@dataclass(frozen=True)
class JournalEvent:
    seq: int
    schema_version: int
    occurred: int
    actor_kind: str
    actor_id: str
    type: str
    task: str | None
    attempt: str | None
    session: str | None
    payload: dict

def append(db, *, actor_kind, actor_id, type, task=None, attempt=None, session=None, payload=None, now=None):
    # Insert and return the row; the caller owns the commit.
    ...

def read_since(db, cursor=0, limit=500):
    ...

def latest_seq(db):
    ...
```

`append` must JSON-encode `payload` with `sort_keys=True` and `default=str`, and must raise `ValueError` if any payload key matches `(api_?key|token|secret|password|authorization)`. `read_since` must decode and return dataclasses ordered by `seq`.

- [x] **Step 4: Migrate `devos/store.py`**

First, make every connection wait for the writer instead of failing immediately. `database()` must run these pragmas on **every** connection, read-only and read-write, before any query:

```python
connection.execute("PRAGMA busy_timeout=5000")
connection.execute("PRAGMA foreign_keys=ON")
```

`busy_timeout` is per-connection, not stored in the file, so setting it once in `initialize` is not enough. Without it, the 0.5 s poller and the dispatch worker raise `sqlite3.OperationalError: database is locked` on Windows even under WAL.

Then add the v3 migration path:

```python
from .journal import SCHEMA as JOURNAL_SCHEMA
# inside database(), after the v2 migration:
if version < 3:
    connection.executescript(
        "BEGIN IMMEDIATE;\n" + JOURNAL_SCHEMA +
        "\nCREATE TABLE IF NOT EXISTS project_setting(key TEXT PRIMARY KEY, value TEXT NOT NULL);"
        "\nPRAGMA user_version=3; COMMIT;"
    )
```

Accept versions `1, 2, 3`; reject anything else. A fresh `initialize=True` database ends at version 3.

- [x] **Step 5: Run the journal tests**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_journal.py" -v`
Verified: six tests passed, including rollback of a state change and its journal event.

- [x] **Step 6: Run the full suite**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`
Expected: all existing tests PASS (6 controller + 3 local + 3 permissions + 3 delivery, or the current count).

- [x] **Step 7: Record verification**

The workspace has Git and the configured OpenCode launcher. The source folder sits outside a Git worktree. Python 3.12.6 ran the 24-test suite successfully. The preliminary migration test exposed an open SQLite handle during Windows fixture cleanup, which was corrected before the passing run.

---

### Task 2: `ControllerAPI` boundary and journal threading

**In progress.** The existing TUI saves the project and queues permission decisions through ControllerAPI. Both paths record typed journal events in the transaction that updates SQLite. Dispatch, revision, acceptance and the remaining controller paths still need integration.

**Files:**
- Create: `devos/controller.py`
- Create: `tests/test_controller_api.py`
- Modify: `devos/local_run.py`, `devos/permissions.py`, `devos/delivery.py`

**Interfaces:**
- Consumes: Task 1; `store`, `local_run`, `permissions`, `delivery`.
- Produces:
  - `ControllerError(Exception)` with `code: str`
  - `BlockedError(ControllerError)` constructed as `BlockedError(code, message)`
  - `ControllerAPI(db_path: Path, *, turn_runner=None)`
  - `doctor() -> dict`
  - `snapshot() -> ProjectSnapshot` (Task 3; until then return a dict)
  - `snapshot_dict() -> dict`
  - `legacy_status() -> dict` (same shape as `store.status`)
  - `stream(cursor=0) -> list[JournalEvent]`
  - `open_project(folder, description, **settings) -> dict`
  - `set_settings(**values) -> dict`
  - `dispatch_task(task, description, files, checks) -> dict`
  - `revise_task(task, feedback, expected_candidate=None) -> dict`
  - `accept_task(task, candidate) -> dict`
  - `answer_permission(key, decision) -> dict`
  - `advance_delivery(scenario=None) -> dict`
  - `cancel_task(task) -> dict` (Task 8)
  - `stop_all() -> dict` (Task 8)
  - `export_report() -> str`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_controller_api.py
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from devos import local_run
from devos.controller import BlockedError, ControllerAPI
from devos.delivery import git
from devos.store import database

class ControllerAPITests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "state.db"
        self.project = self.root / "fixture"
        git(self.root, "init", str(self.project))
        git(self.project, "commit", "--allow-empty", "-m", "seed")

    def fake_turn(self, db, task, revision=None, expected_candidate=None):
        row = local_run.taskrow(db, task)
        (Path(row["workspace"]) / "new.txt").write_text("hello")
        local_run.capture(db, row, local_run.contract(row["contract"]))
        db.execute("UPDATE local_task SET state='Awaiting review' WHERE id=?", (task,))
        db.commit()

    def test_open_project_writes_journal(self):
        api = ControllerAPI(self.path)
        api.open_project(str(self.project), "Build a demo", model="opencode/x", budget="1000")
        types = [e.type for e in api.stream(0)]
        self.assertIn("PROJECT_OPENED", types)
        self.assertEqual(api.snapshot_dict()["project"]["folder"], str(self.project.resolve()))

    def test_dispatch_uses_injected_turn_runner_and_journals(self):
        api = ControllerAPI(self.path, turn_runner=self.fake_turn)
        api.open_project(str(self.project), "Build a demo")
        result = api.dispatch_task("task01", "Create new.txt", ["new.txt"], [])
        self.assertEqual(result["tasks"][0]["state"], "Awaiting review")
        types = [e.type for e in api.stream(0)]
        for expected in ("TASK_DISPATCHED", "CANDIDATE_SUBMITTED"):
            self.assertIn(expected, types)

    def test_accept_requires_current_candidate(self):
        api = ControllerAPI(self.path, turn_runner=self.fake_turn)
        api.open_project(str(self.project), "Build a demo")
        api.dispatch_task("task01", "Create new.txt", ["new.txt"], [])
        with self.assertRaises(BlockedError) as caught:
            api.accept_task("task01", "0" * 40)
        self.assertEqual(caught.exception.code, "STALE_CANDIDATE")

    def test_permission_decision_writes_journal(self):
        # Seed a local_task and a pending permission row, then decide through the API.
        ...

    def test_delivery_step_writes_journal(self):
        api = ControllerAPI(self.path)
        api.advance_delivery("single")
        self.assertIn("DELIVERY_EVENT", [e.type for e in api.stream(0)])
```

- [ ] **Step 2: Run to verify failure**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_controller_api.py" -v`
Expected: FAIL with `ModuleNotFoundError: devos.controller`.

- [ ] **Step 3: Implement `ControllerAPI`**

Rules for every mutating method:

`ControllerAPI.__init__` creates the schema if the database does not exist (`with database(self.db_path, initialize=True): pass`) so `stream()` and `snapshot()` work on first launch. It must not create a project or write a journal row.

```python
def open_project(self, folder, description, **settings):
    target = Path(folder).expanduser().resolve(strict=True)
    if not target.is_dir():
        raise BlockedError("INVALID_PATH", "Project folder does not exist")
    with database(self.db_path, initialize=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        self._assert_single_project(db, target)
        db.execute("INSERT OR REPLACE INTO project_setting VALUES('folder',?)", (str(target),))
        db.execute("INSERT OR REPLACE INTO project_setting VALUES('description',?)", (description,))
        for key, value in settings.items():
            db.execute("INSERT OR REPLACE INTO project_setting VALUES(?,?)", (key, str(value)))
        journal.append(db, actor_kind="operator", actor_id="human",
                       type="PROJECT_OPENED", payload={"folder": str(target)})
    return self.snapshot_dict()
```

`dispatch_task` records the approved contract and reserves the task with its journal event in one SQLite transaction. A separate supervised controller process prepares the checkout and runs the turn. Record preparation and dispatch outcomes explicitly. On restart, reconcile interrupted preparation without duplicate launches. The TUI submits the command and reconnects to the controller without owning its lifetime.

`accept_task` maps `local_run.accept`'s `ValueError` to `BlockedError("STALE_CANDIDATE", ...)`. `revise_task` maps to `BlockedError("STALE_CANDIDATE", ...)` when `expected_candidate` differs.

- [ ] **Step 4: Thread the journal into the domain modules**

Add `from .journal import append as journal_append` and append inside the existing transaction:

| Module | Function | Event type |
|---|---|---|
| `local_run` | `prepare` | `TASK_DISPATCHED` |
| `local_run` | `log` | `TOOL_OBSERVED` |
| `local_run` | `capture` | `CANDIDATE_SUBMITTED` |
| `local_run` | `turn` failure | `TASK_BLOCKED` |
| `local_run` | `accept` | `INTEGRATION_PUBLISHED` |
| `permissions` | `reconcile` insert | `PERMISSION_REQUESTED` |
| `permissions` | `decide` | `PERMISSION_DECIDED` |
| `delivery` | `evidence` | `DELIVERY_EVENT` |

Payloads carry only IDs, paths, SHAs, verdicts, and short messages. Never carry raw command output or secrets. `delivery.evidence` is the one exception: its payload is `{"state": ..., "detail": ...}`, and `detail` may contain a diff because the merge view must show it. A diff is repository content, not shell output or a secret.

- [ ] **Step 5: Run the API tests**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_controller_api.py" -v`
Expected: 5 tests PASS.

- [ ] **Step 6: Run the full suite**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`
Expected: all PASS. If a legacy test fails because `journal.append` is missing the table, confirm it opens the DB through `store.database`.

- [ ] **Step 7: Record verification**

```bash
```

---

### Task 3: Read model and phase derivation

**Files:**
- Create: `devos/readmodel.py`
- Create: `tests/test_readmodel.py`

**Interfaces:**
- Consumes: Task 1/2.
- Produces:
  - `Worker(id, status, task, session, usage)`
  - `TaskView(id, state, base, candidate, patch, scope, checks)`
  - `PermissionView(key, task, session, action, resources, state)`
  - `StreamEvent(seq, occurred, type, actor_kind, actor_id, task, session, title, body, severity, collapsible, payload)`
  - `ProjectSnapshot(project, settings, doctor, mode, phase, workers, tasks, permissions, usage, artifacts, integration, cursor, errors)` with `.to_dict()`
  - `build_snapshot(db_path: Path) -> ProjectSnapshot`
  - `derive_phase(tasks, delivery, project, meeting=None, artifacts=None) -> str`
  - `redact(value) -> value`
  - `ReadModelBusy(RuntimeError)` with `.code = "DB_BUSY"`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_readmodel.py
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from devos.readmodel import ReadModelBusy, build_snapshot, derive_phase, redact
from devos.store import database

class ReadModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "state.db"

    def test_empty_is_init_and_usage_unknown(self):
        snap = build_snapshot(self.path)
        self.assertEqual(snap.phase, "INIT")
        self.assertEqual(snap.workers, [])
        self.assertEqual(snap.usage["status"], "UNKNOWN")
        self.assertEqual(snap.cursor, 0)

    def test_running_task_is_build(self):
        with database(self.path, initialize=True) as db:
            db.executescript("""CREATE TABLE local_task(
                id TEXT PRIMARY KEY, project TEXT, workspace TEXT, base TEXT,
                contract TEXT, digest TEXT, state TEXT, session TEXT,
                candidate TEXT, patch TEXT);""")
            db.execute("INSERT INTO local_task VALUES('task01','p','w','b','c','d','Running',NULL,NULL,'')")
            db.commit()
        self.assertEqual(build_snapshot(self.path).phase, "BUILD")

    def test_awaiting_review_is_merge(self):
        # Same seed with state='Awaiting review'.
        ...

    def test_redact_hides_secrets(self):
        payload = {"api_key": "sk-live", "nested": {"password": "x"}, "path": "a.py"}
        self.assertEqual(redact(payload)["api_key"], "[REDACTED]")
        self.assertEqual(redact(payload)["nested"]["password"], "[REDACTED]")
        self.assertEqual(redact(payload)["path"], "a.py")

    def test_locked_database_raises_db_busy(self):
        with database(self.path, initialize=True):
            pass
        with patch("devos.readmodel.sqlite3.connect",
                   side_effect=sqlite3.OperationalError("database is locked")):
            with self.assertRaises(ReadModelBusy) as caught:
                build_snapshot(self.path)
        self.assertEqual(caught.exception.code, "DB_BUSY")
```

- [ ] **Step 2: Run to verify failure**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_readmodel.py" -v`
Expected: FAIL with `ModuleNotFoundError: devos.readmodel`.

- [ ] **Step 3: Implement `devos/readmodel.py`**

`build_snapshot` opens the DB read-only when it exists, otherwise returns an `INIT` snapshot. It reads `project_setting`, `attempt`, `local_task`, `local_permission`, `delivery_*`, and `journal`; it never writes. It retries a `sqlite3.OperationalError` whose message contains `locked` or `busy` up to 3 times with a 50 ms sleep; if the database is still busy it raises `ReadModelBusy` (`.code = "DB_BUSY"`). `ControllerAPI.snapshot()` maps that to `BlockedError("DB_BUSY", ...)`, and `ControllerAPI.stream()` maps a `sqlite3.OperationalError` containing `locked`/`busy` the same way. The TUI shows a transient statusbar message and leaves `cursor` and the stream untouched. `derive_phase` order:

```text
INIT       no project and no tasks and no delivery
MEETING    an open meeting exists (future)
ARTIFACTS  unapproved artifacts exist (future)
BUILD      any local task state == Running
MERGE      any task in Awaiting review / Blocked, or any delivery run
MERGE      all tasks Accepted
BUILD      project exists, no tasks
```

`usage` is `{"actual_tokens": int, "unknown_tokens": bool, "limit": str|None, "status": "UNKNOWN"|"OK"}`. `status` is `UNKNOWN` when any attempt has `tokens IS NULL` or no limit is configured.

`workers` always has four entries: index `0` is `Orchestrator`, then `D1`–`D3`. `Worker.status` is derived from real state, never a step count: no active task → `IDLE`; a `local_task` in `Running` → `RUN`; a pending `local_permission` for that task → `PERM!`; `Awaiting review` → `REVIEW`; `Blocked` → `BLOCKED`; stop requested but not confirmed → `STOPPING`; stop failed verification → `CANCELLED_UNCONFIRMED`; anything unrecognized → `UNKNOWN`. D2/D3 show `IDLE` unless a legacy `attempt` row is live, in which case they show `RUN`.

- [ ] **Step 4: Run the read-model tests**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_readmodel.py" -v`
Expected: 5 tests PASS.

- [ ] **Step 5: Record verification**

```bash
```

---

### Task 4: TUI shell, theme, and transitional shim

**Files:**
- Create: `devos/tui/__init__.py`, `devos/tui/app.py`, `devos/tui/widgets.py`, `devos/tui/styles.tcss`
- Rename: `devos/tui.py` → `devos/tui_legacy.py` (`git mv`)
- Create: `tests/tui_helpers.py`, `tests/test_tui_shell.py`
- Do **not** modify `devos/__main__.py` or the five legacy TUI tests in this task. They migrate in Tasks 6–9.

**Interfaces:**
- Consumes: Task 2/3.
- Produces:
  - `DevOSApp(db_path: Path, *, turn_runner=None)`
  - Transitional `Dashboard` (still the legacy class until Task 9)
  - Widget IDs: `#header`, `#phases`, `#stream`, `#workers`, `#prompt`, `#statusbar`
  - `DevOSApp.stream_text() -> str`
  - `DevOSApp.submit_prompt(text: str) -> None`
  - `DevOSApp.refresh_view() -> None`

- [ ] **Step 1: Write the failing shell test**

```python
# tests/test_tui_shell.py
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from textual.widgets import Input, Static

from devos.tui import DevOSApp

class ShellTests(unittest.IsolatedAsyncioTestCase):
    async def test_header_phase_rail_and_prompt(self):
        with TemporaryDirectory() as tmp:
            app = DevOSApp(Path(tmp) / "state.db")
            async with app.run_test(size=(100, 40)) as pilot:
                await pilot.pause()
                self.assertIn("devos", str(app.query_one("#header", Static).render()))
                self.assertIn("Init", str(app.query_one("#phases", Static).render()))
                self.assertIsNotNone(app.query_one("#prompt", Input))
                await pilot.press("q")
```

- [ ] **Step 2: Run to verify failure**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_shell.py" -v`
Expected: FAIL with `ModuleNotFoundError: devos.tui` or `ImportError: cannot import name 'DevOSApp'` (because `devos/tui.py` is still a module).

- [ ] **Step 3: Rename the legacy app and create the package**

Run: `git mv devos/tui.py devos/tui_legacy.py`

Create `devos/tui/__init__.py`. It must keep the legacy `Dashboard` import alive so the five legacy tests and the CLI keep working until the Task 9 cutover:

```python
from .app import DevOSApp
from ..tui_legacy import Dashboard  # TEMPORARY: removed in Task 9
__all__ = ["DevOSApp", "Dashboard"]
```

`devos/tui_legacy.py` keeps its old contents unchanged. Do not touch `devos/__main__.py`; it still does `from .tui import Dashboard`, which now resolves to the legacy class through the package.

- [ ] **Step 4: Implement the shell**

`DevOSApp.compose` yields, in order: `HeaderBar(id="header")`, `PhaseRail(id="phases")`, `VerticalScroll(id="stream")`, `WorkerBar(id="workers")`, `Input(id="prompt")`, `StatusBar(id="statusbar")`. Task 5 replaces the `VerticalScroll` with `StreamView`. `#prompt` is docked to the bottom. `#stream` takes `height: 1fr`.

Bindings use `textual.binding.Binding` so stop can beat focused inputs:

```python
BINDINGS = [
    Binding("ctrl+c", "stop", "Stop", priority=True, show=True),
    Binding("ctrl+x", "stop", "Stop", priority=True, show=True),
    Binding("q", "quit", "Quit"),
    Binding("r", "refresh", "Refresh"),
    Binding("f1", "phase(1)", "Init"),
    Binding("f2", "phase(2)", "Meeting"),
    Binding("f3", "phase(3)", "Artifacts"),
    Binding("f4", "phase(4)", "Build"),
    Binding("f5", "phase(5)", "Merge"),
    Binding("0", "worker(0)", "Orchestrator"),
    Binding("1", "worker(1)", "D1"),
    Binding("2", "worker(2)", "D2"),
    Binding("3", "worker(3)", "D3"),
    Binding("question_mark", "help", "Help"),
    Binding("escape", "close_modal", "Close"),
]
```

`priority=True` is required: without it a focused `Input`/`TextArea` consumes `ctrl+c` as copy and the app never sees the stop request. `ctrl+x` is the fallback for terminals that intercept `ctrl+c` before Textual. Task 8 wires `action_stop` to `StopScreen` and tests it while `#prompt` has focus.

`on_mount` creates `self.api = ControllerAPI(self.path, turn_runner=self.turn_runner)`, calls `self.replay()`, and starts `self.set_interval(0.5, self.poll)`.

`poll` reads `self.api.stream(self.cursor)`, appends blocks through the stream view, and updates `self.cursor`. If the read raises `BlockedError("DB_BUSY", ...)`, set a statusbar message and return without advancing `cursor` or clearing the stream.

`devos/tui/__init__.py` at this point is the transitional shim from Step 3. Do not set `Dashboard = DevOSApp` yet.

- [ ] **Step 5: Add the stream-text helper**

Create `tests/tui_helpers.py`:

```python
def stream_text(app) -> str:
    return "\n".join(str(block.render()) for block in app.query("#stream > *"))
```

- [ ] **Step 6: Run the shell test and the full suite**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_shell.py" -v`
Expected: 1 test PASS.

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`
Expected: all PASS. The five legacy TUI tests still import `Dashboard`, which is still the legacy class, so they are untouched and green.

- [ ] **Step 7: Record verification**

```bash
```

---

### Task 5: Stream replay and block rendering

**Files:**
- Create: `devos/tui/stream.py`
- Create: `tests/test_tui_stream.py`
- Modify: `devos/tui/app.py`

**Interfaces:**
- Consumes: Task 3/4.
- Produces:
  - `StreamView(VerticalScroll)` with `append_events(events)`, `text()`, `clear_stream()`
  - `block_for(event: StreamEvent) -> Widget`
  - `GenericBlock`, `SystemBlock`, `ToolBlock`, `MessageBlock`, `ErrorBlock`, `NotImplementedBlock`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_tui_stream.py
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from devos.journal import append
from devos.store import database
from devos.tui import DevOSApp

class StreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_replay_and_no_duplicate_on_poll(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.db"
            with database(path, initialize=True) as db:
                append(db, actor_kind="controller", actor_id="devos",
                       type="TASK_DISPATCHED", task="task01",
                       payload={"detail": "scope new.txt"})
                db.commit()
            app = DevOSApp(path)
            async with app.run_test() as pilot:
                await pilot.pause()
                self.assertEqual(app.cursor, 1)
                self.assertEqual(app.stream_text().count("task01"), 1)
                await pilot.pause()
                self.assertEqual(app.stream_text().count("task01"), 1)

    async def test_unknown_event_renders_generic(self):
        ...
        self.assertIn("MYSTERY_EVENT", app.stream_text())
```

- [ ] **Step 2: Run to verify failure**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_stream.py" -v`
Expected: FAIL with `ModuleNotFoundError: devos.tui.stream`.

- [ ] **Step 3: Implement the block renderer**

First replace the `VerticalScroll(id="stream")` placeholder in `DevOSApp.compose` with `StreamView(id="stream")`; keep the widget id unchanged so the shell test and `tests/tui_helpers.py` keep working.

Map journal types to blocks:

| Type | Block |
|---|---|
| `PROJECT_OPENED`, `SETTINGS_CHANGED` | `SystemBlock` |
| `TASK_DISPATCHED`, `TASK_RUNNING` | `SystemBlock` |
| `TOOL_OBSERVED` | `ToolBlock` (collapsible) |
| `PERMISSION_REQUESTED`, `PERMISSION_DECIDED` | `GenericBlock` in Task 5; Task 8 swaps in `PermissionCard` |
| `CANDIDATE_SUBMITTED`, `CHECK_RECORDED` | `SystemBlock` |
| `INTEGRATION_PUBLISHED` | `SystemBlock` |
| `DELIVERY_EVENT` | `SystemBlock` with `state` and `detail` (a diff may appear in `detail`) |
| `COMMAND_REJECTED`, `BLOCKED_*` | `ErrorBlock` |
| `BLOCKED_NOT_IMPLEMENTED` | `NotImplementedBlock` |
| anything else | `GenericBlock` with the type as title |

Every block carries a left accent bar (`│`), no border, and a timestamp. `ToolBlock` collapses by default and expands on `space`.

- [ ] **Step 4: Run the stream tests**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_stream.py" -v`
Expected: 2 tests PASS.

- [ ] **Step 5: Record verification**

```bash
```

---

### Task 6: Init screen (Phase 1)

**Files:**
- Create: `devos/tui/screens/__init__.py`, `devos/tui/screens/init.py`
- Create: `tests/test_tui_init.py`
- Modify: `devos/tui/app.py`, `tests/test_controller.py`, `tests/test_controller_api.py`

**Interfaces:**
- Consumes: Task 2/4/5.
- Produces:
  - `InitScreen(ModalScreen)` with `#folder`, `#description`, `#model`, `#budget`, `#timezone`, `#context`, `#doctor`, `#save`, `#error`
  - `ControllerAPI.open_project(folder, description, **settings)`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_tui_init.py
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from textual.widgets import Input, TextArea

from devos.tui import DevOSApp

class InitTests(unittest.IsolatedAsyncioTestCase):
    async def test_first_run_opens_init_and_saves(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "app"
            project.mkdir()
            app = DevOSApp(root / "state.db")
            async with app.run_test() as pilot:
                await pilot.pause()
                self.assertIsNotNone(app.query_one("#folder", Input))
                app.screen.query_one("#folder", Input).value = str(project)
                app.screen.query_one("#description", TextArea).text = "Build a demo"
                app.screen.query_one("#model", Input).value = "opencode/deepseek-v4.1-flash-free"
                app.screen.query_one("#budget", Input).value = "100000"
                await pilot.click("#save")
                await pilot.pause()
                self.assertEqual(app.api.snapshot().project["folder"], str(project.resolve()))
                self.assertEqual(app.api.snapshot().settings["model"], "opencode/deepseek-v4.1-flash-free")

    async def test_invalid_folder_does_not_save(self):
        ...
```

- [ ] **Step 2: Run to verify failure**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_init.py" -v`
Expected: FAIL.

- [ ] **Step 3: Implement `InitScreen`**

The screen shows a doctor card with `mode`, `opencode`, `git`, `sandbox`, `live_enabled`, and `provider_readiness`. `sandbox=unverified` and `live_enabled=false` render as amber/`!`, never green. The save button calls `app.api.open_project(...)`; a `BlockedError` renders in `#error` and the modal stays open.

On first run (`phase == INIT`), `DevOSApp.on_mount` pushes `InitScreen`.

Because `InitScreen` is now modal on first run, update `tests/test_tui_shell.py` to dismiss it (`await pilot.press("escape")`) before asserting on `#prompt`, or seed a project so `phase != INIT`.

- [ ] **Step 4: Run the init tests**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_init.py" -v`
Expected: 2 tests PASS.

- [ ] **Step 5: Migrate the legacy init test**

Delete `test_tui_reads_cli_state_on_refresh` from `tests/test_controller.py`. Split its two concerns across the right layers instead of pointing the old assertions at the new widgets:

1. **Project save** is already covered by `test_first_run_opens_init_and_saves` above (folder + description through `InitScreen`).
2. **CLI-state projection** moves to `tests/test_controller_api.py` as a non-async test, because the new TUI never reads the legacy `attempt`/`event` tables directly:

```python
def test_legacy_status_reflects_cli_attempts(self):
    api = ControllerAPI(self.path)
    with database(self.path, initialize=True) as db:
        attempt = start(db, "D2", "review", 60)
    report = api.legacy_status()
    self.assertIn(attempt, [row["id"] for row in report["attempts"]])
    self.assertEqual(api.snapshot().usage["status"], "UNKNOWN")
    self.assertEqual(report["active"], 1)
    self.assertEqual(report["capacity"], 3)
    with database(self.path) as db:
        transition(db, attempt, "confirm", tokens=0)
    self.assertEqual(api.legacy_status()["attempts"][0]["tokens"], 0)
```

Import `start` and `transition` in that test module. Keep the `1/3` and `0 tokens` facts here; they are controller/read-model facts, not widget facts.

- [ ] **Step 6: Run the full suite**

```bash
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

---

### Task 7: Build screen, prompt parser, and worker tabs

**Files:**
- Create: `devos/tui/prompt.py`, `devos/tui/screens/build.py`
- Create: `tests/test_tui_prompt.py`, `tests/test_tui_build.py`
- Modify: `devos/tui/app.py`, `devos/tui/widgets.py`, `tests/test_controller.py`

**Interfaces:**
- Consumes: Task 2/4/5/6.
- Produces:
  - `Prompt(command: str|None, args: list[str], text: str, mentions: list[str])`
  - `parse_prompt(text: str) -> Prompt`
  - `AssignmentScreen(ModalScreen)` with `#task-description`, `#task-files`, `#task-checks`, `#dispatch`, `#task-error`
  - `WorkerBar` with `set_workers(workers, selected)`

- [ ] **Step 1: Write the failing parser tests**

```python
# tests/test_tui_prompt.py
import unittest
from devos.tui.prompt import parse_prompt

class PromptTests(unittest.TestCase):
    def test_command_and_mentions(self):
        prompt = parse_prompt('/task Build parser @api_spec.yaml @"docs/my file.md"')
        self.assertEqual(prompt.command, "task")
        self.assertEqual(prompt.mentions, ["api_spec.yaml", "docs/my file.md"])
        self.assertEqual(prompt.text, "Build parser")

    def test_plain_text_is_a_message(self):
        self.assertIsNone(parse_prompt("hello").command)

    def test_unknown_command_rejected_by_app(self):
        ...
```

- [ ] **Step 2: Run to verify failure**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_prompt.py" -v`
Expected: FAIL.

- [ ] **Step 3: Implement the parser and build screen**

Supported commands: `/init`, `/task`, `/run`, `/stop`, `/cancel`, `/accept`, `/revise`, `/permission`, `/diff`, `/doctor`, `/export`, `/meeting`, `/artifacts`, `/skills`, `/help`. Unknown commands raise `BlockedError("UNKNOWN_COMMAND", ...)`.

`/task <description>` opens `AssignmentScreen` with the description prefilled. The screen builds `files` from one relative path per line and `checks` from a JSON list. It validates the input and submits the request to the independent controller. A background UI worker keeps the interface responsive while awaiting the command response.

`WorkerBar` renders only real state from `ProjectSnapshot.workers`, one segment per worker:

```text
[0 Orchestrator] [1 D1 · RUN] [2 D2 · PERM!] [3 D3 · IDLE]
```

Allowed status labels: `IDLE`, `RUN`, `PERM!`, `REVIEW`, `BLOCKED`, `STOPPING`, `CANCELLED_UNCONFIRMED`, `UNKNOWN`. There is **no** `3/5`-style progress: the controller does not know a total number of steps, so a fraction would be invented. `Worker.status` is already one of these labels from Task 3. Pressing `0`–`3` sets `app.selected_worker`; `StreamView` filters to that worker when not `0`.

Add this assertion to `tests/test_tui_build.py`:

```python
import re
...
bar = str(app.query_one("#workers", Static).render())
self.assertIsNone(re.search(r"\d+/\d+", bar), bar)
self.assertIn("REVIEW", bar)
```

While the turn is running the same slot reads `RUN`; after `wait_for_complete` the task is `Awaiting review`, so the build test asserts `REVIEW`. Add a separate seeded-Running assertion if you want to pin `RUN` directly.

- [ ] **Step 4: Write the failing build test**

```python
# tests/test_tui_build.py
async def test_dispatch_and_worker_tab(self):
    app = DevOSApp(self.path, turn_runner=self.fake_turn)
    async with app.run_test() as pilot:
        await pilot.pause()
        app.submit_prompt("/task Create new.txt")
        # fill files/checks and dispatch
        app.screen.query_one("#task-files", TextArea).text = "new.txt"
        await pilot.click("#dispatch")
        await app.workers.wait_for_complete()
        self.assertIn("task01", app.stream_text())
        self.assertIn("Awaiting review", app.stream_text())
        await pilot.press("1")
        self.assertIn("new.txt", app.stream_text())
```

Add a `fake_turn(db, task)` helper to `tests/test_tui_build.py` (same body as `test_controller_api.py`): write `new.txt` in the workspace, call `local_run.capture`, and set `state='Awaiting review'`. Both build tests use it as `turn_runner`.

- [ ] **Step 5: Run the build tests**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_build.py" -v`
Expected: 1 test PASS.

- [ ] **Step 6: Migrate the legacy build test**

Delete `test_assignment_requires_explicit_start_and_valid_paths` from `tests/test_controller.py` and move its behavior into `tests/test_tui_build.py`. Do not patch a `launch_assignment` method that no longer exists; drive the real controller and inspect the contract it writes:

```python
async def test_assignment_rejects_outside_paths_and_dispatches(self):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        project = root / "app"
        project.mkdir()
        app = DevOSApp(root / "state.db", turn_runner=self.fake_turn)
        async with app.run_test(size=(100, 40)) as pilot:
            await pilot.pause()
            app.screen.query_one("#folder", Input).value = str(project)
            app.screen.query_one("#description", TextArea).text = "Project context"
            await pilot.click("#save")
            app.submit_prompt("/task Implement my task")
            await pilot.pause()
            app.screen.query_one("#task-files", TextArea).text = "../outside"
            await pilot.click("#dispatch")
            await pilot.pause()
            with database(app.path) as db:
                self.assertIsNone(db.execute("SELECT id FROM local_task").fetchone())
            app.screen.query_one("#task-files", TextArea).text = "hello.py"
            await pilot.click("#dispatch")
            await app.workers.wait_for_complete()
        with database(app.path) as db:
            row = db.execute("SELECT * FROM local_task WHERE id='task01'").fetchone()
        text = row["contract"]
        self.assertEqual(contract(text)["files"], ["hello.py"])
        self.assertIn("Implement my task", text)
        self.assertIn("Project context", text)
```

Import `contract` from `devos.local_run`, `database` from `devos.store`, and `Input`/`TextArea` from `textual.widgets` in `tests/test_tui_build.py`.

- [ ] **Step 7: Run the full suite**

```bash
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

---

### Task 8: Permission card, cancel, and stop

**Files:**
- Create: `devos/tui/screens/permissions.py`, `devos/tui/screens/stop.py`
- Create: `tests/test_tui_permissions.py`, `tests/test_tui_stop.py`
- Modify: `devos/controller.py`, `devos/local_run.py`, `devos/tui/app.py`, `devos/tui/stream.py`, `tests/test_permissions.py`

**Interfaces:**
- Consumes: Task 2/4/5/7.
- Produces:
  - `PermissionCard` with `#permission-info`, `#allow-once`, `#deny-edit`
  - `StopScreen` with `#stop-info`, `#stop-confirm`, `#stop-cancel`
  - `ControllerAPI.cancel_task(task) -> dict`
  - `ControllerAPI.stop_all() -> dict`
  - a durable worker record containing task, PID, OS process creation time and run identity

- [ ] **Step 1: Identify and supervise the worker**

Record the worker PID, operating-system process creation time, controller run identity and task before exposing stop. Retain a process handle or Windows Job Object where practical. Before signalling a recorded PID, compare its creation time and run ownership with the persisted identity. If identity cannot be proven, never signal that PID. Record an unconfirmed stop and retain the slot.

On stop, persist STOP_REQUESTED, prevent the worker from submitting a candidate, terminate the verified worker tree and confirm its termination. Persist STOP_CONFIRMED and transition the legacy task to Blocked only after confirmation. If confirmation is unavailable, keep the task Running, record STOP_UNCONFIRMED, and reject late submissions. A restarted controller reconciles the worker identity before any further action.

- [ ] **Step 2: Write the failing tests**

```python
# tests/test_tui_stop.py
async def test_stop_keeps_slot_until_confirmed(self):
    # Seed a Running task with a verified worker identity.
    # Simulate confirmed termination and verify late candidates are rejected.
    result = api.cancel_task("task01")
    self.assertEqual(result["state"], "Blocked")
    # Simulate a reused PID or unconfirmed termination; expect no unsafe kill and state Running.
```

```python
# tests/test_tui_permissions.py
async def test_allow_once_and_twice_rejected(self):
    # Seed local_task + local_permission pending.
    await pilot.click("#allow-once")
    with self.assertRaises(ValueError):
        permissions.decide(db, key, "reject")
    self.assertIn("acknowledged", app.stream_text())
```

```python
# tests/test_tui_stop.py
async def test_ctrl_c_opens_stop_while_prompt_focused(self):
    app = DevOSApp(self.path)
    async with app.run_test() as pilot:
        await pilot.pause()
        app.query_one("#prompt", Input).focus()
        await pilot.press("ctrl+c")
        await pilot.pause()
        self.assertIsNotNone(app.screen.query_one("#stop-confirm", Button))
        await pilot.press("escape")
        app.query_one("#prompt", Input).focus()
        await pilot.press("ctrl+x")
        await pilot.pause()
        self.assertIsNotNone(app.screen.query_one("#stop-confirm", Button))
```

- [ ] **Step 3: Run to verify failure**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_stop.py" -v`
Expected: FAIL.

- [ ] **Step 4: Implement the cards**

`PermissionCard` shows task, session, action, resources, and state. Offer Allow once and Deny for a scoped edit. Command and session-wide permissions require separate design and validation.” Replace the Task 5 `GenericBlock` mapping for `PERMISSION_REQUESTED` / `PERMISSION_DECIDED` in `devos/tui/stream.py` with `PermissionCard`.

`StopScreen` requires the operator to press `#stop-confirm`; it calls `api.stop_all()` and renders each task's confirmed Blocked or stop-unconfirmed state. `DevOSApp.action_stop` pushes `StopScreen`. The `ctrl+c` / `ctrl+x` bindings were registered with `priority=True` in Task 4; that is what makes stop work while `#prompt` (an `Input`) or a `TextArea` has focus, because those widgets otherwise consume `ctrl+c`. Test both keys with focus in Input and TextArea, with modals open and on each screen.

- [ ] **Step 5: Run the tests**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_stop.py" -v`
Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_permissions.py" -v`
Expected: all PASS.

- [ ] **Step 6: Migrate the legacy permission test**

Delete `test_reopen_tui_and_reply_once` from `tests/test_permissions.py` and move its behavior into `tests/test_tui_permissions.py`. Keep the existing `setUp`, `api`, and `sync` helpers; drop the `TabbedContent` activation because the permission card is now inline in the stream:

```python
async def test_reopen_tui_and_reply_once(self):
    app = DevOSApp(self.path)
    async with app.run_test() as pilot:
        await pilot.pause()
        self.assertIn("hello.py", app.stream_text())
        await pilot.click("#allow-once")
        await pilot.pause()
    with database(self.path) as db:
        with self.assertRaisesRegex(ValueError, "already answered"):
            permissions.decide(db, ("instance", "ses_one", "req_1"), "reject")
        self.sync(db)
        self.sync(db)
        self.assertEqual(self.replies, [{"decision": "once"}])
        self.assertEqual(permissions.visible(db, "task01")[0]["state"], "acknowledged")
        self.assertEqual(local_run.taskrow(db, "task01")["state"], "Running")
```

The old test switched tabs because the card lived in a hidden `TabbedContent` pane. The stream-first UI has no hidden pane, so the assertion is simply that the resource text and the `#allow-once` button are present and the decision is applied exactly once.

- [ ] **Step 7: Run the full suite**

```bash
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

---

### Task 9: Merge screen and diff drill-down

**Files:**
- Create: `devos/tui/screens/merge.py`
- Create: `tests/test_tui_merge.py`
- Modify: `devos/tui/app.py`, `devos/tui/__init__.py`, `devos/__main__.py`, `tests/test_local_run.py`, `tests/test_delivery.py`
- Delete: `devos/tui_legacy.py`

**Interfaces:**
- Consumes: Task 2/3/5/7.
- Produces:
  - `MergePanel` with `#merge-summary`, `#merge-checks`, `#accept`, `#revise`, `#diff`
  - `DiffScreen` with `#diff`
  - `ControllerAPI.accept_task(task, candidate)`
  - `ControllerAPI.revise_task(task, feedback, expected_candidate=None)`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_tui_merge.py
async def test_merge_shows_base_candidate_and_checks(self):
    # Seed Awaiting review with base, candidate, patch, and a PASS check.
    app = DevOSApp(self.path)
    async with app.run_test() as pilot:
        await pilot.pause()
        text = app.stream_text()
        for expected in ("base", "candidate", "PASS"):
            self.assertIn(expected, text)

async def test_accept_rejects_changed_candidate(self):
    api = ControllerAPI(self.path)
    with self.assertRaises(BlockedError) as caught:
        api.accept_task("task01", "0" * 40)
    self.assertEqual(caught.exception.code, "STALE_CANDIDATE")
```

- [ ] **Step 2: Run to verify failure**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_merge.py" -v`
Expected: FAIL.

- [ ] **Step 3: Implement the merge panel**

`MergePanel` renders the pipeline `Collect → Verify → Review → Integrate → Published`, per-task contribution status, check verdicts (`PASS`/`FAIL`/`UNKNOWN`/`NOT IMPLEMENTED`), base/head SHA, and the candidate SHA. `#accept` opens a confirmation with `#confirm-input`; on `ACCEPT`, it calls `api.accept_task(task, displayed_candidate)`. `#revise` opens a feedback input and calls `api.revise_task(task, feedback, displayed_candidate)`. `#diff` opens `DiffScreen` with the full patch.

`#accept` is disabled when any required check is `FAIL` or `UNKNOWN`. There is no “rollback” button in the TUI; rollback is a controller operation, not a raw `git reset`.

- [ ] **Step 4: Run the merge tests**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_merge.py" -v`
Expected: 2 tests PASS.

- [ ] **Step 5: Migrate the two legacy merge tests**

**`tests/test_local_run.py::test_exact_acceptance_from_dashboard`** — delete it from `test_local_run.py` and add this to `tests/test_tui_merge.py`. Copy the local-run `setUp` and `prepare` helper from `test_local_run.py` into the merge test class (`TemporaryDirectory`, `git init`, `task01.md`, `live.prepare`) and import `live`, `git`, and `database`:

```python
async def test_exact_acceptance_from_dashboard(self):
    with database(self.path, initialize=True) as db:
        row = self.prepare(db)
        (Path(row["workspace"]) / "new.txt").write_text("hello")
        sha = live.capture(db, row, self.meta)
        db.execute("UPDATE local_task SET state='Awaiting review', session='ses_test'")
        db.commit()
        with self.assertRaisesRegex(ValueError, "Approval"):
            live.accept(db, "task01", row["base"])
    app = DevOSApp(self.path)
    async with app.run_test() as pilot:
        await pilot.pause()
        text = app.stream_text()
        self.assertIn(sha, text)
        self.assertIn(row["workspace"], text)
        await pilot.click("#accept")
        app.screen.query_one("#confirm-input", Input).focus()
        await pilot.press(*"ACCEPT", "enter")
        await app.workers.wait_for_complete()
    with database(self.path) as db:
        self.assertEqual(live.taskrow(db, "task01")["state"], "Accepted")
        self.assertEqual(git(self.project, "rev-parse", "devos-reviewed"), sha)
        self.assertEqual(git(self.project, "rev-parse", "HEAD"), row["base"])
```

**`tests/test_delivery.py::test_reopen_conflict_publish_recovery_and_view`** — keep the delivery scenario in place, but replace the legacy view check:

```python
from devos.tui import DevOSApp
...
app = DevOSApp(self.path)
async with app.run_test():
    rendered = app.stream_text()
    for expected in ("BLOCKED", "INTEGRATED", task["candidate"], "diff --git"):
        self.assertIn(expected, rendered)
```

Remove `from devos.tui import Dashboard` and `from textual.widgets import Static` from `tests/test_delivery.py`. The delivery setup, crash-boundary recovery, and Git assertions stay exactly as they are.

- [ ] **Step 6: Cut over the CLI and delete the legacy app**

1. Replace `devos/tui/__init__.py` with the real shim:

```python
from .app import DevOSApp
Dashboard = DevOSApp
__all__ = ["DevOSApp", "Dashboard"]
```

2. In `devos/__main__.py`, change the `tui` branch:

```python
if args.command in (None, "tui"):
    from .tui import DevOSApp
    DevOSApp(args.db).run()
```

3. Delete the legacy app:

```bash
git rm devos/tui_legacy.py
```

4. Add the cutover assertion to `tests/test_tui_shell.py`:

```python
def test_dashboard_is_the_new_app(self):
    from devos.tui import Dashboard
    self.assertIs(Dashboard, DevOSApp)
```

5. Confirm no test still drives the old widgets:

Run: `git grep -n "Dashboard(" tests`
Expected: only `tests/test_tui_shell.py` (the identity test). All five legacy integration tests were migrated in Tasks 6–9.

The temporary `from ..tui_legacy import Dashboard` line must be gone now; Task 11's boundary test fails if it remains.

- [ ] **Step 7: Run the full suite**

```bash
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

---

### Task 10: Meeting and artifact surfaces (explicit NOT IMPLEMENTED)

**Files:**
- Create: `devos/tui/screens/meeting.py`, `devos/tui/screens/artifacts.py`
- Create: `tests/test_tui_not_implemented.py`
- Modify: `devos/controller.py`, `devos/tui/app.py`

**Interfaces:**
- Consumes: Task 2/4/5.
- Produces:
  - `ControllerAPI.start_meeting(kind="bootstrap") -> dict` raises `BlockedError("BLOCKED_NOT_IMPLEMENTED", ...)`
  - `ControllerAPI.artifacts() -> list[dict]` returns `[]`
  - `NotImplementedCard` renders the code and the next action.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_tui_not_implemented.py
async def test_meeting_is_explicitly_not_implemented(self):
    app = DevOSApp(self.path)
    async with app.run_test() as pilot:
        await pilot.pause()
        app.submit_prompt("/meeting")
        await pilot.pause()
        text = app.stream_text()
        self.assertIn("NOT IMPLEMENTED", text)
        self.assertIn("BLOCKED_NOT_IMPLEMENTED", text)
        self.assertNotIn("Agent-1", text)
```

- [ ] **Step 2: Run to verify failure**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_not_implemented.py" -v`
Expected: FAIL.

- [ ] **Step 3: Implement the surfaces**

`MeetingScreen` and `ArtifactsScreen` render the phase rail and a single `NotImplementedCard`:

```text
! Meeting is not implemented in this build
  Backend: docs/PHASES.md Phase 2 (M-01–M-05)
  Next action: complete the meeting engine plan; no messages are shown.
```

`/meeting`, `/artifacts`, and `/skills` append the card and a `BLOCKED_NOT_IMPLEMENTED` journal row. No sample agent, no fake consensus, no fabricated artifact.

- [ ] **Step 4: Run the tests**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_tui_not_implemented.py" -v`
Expected: 1 test PASS.

- [ ] **Step 5: Record verification**

```bash
```

---

### Task 11: Boundary enforcement, CLI parity, and status docs

**Files:**
- Create: `tests/test_boundary.py`
- Modify: `devos/__main__.py`, `docs/IMPLEMENTATION_STATUS.md`

**Interfaces:**
- Consumes: all prior tasks.
- Produces:
  - `tests/test_boundary.py` (AST check)
  - `devos snapshot --json` returning `ControllerAPI.snapshot_dict()`
  - `docs/IMPLEMENTATION_STATUS.md` section for TUI v2

- [ ] **Step 1: Write the boundary test**

```python
# tests/test_boundary.py
import ast
import importlib.util
from pathlib import Path
import unittest

FORBIDDEN = {"sqlite3", "subprocess", "devos.store", "devos.local_run",
             "devos.permissions", "devos.delivery"}
ALLOWED_DEVOS = ("devos.controller", "devos.readmodel", "devos.tui")

def package_for(path: Path) -> str:
    return ".".join(path.with_suffix("").parts[:-1])

def allowed(name: str) -> bool:
    if name in FORBIDDEN or name.split(".")[0] in FORBIDDEN:
        return False
    if name.split(".")[0] != "devos":
        return True
    return any(name == root or name.startswith(root + ".") for root in ALLOWED_DEVOS)

def imported_names(tree: ast.AST, package: str) -> list[str]:
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = importlib.util.resolve_name(
                "." * node.level + (node.module or ""), package)
            resolved = [f"{base}.{alias.name}" for alias in node.names
                        if alias.name != "*"]
            names.extend(resolved or [base])
    return names

class BoundaryTests(unittest.TestCase):
    def test_tui_imports_only_controller_and_readmodel(self):
        files = sorted(Path("devos/tui").rglob("*.py"))
        if Path("devos/tui.py").exists():
            files.append(Path("devos/tui.py"))
        self.assertTrue(files, "devos/tui package is missing")
        for path in files:
            package = package_for(path)
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for name in imported_names(tree, package):
                self.assertTrue(allowed(name), f"{path}: forbidden import {name}")

    def test_checker_rejects_loopholes(self):
        cases = {
            "from devos import store": "devos.store",
            "from .. import local_run": "devos.local_run",
            "import devos.delivery": "devos.delivery",
            "from devos.store import database": "devos.store.database",
            "import sqlite3": "sqlite3",
        }
        for source, expected in cases.items():
            names = imported_names(ast.parse(source), "devos.tui")
            self.assertIn(expected, names)
            self.assertFalse(allowed(expected), f"{source} should be rejected")

    def test_legacy_app_is_deleted(self):
        self.assertFalse(Path("devos/tui_legacy.py").exists(),
                         "delete the legacy TUI at the Task 9 cutover")
```

- [ ] **Step 2: Run the boundary test**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_boundary.py" -v`
Expected: 3 tests PASS. This is a guard, not a red-green driver: `test_checker_rejects_loopholes` proves the checker catches `from devos import store`, `from .. import store`, and `import devos.store`. If the real-tree test fails, the Task 9 cutover left a forbidden import or `devos/tui_legacy.py`.

- [ ] **Step 3: Add the CLI `snapshot` command**

In `devos/__main__.py`:

```python
snapshot = commands.add_parser("snapshot")
snapshot.add_argument("--json", action="store_true")
...
if args.command == "snapshot":
    from .controller import ControllerAPI
    print(json.dumps(ControllerAPI(args.db).snapshot_dict()))
    return
```

Keep `status --json` unchanged so existing tests stay green.

- [ ] **Step 4: Update the status doc**

Add a short section to `docs/IMPLEMENTATION_STATUS.md`:

```markdown
## TUI v2 (2026-12-05)

The TUI is a stream-first client of `ControllerAPI`. It renders only persisted
journal rows and read-model state. Init, Build and Merge are functional over
the local Windows experiment. Meeting, Artifacts and Skills render
`BLOCKED_NOT_IMPLEMENTED`; no backend exists yet. Live isolation, provider
budget and the meeting engine remain blocked.

Commands:
- `python -m devos --db <path> tui`
- `python -m devos --db <path> snapshot --json`
```

- [ ] **Step 5: Run the boundary, snapshot, and full suites**

Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_boundary.py" -v`
Run: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`
Expected: all PASS.

- [ ] **Step 6: Record verification**

```bash
```

---

## Operator Flow After Implementation

This is the behavior a person gets after Tasks 0–11 land.

### 1. Launch and project setup

```text
python -m devos --db state.db tui
```

`DevOSApp` constructs `ControllerAPI` on `state.db`, builds a `ProjectSnapshot`, replays journal rows from the persisted cursor, and starts a 0.5 s poll. With no project, `phase == INIT` and the app pushes `InitScreen`. The operator enters the folder, goal, model, budget, timezone, and context files. The doctor card shows `opencode`, `git`, `sandbox=unverified`, and `live_enabled=false` in amber, never green. Saving writes `PROJECT_OPENED`; no worker starts.

### 2. Meeting and artifacts are honest placeholders

`/meeting`, `/artifacts`, and `/skills` append a `NotImplementedCard` and a `BLOCKED_NOT_IMPLEMENTED` journal row. No agents speak, no consensus is claimed, no artifact is fabricated. The operator can proceed straight to Build.

### 3. Build

`/task <description>` opens `AssignmentScreen`. The operator supplies one relative path per line and an optional JSON list of checks. Invalid or escaping paths are rejected before any controller call. Dispatch writes `TASK_DISPATCHED`, prepares a private clone at the base SHA, and dispatches the OpenCode turn to the supervised controller. The poller renders `TOOL_OBSERVED`, `CANDIDATE_SUBMITTED`, and `CHECK_RECORDED` blocks from the journal. Worker tabs `0`–`3` filter the stream; each tab shows a real state label (`IDLE`, `RUN`, `PERM!`, `REVIEW`, `BLOCKED`, `STOPPING`, `CANCELLED_UNCONFIRMED`, `UNKNOWN`), never a step fraction.

### 4. Permissions

The selected worker offers Open session for its exact native OpenCode session and Open checkout for its private workspace in VS Code. A `PERMISSION_REQUESTED` event renders an inline `PermissionCard` with the task, session, action, and resources. `#allow-once` and `#deny-edit` call `ControllerAPI.answer_permission`; Command and session-wide permissions require separate design and validation.” A second decision on the same request fails as already answered and the card shows stale.

### 5. Stop

`Ctrl+C` or `Ctrl+X` works from any view, including while `#prompt` or a `TextArea` has focus, because both bindings use `priority=True`. `StopScreen` requires an explicit confirm. `cancel_task` verifies worker identity, requests termination and confirms the worker tree stopped before freeing the slot. Unconfirmed processes leave the slot occupied and show `CANCELLED_UNCONFIRMED`; a late candidate is rejected.

### 6. Merge

`Awaiting review` opens `MergePanel` with the pipeline, check verdicts, base/head SHA, and candidate SHA. `#accept` requires typing `ACCEPT` and passes the displayed candidate to `ControllerAPI.accept_task`; if the candidate changed, the command fails with `STALE_CANDIDATE` and nothing is published. `#revise` sends feedback with the same expected candidate. `#diff` opens the full patch. `#accept` is disabled on `FAIL` or `UNKNOWN` checks.

### 7. Restart

Reopening the TUI reconstructs visible history from durable records and resumes the stream without duplicate or missing blocks. Test fresh views, cursor persistence and a pending request against the still-running controller. Unknown event types render as generic blocks instead of crashing. If the database is busy, the statusbar shows `DB_BUSY` and the cursor and stream are preserved.

### 8. CLI parity

`python -m devos --db state.db snapshot --json` returns the same `ProjectSnapshot` the TUI renders. `status --json` remains for the legacy offline session commands.

### What remains blocked

Meeting and Artifacts are command surfaces only; their backends do not exist. Live isolation, provider budget enforcement, and the M0 gate remain blocked on the environment decisions recorded in `docs/IMPLEMENTATION_STATUS.md`. The TUI cannot be more functional than the controller underneath it.

## Self-Review

**Spec coverage:**

| Requirement | Task |
|---|---|
| R-15 operator can inspect and halt | Tasks 4, 5, 8, 9 |
| R-14 durable events and restart | Tasks 1, 3, 5 |
| R-13 approval tied to exact version | Task 9 |
| R-11 verified integration only | Task 9 |
| DESIGN §7 CLI-first, TUI as projection | Tasks 2, 4, 11 |
| No invented progress or private reasoning | Tasks 3, 5, 7, 10 |
| Doctor/capability visible without secrets | Task 6 |
| Budget `used + reserved` / `UNKNOWN` | Task 3 |
| Global stop | Tasks 4, 8 |
| Narrow terminal, keyboard, no color reliance | Tasks 4, 5 |
| SQLite poller/worker concurrency | Tasks 1, 3, 4 |
| Legacy tests migrate with their screens | Tasks 6, 7, 8, 9 |
| Strict TUI import boundary | Task 11 |

**Review Focus coverage:** stop mid-run → Task 8; restart replay → Task 5; permission twice → Task 8; candidate changed → Task 9; usage UNKNOWN → Task 3; `Ctrl+C` while typing → Tasks 4, 8; `DB_BUSY` → Tasks 1, 3, 4.

**Type consistency:** `JournalEvent` is produced in Task 1 and consumed in Tasks 2/3/5. `ProjectSnapshot` is produced in Task 3 and consumed in Tasks 4/6/7/9. `ControllerAPI` signatures in Task 2 match the calls in Tasks 6–10. `ReadModelBusy` is defined in Task 3 and mapped to `BlockedError("DB_BUSY")` by the controller; the TUI never imports `sqlite3`.

**Cutover:** Tasks 4–8 keep `Dashboard` pointed at `devos/tui_legacy.py` so the existing suite stays green. Each legacy integration test is deleted from its old file and re-expressed in the task that builds its replacement screen. Task 9 flips `Dashboard` to `DevOSApp`, switches `__main__.py`, and deletes `tui_legacy.py`. Task 11 asserts the legacy file is gone and that no `devos/tui/**` module imports a forbidden module.

**Proportion:** 11 tasks, each with a test, an implementation signature, a verification command, and verification evidence. The plan does not contain the full bodies of the modules.

## Execution Handoff

Plan complete and saved to `C:\Users\tejes\.opencode\plan\2026-12-05-devos-tui-v2.md`.

The five reported bugs are fixed in this revision:

| Bug | Fix |
|---|---|
| Task 4 broke its own test gate | Task 4 only renames the legacy app and builds the shell. Legacy tests migrate in Tasks 6–9. |
| `3/5` invented progress | `WorkerBar` renders real state labels; the build test forbids `\d+/\d+`. |
| Boundary-test import loophole | The checker resolves relative imports and rejects `from devos import store`, `from .. import store`, and `import devos.store`. |
| SQLite poller/worker locking | Every connection sets `PRAGMA busy_timeout=5000`; the read model retries and surfaces `DB_BUSY` without clearing the stream. |
| `Ctrl+C` eaten by `Input`/`TextArea` | `ctrl+c` and `ctrl+x` use `priority=True`; a test presses both while `#prompt` is focused. |

Please review it. Two execution approaches:

- **Subagent-driven** — a fresh subagent implements each task and a fresh reviewer checks it before the next starts, then a whole-branch review. Most thorough; the boundary and journal invariants are easy to break, so this is the safer choice.
- **Native** — I implement every task in this session, then one fresh reviewer checks the whole branch. Cheaper and faster; no independent review until the end.

For this plan I recommend **subagent-driven**, because Tasks 1–3 define the `JournalEvent` / `ProjectSnapshot` / `ControllerAPI` interfaces that Tasks 4–11 consume; a shipped mistake there would ripple through every screen.
