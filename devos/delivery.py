"""A stepped, restartable delivery exercise. All workers in this module are scripted."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from uuid import uuid4

from .store import record, reserve
from .journal import append

SCHEMA = """
CREATE TABLE IF NOT EXISTS delivery_run (
    id INTEGER PRIMARY KEY CHECK(id=1), root TEXT NOT NULL, stage INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS delivery_task (
    id TEXT PRIMARY KEY, attempt TEXT NOT NULL REFERENCES attempt(id), scope TEXT NOT NULL,
    base TEXT NOT NULL, revision INTEGER NOT NULL, state TEXT NOT NULL, candidate TEXT
);
CREATE TABLE IF NOT EXISTS delivery_event (
    seq INTEGER PRIMARY KEY, task TEXT NOT NULL, state TEXT NOT NULL, detail TEXT NOT NULL
);
"""
STAGES = ("assign", "submit-old-ui", "submit-api", "verify-api", "publish-api",
          "reject-old-ui", "reassign-ui", "submit-ui", "verify-ui", "publish-ui")


def git(repo, *args):
    result = subprocess.run(
        ["git", "-c", "user.name=DevOS Fixture", "-c", "user.email=fixture@devos.invalid",
         "-c", "commit.gpgSign=false", "-c", "core.hooksPath=NUL" if os.name == "nt"
         else "core.hooksPath=/dev/null", "-C", str(repo), *args],
        capture_output=True, encoding="utf-8", errors="replace", timeout=30,
    )
    if result.returncode:
        raise ValueError(f"Git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout.rstrip("\n")


def evidence(db, task, state, detail):
    db.execute("INSERT INTO delivery_event(task,state,detail) VALUES(?,?,?)", (task, state, detail))
    append(db,actor_kind="controller",actor_id="fixture",type="DELIVERY_EVENT",task=task,
           payload={"state":state})


def assign(db, root, task, developer, scope, revision):
    attempt = reserve(db, developer, "implementation", 86400)
    repo = root / "integration.git"
    base = git(repo, "rev-parse", "refs/heads/main")
    worker = root / attempt
    git(root, "clone", "--no-local", "--quiet", str(repo), str(worker))
    db.execute("INSERT INTO delivery_task VALUES(?,?,?,?,?,'RUNNING',NULL)",
               (task, attempt, scope, base, revision))
    evidence(db, task, "RUNNING", f"{developer} / fake-{attempt} / revision {revision} / base {base} / {scope}")


def bootstrap(db, directory):
    directory.mkdir(exist_ok=True, parents=True)
    root = Path(tempfile.mkdtemp(prefix="delivery-", dir=directory)).resolve()
    seed = root / "seed"
    git(root, "init", "--quiet", "--initial-branch=main", str(seed))
    (seed / "issue.json").write_text('{"title":"Fix search"}\n', encoding="utf-8")
    git(seed, "add", "issue.json")
    git(seed, "commit", "--quiet", "-m", "Bootstrap issue contract v1")
    git(root, "clone", "--bare", "--no-local", str(seed), str(root / "integration.git"))
    db.execute("INSERT INTO delivery_run VALUES(1,?,0)", (str(root),))
    evidence(db, "bootstrap", "READY", "Scripted fixture decision: issue contract starts at revision 1.")
    return root


def submit(db, root, task, content):
    worker = root / task["attempt"]
    (worker / task["scope"]).write_text(content + "\n", encoding="utf-8")
    git(worker, "add", "--all")
    # A crash after commit leaves the same candidate available on the next invocation.
    if git(worker, "diff", "--cached", "--name-only"):
        git(worker, "commit", "--quiet", "-m", task["id"])
    candidate = git(worker, "rev-parse", "HEAD")
    repo = root / "integration.git"
    git(repo, "fetch", "--quiet", str(worker), "HEAD")
    paths = git(repo, "diff", "--name-only", task["base"], candidate)
    if paths != task["scope"] or git(repo, "rev-parse", candidate + "^") != task["base"]:
        raise ValueError("Candidate exceeds assigned scope or changed its base")
    git(repo, "update-ref", "refs/candidates/" + task["attempt"], candidate)
    db.execute("UPDATE delivery_task SET state='SUBMITTED',candidate=? WHERE id=?", (candidate, task["id"]))
    patch = git(repo, "diff", "--no-ext-diff", task["base"], candidate)
    evidence(db, task["id"], "SUBMITTED", f"{candidate}\n{patch}")
    db.execute("UPDATE attempt SET state='stopped' WHERE id=?", (task["attempt"],))
    record(db, task["attempt"], "fake_stopped", int(time.time()))


def verify(repo, task):
    sha = task["candidate"]
    issue = json.loads(git(repo, "show", sha + ":issue.json"))
    if issue != {"summary": "Fix search"}:
        raise ValueError("Protected issue contract check failed")
    if task["scope"] == "display.txt":
        template = git(repo, "show", sha + ":display.txt")
        if template != "Issue: {summary}" or template.replace("{summary}", issue["summary"]) != "Issue: Fix search":
            raise ValueError("Protected display check failed")
    return "controller check passed: issue contract v2" + (" and rendered issue" if task["scope"] == "display.txt" else "")


SINGLE_STAGES = ("assign", "submit-api", "verify-api", "publish-api")


def step(db, directory, scenario=None):
    with db:
        db.execute("BEGIN IMMEDIATE")
        run = db.execute("SELECT * FROM delivery_run").fetchone()
        stage = run["stage"] if run else 0
        if run:
            # The original two-developer fixture predates explicit scenario selection.
            existing = db.execute("SELECT detail FROM delivery_event WHERE task='scenario'").fetchone()
            selected = existing[0] if existing else "conflict"
            if scenario is not None and scenario != selected:
                raise ValueError("This database already contains a different demo scenario")
        else:
            selected = scenario or "conflict"
        stages = SINGLE_STAGES if selected == "single" else STAGES
        if stage == len(stages):
            return "complete"
        root = Path(run["root"]) if run else bootstrap(db, directory)
        repo = root / "integration.git"
        action = stages[stage]
        if run is None:
            evidence(db, "scenario", "READY", selected)
        if action == "assign":
            assign(db, root, "api-v2", "D1", "issue.json", 2)
            if selected == "conflict":
                assign(db, root, "ui-v1", "D2", "display.txt", 1)
        elif action == "reassign-ui":
            assign(db, root, "ui-v2", "D2", "display.txt", 2)
        else:
            name = "ui-v1" if action.endswith("old-ui") else "api-v2" if action.endswith("api") else "ui-v2"
            task = db.execute("SELECT * FROM delivery_task WHERE id=?", (name,)).fetchone()
            head = git(repo, "rev-parse", "refs/heads/main")
            if action.startswith("submit"):
                worker_state = db.execute("SELECT state,deadline FROM attempt WHERE id=?", (task["attempt"],)).fetchone()
                if worker_state["state"] != "running" or worker_state["deadline"] <= time.time():
                    raise ValueError("Assignment stopped or expired before submission")
                content = {"ui-v1":"Issue: {title}", "api-v2":'{"summary":"Fix search"}', "ui-v2":"Issue: {summary}"}
                submit(db, root, task, content[name])
            elif action == "reject-old-ui":
                if head == task["base"] or "title" in json.loads(git(repo, "show", head + ":issue.json")):
                    raise ValueError("Expected the integrated issue contract to have changed")
                db.execute("UPDATE delivery_task SET state='BLOCKED' WHERE id=?", (name,))
                evidence(db, name, "BLOCKED", "Integrated API removed title; revision 1 is stale. Request updated UI assignment.")
            elif action.startswith("verify"):
                if head != task["base"]:
                    raise ValueError("Integration base changed; reassign and verify again")
                detail = verify(repo, task)
                db.execute("UPDATE delivery_task SET state='VERIFYING' WHERE id=?", (name,))
                evidence(db, name, "VERIFYING", f"{detail} at {task['candidate']}")
            else:
                if task["state"] != "VERIFYING":
                    raise ValueError("Missing verification evidence")
                if head != task["candidate"]:
                    git(repo, "update-ref", "refs/heads/main", task["candidate"], task["base"])
                db.execute("UPDATE delivery_task SET state='INTEGRATED' WHERE id=?", (name,))
                evidence(db, name, "INTEGRATED", task["candidate"])
        db.execute("UPDATE delivery_run SET stage=stage+1")
        return action


def report(db):
    return [dict(row) for row in db.execute("SELECT * FROM delivery_event ORDER BY seq")]

