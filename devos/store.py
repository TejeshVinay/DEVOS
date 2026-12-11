"""Durable offline session controller. All mutations use one SQLite transaction."""
from contextlib import contextmanager
import sqlite3
import time
from uuid import uuid4

SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS project(id INTEGER PRIMARY KEY CHECK(id=1), mode TEXT CHECK(mode='offline'));
INSERT OR IGNORE INTO project VALUES(1,'offline');
CREATE TABLE IF NOT EXISTS developer(id TEXT PRIMARY KEY CHECK(id IN ('D1','D2','D3')));
INSERT OR IGNORE INTO developer VALUES('D1'),('D2'),('D3');
CREATE TABLE IF NOT EXISTS attempt(
    id TEXT PRIMARY KEY, developer TEXT NOT NULL REFERENCES developer(id),
    purpose TEXT NOT NULL, session TEXT NOT NULL UNIQUE, deadline INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('running','cancelling','stopped')),
    tokens INTEGER CHECK(tokens >= 0));
CREATE UNIQUE INDEX IF NOT EXISTS active_developer ON attempt(developer) WHERE state != 'stopped';
CREATE TABLE IF NOT EXISTS event(seq INTEGER PRIMARY KEY, attempt TEXT NOT NULL REFERENCES attempt(id),
    kind TEXT NOT NULL, occurred INTEGER NOT NULL);
PRAGMA user_version=1;
COMMIT;
"""

@contextmanager
def database(path, *, initialize=False):
    if initialize:
        path.parent.mkdir(parents=True, exist_ok=True)
    mode = "rwc" if initialize else "rw"
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=" + mode, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA busy_timeout=5000")
        connection.execute("PRAGMA foreign_keys=ON")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version == 0 and initialize:
            connection.execute("PRAGMA journal_mode=WAL")
        if version != 3:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                _migrate(connection, initialize)
        yield connection
    finally:
        connection.close()


def _migrate(connection, initialize):
    from .delivery import SCHEMA as delivery_schema
    from .journal import SCHEMA as journal_schema

    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version == 0 and initialize:
        if connection.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            raise ValueError("Choose an empty database for initialization")
        # The migration owns the transaction. The fixture schema includes its own wrapper.
        baseline = SCHEMA.strip().removeprefix("BEGIN IMMEDIATE;").removesuffix("COMMIT;")
        _execute_schema(connection, baseline)
        version = 1
    if version not in (1, 2, 3):
        raise ValueError("Unsupported project database")
    if version == 1:
        _execute_schema(connection, delivery_schema)
    if version < 3:
        _execute_schema(connection, journal_schema)
        connection.execute("CREATE TABLE IF NOT EXISTS project_setting("
                           "key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        connection.execute("PRAGMA user_version=3")


def _execute_schema(connection, schema):
    statement = ""
    for line in schema.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            connection.execute(statement)
            statement = ""


def record(db, attempt, kind, now):
    db.execute("INSERT INTO event(attempt,kind,occurred) VALUES(?,?,?)", (attempt, kind, now))


def expire(db, now):
    rows = db.execute("SELECT id FROM attempt WHERE state='running' AND deadline<=?", (now,)).fetchall()
    for row in rows:
        db.execute("UPDATE attempt SET state='cancelling' WHERE id=?", (row["id"],))
        record(db, row["id"], "deadline_reached", now)


def start(db, developer, purpose, seconds):
    with db:
        db.execute("BEGIN IMMEDIATE")
        return reserve(db, developer, purpose, seconds)


def reserve(db, developer, purpose, seconds):
    if purpose not in ("meeting","implementation","review","learning") or not 1 <= seconds <= 86400:
        raise ValueError("Invalid purpose or deadline (1–86400 seconds)")
    now = int(time.time())
    attempt = uuid4().hex
    expire(db, now)
    db.execute("INSERT INTO attempt VALUES(?,?,?,?,?,'running',NULL)",
               (attempt, developer, purpose, "fake-" + attempt, now + seconds))
    record(db, attempt, "fake_prompt_started", now)
    return attempt


def transition(db, attempt, action, tokens=None):
    if tokens is not None and (action != "confirm" or type(tokens) is not int or tokens < 0):
        raise ValueError("Supply a nonnegative fake token total only on confirmation")
    now = int(time.time())
    with db:
        db.execute("BEGIN IMMEDIATE")
        expire(db, now)
        row = db.execute("SELECT state,tokens FROM attempt WHERE id=?", (attempt,)).fetchone()
        if row is None:
            raise ValueError("Unknown attempt")
        if action == "cancel":
            if row["state"] == "cancelling":
                return
            if row["state"] != "running":
                raise ValueError("Attempt already stopped")
            state = "cancelling"
        elif action == "confirm":
            if row["state"] == "stopped":
                if row["tokens"] != tokens:
                    raise ValueError("Conflicting usage on replay")
                return
            state = "stopped"
        else:
            raise ValueError("Unknown action")
        db.execute("UPDATE attempt SET state=?,tokens=? WHERE id=?", (state, tokens, attempt))
        record(db, attempt, "fake_" + state, now)


def status(db, *, update_deadlines=True):
    with db:
        db.execute("BEGIN IMMEDIATE" if update_deadlines else "BEGIN")
        if update_deadlines:
            expire(db, int(time.time()))
        rows = db.execute("SELECT * FROM attempt ORDER BY rowid").fetchall()
        events = db.execute("SELECT * FROM event ORDER BY seq").fetchall()
        from .delivery import report
        delivery = report(db)
        from .local_run import snapshot
        tasks, activity = snapshot(db)
    return {"local_tasks":tasks,"local_activity":activity,"delivery":delivery, "mode":"local-windows" if tasks else "offline", "attempts":[dict(r) for r in rows], "events":[dict(r) for r in events],
            "active":sum(r["state"] != "stopped" for r in rows), "capacity":3}
