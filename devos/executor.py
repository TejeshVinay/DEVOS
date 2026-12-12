"""Durable prompt admission; no network request is automatically replayed.

The trusted supervisor supplies the current fencing token and authenticates the
binding. This ledger does not itself grant authority or reserve inference slots.
"""
from contextlib import contextmanager
from hashlib import sha256
import sqlite3
import json


class AdmissionLedger:
    def __init__(self, path):
        self.path = path
        with self._db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS prompt_admission(
                id TEXT PRIMARY KEY, session TEXT NOT NULL, fence TEXT NOT NULL,
                digest TEXT NOT NULL, state TEXT NOT NULL)''')
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS pending_session ON prompt_admission(session) WHERE state!='stopped'")
            db.execute('CREATE TABLE IF NOT EXISTS prompt_result(id TEXT PRIMARY KEY, payload TEXT NOT NULL)')

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute('BEGIN IMMEDIATE')
                yield db
        finally:
            db.close()

    def get(self, turn):
        with self._db() as db:
            row = db.execute('SELECT * FROM prompt_admission WHERE id=?', (turn,)).fetchone()
            if row is None:
                raise ValueError('unknown admission')
            return dict(row)

    def submit(self, turn, session, fence, text, send):
        if not all(isinstance(v, str) and v.strip() for v in (turn, session, fence, text)):
            raise ValueError('turn, session, fence and exact prompt required')
        digest = sha256(text.encode('utf-8')).hexdigest()
        with self._db() as db:
            old = db.execute('SELECT * FROM prompt_admission WHERE id=?', (turn,)).fetchone()
            if old:
                if (old['session'], old['fence'], old['digest']) != (session, fence, digest):
                    raise ValueError('turn ID reused with different binding or prompt')
                # A previous process may have died after persisting intent but
                # before/after sending. Even "sending" must not be retried.
                return dict(old)
            try:
                db.execute("INSERT INTO prompt_admission VALUES(?,?,?,?,'sending')", (turn, session, fence, digest))
            except sqlite3.IntegrityError as exc:
                raise ValueError('session has an unresolved turn') from exc
        try:
            acknowledged = send(text)
        except (OSError, ValueError, TypeError):
            acknowledged = False
        with self._db() as db:
            db.execute("UPDATE prompt_admission SET state=? WHERE id=? AND state='sending'",
                       ('admitted' if acknowledged is True else 'unknown', turn))
        return self.get(turn)

    def finish(self, turn, fence, *, confirmed):
        with self._db() as db:
            row = db.execute('SELECT * FROM prompt_admission WHERE id=? AND fence=?', (turn, fence)).fetchone()
            if row is None:
                raise ValueError('stale admission ownership')
            if confirmed is True:
                db.execute("UPDATE prompt_admission SET state='stopped' WHERE id=?", (turn,))
        return self.get(turn)

    def result(self, turn, session, text):
        with self._db() as db:
            row = db.execute('SELECT a.session,a.digest,r.payload FROM prompt_admission a '
                             'LEFT JOIN prompt_result r ON r.id=a.id WHERE a.id=?',(turn,)).fetchone()
            if row is None:
                return None
            if row['session'] != session or row['digest'] != sha256(text.encode()).hexdigest():
                raise ValueError('Stored turn input or session differs')
            return json.loads(row['payload']) if row['payload'] else None

    def record_result(self, turn, fence, value):
        encoded = json.dumps(value,sort_keys=True,allow_nan=False)
        with self._db() as db:
            row = db.execute("SELECT 1 FROM prompt_admission WHERE id=? AND fence=? AND state='admitted'",(turn,fence)).fetchone()
            if not row:
                raise ValueError('Result does not belong to an admitted turn')
            old = db.execute('SELECT payload FROM prompt_result WHERE id=?',(turn,)).fetchone()
            if old and old[0] != encoded:
                raise ValueError('Conflicting result for the same native turn')
            db.execute('INSERT OR IGNORE INTO prompt_result VALUES(?,?)',(turn,encoded))
