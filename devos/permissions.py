"""Controller-owned loopback transport for interactive D1 permission trials."""
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
from queue import Queue, Empty
import re
import subprocess
from threading import Thread
import time
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from uuid import uuid4

from .local_run import binary, MODEL, log, policy, FileScope, stop_pending, StopRequested
from .journal import append

SCHEMA = """
CREATE TABLE IF NOT EXISTS local_permission (
 server TEXT, session TEXT, request TEXT, task TEXT NOT NULL REFERENCES local_task(id),
 action TEXT NOT NULL, resources TEXT NOT NULL, state TEXT NOT NULL, decision TEXT,
 observed REAL NOT NULL, PRIMARY KEY(server,session,request));
"""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


@contextmanager
def background_service(work):
    """Use OpenCode's own authenticated CLI connection, scoped to this workspace."""
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in {"OPENROUTER_API_KEY", "LLM_API_KEY", "OPENCODE_PASSWORD"}}
    exe = str(binary())

    def api(path, payload=None, timeout=8):
        args = [exe, "api", "GET" if payload is None else "POST", path]
        if payload is not None:
            args.extend(["--data", json.dumps(payload, ensure_ascii=False)])
        result = subprocess.run(args, cwd=work, env=env, capture_output=True, timeout=timeout)
        if result.returncode:
            raise ValueError(f"OpenCode background service failed for {path}")
        return json.loads(result.stdout) if result.stdout.strip() else None

    yield api, None


@contextmanager
def server(work):
    env = {key: value for key, value in os.environ.items()
           if key.upper() not in {"OPENROUTER_API_KEY", "LLM_API_KEY", "OPENCODE_PASSWORD"}}
    proc = subprocess.Popen([str(binary()), "serve", "--hostname", "127.0.0.1", "--port", "0"],
                            env=env,
                            cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    lines = Queue()
    def consume():
        for line in proc.stdout:
            if line.startswith(("server listening on ", "server password ")):
                lines.put(line.strip())
    thread = Thread(target=consume, daemon=True)
    thread.start()
    try:
        banner = [lines.get(timeout=10), lines.get(timeout=10)]
        url = next((s.removeprefix("server listening on ") for s in banner if s.startswith("server listening on ")), "")
        password = next((s.removeprefix("server password ") for s in banner if s.startswith("server password ")), "")
        if not re.fullmatch(r"http://127\.0\.0\.1:\d+", url) or not password:
            raise ValueError("Unrecognized OpenCode startup handshake")
        token = base64.b64encode(("opencode:" + password).encode()).decode()
        def request(path, payload=None, timeout=8):
            req = Request(url + path, data=json.dumps(payload).encode() if payload is not None else None,
                          headers={"Authorization":"Basic " + token, "Content-Type":"application/json"})
            return build_opener(ProxyHandler({}), NoRedirect()).open(req,timeout=timeout)
        def api(path, payload=None, timeout=30):
            with request(path, payload, timeout) as response:
                raw = response.read()
                return json.loads(raw) if raw else None
        api.events = lambda: request("/api/event", timeout=10)
        def open_client(sid):
            env = dict(os.environ, OPENCODE_PASSWORD=password)
            subprocess.Popen([str(binary()),"--server",url,"--session",sid],
                             cwd=work,env=env,creationflags=subprocess.CREATE_NEW_CONSOLE)
        yield api, open_client
    except Empty as exc:
        raise ValueError("OpenCode server startup timed out") from exc
    finally:
        if proc.poll() is None:
            subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True,timeout=10)
        proc.wait(timeout=10)
        thread.join(timeout=2)
        proc.stdout.close()


def visible(db, task):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='local_permission'").fetchone():
        return []
    return [dict(r) for r in db.execute(
        "SELECT * FROM local_permission WHERE task=? ORDER BY rowid DESC", (task,))]


def decide(db, key, decision):
    if decision not in ("once","reject"):
        raise ValueError("Unknown permission decision")
    with db:
        changed = db.execute("""UPDATE local_permission SET decision=?,state='queued'
            WHERE server=? AND session=? AND request=? AND state='pending' AND observed>?
            AND EXISTS (SELECT 1 FROM local_task t WHERE t.id=local_permission.task
                        AND t.session=local_permission.session AND t.state='Running')
            AND NOT EXISTS (SELECT 1 FROM local_stop s WHERE s.task=local_permission.task)""",
            (decision,*key,time.time()-10))
        if changed.rowcount != 1:
            raise ValueError("Permission request is stale or already answered")

        row = db.execute("SELECT task FROM local_permission WHERE server=? AND session=? AND request=?", key).fetchone()
        append(db, actor_kind="operator", actor_id="human", type="PERMISSION_DECISION_QUEUED",
               task=row["task"], session=key[1], payload={"request":key[2], "decision":decision})


def reconcile(db, api, instance, sid, task, files, *, workspace=None):
    scope = FileScope(tuple(files), workspace)
    if not files and workspace is None:
        raise ValueError('Workspace scope requires a checkout root')
    path = "/api/session/" + sid + "/permission"
    items = api(path)["data"]
    seen = set()
    for item in items:
        rid = item["id"]
        if item["sessionID"] != sid or not re.fullmatch(r"[A-Za-z0-9_-]+",rid):
            raise ValueError("Invalid permission ownership")
        resources = item["resources"]
        if item["action"] != "edit" or not isinstance(resources, list) or not resources:
            raise ValueError("Permission outside approved file scope")
        for name in resources:
            scope.check(name)
        seen.add(rid)
        key = (instance,sid,rid)
        encoded = json.dumps(resources)
        with db:
            existing = db.execute("SELECT 1 FROM local_permission WHERE server=? AND session=? AND request=?", key).fetchone()
            db.execute("""INSERT INTO local_permission VALUES(?,?,?,?,?,?,'pending',NULL,?)
                       ON CONFLICT(server,session,request) DO UPDATE SET observed=excluded.observed""",
                       (*key,task,item["action"],encoded,time.time()))
            row = db.execute("SELECT * FROM local_permission WHERE server=? AND session=? AND request=?",key).fetchone()
            if row["resources"] != encoded or row["action"] != item["action"]:
                raise ValueError("Native permission identity reused")
            if not existing:
                append(db,actor_kind="executor",actor_id="opencode",type="PERMISSION_REQUESTED",task=task,
                       session=sid,payload={"request":rid,"action":item["action"],"resources":resources})
            changed = db.execute("""UPDATE local_permission SET state='sending' 
                WHERE server=? AND session=? AND request=? AND state='queued'""",key)
        if changed.rowcount:
            state = "unknown"
            try:
                if row["decision"] == "once" and workspace is not None:
                    for name in resources:
                        scope.check(name)
                api(path + "/" + rid + "/reply", {"decision":row["decision"]})
                state = "acknowledged"
            finally:
                with db:
                    db.execute("UPDATE local_permission SET state=? WHERE server=? AND session=? AND request=?",
                               (state,*key))
                    append(db,actor_kind="controller",actor_id="devos",type="PERMISSION_REPLY",task=task,
                           session=sid,payload={"request":rid,"state":state,"decision":row["decision"]})
    with db:
        for row in visible(db,task):
            if row["server"] == instance and row["request"] not in seen and row["state"] in ("pending","queued"):
                db.execute("UPDATE local_permission SET state='expired' WHERE server=? AND session=? AND request=?",
                           (instance,sid,row["request"]))


def observe_tools(db, api, sid, task, seen, *, record=True):
    try:
        messages = api("/api/session/" + sid + "/message", timeout=2)["data"]
    except OSError:
        # Permission polling and the native outcome remain authoritative.
        return
    with db:
        for message in messages:
            if message.get("type") != "assistant":
                continue
            for part in message.get("content", []):
                if part.get("type") != "tool":
                    continue
                tool, state = part.get("name", ""), part.get("state", {}).get("status")
                if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", tool):
                    continue
                if state not in ("streaming","running","completed","error"):
                    continue
                key = (message["id"],part["id"],state)
                if key in seen:
                    continue
                if record:
                    append(db,actor_kind="executor",actor_id="opencode",type="TOOL_OBSERVED",
                           task=task,session=sid,payload={"tool":tool,"state":state})
                seen.add(key)


def run(db, row, meta, prompt):
    db.executescript(SCHEMA)
    instance = uuid4().hex
    with db:
        db.execute("INSERT OR REPLACE INTO local_owner VALUES (?,?,?)",(row["id"],instance,time.time()))
    try:
        _run_owned(db,row,meta,prompt,instance)
    finally:
        with db:
            db.execute("DELETE FROM local_view WHERE task=? AND instance=?",(row["id"],instance))
            db.execute("DELETE FROM local_owner WHERE task=? AND instance=?",(row["id"],instance))


def _run_owned(db, row, meta, prompt, instance):
    with ThreadPoolExecutor(max_workers=1) as threads, server(Path(row["workspace"])) as (api, open_client):
        rules = json.loads(policy(meta["files"], interactive=True))["agents"]["build"]["permissions"]
        if row["session"]:
            session = api("/api/session/" + row["session"])["data"]
        else:
            session = api("/api/session", {
                "agent": "build", "permissions": rules,
                "location": {"directory": row["workspace"]},
                "model": {"providerID": "opencode", "id": MODEL.split("/", 1)[1]},
            })["data"]
        if session.get("permissions") != rules or Path(session["location"]["directory"]).resolve() != Path(row["workspace"]).resolve():
            raise ValueError("Native session does not match the approved workspace and permissions")
        model = session.get("model") or {}
        if f"{model.get('providerID')}/{model.get('id')}" != MODEL:
            raise ValueError("Unexpected native session model")
        sid = session["id"]
        if not re.fullmatch(r"ses_[\w-]+", sid):
            raise ValueError("Invalid server session ID")
        db.execute("UPDATE local_task SET session=? WHERE id=?", (sid,row["id"]))
        log(db,row["id"],"Interactive D1 session " + sid)
        seen = set()
        observe_tools(db,api,sid,row["id"],seen,record=False)
        try:
            reconcile(db,api,instance,sid,row["id"],meta["files"],workspace=Path(row["workspace"]))
            api("/api/session/" + sid + "/prompt", {"text":prompt})
            idle = threads.submit(api,"/api/experimental/session/" + sid + "/wait",{},195)
            deadline = time.monotonic()+180
            while not idle.done():
                with db:
                    db.execute("UPDATE local_owner SET observed=? WHERE task=? AND instance=?",
                               (time.time(),row["id"],instance))
                    open_requested = db.execute("DELETE FROM local_view WHERE task=? AND instance=?",
                                                (row["id"],instance)).rowcount
                if open_requested:
                    try:
                        open_client(sid)
                        log(db,row["id"],"Native session window opened","SESSION_OPENED")
                    except (OSError, ValueError):
                        log(db,row["id"],"Could not open native session window","SESSION_OPEN_FAILED")
                if stop_pending(db,row["id"]):
                    api("/api/session/" + sid + "/interrupt?resume=false", {})
                    idle.result(timeout=12)
                    raise StopRequested("OpenCode confirmed the session is idle after interrupt")
                if time.monotonic() >= deadline:
                    raise ValueError("Interactive turn deadline reached")
                reconcile(db,api,instance,sid,row["id"],meta["files"],workspace=Path(row["workspace"]))
                observe_tools(db,api,sid,row["id"],seen)
                time.sleep(0.4)
            idle.result()
            observe_tools(db,api,sid,row["id"],seen)
            outcome = api("/api/session/" + sid)["data"].get("outcome")
            log(db,row["id"],"Native session outcome " + str(outcome))
            if stop_pending(db,row["id"]):
                raise StopRequested("OpenCode session was idle when the stop was processed")
            if outcome != "succeeded":
                raise ValueError("OpenCode failed or did not confirm success")
        finally:
            with db:
                db.execute("""UPDATE local_permission SET state=CASE WHEN state='sending' THEN 'unknown'
                    ELSE 'expired' END WHERE server=? AND state IN ('pending','queued','sending')""",(instance,))

