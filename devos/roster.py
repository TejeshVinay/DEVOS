"""Offline controller-side ownership store. All projects must use the same owner DB.

Project keys are stable opaque IDs supplied by the caller. A token identifies
one reservation, never a worker process; this module cannot confirm process exit.
"""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4


class RosterError(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


_HELD = "state IN ('held','stop_unconfirmed')"
_LEASE_VIEW = """SELECT l.token,l.slot,l.purpose,l.state,i.id AS identity_id,i.project,i.name
                 FROM lease l JOIN identity i ON i.id=l.identity_id"""


def _key(value):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError('expected a nonblank key without surrounding whitespace')
    return value


class Roster:
    def __init__(self, owner_db=None):
        self.path = (Path(owner_db) if owner_db is not None else
                     Path.home() / '.devos' / 'roster-owner.sqlite').resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction() as db:
            tag = db.execute('PRAGMA application_id').fetchone()[0]
            if tag == 0 and not db.execute('SELECT 1 FROM sqlite_master LIMIT 1').fetchone():
                db.execute('PRAGMA application_id=0x44565231')  # DVR1
                db.execute('''CREATE TABLE identity(
                    id TEXT PRIMARY KEY NOT NULL, project TEXT NOT NULL, name TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('active','bench','drained')),
                    UNIQUE(project,name))''')
                db.execute('''CREATE TABLE lease(
                    token TEXT PRIMARY KEY NOT NULL, identity_id TEXT NOT NULL REFERENCES identity(id),
                    purpose TEXT NOT NULL, slot INTEGER NOT NULL CHECK(slot IN (1,2,3)),
                    state TEXT NOT NULL CHECK(state IN
                        ('held','stop_unconfirmed','completed','failed','stopped')))''')
                db.execute(f'CREATE UNIQUE INDEX held_slot ON lease(slot) WHERE {_HELD}')
                db.execute(f'CREATE UNIQUE INDEX held_identity ON lease(identity_id) WHERE {_HELD}')
            elif tag != 0x44565231:
                raise RosterError('NOT_OWNER_DB')
            db.execute('''CREATE TABLE IF NOT EXISTS command_receipt(
                command_id TEXT PRIMARY KEY, project TEXT NOT NULL, name TEXT NOT NULL,
                purpose TEXT NOT NULL, lease TEXT NOT NULL REFERENCES lease(token))''')
            db.execute('''CREATE TABLE IF NOT EXISTS lease_scope(
                lease TEXT NOT NULL REFERENCES lease(token), project TEXT NOT NULL,
                task TEXT NOT NULL, revision TEXT NOT NULL, path TEXT NOT NULL,
                PRIMARY KEY(lease,path))''')

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('BEGIN IMMEDIATE')
            yield db

    @staticmethod
    def _seed(db, project):
        if not db.execute('SELECT 1 FROM identity WHERE project=? LIMIT 1', (_key(project),)).fetchone():
            db.executemany("INSERT INTO identity VALUES(?,?,?,'active')",
                           [(uuid4().hex, project, n) for n in ('D1', 'D2', 'D3')])

    @staticmethod
    def _identity(db, project, name):
        row = db.execute('SELECT * FROM identity WHERE project=? AND name=?',
                         (project, _key(name))).fetchone()
        if row is None:
            raise RosterError('UNKNOWN_IDENTITY')
        return dict(row)

    def identities(self, project):
        with self._transaction() as db:
            self._seed(db, project)
            return [dict(r) for r in db.execute('SELECT * FROM identity WHERE project=? ORDER BY rowid',
                                                (project,))]

    def add(self, project, name):
        """Create an identity on the bench; retries preserve ID and current state."""
        with self._transaction() as db:
            self._seed(db, project)
            db.execute("INSERT INTO identity VALUES(?,?,?,'bench') ON CONFLICT(project,name) DO NOTHING",
                       (uuid4().hex, project, _key(name)))
            return self._identity(db, project, name)

    def _set_state(self, project, name, state):
        with self._transaction() as db:
            self._seed(db, project)
            db.execute('UPDATE identity SET state=? WHERE project=? AND name=?', (state, project, name))
            return self._identity(db, project, name)

    def drain(self, project, name):
        """Prevent new reservations; existing leases are unaffected."""
        return self._set_state(project, name, 'drained')

    def activate(self, project, name):
        return self._set_state(project, name, 'active')

    def leases(self, project):
        """Return current capacity holders for controller recovery (includes tokens)."""
        with self._transaction() as db:
            return [dict(r) for r in db.execute(
                _LEASE_VIEW + f' WHERE i.project=? AND l.{_HELD} ORDER BY l.slot', (_key(project),))]

    def acquire(self, project, name, purpose, *, command_id=None, resources=(), task='', revision=''):
        paths = sorted(set(resources))
        if paths:
            from .local_run import validate_path
            _key(task); _key(revision)
            for path in paths:
                if path != '*':
                    validate_path(path)
        with self._transaction() as db:
            self._seed(db, project)
            if command_id is not None:
                old = db.execute('SELECT * FROM command_receipt WHERE command_id=?', (_key(command_id),)).fetchone()
                if old:
                    if (old['project'],old['name'],old['purpose']) != (project,name,purpose):
                        raise RosterError('COMMAND_CONFLICT')
                    scopes = [tuple(r) for r in db.execute('SELECT task,revision,path FROM lease_scope WHERE lease=? ORDER BY path', (old['lease'],))]
                    if scopes != [(task,revision,path) for path in paths]:
                        raise RosterError('COMMAND_CONFLICT')
                    return dict(db.execute(_LEASE_VIEW+' WHERE l.token=?',(old['lease'],)).fetchone())
            identity = self._identity(db, project, name)
            if identity['state'] != 'active':
                raise RosterError('INACTIVE')
            held = dict(db.execute(f'SELECT slot,identity_id FROM lease WHERE {_HELD}'))
            if identity['id'] in held.values():
                raise RosterError('IDENTITY_BUSY')
            slot = next((s for s in (1, 2, 3) if s not in held), None)
            if slot is None:
                raise RosterError('CAPACITY')
            active = db.execute('SELECT s.task,s.path FROM lease_scope s JOIN lease l ON l.token=s.lease '
                                f'WHERE s.project=? AND l.{_HELD}',(project,))
            for row in active:
                if task and row['task'] == task:
                    raise RosterError('TASK_BUSY')
                for path in paths:
                    a,b = row['path'].casefold().rstrip('/'),path.casefold().rstrip('/')
                    if a == '*' or b == '*' or a == b or a.startswith(b+'/') or b.startswith(a+'/'):
                        raise RosterError('RESOURCE_BUSY')
            token = uuid4().hex
            db.execute("INSERT INTO lease VALUES(?,?,?,?,'held')",
                       (token, identity['id'], _key(purpose), slot))
            db.executemany('INSERT INTO lease_scope VALUES(?,?,?,?,?)',
                           [(token,project,task,revision,path) for path in paths])
            if command_id is not None:
                db.execute('INSERT INTO command_receipt VALUES(?,?,?,?,?)', (command_id,project,name,purpose,token))
            return dict(db.execute(_LEASE_VIEW + ' WHERE l.token=?', (token,)).fetchone())

    def outcome(self, project, name, token, state):
        """Record a fenced result. Only confirmed 'stopped' clears an uncertain stop."""
        if state not in ('completed', 'failed', 'stopped', 'stop_unconfirmed'):
            raise ValueError('unknown outcome')
        with self._transaction() as db:
            row = db.execute(_LEASE_VIEW + f' WHERE i.project=? AND i.name=? AND l.token=? AND l.{_HELD}',
                             (_key(project), _key(name), _key(token))).fetchone()
            if row is None:
                raise RosterError('STALE_LEASE')
            if row['state'] == 'stop_unconfirmed' and state not in ('stopped', 'stop_unconfirmed'):
                raise RosterError('STOP_UNCONFIRMED')
            db.execute('UPDATE lease SET state=? WHERE token=?', (state, token))
            return dict(row) | {'state': state}
