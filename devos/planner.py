"""Deterministic task planning and serial D1 readiness."""
import json
from pathlib import Path

from . import journal, local_run, specification
from .delivery import git


def exists(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE name='task_plan'").fetchone() is not None


def validate(tasks, spec, *, root=None):
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("Task plan is empty.")
    reqs = {row["id"] for row in spec["requirements"]}
    criteria = {row["id"]: row["requirement_id"] for row in spec["acceptance"]}
    graph, covered, tested = {}, set(), set()
    for task in tasks:
        key = task["task_id"]
        if key in graph:
            raise ValueError("Duplicate planned task ID.")
        graph[key] = task["depends_on"]
        if not task["title"].strip() or not task["description"].strip():
            raise ValueError("Planned tasks need a title and description.")
        linked = set(task["requirement_ids"])
        evidence = set(task["acceptance_criteria_ids"])
        if (not linked or not evidence or linked - reqs or evidence - criteria.keys()
                or {criteria[ac] for ac in evidence} != linked):
            raise ValueError("Task references invalid requirements or acceptance criteria.")
        covered.update(linked)
        tested.update(evidence)
        files = task["allowed_files"]
        if not files and task.get("workspace_scoped") is not True:
            raise ValueError("Empty file scope requires explicit workspace scope.")
        scope = local_run.FileScope(tuple(files), root)
        for path in files:
            scope.check(path)
        checks = task["checks"]
        if {row["criterion_id"] for row in checks} != evidence:
            raise ValueError("Every task criterion needs a check or manual evidence marker.")
        for check in checks:
            if check.get("kind") == "manual":
                if not check.get("instruction"):
                    raise ValueError("Manual evidence marker needs an instruction.")
            elif (check.get("kind") != "command" or not isinstance(check.get("argv"), list)
                  or not check["argv"] or not all(isinstance(arg, str) and arg for arg in check["argv"])):
                raise ValueError("Command checks require a nonempty argument array.")
    if covered != reqs or tested != criteria.keys():
        raise ValueError("Task plan has uncovered requirements or acceptance criteria.")
    specification.topological(graph)


def create(db, run, bundle, identity, project):
    spec = bundle["spec"]
    ids = {row["id"]: f"TASK-{index:03d}" for index, row in enumerate(spec["components"], 1)}
    tasks = []
    for item in spec["components"]:
        criteria = [row for row in spec["acceptance"] if row["requirement_id"] in item["requirement_ids"]]
        tasks.append({
            "task_id": ids[item["id"]], "title": item["name"], "description": item["description"],
            "requirement_ids": item["requirement_ids"], "acceptance_criteria_ids": [row["id"] for row in criteria],
            "allowed_files": item["files"], "workspace_scoped": False,
            "depends_on": [ids[key] for key in item["depends_on"]],
            "checks": [{"kind": "manual", "criterion_id": row["id"], "instruction": row["description"]}
                       for row in criteria],
        })
    validate(tasks, spec, root=Path(project))
    for path in spec["directory_tree"]:
        entry = git(project, "--literal-pathspecs", "ls-tree", bundle["base"], "--", path)
        if entry and not entry.startswith(("100644 blob ", "100755 blob ")):
            raise ValueError(f"Planned path is not a regular file at the verified revision: {path}")
        for parent in Path(path).parents:
            if parent == Path("."):
                continue
            entry = git(project, "--literal-pathspecs", "ls-tree", bundle["base"], "--", parent.as_posix())
            if entry and not entry.startswith("040000 tree "):
                raise ValueError(f"Planned path traverses a non-directory: {parent.as_posix()}")
    db.execute("""CREATE TABLE IF NOT EXISTS task_plan (
        run TEXT PRIMARY KEY REFERENCES meeting(run), bundle_digest TEXT NOT NULL,
        base TEXT NOT NULL, tasks TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS planned_assignment (
        run TEXT NOT NULL REFERENCES task_plan(run), task_id TEXT NOT NULL,
        local_id TEXT NOT NULL UNIQUE REFERENCES local_task(id), PRIMARY KEY(run,task_id))""")
    db.execute("INSERT INTO task_plan VALUES (?,?,?,?)", (run, identity, bundle["base"], json.dumps(tasks)))
    journal.append(db, actor_kind="controller", actor_id="devos", type="TASK_PLAN_CREATED",
                   payload={"run": run, "tasks": list(ids.values()), "base": bundle["base"]})


def project(db, run):
    if not exists(db):
        return None
    row = db.execute("SELECT * FROM task_plan WHERE run=?", (run,)).fetchone()
    if row is None:
        return None
    assignments = {}
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='local_task'").fetchone():
        assignments = {item["task_id"]: dict(item) for item in db.execute(
            """SELECT p.task_id, t.id, t.state, t.base, t.candidate FROM planned_assignment p
               JOIN local_task t ON t.id=p.local_id WHERE p.run=? ORDER BY t.rowid""", (run,))}
    tasks = json.loads(row["tasks"])
    completed = {key for key, item in assignments.items() if item["state"] == "Accepted"}
    for task in tasks:
        assigned = assignments.get(task["task_id"])
        if assigned:
            task["state"] = {"Accepted": "COMPLETED", "Blocked": "FAILED"}.get(assigned["state"], "IN_PROGRESS")
            task["local_id"] = assigned["id"]
        else:
            task["state"] = "READY" if set(task["depends_on"]) <= completed else "BLOCKED"
    ready = [task for task in tasks if task["state"] == "READY"]
    overlaps = []
    for i, first in enumerate(ready):
        for second in ready[i + 1:]:
            paths = {path.casefold() for path in first["allowed_files"]} & {
                path.casefold() for path in second["allowed_files"]}
            if paths or first["workspace_scoped"] or second["workspace_scoped"]:
                overlaps.append({"tasks": [first["task_id"], second["task_id"]], "files": sorted(paths)})
    return {"bundle_digest": row["bundle_digest"], "base": row["base"], "tasks": tasks,
            "overlaps": overlaps, "assignments": assignments}


def next_task(plan, bundle, identity, repo):
    if not plan or plan["bundle_digest"] != identity or plan["base"] != bundle["base"]:
        raise ValueError("A valid task plan for the verified bundle is required.")
    validate(plan["tasks"], bundle["spec"], root=repo)
    head = plan["base"]
    for assigned in plan["assignments"].values():
        if assigned["state"] != "Accepted":
            raise ValueError("Finish the current D1 assignment before starting another.")
        if assigned["base"] != head or not assigned["candidate"]:
            raise ValueError("Accepted tasks do not form the verified base chain.")
        head = assigned["candidate"]
    if local_run.reviewed_base(repo) != head:
        raise ValueError("Project baseline changed outside this task plan.")
    task = next((task for task in plan["tasks"] if task["state"] == "READY"), None)
    if task is None:
        raise ValueError("No READY tasks remain.")
    return task, head


def set_command(db, run, bundle, identity, task_id, criterion_id, argv):
    plan = project(db, run)
    if not plan or plan["bundle_digest"] != identity:
        raise ValueError("The task plan no longer matches the verified bundle.")
    task = next((item for item in plan["tasks"] if item["task_id"] == task_id), None)
    if task is None or task_id in plan["assignments"]:
        raise ValueError("Choose an undispatched planned task.")
    check = next((item for item in task["checks"] if item["criterion_id"] == criterion_id), None)
    if check is None:
        raise ValueError("That acceptance criterion does not belong to the task.")
    check.update(kind="command", argv=argv)
    validate(plan["tasks"], bundle["spec"])
    tasks = [{key: value for key, value in item.items() if key not in {"state", "local_id"}}
             for item in plan["tasks"]]
    db.execute("UPDATE task_plan SET tasks=? WHERE run=?", (json.dumps(tasks), run))
    from .memory import revoke_tasks
    revoke_tasks(db,run,task=task_id,reason='Approved acceptance check changed')
    journal.append(db, actor_kind="operator", actor_id="human", type="TASK_CHECK_APPROVED",
                   payload={"run": run, "planned_task": task_id, "criterion": criterion_id})
