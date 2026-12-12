"""Read-only projection shared by the terminal and CLI."""
from dataclasses import asdict, dataclass
import re
import sqlite3
import time

from . import delivery, journal, local_run, permissions
from .store import database


def redact(value):
    if isinstance(value, dict):
        return {key: "[redacted]" if journal.SENSITIVE_KEY.search(key) else redact(item)
                for key, item in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


@dataclass(frozen=True)
class ProjectSnapshot:
    project: dict
    settings: dict
    doctor: dict
    mode: str
    phase: str
    workers: list
    tasks: list
    permissions: list
    usage: str
    artifacts: list
    integration: dict
    cursor: int
    errors: list

    def to_dict(self):
        return redact(asdict(self))


class ReadModelBusy(RuntimeError):
    pass


def run_progress(db, run_id):
    """Build one run's projection inside the caller's snapshot transaction."""
    from . import meeting, planner
    row = db.execute('SELECT project, request FROM project_run WHERE id=?', (run_id,)).fetchone()
    if row is None:
        raise ValueError('Unknown run')
    plan = planner.project(db, run_id)
    states, candidates = {}, {}
    if plan is not None:
        states = {task['task_id']:task['state'] for task in plan['tasks']}
        for key, entry in plan['assignments'].items():
            if entry['state'] == 'Awaiting review':
                candidates[key] = entry['candidate']
    elif db.execute("SELECT 1 FROM sqlite_master WHERE name='local_task'").fetchone():
        for entry in db.execute('SELECT id, contract, candidate, state FROM local_task WHERE project=?', (row['project'],)):
            if local_run.contract(entry['contract']).get('run') == run_id:
                states[entry['id']] = entry['state']
                if entry['state'] == 'Awaiting review':
                    candidates[entry['id']] = entry['candidate']
    planning = meeting.get(db, run_id)
    return dict(version=1, run_id=run_id, project=row['project'], goal=row['request'],
                scope=len(states) if states or plan is not None else None,
                accepted=sum(s in ('Accepted', 'COMPLETED') for s in states.values()),
                blocked=[k for k,v in states.items() if v in ('BLOCKED','Blocked','FAILED')],
                candidates=candidates, tasks=states, meeting_state=planning['state'] if planning else None,
                artifact_digest=plan['bundle_digest'] if plan else None, cursor=journal.latest_seq(db))


def build_snapshot(path):
    from .__main__ import doctor

    project, settings, tasks, requests, events, cursor = {}, {}, [], [], [], 0
    stops = {}
    owners = {}
    if path.exists():
        try:
            with database(path) as db, db:
                db.execute("BEGIN")
                settings = dict(db.execute("SELECT key,value FROM project_setting WHERE key!='terminal_state'"))
                project = {key: settings[key] for key in ("folder", "description") if key in settings}
                if not project and db.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='project_brief'"
                ).fetchone():
                    row = db.execute("SELECT folder,description FROM project_brief WHERE id=1").fetchone()
                    if row:
                        project = dict(row)
                tasks, _ = local_run.snapshot(db)
                requests = [item for task in tasks for item in permissions.visible(db, task["id"])]
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='local_stop'").fetchone():
                    stops = dict(db.execute("SELECT task,state FROM local_stop").fetchall())
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='local_owner'").fetchone():
                    owners = dict(db.execute("SELECT task,observed FROM local_owner").fetchall())
                events = delivery.report(db)
                cursor = journal.latest_seq(db)
        except sqlite3.OperationalError as exc:
            if re.search(r"locked|busy", str(exc), re.IGNORECASE):
                raise ReadModelBusy("Project database is busy") from exc
            raise
    current = tasks[-1] if tasks else None
    active_request = any(req["state"] == "pending" and req["task"] == current["id"]
                         for req in requests) if current else False
    state = {"Accepted":"IDLE","Running":"RUN","Blocked":"BLOCKED",
             "Awaiting review":"REVIEW"}.get(current["state"],"UNKNOWN") if current else "IDLE"
    if active_request and state == "RUN":
        state = "PERM!"
    if current and state in ("RUN","PERM!"):
        stop = stops.get(current["id"])
        owner_fresh = owners.get(current["id"], 0) > time.time()-20
        if stop:
            state = "STOPPING" if stop == "requested" and owner_fresh else "CANCELLED_UNCONFIRMED"
    workers = [{"id":"D1","state":state,"task":current["id"] if current else None},
               {"id":"D2","state":"UNAVAILABLE","task":None},{"id":"D3","state":"UNAVAILABLE","task":None}]
    if current and not project:
        project = {"folder":current["project"]}
    phase = "MERGE" if state == "REVIEW" else "BUILD" if project else "INIT"
    return ProjectSnapshot(project,settings,doctor(),"local-windows" if tasks else "offline",
                           phase,workers,tasks,requests,"UNKNOWN",[],
                           {"events": events},cursor,[])

