"""Commands shared by DevOS operator interfaces."""
from pathlib import Path
from hashlib import sha256
import os
import re
import json
from sqlite3 import Error as StorageError
import subprocess
import sys
import time
from uuid import uuid4

from . import delivery, journal, local_run, meeting, permissions, planner
from .store import database, status


class ControllerError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class BlockedError(ControllerError):
    pass


class ControllerAPI:
    @staticmethod
    def connect(db_path, state_dir):
        from .ipc import RemoteController
        return RemoteController(Path(db_path),Path(state_dir))

    def __init__(self, db_path: Path, meeting_adapter=None, *, owner_db=None, skill_loader=None):
        self.db_path = db_path
        self.meeting_adapter = meeting_adapter
        self.skill_loader = skill_loader
        # Offline UI metadata is local; a live service must pass its single shared
        # owner DB explicitly before admitting work across project databases.
        self.owner_db = owner_db or db_path.with_suffix('.roster.sqlite')

    def _roster(self):
        from .roster import Roster
        return Roster(self.owner_db)

    def roster_state(self):
        return self._roster().identities(str(self.db_path.resolve()))

    def add_developer(self, name):
        if not re.fullmatch(r'D[1-9][0-9]{0,3}', name):
            raise ValueError('Use a developer name such as D4 (D1–D9999)')
        return self._roster().add(str(self.db_path.resolve()), name)

    def set_developer_available(self, name, available):
        registry = self._roster()
        action = registry.activate if available else registry.drain
        return action(str(self.db_path.resolve()), name)

    def terminal_state(self):
        if not self.db_path.exists():
            return {'selected':'Orchestrator', 'drafts':{}}
        with database(self.db_path) as db:
            row = db.execute("SELECT value FROM project_setting WHERE key='terminal_state'").fetchone()
            return json.loads(row[0]) if row else {'selected':'Orchestrator', 'drafts':{}}

    def save_terminal_state(self, selected, text, cursor, *, focus=True):
        if selected not in {'Orchestrator', *(row['name'] for row in self.roster_state())}:
            raise ValueError('Unknown developer')
        if not isinstance(text, str) or len(text) > 100000 or len(cursor) != 2 or any(type(n) is not int or n < 0 for n in cursor):
            raise ValueError('Invalid terminal draft')
        with database(self.db_path) as db, db:
            db.execute('PRAGMA busy_timeout=50')  # preferences must never stall the composer
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("SELECT value FROM project_setting WHERE key='terminal_state'").fetchone()
            state = json.loads(row[0]) if row else {'drafts':{}}
            if focus or 'selected' not in state:
                state['selected'] = selected
            state['drafts'][selected] = {'text':text, 'cursor':list(cursor)}
            db.execute("INSERT INTO project_setting VALUES('terminal_state',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       (json.dumps(state),))

    def dashboard_state(self):
        with database(self.db_path) as db:
            local_run.reconcile_published(db)
            return status(db,update_deadlines=False), self.saved_project(db)

    def read_permissions(self, task):
        with database(self.db_path) as db:
            return permissions.visible(db,task)

    @staticmethod
    def validate_assignment(text):
        return local_run.contract(text)

    def advance_delivery(self):
        with database(self.db_path, initialize=True) as db:
            if local_run.snapshot(db)[0]:
                raise BlockedError("LOCAL_PROJECT", "Use New task for the next Windows assignment.")
            return delivery.step(db,self.db_path.resolve().parent / "delivery-workspaces")

    @staticmethod
    def await_controller(process, errors, listening):
        while listening():
            try:
                if process.wait(timeout=0.5):
                    detail = errors.read_text(encoding="utf-8",errors="replace").strip()
                    raise ValueError(detail[-500:] or f"Controller exited with code {process.returncode}")
                return
            except subprocess.TimeoutExpired:
                continue

    def open_workspace(self, task, *, session=False):
        with database(self.db_path) as db:
            row = local_run.taskrow(db,task)
        workspace = Path(row["workspace"]).resolve(strict=True)
        if session:
            try:
                workspace_scope = not local_run.contract(row["contract"])["files"]
            except ValueError:
                workspace_scope = False  # Older task records may lack a readable contract.
            if workspace_scope:
                raise BlockedError("SESSION_VIEW_ONLY",
                                   "Use the D1 activity stream for workspace scope. Edit approvals must go through DevOS.")
            if not row["session"]:
                raise BlockedError("SESSION_UNAVAILABLE", "OpenCode has not created a session yet.")
            if row["state"] == "Running":
                with database(self.db_path) as db, db:
                    owner = db.execute("SELECT instance,observed FROM local_owner WHERE task=?", (task,)).fetchone()
                    if not owner or owner["observed"] < time.time() - 10:
                        raise BlockedError("SESSION_UNAVAILABLE", "The session owner could not be reached.")
                    db.execute("INSERT OR REPLACE INTO local_view VALUES (?,?)",(task,owner["instance"]))
                    journal.append(db,actor_kind="operator",actor_id="human",type="SESSION_OPEN_REQUESTED",
                                   task=task,session=row["session"])
                return
            subprocess.Popen([str(local_run.binary()),"--standalone","--session",row["session"]],
                             cwd=workspace,creationflags=subprocess.CREATE_NEW_CONSOLE)
            return
        candidates = [Path(os.environ[name]) / relative for name,relative in (
            ("LOCALAPPDATA","Programs/Microsoft VS Code/Code.exe"),
            ("ProgramFiles","Microsoft VS Code/Code.exe"),
        ) if name in os.environ]
        code = next((path for path in candidates if path.is_file()),None)
        if code is None:
            raise BlockedError("EDITOR_UNAVAILABLE", f"Open this checkout in VS Code: {workspace}")
        subprocess.Popen([str(code),"--new-window",str(workspace)],cwd=workspace)

    def legacy_status(self):
        with database(self.db_path) as db:
            return status(db)

    def snapshot(self):
        from .readmodel import ReadModelBusy, build_snapshot
        try:
            return build_snapshot(self.db_path)
        except ReadModelBusy as exc:
            raise BlockedError("DB_BUSY", str(exc)) from exc

    def snapshot_dict(self):
        return self.snapshot().to_dict()

    def progress(self, run_id):
        from .readmodel import run_progress
        with database(self.db_path) as db:
            db.execute('BEGIN')
            return run_progress(db, run_id)

    def plan_run(self, description, references=()):
        if not description.strip():
            raise ValueError("Enter a task description.")
        with database(self.db_path, initialize=True) as db:
            setup = self.saved_project(db)
            if not setup:
                raise BlockedError("PROJECT_REQUIRED", "Save a project before starting a run.")
            project = Path(setup[0])
            base, tracked, artifacts = None, [], []
            try:
                if Path(delivery.git(project,"rev-parse","--show-toplevel")).resolve() == project:
                    base = local_run.reviewed_base(project)
                    tree = delivery.git(project,"ls-tree","-r","--name-only","-z",base)
                    tracked = tree.rstrip("\0").split("\0") if tree else []
            except ValueError:
                pass
            artifacts = [path for path in tracked if Path(path).stem.casefold() in
                         {"prd","arch","architecture","design"} and Path(path).suffix.casefold() == ".md"]
            files = []
            for name in (*references, *re.findall(r"(?<![\w./\\-])[\w-]+(?:/[\w.-]+)*\.[\w-]+",description)):
                try:
                    local_run.validate_path(name)
                except ValueError:
                    continue
                if name in tracked and name not in artifacts and name not in files:
                    files.append(name)
            mechanical = re.search(r"\b(typo|spelling|wording|rename|fix|correct)\b",description,re.I)
            broad = re.search(r"\b(feature|architecture|schema|migration|contract|authentication|dependency|dependencies|api|refactor|cross-cutting)\b",description,re.I)
            route = "scoped-build" if base and 0 < len(files) <= 3 and mechanical and not broad else "needs-planning"
            run = uuid4().hex
            with db:
                db.execute("""CREATE TABLE IF NOT EXISTS project_run(
                    id TEXT PRIMARY KEY, request TEXT NOT NULL, project TEXT NOT NULL, base TEXT,
                    route TEXT NOT NULL, scopes TEXT NOT NULL, artifacts TEXT NOT NULL)""")
                db.execute("INSERT INTO project_run VALUES (?,?,?,?,?,?,?)",
                           (run,description,str(project),base,route,json.dumps(files),json.dumps(artifacts)))
                journal.append(db,actor_kind="operator",actor_id="human",type="RUN_REQUESTED",payload={"run":run})
                journal.append(db,actor_kind="controller",actor_id="devos",type="REPO_RECON_COMPLETED",
                               payload={"run":run,"base":base,"tracked_count":len(tracked),"artifacts":artifacts,
                                        "references":[name for name in references if name in tracked][:10]})
                journal.append(db,actor_kind="controller",actor_id="devos",type="RUN_ROUTED",
                               payload={"run":run,"state":route,"resources":files})
        return {"id":run,"route":route,"folder":str(project),"base":base,"files":files,"artifacts":artifacts}

    def launch_assignment(self, folder, task, text):
        meta = local_run.contract(text)
        if meta["id"] != task:
            raise ValueError("Task ID differs from its contract")
        run_dir = self.db_path.resolve().parent / "assignments" / uuid4().hex
        run_dir.mkdir(parents=True)
        spec = run_dir / (task + ".md")
        spec.write_text(text, encoding="utf-8", newline="\n")
        if run := meta.get("run"):
            with database(self.db_path) as db, db:
                if not db.execute("SELECT 1 FROM project_run WHERE id=? AND project=?",
                                  (run, str(Path(folder).resolve()))).fetchone():
                    raise ValueError("Unknown run for this project")
                saved = spec.read_text(encoding="utf-8")
                if meeting.get(db, run):
                    if meeting.handoff_text(db, run, task) != saved:
                        raise ValueError("The assignment differs from the verified D1 handoff.")
                else:
                    journal.append(db, actor_kind="operator", actor_id="human", type="DIRECT_BUILD_CONFIRMED",
                                   task=task, payload={"run": run, "digest": sha256(saved.encode()).hexdigest()})
        return self._launch(run_dir,"local-start","--ask-edits",folder,str(spec))

    def run_history(self):
        """Project runs with task state; valid for databases predating run records."""
        if not self.db_path.exists():
            return []
        with database(self.db_path) as db:
            tasks, _ = local_run.snapshot(db)
            if tasks:
                tasks = [dict(row) for row in db.execute('SELECT * FROM local_task ORDER BY rowid')]
            runs = []
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='project_run'").fetchone():
                runs = [dict(row) for row in db.execute("SELECT * FROM project_run ORDER BY rowid")]
            by_run = {}
            choices = {}
            for row in db.execute("SELECT payload FROM journal WHERE type='WORKFLOW_SELECTED' ORDER BY seq"):
                item = json.loads(row[0])
                choices[item['run']] = item['choice']
            for task in tasks:
                try:
                    meta = local_run.contract(task['contract'])
                    if meta.get('run'):
                        by_run[meta['run']] = task
                except (ValueError, KeyError):
                    continue
            for number, run in enumerate(runs, 1):
                task = by_run.get(run['id'])
                planning = meeting.get(db, run["id"])
                task_plan = planner.project(db, run["id"])
                continuing = task and task["state"] == "Accepted" and task_plan and any(
                    item["state"] == "READY" for item in task_plan["tasks"])
                run.update(number=number, task=task['id'] if task else None,
                           state="VERIFIED" if continuing else task['state'] if task else planning["state"] if planning else
                           {'dismiss':'Deferred'}.get(choices.get(run['id']), 'Awaiting workflow'),
                           candidate=task['candidate'] if task else None)
            return runs

    def select_workflow(self, run, choice):
        if choice not in ('full', 'direct', 'dismiss'):
            raise ValueError('Unknown workflow')
        with database(self.db_path) as db, db:
            if not db.execute('SELECT 1 FROM project_run WHERE id=?', (run,)).fetchone():
                raise ValueError('Unknown run')
            journal.append(db, actor_kind='operator', actor_id='human', type='WORKFLOW_SELECTED',
                           payload={'run':run, 'choice':choice})

    def start_meeting(self, run, references=()):
        with database(self.db_path) as db:
            meeting.start(db, run, references,skill_loader=self.skill_loader)

    def advance_meeting(self, run, *, listening=lambda: True):
        if self.meeting_adapter is None:
            raise BlockedError('NATIVE_MEETING_UNAVAILABLE',
                               'Configure supervised native meeting sessions first; direct-provider fallback is disabled.')
        meeting.advance(self.db_path, run, self.meeting_adapter, listening=listening)

    def meeting_state(self, run):
        with database(self.db_path) as db:
            state = meeting.read(db, run)
            if state:
                state["task_plan"] = planner.project(db, run)
        if state and state["bundle"]:
            state["bundle_digest"] = meeting.digest(state["bundle"])
        return state

    def meeting_review(self, run):
        state = self.meeting_state(run)
        if not state or not state["bundle"]:
            raise ValueError("No artifact bundle is available.")
        return state["bundle_digest"], meeting.review_text(state)

    def answer_meeting(self, run, question, text):
        with database(self.db_path) as db:
            meeting.answer(db, run, question, text)

    def retry_meeting(self, run):
        with database(self.db_path) as db:
            meeting.retry(db, run)

    def stop_meeting(self, run):
        with database(self.db_path) as db:
            meeting.stop(db, run)

    def verify_meeting(self, run, expected):
        with database(self.db_path) as db:
            meeting.verify(db, run, expected)

    def export_meeting(self, run=None):
        if run is None:
            with database(self.db_path) as db:
                if meeting.exists(db):
                    row = db.execute("SELECT run FROM meeting WHERE state='VERIFIED' ORDER BY rowid DESC LIMIT 1").fetchone()
                    if row:
                        run = row["run"]
        state = self.meeting_state(run) if run else None
        if not state or state["state"] != "VERIFIED" or state["bundle_digest"] != state["verified_digest"]:
            raise ValueError("Verify the artifact bundle before exporting it.")
        bundle = state["bundle"]
        destination = self.db_path.resolve().parent / "artifact-exports" / f"{run[:8]}-{uuid4().hex[:8]}"
        files = dict(bundle["documents"])
        files["specification.json"] = json.dumps(bundle.get("spec", bundle), ensure_ascii=False, indent=2) + "\n"
        if state["task_plan"]:
            files["task_plan.json"] = json.dumps(state["task_plan"], ensure_ascii=False, indent=2) + "\n"
        files["verification_report.md"] = (f"# Artifact verification\n\nBundle: {state['verified_digest']}\n\n"
                                           + meeting.verification_report(bundle) + "\n")
        files["minutes.md"] = meeting.minutes_text(state)
        destination.mkdir(parents=True)
        for path, content in files.items():
            target = destination / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")
        return destination

    def task_plan(self, run):
        state = self.meeting_state(run)
        if not state or state["state"] != "VERIFIED" or state["bundle_digest"] != state["verified_digest"]:
            raise ValueError("Verify the current artifact bundle before inspecting its task plan.")
        return state["task_plan"]

    def task_context(self, run, task_id, invocation, *, budget_bytes=32000):
        """Compile a public, version-pinned handoff; never run a model for this."""
        from contextlib import closing
        from dataclasses import asdict
        from .context import compile_context
        from .memory import MemoryStore
        state = self.meeting_state(run)
        if not state or state['state'] != 'VERIFIED' or state['verified_digest'] != state.get('bundle_digest'):
            raise ValueError('Verify the current artifact bundle before compiling context')
        plan = self.task_plan(run)
        task = next((t for t in plan['tasks'] if t['task_id'] == task_id), None)
        if task is None:
            raise ValueError('Unknown planned task')
        project = str(self.db_path.resolve())
        with closing(MemoryStore(self.db_path)) as memory, memory.transaction():
            def approved(kind, key, body, dependencies=()):
                previous = memory.latest(project,kind,key)
                if previous:
                    row = memory.get(project,previous)
                    if row['body'] == body and row['dependencies'] == sorted(dependencies):
                        return previous
                return memory.append(project,kind,key,body,author='controller',
                                     source=f'verified-meeting:{run}:{state["verified_digest"]}',
                                     status='approved',previous=previous,dependencies=dependencies)
            artifact = approved('artifact',run,state['bundle'])
            body = dict(scope=task['allowed_files'] or ['workspace-scoped'],
                        acceptance=task['acceptance_criteria_ids'],
                        acceptance_details=[r for r in state['bundle']['spec']['acceptance']
                                            if r['id'] in task['acceptance_criteria_ids']],
                        requirement_details=[r for r in state['bundle']['spec']['requirements']
                                             if r['id'] in task['requirement_ids']],
                        decision_details=state['decisions'],
                        interface_details=[r for r in state['bundle']['spec']['components']
                                           if r['requirement_ids'] and set(r['requirement_ids']) & set(task['requirement_ids'])],
                        safety=['No peer communication outside meetings', 'Controller alone publishes reviewed ref',
                                'Task and shared interface changes require meeting ratification'],
                        base_sha=plan['base'], permissions=['read', 'scoped-edit-with-approval'],
                        title=task['title'], description=task['description'], checks=task['checks'],
                        depends_on=task['depends_on'], requirements=task['requirement_ids'])
            contract = approved('task',f'{run}/{task_id}',body,[artifact])
            pack = compile_context(memory,project,'implementation',contract,
                                   invocation=invocation,budget_bytes=budget_bytes)
            revision = memory.get(project,contract)['revision']
            folder = self.db_path.resolve().parent/'contexts'/run/task_id/f'r{revision}'
            folder.mkdir(parents=True,exist_ok=True)
            (folder/(pack.digest + '.json')).write_text(pack.serialized,encoding='utf-8')
            (folder/'task.md').write_text(
                f'# {task_id} r{revision}: {task["title"]}\n\n{task["description"]}\n\n'
                f'Context: `{pack.digest}`\nBase: `{plan["base"]}`\n\n'
                + '\n'.join(f'- {r["id"]}: {r["description"]}' for r in body['acceptance_details'])+'\n',
                encoding='utf-8')
            return asdict(pack)

    def export_project_memory(self):
        from contextlib import closing
        from .memory import MemoryStore
        if not self.db_path.exists():
            raise ValueError('Open a project before exporting memory')
        with database(self.db_path) as db:
            if not self.saved_project(db):
                raise ValueError('Open a project before exporting memory')
        with closing(MemoryStore(self.db_path)) as memory:
            return memory.export_markdown(str(self.db_path.resolve()), self.db_path.resolve().parent/'memory')

    def prepare_task_session(self,run,task_id,developer,invocation):
        """Prepare approved context + private worktree only; no runtime launch."""
        from contextlib import closing
        from .memory import MemoryStore
        from .supervisor import SessionBindings
        from .workspaces import WorkspaceError
        self.task_context(run,task_id,invocation)
        state=self.meeting_state(run)
        registry=self._roster()
        bindings=SessionBindings(registry,Path(self.owner_db).resolve().parent/'session-workspaces')
        try:
            with closing(MemoryStore(self.db_path)) as memory:
                record=bindings.prepare(memory,str(self.db_path.resolve()),developer,'implementation',
                                        Path(state['project']),invocation,request_id=invocation)
        except WorkspaceError as exc:
            raise BlockedError('WORKSPACE_UNAVAILABLE',str(exc)) from exc
        return {key:value for key,value in record.items() if key!='lease'}

    def session_bindings(self):
        from .supervisor import SessionBindings
        bindings=SessionBindings(self._roster(),Path(self.owner_db).resolve().parent/'session-workspaces')
        return [{key:value for key,value in row.items() if key!='lease'}
                for row in bindings.list(str(self.db_path.resolve()))]

    def agile_state(self):
        from .agile import AgileBoard
        return AgileBoard(self.db_path).snapshot()

    def add_story(self, key, title, acceptance, *, priority, task_ids=()):
        from .agile import AgileBoard
        return AgileBoard(self.db_path).add_story(key,title,acceptance,priority=priority,task_ids=task_ids)

    def plan_sprint(self, key, goal, items, *, run, timebox_seconds):
        from .agile import AgileBoard
        state = self.meeting_state(run)
        if not state or state['state'] != 'VERIFIED' or state['verified_digest'] != state.get('bundle_digest'):
            raise ValueError('Sprint planning requires the current approved meeting artifacts')
        return AgileBoard(self.db_path).plan(key,goal,items,
                    decision=f'{run}:{state["verified_digest"]}',timebox_seconds=timebox_seconds)

    def sprint_action(self, key, action, *, expected, **details):
        from .agile import AgileBoard
        board = AgileBoard(self.db_path)
        if action not in ('start','review','close'):
            raise ValueError('Unknown sprint action')
        return getattr(board,action)(key,expected=expected,**details)

    def record_retrospective(self, sprint, text, *, owner, followup, measure):
        from .agile import AgileBoard
        return AgileBoard(self.db_path).retro(sprint,text,owner=owner,followup=followup,measure=measure)

    def approve_plan_check(self, run, task_id, criterion_id, argv, expected):
        with database(self.db_path) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = meeting.read(db, run)
            if (not state or state["state"] != "VERIFIED" or state["verified_digest"] != expected
                    or meeting.digest(state["bundle"]) != expected):
                raise ValueError("Verify the current artifact bundle before approving a check.")
            planner.set_command(db, run, state["bundle"], expected, task_id, criterion_id, argv)

    def d1_handoff(self, run):
        with database(self.db_path) as db:
            tasks, _ = local_run.snapshot(db)
            if any(row["state"] != "Accepted" for row in tasks):
                raise ValueError("Finish the current assignment before starting D1.")
            task = "task%02d" % (max((int(row["id"][4:]) for row in tasks), default=0) + 1)
            project = db.execute("SELECT project FROM project_run WHERE id=?", (run,)).fetchone()
            return project["project"], task, meeting.handoff_text(db, run, task)

    def launch_revision(self, task, feedback, candidate):
        run_dir = self.db_path.resolve().parent / "assignments" / uuid4().hex
        run_dir.mkdir(parents=True)
        return self._launch(run_dir,"local-revise",task,feedback,"--expected-candidate",candidate)

    def _launch(self, run_dir, *args):
        errors = run_dir / "controller.log"
        worker_env = {key: value for key, value in os.environ.items()
                      if key.upper() not in {"DEVOS_MEETING_API_KEY", "GROQ_API_KEY"}}
        with errors.open("wb") as log:
            process = subprocess.Popen(
                [sys.executable, "-B", "-m", "devos", "--db", str(self.db_path.resolve()), *args],
                cwd=Path(__file__).resolve().parent.parent, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=log, env=worker_env,
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),
            )
        return process, errors

    def accept_task(self, task, candidate):
        with database(self.db_path) as db:
            local_run.accept(db,task,candidate)

    def cancel_task(self, task):
        with database(self.db_path) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = local_run.taskrow(db,task)
            if row["state"] != "Running" or not local_run.interactive_task(db,task):
                raise BlockedError("STOP_UNAVAILABLE", "Only an active interactive DevOS run can be stopped here.")
            owner = db.execute("SELECT observed FROM local_owner WHERE task=?", (task,)).fetchone()
            pending = db.execute("SELECT state FROM local_stop WHERE task=?", (task,)).fetchone()
            if owner is None or owner[0] < time.time() - 20:
                if pending is None:
                    db.execute("INSERT INTO local_stop VALUES (?, 'requested')", (task,))
                    journal.append(db,actor_kind="operator",actor_id="human",type="STOP_REQUESTED",task=task)
                # Keep a queued stop for a delayed owner, without guessing at a process identity.
                return {"task":task,"state":"CANCELLED_UNCONFIRMED"}
            if pending is None:
                db.execute("INSERT INTO local_stop VALUES (?, 'requested')", (task,))
                journal.append(db,actor_kind="operator",actor_id="human",type="STOP_REQUESTED",task=task)
            elif pending[0] == "unconfirmed":
                return {"task":task,"state":"CANCELLED_UNCONFIRMED"}
        return {"task":task,"state":"STOPPING"}

    def stop_all(self):
        snapshot = self.snapshot()
        return [self.cancel_task(task["id"]) for task in snapshot.tasks if task["state"] == "Running"]

    def export_report(self):
        destination = self.db_path.resolve().parent / "reports"
        destination.mkdir(parents=True,exist_ok=True)
        path = destination / (uuid4().hex + ".json")
        snapshot = self.snapshot_dict()
        # Source patches and free-form project input are reviewed in the TUI.
        snapshot["project"].pop("description", None)
        snapshot["settings"].pop("description", None)
        snapshot["integration"].pop("events", None)
        for task in snapshot["tasks"]:
            task.pop("patch", None)
        path.write_text(json.dumps(snapshot,indent=2),encoding="utf-8")
        return path

    def stream(self, cursor=0):
        with database(self.db_path) as db:
            return journal.read_since(db, cursor)

    def task_activity(self, task):
        with database(self.db_path) as db:
            if not task or not db.execute("SELECT 1 FROM sqlite_master WHERE name='local_event'").fetchone():
                return []
            return [row[0] for row in db.execute(
                'SELECT detail FROM (SELECT seq,detail FROM local_event WHERE task=? ORDER BY seq DESC LIMIT 200) ORDER BY seq',
                (task,))]

    def candidate_checks(self, task, candidate):
        with database(self.db_path) as db:
            rows = db.execute("SELECT payload FROM journal WHERE task=? AND type='CHECK_RECORDED' ORDER BY seq", (task,))
            return [p for row in rows if (p := json.loads(row[0])).get('candidate') == candidate]

    @staticmethod
    def saved_project(db):
        settings = dict(db.execute(
            "SELECT key,value FROM project_setting WHERE key IN ('folder','description')"
        ).fetchall())
        if "folder" in settings and "description" in settings:
            return settings["folder"], settings["description"]
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='project_brief'").fetchone():
            return db.execute("SELECT folder,description FROM project_brief WHERE id=1").fetchone()
        return None

    @staticmethod
    def doctor():
        from .__main__ import doctor
        return doctor()

    def open_project(self, folder, description, **settings):
        target = Path(folder).expanduser().resolve(strict=True)
        if not target.is_dir() or not description.strip():
            raise BlockedError("INVALID_PROJECT", "Enter an existing project folder and description.")
        with database(self.db_path, initialize=True) as db, db:
            db.execute("BEGIN IMMEDIATE")
            tasks, _ = local_run.snapshot(db)
            if any(Path(task["project"]).resolve() != target for task in tasks):
                raise BlockedError("PROJECT_MISMATCH", "Use a separate database for a different project.")
            values = {"folder":str(target),"description":description,"model":local_run.MODEL}
            for key in ("timezone","context"):
                if key in settings:
                    values[key] = settings[key]
            db.executemany("INSERT OR REPLACE INTO project_setting VALUES (?,?)",values.items())
            journal.append(db, actor_kind="operator", actor_id="human", type="PROJECT_OPENED",
                           payload={"folder": str(target)})

    def answer_permission(self, key, decision):
        with database(self.db_path) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='local_permission'").fetchone():
                raise BlockedError("STALE_PERMISSION", "The permission request is no longer available.")
            try:
                permissions.decide(db, key, decision)
            except ValueError as exc:
                raise BlockedError("INVALID_PERMISSION", str(exc)) from exc

