"""Opt-in, non-isolated Windows experiment for one trusted project and D1."""
import hashlib
from dataclasses import dataclass
import json
import os
from pathlib import Path, PureWindowsPath
import re
import subprocess
from threading import Timer
from uuid import uuid4

from .delivery import git
from .journal import append

MODEL = "opencode/deepseek-v4.1-flash-free"
PIN = "b12b0613e9b4a491e5b12d90a5e9bbae6d261fe9688c82bf73125a036963d399"
SCHEMA = """
CREATE TABLE IF NOT EXISTS local_task(
 id TEXT PRIMARY KEY, project TEXT NOT NULL, workspace TEXT NOT NULL, base TEXT NOT NULL,
 contract TEXT NOT NULL, digest TEXT NOT NULL, state TEXT NOT NULL, session TEXT,
 candidate TEXT, patch TEXT NOT NULL DEFAULT '');
CREATE UNIQUE INDEX IF NOT EXISTS one_local_turn ON local_task(state) WHERE state='Running';
CREATE TABLE IF NOT EXISTS local_event(seq INTEGER PRIMARY KEY, task TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS local_owner (
 task TEXT PRIMARY KEY REFERENCES local_task(id), instance TEXT NOT NULL, observed REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS local_view (
 task TEXT PRIMARY KEY REFERENCES local_task(id), instance TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS local_stop (
 task TEXT PRIMARY KEY REFERENCES local_task(id), state TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class FileScope:
    """One scope definition for contracts, native policy, permissions and capture."""
    files: tuple = ()
    root: Path | None = None

    PROTECTED = ('.git', '.council-artifacts', '.devos', '.opencode', 'opencode.json', 'opencode.jsonc')

    def __post_init__(self):
        for name in self.files:
            if not isinstance(name, str) or not re.fullmatch(r"[\w./-]+", name):
                raise ValueError("Expected an exact project-relative file path")
            self.check(name, enforce_files=False)

    @property
    def label(self):
        return ('Scope: project workspace (protected paths excluded)' if not self.files
                else 'Scope: exact files — ' + ', '.join(self.files))

    @classmethod
    def relative_path(cls, name):
        if not isinstance(name, str) or not name or re.search(r'[<>:"\\|?*\x00-\x1f]', name):
            raise ValueError('Expected an exact project-relative file path')
        for part in name.split('/'):
            if (part in ('', '.', '..') or part.endswith(('.', ' ')) or PureWindowsPath(part).is_reserved()
                    or part.casefold() in cls.PROTECTED or part.casefold().startswith('.env')):
                raise ValueError('Invalid or protected file path')
        return name

    def check(self, name, *, enforce_files=True):
        name = self.relative_path(name)
        if enforce_files and self.files and name not in self.files:
            raise ValueError('File outside approved scope: ' + name)
        if self.root is not None:
            root = Path(self.root).resolve(strict=True)
            try:
                target = (root / name).resolve()
            except (OSError, RuntimeError) as exc:
                raise ValueError('Unresolvable scope path: ' + name) from exc
            if not target.is_relative_to(root):
                raise ValueError('Path resolves outside checkout scope: ' + name)
            resolved = target.relative_to(root).as_posix()
            self.relative_path(resolved)
            if enforce_files and self.files and resolved not in self.files:
                raise ValueError('Link target outside approved scope: ' + name)
            if self.files and enforce_files:
                component = root
                for part in name.split('/'):
                    component /= part
                    if component.is_symlink() or component.is_junction():
                        raise ValueError('Links are outside the exact file scope: ' + name)
            if target.exists() and not target.is_file():
                raise ValueError('Expected a regular file path: ' + name)
        return name

    def edit_rules(self, interactive):
        # Workspace edits must always be checked against the actual checkout by
        # the permission controller; an unrestricted native allow is unsafe.
        rules = [{'action':'edit', 'resource':name, 'effect':'ask' if interactive or not self.files else 'allow'}
                 for name in (self.files or ('*',))]
        if not self.files:
            for name in (*self.PROTECTED, '.env*'):
                for pattern in (name, name + '/*', '*/' + name, '*/' + name + '/*'):
                    rules.append({'action':'edit', 'resource':pattern, 'effect':'deny'})
        return rules


def validate_path(name):
    return FileScope().check(name)


def validate_checkout_path(work, name):
    return FileScope((name,), work).check(name)


def reviewed_base(project):
    ref = "refs/heads/devos-reviewed"
    reviewed = git(project, "for-each-ref", "--format=%(objectname)", ref)
    return reviewed or git(project, "rev-parse", "HEAD")


def contract(text):
    parts = text.split("\n---\n", 1)
    if len(parts) != 2 or not parts[0].startswith("---\n") or not parts[1].strip():
        raise ValueError("Expected a JSON header between --- lines, followed by the assignment")
    meta = json.loads(parts[0][4:])
    if not isinstance(meta, dict) or not isinstance(meta.get("id"), str) or not re.fullmatch(r"task[0-9]+", meta["id"]):
        raise ValueError("Expected a numbered task id")
    for key in ("files", "depends", "checks"):
        if not isinstance(meta.get(key), list):
            raise ValueError(f"Expected a list for {key}")
    FileScope(tuple(meta['files']))
    if "run" in meta and not re.fullmatch(r"[a-f0-9]{32}", str(meta["run"])):
        raise ValueError("Invalid run identity")
    if "base" in meta and not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", str(meta["base"])):
        raise ValueError("Invalid pinned base")
    if not all(isinstance(dep, str) and re.fullmatch(r"task[0-9]+",dep) for dep in meta["depends"]):
        raise ValueError("Invalid dependency")
    if not all(isinstance(cmd,list) and cmd and all(isinstance(arg,str) and arg for arg in cmd) for cmd in meta["checks"]):
        raise ValueError("Checks must be argument arrays")
    return meta


def log(db, task, message, event='TASK_ACTIVITY', payload=None):
    db.execute("INSERT INTO local_event(task,detail) VALUES(?,?)", (task,message))
    append(db, actor_kind="controller", actor_id="devos", type=event, task=task,
           payload={} if payload is None else payload)
    db.commit()


def taskrow(db, task):
    row = db.execute("SELECT * FROM local_task WHERE id=?", (task,)).fetchone()
    if row is None:
        raise ValueError("Unknown local task")
    return row


def policy(files, interactive=False):
    rules = [{"action":"*", "resource":"*", "effect":"deny"}]
    rules += [{"action":"read", "resource":"*", "effect":"allow"}]
    rules += FileScope(tuple(files)).edit_rules(interactive)
    agents = {name:{"model":MODEL} for name in ("build","title","summary","compaction")}
    agents["build"]["permissions"] = rules
    return json.dumps({"model":MODEL,"agents":agents}, indent=2)


def binary():
    exe = Path(os.environ["APPDATA"]) / "npm/node_modules/@opencode/cli/bin/opencode.exe"
    with exe.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != PIN:
            raise ValueError("OpenCode differs from the verified Windows v2.1.4 binary")
    return exe


def interactive_task(db, task):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='local_interactive'").fetchone()
                and db.execute("SELECT 1 FROM local_interactive WHERE task=?", (task,)).fetchone())


def ensure_project_base(project):
    try:
        root = Path(git(project, "rev-parse", "--show-toplevel")).resolve()
    except ValueError as exc:
        if "not a git repository" not in str(exc) or any(
            (folder / ".git").exists() for folder in (project, *project.parents)
        ):
            raise
        git(project, "init", "--quiet")
        root = project
    if root != project:
        raise ValueError(f"Select the Git project root: {root}")
    if not git(project, "rev-parse", "--revs-only", "HEAD"):
        git(project, "commit", "--only", "--allow-empty", "-m", "Initialize DevOS project")


def prepare(db, directory, project, file, *, interactive=False):
    project = project.resolve(strict=True)
    text = file.read_text(encoding="utf-8-sig")
    meta = contract(text)
    digest = hashlib.sha256(text.encode()).hexdigest()
    ensure_project_base(project)
    base = reviewed_base(project)
    if meta.get("base", base) != base:
        raise ValueError("Project baseline changed. Submit the prompt again to refresh its scope.")
    directory.mkdir(parents=True, exist_ok=True)
    work = directory.resolve() / uuid4().hex
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM local_task WHERE project != ?", (str(project),)).fetchone():
            raise ValueError("Use a separate DevOS database per disposable project")
        if db.execute("SELECT 1 FROM local_task WHERE state != 'Accepted'").fetchone():
            raise ValueError("Finish the current assignment before starting the next")
        if run := meta.get("run"):
            from . import meeting
            approved = db.execute("SELECT * FROM project_run WHERE id=?", (run,)).fetchone()
            planning = meeting.get(db, run)
            if planning and meeting.handoff_text(db, run, meta["id"]) != text:
                raise ValueError("Assignment differs from the verified D1 handoff")
            direct = db.execute("""SELECT 1 FROM journal WHERE type='DIRECT_BUILD_CONFIRMED' AND task=?
                AND json_extract(payload, '$.run')=? AND json_extract(payload, '$.digest')=?""",
                                (meta["id"], run, digest)).fetchone()
            if (approved is None or approved["project"] != str(project) or
                    (not meta.get("planned_task") and approved["base"] != base
                     and not (direct and approved["base"] is None))):
                raise ValueError("Assignment differs from the proposed run baseline")
            if not planning and not direct and (approved["route"] != "scoped-build" or
                               json.loads(approved["scopes"]) != meta["files"]):
                raise ValueError("Assignment differs from the proposed run scope")
            if not meta.get("planned_task"):
                db.execute("""CREATE TABLE IF NOT EXISTS project_run_task(
                    run TEXT PRIMARY KEY REFERENCES project_run(id), task TEXT UNIQUE NOT NULL)""")
                if db.execute("SELECT 1 FROM project_run_task WHERE run=?", (run,)).fetchone():
                    raise ValueError("Run already dispatched")
                db.execute("INSERT INTO project_run_task VALUES (?,?)", (run, meta["id"]))
        for dep in meta["depends"]:
            prior = taskrow(db, dep)
            if prior["project"] != str(project) or prior["state"] != "Accepted":
                raise ValueError(f"Dependency {dep} is unfinished")
            git(project, "merge-base", "--is-ancestor", prior["candidate"], base)
        db.execute("INSERT INTO local_task(id,project,workspace,base,contract,digest,state) VALUES(?,?,?,?,?,?,'Running')",
                   (meta["id"], str(project), str(work), base, text, digest))
        if planned := meta.get("planned_task"):
            if not meta.get("run") or not planning:
                raise ValueError("Planned tasks require a verified Full Cycle run.")
            db.execute("INSERT INTO planned_assignment VALUES (?,?,?)", (run, planned, meta["id"]))
        git(directory, "clone", "--no-local", "--quiet", str(project), str(work))
        git(work, "checkout", "--detach", base)
        scope = FileScope(tuple(meta['files']), work)
        for name in meta["files"]:
            scope.check(name)
            entry = git(work,"ls-tree",base,"--",name)
            if entry and not entry.startswith(("100644 blob ","100755 blob ")):
                raise ValueError(f"Expected a regular tracked file: {name}")
        if any((work / name).exists() for name in ("opencode.json","opencode.jsonc",".opencode")):
            raise ValueError("Choose a disposable project without OpenCode project overrides")
        interactive = interactive or not meta['files']
        if interactive:
            db.execute("CREATE TABLE IF NOT EXISTS local_interactive(task TEXT PRIMARY KEY REFERENCES local_task(id))")
            db.execute("INSERT INTO local_interactive VALUES(?)", (meta["id"],))
        (work / "opencode.jsonc").write_text(policy(meta["files"], interactive),encoding="utf-8")
        append(db,actor_kind="controller",actor_id="devos",type="TASK_DISPATCHED",
               task=meta["id"],payload={"base":base,"run":meta.get("run"),"scope":scope.label})
    return meta["id"]


def activity(db, task, item):
    sid = item.get("sessionID") or item.get("sessionId")
    kind = str(item.get("type","unknown"))
    part = item.get("part") or {}
    if sid:
        if not isinstance(sid,str) or not re.fullmatch(r"ses_[\w-]+",sid):
            raise ValueError("Invalid native session identity")
        old = taskrow(db,task)["session"]
        if old and old != sid:
            raise ValueError("Native session changed during the assignment")
        db.execute("UPDATE local_task SET session=? WHERE id=?", (sid,task))
    detail = kind
    if kind == "text":
        detail += " " + str(part.get("text", ""))
    if kind == "tool_use":
        detail += " " + str(part.get("tool","")) + " " + str((part.get("state") or {}).get("status",""))
    log(db,task,detail[:250],"TOOL_OBSERVED" if kind == "tool_use" else "TASK_ACTIVITY")
    if "permission" in kind or kind == "error":
        raise ValueError("OpenCode reported " + kind)


def capture(db, row, meta):
    work = Path(row["workspace"])
    scope = FileScope(tuple(meta['files']), work)
    if (work / "opencode.jsonc").read_text("utf-8") != policy(meta["files"], interactive_task(db,row["id"])):
        raise ValueError("Worker policy changed")
    for name in meta["files"]:
        scope.check(name)
    ignored = git(work, "ls-files", "--others", "--ignored", "--exclude-standard", "-z")
    if ignored.strip("\0"):
        raise ValueError("Ignored files require explicit review before capture")
    changed = git(work, 'diff', '--name-only', '--no-renames', '-z', row['base']).split('\0')
    untracked = git(work, 'ls-files', '--others', '--exclude-standard', '-z').split('\0')
    for name in set(changed + untracked) - {'', 'opencode.jsonc'}:
        scope.check(name, enforce_files=False)
    git(work,"add","--all","--",".",":(exclude)opencode.jsonc")
    tree = git(work,"write-tree")
    paths = git(work,"diff","--name-only","--no-renames","-z",row["base"],tree).strip("\0").split("\0")
    for name in filter(None, paths):
        scope.check(name, enforce_files=False)
    patch = git(work,"diff","--no-ext-diff","--binary",row["base"],tree)
    if paths == [""] or (scope.files and not set(paths).issubset(scope.files)):
        db.execute("UPDATE local_task SET patch=?, candidate=NULL WHERE id=?", (patch, row["id"]))
        db.commit()
        raise ValueError("Empty patch or out-of-scope files: " + ", ".join(paths))
    for name in paths:
        scope.check(name)
        entry = git(work, "--literal-pathspecs", "ls-tree", tree, "--", name)
        if entry and not entry.startswith(("100644 blob ", "100755 blob ")):
            link = work / name
            if (not entry.startswith("120000 blob ") or not link.is_symlink()
                    or Path(os.readlink(link)).anchor):
                raise ValueError("Expected a regular file or verified checkout link: " + name)
    candidate = git(work,"commit-tree",tree,"-p",row["base"],"-m","DevOS " + row["id"])
    git(work,"update-ref","refs/devos/candidate",candidate)
    db.execute("UPDATE local_task SET patch=?, candidate=? WHERE id=?", (patch,candidate,row["id"]))
    append(db,actor_kind="controller",actor_id="devos",type="CANDIDATE_CAPTURED",
           task=row["id"],payload={"candidate":candidate})
    db.commit()
    return candidate


class StopRequested(ValueError):
    pass


def stop_pending(db, task):
    row = db.execute("SELECT state FROM local_stop WHERE task=?", (task,)).fetchone()
    return row is not None and row["state"] == "requested"


def turn(db, task, revision=None, expected_candidate=None):
    row = taskrow(db,task)
    meta = contract(row["contract"])
    work = Path(row["workspace"])
    if revision is not None:
        if not revision.strip() or not row["session"]:
            raise ValueError("A revision requires feedback and an observed native session")
        with db:
            db.execute("BEGIN IMMEDIATE")
            if expected_candidate and taskrow(db,task)["candidate"] != expected_candidate:
                raise ValueError("Displayed candidate changed; refresh before revising")
            changed = db.execute("UPDATE local_task SET state='Running' WHERE id=? AND state IN ('Awaiting review','Blocked')",(task,))
            if changed.rowcount != 1:
                raise ValueError("Task is unavailable for revision")
            db.execute("DELETE FROM local_stop WHERE task=?", (task,))
            append(db,actor_kind="operator",actor_id="human",type="REVISION_REQUESTED",task=task,
                   payload={"previous_candidate":row["candidate"]})
    try:
        if (work / "opencode.jsonc").read_text("utf-8") != policy(meta["files"], interactive_task(db,row["id"])):
            raise ValueError("Worker policy changed")
        if interactive_task(db,task):
            from .permissions import run
            run(db,row,meta,(revision or row["contract"]) + "\nUse native edits only. Leave Git and checks to DevOS.")
        else:
            argv = [str(binary()),"run","--standalone","--agent","build","--model",MODEL,"--format","json"]
            if revision is not None:
                argv.extend(["--session",row["session"]])
            argv.extend(["--", (revision or row["contract"]) + "\nUse native edits only. Leave Git and checks to DevOS."])
            log(db,task,"Local Windows / non-isolated / D1 / " + MODEL)
            with subprocess.Popen(argv,cwd=work,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL,text=True,encoding="utf-8",errors="replace") as proc:
                def terminate():
                    subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True)
                timer = Timer(180,terminate)
                timer.start()
                try:
                    for line in proc.stdout:
                        if line.strip():
                            activity(db,task,json.loads(line))
                    code = proc.wait()
                finally:
                    if proc.poll() is None:
                        terminate()
                    timer.cancel()
            log(db,task,f"OpenCode exit {code}")
            if code or not taskrow(db,task)["session"]:
                raise ValueError("OpenCode failed or supplied no native session ID")
        if stop_pending(db,task):
            raise StopRequested("Worker stopped")
        candidate = capture(db,row,meta)
        if meta["checks"]:
            checkdir = work.parent / ("check-" + uuid4().hex)
            git(work.parent,"clone","--no-local","--quiet",str(work),str(checkdir))
            git(checkdir,"fetch",str(work),candidate)
            git(checkdir,"checkout","--detach",candidate)
            for cmd in meta["checks"]:
                result = subprocess.run(cmd,cwd=checkdir,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
                log(db,task,f"Check {cmd[0]} exit {result.returncode} for {candidate}",
                    "CHECK_RECORDED",{"candidate":candidate,"exit":result.returncode})
                if result.returncode:
                    raise ValueError("Acceptance check failed")
        db.execute("BEGIN IMMEDIATE")
        if stop_pending(db,task):
            db.rollback()
            raise StopRequested("Worker stopped")
        db.execute("UPDATE local_task SET state='Awaiting review' WHERE id=?", (task,))
        log(db,task,"Awaiting human review: " + candidate,"CANDIDATE_SUBMITTED",{"candidate":candidate})
    except StopRequested as exc:
        db.execute("UPDATE local_stop SET state='confirmed' WHERE task=?", (task,))
        db.execute("UPDATE local_task SET state='Blocked' WHERE id=?", (task,))
        log(db,task,str(exc),"STOP_CONFIRMED")
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        db.rollback()
        if stop_pending(db,task):
            db.execute("UPDATE local_stop SET state='unconfirmed' WHERE task=?", (task,))
            log(db,task,"Stop could not be confirmed","STOP_UNCONFIRMED")
        else:
            db.execute("UPDATE local_task SET state='Blocked' WHERE id=?", (task,))
            log(db,task,str(exc),"TASK_BLOCKED")
        raise


def accept(db, task, candidate):
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = taskrow(db,task)
        if row["state"] != "Awaiting review" or candidate != row["candidate"]:
            raise ValueError("Approval requires the current reviewed commit")
        append(db,actor_kind="operator",actor_id="human",type="INTEGRATION_REQUESTED",
               task=task,payload={"candidate":candidate,"base":row["base"]})
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = taskrow(db,task)
        if row["state"] == "Accepted" and row["candidate"] == candidate:
            return
        if row["state"] != "Awaiting review" or candidate != row["candidate"]:
            raise ValueError("Approval requires the current reviewed commit")
        project = Path(row["project"])
        ref = "refs/heads/devos-reviewed"
        if ("branch " + ref) in git(project,"worktree","list","--porcelain").splitlines():
            raise ValueError("Review branch is checked out")
        head = git(project,"for-each-ref","--format=%(objectname)",ref)
        if head != candidate:
            if (head or git(project,"rev-parse","HEAD")) != row["base"]:
                raise ValueError("Review base changed")
            git(project,"fetch","--no-tags",row["workspace"],candidate)
            git(project,"update-ref",ref,candidate,head or "0"*len(candidate))
        finish_acceptance(db,task,candidate)


def finish_acceptance(db, task, candidate):
    db.execute("UPDATE local_task SET state='Accepted' WHERE id=?", (task,))
    log(db,task,"Accepted on devos-reviewed: " + candidate,"INTEGRATION_PUBLISHED",{"candidate":candidate})


def reconcile_published(db):
    tasks, _ = snapshot(db)
    for row in tasks:
        if row["state"] != "Awaiting review":
            continue
        request = db.execute("""SELECT payload FROM journal WHERE task=? AND type='INTEGRATION_REQUESTED'
                                ORDER BY seq DESC LIMIT 1""",(row["id"],)).fetchone()
        if request is None or json.loads(request[0])["candidate"] != row["candidate"]:
            continue
        with db:
            db.execute("BEGIN IMMEDIATE")
            current = taskrow(db,row["id"])
            if current["state"] != "Awaiting review" or current["candidate"] != row["candidate"]:
                continue
            try:
                head = git(Path(row["project"]),"for-each-ref","--format=%(objectname)","refs/heads/devos-reviewed")
            except ValueError:
                continue
            if head == row["candidate"]:
                finish_acceptance(db,row["id"],head)


def snapshot(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='local_task'").fetchone():
        return [], []
    tasks = []
    for row in db.execute("SELECT * FROM local_task ORDER BY rowid"):
        task = dict(row)
        try:
            scope = FileScope(tuple(contract(task.pop("contract"))["files"]))
            task["scope"] = scope.label
            task["workspace_scope"] = not scope.files
        except ValueError:
            task["scope"] = None
        tasks.append(task)
    return tasks, [dict(r) for r in db.execute("SELECT * FROM local_event ORDER BY seq")]

