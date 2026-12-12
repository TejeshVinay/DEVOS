"""Durable session/workspace bindings, separate from native process provisioning.

Preparing a binding never invokes a model. Reservations use the one shared owner
database. Only a trusted executor may report stop confirmation; this operation is
not exposed as a user/worker IPC command. Live launch needs a verified backend.
"""
import json
from pathlib import Path
from uuid import uuid4

from .context import require_current
from .memory import canonical, digest
from .scheduler import reserve_task
from .workspaces import provision_workspace, resume_workspace


class SessionBindings:
    def __init__(self,owner,workspace_root):
        self.owner,self.root = owner,Path(workspace_root).resolve()
        with owner._transaction() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS runtime_binding(
                id TEXT PRIMARY KEY,project TEXT NOT NULL,request_id TEXT NOT NULL,
                fingerprint TEXT NOT NULL,invocation TEXT NOT NULL,record TEXT NOT NULL,
                UNIQUE(project,request_id),UNIQUE(project,invocation))''')
            db.execute('''CREATE TABLE IF NOT EXISTS runtime_binding_event(
                seq INTEGER PRIMARY KEY,project TEXT NOT NULL,binding TEXT NOT NULL,
                kind TEXT NOT NULL)''')

    @staticmethod
    def _save(db,record,kind,*,expected=None):
        if expected is not None:
            current=db.execute('SELECT record FROM runtime_binding WHERE id=? AND project=?',
                               (record['id'],record['project'])).fetchone()
            if current is None or json.loads(current[0])!=expected:
                raise ValueError('Session binding changed concurrently; refresh ownership')
        db.execute('UPDATE runtime_binding SET record=? WHERE id=? AND project=?',
                   (canonical(record),record['id'],record['project']))
        db.execute('INSERT INTO runtime_binding_event(project,binding,kind) VALUES(?,?,?)',
                   (record['project'],record['id'],kind))

    def get(self,project,binding):
        with self.owner._transaction() as db:
            row=db.execute('SELECT record FROM runtime_binding WHERE project=? AND id=?',(project,binding)).fetchone()
            if not row:
                raise ValueError('Unknown session binding')
            return json.loads(row[0])

    def list(self,project):
        with self.owner._transaction() as db:
            return [json.loads(r[0]) for r in db.execute(
                'SELECT record FROM runtime_binding WHERE project=? ORDER BY rowid',(project,))]

    def prepare(self,memory,project,developer,purpose,source,invocation,*,request_id):
        if not isinstance(request_id,str) or not 1 <= len(request_id) <= 128:
            raise ValueError('Bounded preparation request ID required')
        with memory.transaction():
            pack=require_current(memory,project,invocation)
            document=json.loads(pack.serialized)
            if document['purpose'] != purpose:
                raise ValueError('Purpose does not match the approved context')
            subject=memory.get(project,document['subject'])
            base=subject['body']['base_sha']
            source=str(Path(source).resolve())
            fingerprint=digest(canonical([project,developer,purpose,source,base,pack.digest,invocation]))
            identities=self.owner.identities(project)
            if not any(r['name']==developer and r['state']=='active' for r in identities):
                raise ValueError('Developer must be active before task preparation')
            with self.owner._transaction() as db:
                old=db.execute('SELECT fingerprint,record FROM runtime_binding WHERE project=? AND request_id=?',
                               (project,request_id)).fetchone()
                if old:
                    if old[0] != fingerprint:
                        raise ValueError('Preparation request reused with different inputs')
                    return json.loads(old[1])
                if db.execute('SELECT 1 FROM runtime_binding WHERE project=? AND invocation=?',(project,invocation)).fetchone():
                    raise ValueError('Invocation already belongs to another workspace binding')
                binding=uuid4().hex
                record=dict(id=binding,project=project,developer=developer,purpose=purpose,source=source,
                            base_sha=base,manifest=pack.digest,invocation=invocation,state='preparing',
                            workspace=None,native_session=None,lease=None)
                db.execute('INSERT INTO runtime_binding VALUES(?,?,?,?,?,?)',
                           (binding,project,request_id,fingerprint,invocation,canonical(record)))
                self._save(db,record,'BINDING_PREPARING')
            workspace=provision_workspace(self.root,Path(source),binding,base)
            previous=dict(record)
            record.update(workspace=str(workspace.worktree),state='ready')
            with self.owner._transaction() as db:
                self._save(db,record,'WORKSPACE_READY',expected=previous)
            return record

    def reconcile_workspace(self,memory,project,binding):
        record=self.get(project,binding)
        if record['lease'] is not None:
            raise ValueError('Reconcile runtime termination before workspace ownership')
        pack=require_current(memory,project,record['invocation'])
        if pack.digest != record['manifest']:
            raise ValueError('Binding context changed')
        workspace=resume_workspace(self.root,binding,record['base_sha'])
        previous=dict(record)
        record.update(state='ready',workspace=str(workspace.worktree))
        with self.owner._transaction() as db:
            self._save(db,record,'WORKSPACE_RECONCILED',expected=previous)
        return record

    def reserve(self,memory,project,binding):
        record=self.get(project,binding)
        with memory.transaction():
            pack=require_current(memory,project,record['invocation'])
            if pack.digest != record['manifest'] or record['state'] not in ('ready','reserved'):
                raise ValueError('Binding is not eligible for a native turn')
            resume_workspace(self.root,binding,record['base_sha'])
            if record['purpose'] != 'implementation':
                raise ValueError('Use meeting turn admission for conversational bindings')
            lease=reserve_task(memory,self.owner,project,record['developer'],record['invocation'])
            if lease['state'] != 'held':
                raise ValueError('Prior invocation has already settled; prepare a new attempt')
            previous=dict(record)
            record.update(state='reserved',lease=lease['token'])
            with self.owner._transaction() as db:
                current=db.execute('SELECT l.state,i.project,i.name FROM lease l JOIN identity i ON i.id=l.identity_id WHERE l.token=?',
                                   (lease['token'],)).fetchone()
                if current is None or tuple(current)!=('held',project,record['developer']):
                    raise ValueError('Reservation no longer owns a held runtime lease')
                self._save(db,record,'TURN_RESERVED',expected=previous)
            return record

    def record_stop(self,project,binding,fence,*,confirmed):
        with self.owner._transaction() as db:
            row=db.execute('SELECT record FROM runtime_binding WHERE project=? AND id=?',(project,binding)).fetchone()
            if row is None:
                raise ValueError('Unknown session binding')
            record=json.loads(row[0])
            if not record['lease'] or record['lease'] != fence:
                raise ValueError('Stale native turn fence')
            if record['state']=='stopped' and confirmed is True:
                return record
            held=db.execute("SELECT 1 FROM lease l JOIN identity i ON i.id=l.identity_id "
                            "WHERE l.token=? AND i.project=? AND i.name=? AND l.state IN ('held','stop_unconfirmed')",
                            (fence,project,record['developer'])).fetchone()
            if not held:
                raise ValueError('Stale native turn ownership')
            db.execute('UPDATE lease SET state=? WHERE token=?',
                       ('stopped' if confirmed is True else 'stop_unconfirmed',fence))
            record['state']='stopped' if confirmed is True else 'unknown'
            self._save(db,record,'RUNTIME_STOPPED' if confirmed is True else 'RUNTIME_STOP_UNCONFIRMED')
            return record
