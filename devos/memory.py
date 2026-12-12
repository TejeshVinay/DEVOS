"""Controller-owned, append-only project memory. Inputs must already be public and sanitized.

An approved write is a trusted controller assertion about an external approval;
``source`` identifies that record. Never expose append() directly to workers.
"""
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3


class StaleRevision(ValueError):
    """A pinned record was superseded or its approved dependencies changed."""


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(text):
    return sha256(text.encode('utf-8')).hexdigest()


KINDS = frozenset('meeting message proposal decision artifact task outcome blocker skill evidence interface acceptance policy'.split())
SECRET = re.compile(r'(?i)(?:-----BEGIN [^\n]*PRIVATE KEY|\bbearer\s+[\w.~-]+|'
                    r'(?:api[_-]?key|password|secret|access[_-]?token|authorization|private_history)"?\s*[:=]|'
                    r'\b(?:sk-|ghp_)[\w-]{12,})')


def public_text(value):
    if SECRET.search(canonical(value)):
        raise ValueError('refusing private or credential-like material')


class MemoryStore:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS memory_revision(
          project TEXT NOT NULL,kind TEXT NOT NULL,key TEXT NOT NULL, revision INTEGER NOT NULL,
          status TEXT NOT NULL,digest TEXT PRIMARY KEY, document TEXT NOT NULL,
          UNIQUE(project,kind,key,revision));
        CREATE TABLE IF NOT EXISTS memory_edge(
          child TEXT REFERENCES memory_revision(digest),parent TEXT REFERENCES memory_revision(digest),
          PRIMARY KEY(child,parent));
        CREATE INDEX IF NOT EXISTS memory_reverse ON memory_edge(parent,child);
        CREATE TABLE IF NOT EXISTS memory_pack(digest TEXT PRIMARY KEY, serialized TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS memory_invocation(project TEXT,invocation TEXT,request TEXT NOT NULL,
          digest TEXT REFERENCES memory_pack(digest), PRIMARY KEY(project,invocation));
        CREATE TABLE IF NOT EXISTS memory_pin(pack TEXT REFERENCES memory_pack(digest),
          record TEXT REFERENCES memory_revision(digest), PRIMARY KEY(record,pack));
        CREATE TABLE IF NOT EXISTS memory_revocation(record TEXT PRIMARY KEY, reason TEXT NOT NULL);
        ''')

    def close(self):
        self.db.close()

    @contextmanager
    def transaction(self):
        """Compose freshness checks and caller mutations in one write transaction."""
        if self.db.in_transaction:
            yield
            return
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def latest(self, project, kind, key, *, approved=False):
        row = self.db.execute('SELECT digest FROM memory_revision WHERE project=? AND kind=? AND key=? '
                              + ("AND status='approved' " if approved else '') + 'ORDER BY revision DESC LIMIT 1',
                              (project, kind, key)).fetchone()
        return row[0] if row else None

    def get(self, project, ref):
        row = self.db.execute('SELECT document FROM memory_revision WHERE project=? AND digest=?',
                              (project, ref)).fetchone()
        if not row:
            raise KeyError(ref)
        return dict(json.loads(row[0]), digest=ref)

    def epoch(self, project):
        return self.db.execute("SELECT count(*) FROM memory_revision WHERE project=? AND status='approved'",
                               (project,)).fetchone()[0]

    def append(self, project, kind, key, body, *, author, source, previous=None, status='proposed', dependencies=()):
        if not all(isinstance(x, str) and x.strip() for x in (project, key, author, source)):
            raise ValueError('project, key, author and provenance are required')
        if kind not in KINDS or status not in {'public', 'proposed', 'approved', 'rejected'}:
            raise ValueError('unknown kind or status')
        if status == 'approved' and kind in {'message', 'proposal'}:
            raise ValueError('discussion cannot become policy')
        deps = sorted(set(dependencies))
        with self.transaction():
            if self.latest(project, kind, key) != previous:
                raise StaleRevision('expected previous revision does not match')
            for ref in deps:
                parent = self.get(project, ref)
                if status == 'approved':
                    self.require_approved(project, ref)
            revision = self.get(project, previous)['revision'] + 1 if previous else 1
            document = dict(project=project, kind=kind, key=key, revision=revision, previous=previous,
                            author=author, source=source, status=status, body=body, dependencies=deps)
            public_text(document)
            text = canonical(document)
            ref = digest(text)
            self.db.execute('INSERT INTO memory_revision VALUES(?,?,?,?,?,?,?)',
                            (project, kind, key, revision, status, ref, text))
            self.db.executemany('INSERT INTO memory_edge VALUES(?,?)', [(ref, dep) for dep in deps])
            return ref

    def dependents(self, project, ref):
        self.get(project, ref)
        return tuple(r[0] for r in self.db.execute('''WITH RECURSIVE impacted(id) AS (
          SELECT child FROM memory_edge WHERE parent=? UNION SELECT child FROM memory_edge
          JOIN impacted ON parent=id) SELECT id FROM impacted ORDER BY id''', (ref,)))

    def affected_invocations(self, project, ref):
        self.get(project, ref)
        return tuple(r[0] for r in self.db.execute('''SELECT invocation FROM memory_invocation
          JOIN memory_pin ON pack=digest WHERE project=? AND record=? ORDER BY invocation''', (project, ref)))

    def require_approved(self, project, ref):
        """Return the current transitive pin set, or block on the first invalid pin."""
        pins, pending = {}, [ref]
        while pending:
            pin = pending.pop()
            if pin in pins:
                continue
            r = self.get(project, pin)
            if self.db.execute('SELECT 1 FROM memory_revocation WHERE record=?',(pin,)).fetchone():
                raise StaleRevision('Authority revoked for '+r['key'])
            if self.latest(project, r['kind'], r['key'], approved=True) != pin:
                raise StaleRevision(f"{r['kind']}:{r['key']}@{r['revision']} is not current approved memory")
            pins[pin] = r
            pending.extend(r['dependencies'])
        return pins

    def export_markdown(self, project, root):
        """Project approved memory under a trusted controller directory. Never read it as authority."""
        with self.transaction():
            epoch = self.epoch(project)
            lines = [f'# Project memory: {project} (epoch {epoch})', '']
            for row in self.db.execute("SELECT document,digest FROM memory_revision WHERE project=? "
                                       "AND status='approved' ORDER BY kind,key,revision", (project,)):
                r = json.loads(row[0]); ref = row[1]
                try:
                    self.require_approved(project, ref)
                except StaleRevision:
                    label = 'superseded/stale'
                    detail = ''
                else:
                    label = r['kind']; detail = canonical(r['body']) if label != 'evidence' else '(linked evidence)'
                lines.append(f"- {label}: {r['key']} r{r['revision']} `{ref}` {detail}")
            text = '\n'.join(lines) + '\n'
            folder = Path(root) / digest(project) / str(epoch) / digest(text)
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / 'PROJECT_MEMORY.md'
            data = text.encode()
            if not path.exists() or path.read_bytes() != data:
                from tempfile import NamedTemporaryFile
                with NamedTemporaryFile(dir=folder, delete=False) as temp:
                    temp.write(data)
                Path(temp.name).replace(path)
            return path


def revoke_tasks(db, run, *, task=None, reason):
    """Call in the same transaction that changes the authoritative task/meeting."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='memory_revision'").fetchone():
        return
    db.execute('CREATE TABLE IF NOT EXISTS memory_revocation(record TEXT PRIMARY KEY, reason TEXT NOT NULL)')
    if task is None:
        rows = db.execute("SELECT digest FROM memory_revision WHERE kind='task' AND key LIKE ?",(run+'/%',)).fetchall()
    else:
        rows = db.execute("SELECT digest FROM memory_revision WHERE kind='task' AND key=?",(run+'/'+task,)).fetchall()
    db.executemany('INSERT OR IGNORE INTO memory_revocation VALUES(?,?)',[(r[0],reason) for r in rows])
