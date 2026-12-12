"""API contract wrapper for an already-created pinned OpenCode session.

The controller supplies the authenticated transport and verified binding. This
module does not start processes, select providers, grant tools or create sessions.
The message/wait contract is offline-tested, not a live capability assertion.
"""
from pathlib import Path
from contextlib import closing
import json
import re
import sqlite3

from .meeting_llm import Reply
from .meeting_transport import TurnResult
from .memory import canonical, digest


class OpenCodeSession:
    def __init__(self, api, session_id, workspace, permissions, model, *, cursor_db=None):
        if not re.fullmatch(r'ses_[A-Za-z0-9_-]+', session_id):
            raise ValueError('invalid native session ID')
        self.api, self.session_id = api, session_id
        self.workspace, self.permissions, self.model = Path(workspace).resolve(), permissions, model
        self.path = '/api/session/' + session_id
        self.before = set()
        self.submitted = False
        self.cursor_db = cursor_db
        self.binding = digest(canonical([session_id,str(self.workspace),permissions,model]))
        if cursor_db is not None:
            with closing(sqlite3.connect(cursor_db)) as db, db:
                db.execute('CREATE TABLE IF NOT EXISTS native_cursor(session TEXT PRIMARY KEY,binding TEXT,prompt TEXT,watermark TEXT)')

    def inspect(self):
        state = self.api(self.path)['data']
        model = state.get('model') or {}
        if (state.get('id') != self.session_id or
                Path(state.get('location',{}).get('directory','')).resolve() != self.workspace or
                state.get('permissions') != self.permissions or
                f"{model.get('providerID')}/{model.get('id')}" != self.model):
            raise ValueError('native session does not match its approved binding')
        return state

    def submit(self, text):
        self.inspect()
        self.before = {m['info']['id'] for m in self.api(self.path+'/message')['data']}
        if self.cursor_db is not None:
            with closing(sqlite3.connect(self.cursor_db)) as db, db:
                db.execute('INSERT INTO native_cursor VALUES(?,?,?,?) ON CONFLICT(session) DO UPDATE SET '
                           'binding=excluded.binding,prompt=excluded.prompt,watermark=excluded.watermark',
                           (self.session_id,self.binding,digest(text),json.dumps(sorted(self.before))))
        self.submitted = True
        self.api(self.path+'/prompt',{'text':text})
        return True  # HTTP request acknowledged; execution still not complete

    def collect(self, cap):
        if not self.submitted:
            if self.cursor_db is None:
                raise ValueError('No persisted admission watermark; reconcile before collecting')
            with closing(sqlite3.connect(self.cursor_db)) as db:
                row = db.execute('SELECT binding,watermark FROM native_cursor WHERE session=?',(self.session_id,)).fetchone()
            if row is None or row[0] != self.binding:
                raise ValueError('Missing or mismatched native watermark')
            self.before = set(json.loads(row[1]))
        self.api('/api/experimental/session/'+self.session_id+'/wait',{},timeout=180)
        if self.inspect().get('outcome') != 'succeeded':
            raise ValueError('native outcome is not confirmed successful')
        replies = [m for m in self.api(self.path+'/message')['data']
                   if m.get('info',{}).get('role') == 'assistant' and m['info']['id'] not in self.before]
        if not replies:
            raise ValueError('no new native assistant message')
        final = replies[-1]
        text = '\n'.join(p['text'] for p in final.get('parts',[]) if p.get('type') == 'text')
        def total(key):
            values = [m['info'].get('tokens',{}).get(key) for m in replies]
            return sum(values) if all(type(v) is int and v >= 0 for v in values) else None
        reply = Reply(text,total('input'),total('output'))
        return TurnResult(reply,confirmed_idle=True)

    def interrupt(self):
        self.api(self.path+'/interrupt?resume=false',{})
        # Only the subsequent successful native wait confirms the turn boundary.
        self.api('/api/experimental/session/'+self.session_id+'/wait',{},timeout=12)
        return True
