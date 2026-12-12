"""Serialized controller-side integration of Git candidates.

The injected verifier is controller-trusted and must use an approved environment.
No candidate-provided command is executed here. Live worker isolation and scope
validation remain the dispatcher's responsibility, not a property of Git merge.
"""
from contextlib import contextmanager
from dataclasses import asdict
import json
from pathlib import Path
import re
import sqlite3

from .verification import require_evidence
from .workspaces import _git, provision_workspace, WorkspaceError


class IntegrationQueue:
    REF = 'refs/heads/devos-reviewed'

    def __init__(self, path, repository, root, environment):
        self.path, self.repository, self.root = path, Path(repository).resolve(), Path(root).resolve()
        self.environment = environment
        with self._db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS integration_operation(
                id TEXT PRIMARY KEY, request TEXT NOT NULL, expected TEXT NOT NULL,
                combined TEXT, state TEXT NOT NULL, evidence TEXT NOT NULL, detail TEXT NOT NULL)''')

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path,timeout=30)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute('BEGIN IMMEDIATE')
                yield db
        finally:
            db.close()

    def get(self, operation):
        with self._db() as db:
            row = db.execute('SELECT * FROM integration_operation WHERE id=?',(operation,)).fetchone()
            if row is None:
                raise ValueError('Unknown integration operation')
            return dict(row)

    def _head(self):
        return _git(self.repository,'rev-parse',self.REF).decode().strip()

    def prepare(self, operation, candidate_repo, candidate, *, base, criteria, verify):
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',operation) or any(not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}',s) for s in (candidate,base)):
            raise ValueError('Safe operation ID and exact commits required')
        request = json.dumps([str(self.repository),str(Path(candidate_repo).resolve()),base,candidate,criteria,self.environment])
        with self._db() as db:
            old = db.execute('SELECT * FROM integration_operation WHERE id=?',(operation,)).fetchone()
            if old:
                if old['request'] != request:
                    raise ValueError('Integration ID reused with different candidate')
                return dict(old)
            head = self._head()
            db.execute("INSERT INTO integration_operation VALUES(?,?,?,NULL,'preparing','[]','')",(operation,request,head))
        combined, evidence, detail, state = None, [], '', 'blocked'
        # Only one preparation/publication per queue holds this write transaction.
        # A crash leaves the intent for explicit reconciliation, never an auto-retry.
        with self._db() as db:
            try:
                if self._head() != head:
                    raise ValueError('Reviewed head changed before preparation')
                workspace = provision_workspace(self.root,self.repository,operation,head)
                _git(workspace.clone,'fetch','--no-tags',str(Path(candidate_repo).resolve()),candidate)
                _git(workspace.clone,'merge-base','--is-ancestor',base,candidate)
                _git(workspace.clone,'merge-base','--is-ancestor',base,head)
                _git(workspace.worktree,'-c','user.name=DevOS Integration','-c','user.email=integration@devos.invalid',
                     'merge','--no-ff','--no-commit',candidate)
                _git(workspace.worktree,'-c','user.name=DevOS Integration','-c','user.email=integration@devos.invalid',
                     '-c','commit.gpgSign=false','commit','-m','Verified candidate preparation')
                combined = _git(workspace.worktree,'rev-parse','HEAD').decode().strip()
                evidence = list(verify(workspace.worktree,combined))
                require_evidence(criteria,evidence,combined,self.environment)
                _git(self.repository,'fetch','--no-tags',str(workspace.clone),combined)
                state = 'verified'
            except (ValueError,WorkspaceError,OSError) as exc:
                detail = str(exc)[:500]
            db.execute('UPDATE integration_operation SET combined=?,state=?,evidence=?,detail=? WHERE id=?',
                       (combined,state,json.dumps([asdict(row) for row in evidence]),detail,operation))
        return self.get(operation)

    def publish(self, operation, *, approved_sha):
        with self._db() as db:
            row = db.execute('SELECT * FROM integration_operation WHERE id=?',(operation,)).fetchone()
            if not row or row['state'] not in ('verified','publishing','published') or approved_sha != row['combined']:
                raise ValueError('Approve the exact verified combined candidate')
            request = json.loads(row['request'])
            if request[0] != str(self.repository) or request[-1] != self.environment:
                raise ValueError('Repository or verification environment changed; evidence is stale')
            if row['state'] == 'published':
                return dict(row)
            worktrees = _git(self.repository,'worktree','list','--porcelain').decode('utf-8','replace')
            if 'branch '+self.REF in worktrees.splitlines():
                raise ValueError('Reviewed ref is checked out; refusing to change its working tree underneath it')
            head = self._head()
            if head != row['expected'] and not (row['state']=='publishing' and head==row['combined']):
                raise ValueError('Reviewed head changed; rebuild, reverify and reapprove')
            db.execute("UPDATE integration_operation SET state='publishing' WHERE id=?",(operation,))
        with self._db() as db:
            row = db.execute('SELECT * FROM integration_operation WHERE id=?',(operation,)).fetchone()
            if self._head() != row['combined']:
                _git(self.repository,'update-ref',self.REF,row['combined'],row['expected'])
            db.execute("UPDATE integration_operation SET state='published' WHERE id=?",(operation,))
        return self.get(operation)
