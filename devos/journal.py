"""Typed SQLite events. The caller owns the state change and commit."""
from dataclasses import dataclass
import json
import re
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
SENSITIVE_KEY = re.compile(r"api_?key|token|secret|password|authorization", re.IGNORECASE)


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


def _validate_payload(value):
    if isinstance(value, dict):
        for key, nested in value.items():
            if SENSITIVE_KEY.search(str(key)):
                raise ValueError("Sensitive field in journal payload")
            _validate_payload(nested)
    elif isinstance(value, (list, tuple)):
        for nested in value:
            _validate_payload(nested)


def append(db, *, actor_kind, actor_id, type, task=None, attempt=None, session=None,
           payload=None, now=None):
    payload = {} if payload is None else payload
    if not isinstance(payload, dict):
        raise ValueError("Journal payload must be an object")
    _validate_payload(payload)
    encoded = json.dumps(payload, sort_keys=True, default=str)
    fields = (SCHEMA_VERSION, int(time.time()) if now is None else now,
              actor_kind, actor_id, type, task, attempt, session)
    result = db.execute(
        """INSERT INTO journal(schema_version, occurred, actor_kind, actor_id, type,
                               task, attempt, session, payload)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (*fields, encoded),
    )
    return JournalEvent(result.lastrowid, *fields, json.loads(encoded))


def read_since(db, cursor=0, limit=500):
    if cursor < 0 or limit < 1:
        raise ValueError("Use a nonnegative cursor and a positive limit")
    rows = db.execute(
        """SELECT seq, schema_version, occurred, actor_kind, actor_id, type,
                  task, attempt, session, payload
           FROM journal WHERE seq > ? ORDER BY seq LIMIT ?""",
        (cursor, limit),
    )
    return [JournalEvent(*row[:-1], json.loads(row[-1])) for row in rows]


def latest_seq(db):
    return db.execute("SELECT COALESCE(MAX(seq), 0) FROM journal").fetchone()[0]

