"""Durable artifacts-first runs. The service, not the terminal, owns execution."""
import asyncio
from contextlib import closing, contextmanager
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from threading import Lock
from uuid import uuid4

from .council.pipeline import contract, instructions, render_documents
from .ipc_security import private_directory, atomic_private_write
from .orchestration.context import inspect_project
from .orchestration.provider import ProviderFailure

_locks={}
_lock_guard=Lock()


def encoded(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'))


class RunDriver:
    def __init__(self,project,provider=None):
        self.project=project; self.provider=provider
        self.path=Path(project['state_db']).with_name('meetings.sqlite')
        private_directory(self.path.parent)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS project_meeting(id TEXT PRIMARY KEY, data TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS api_turn(id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, status TEXT NOT NULL, result TEXT)')
        with _lock_guard:
            self.lock=_locks.setdefault(str(self.path),Lock())

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path,timeout=10)) as db,db:
            db.execute('BEGIN IMMEDIATE'); yield db

    @staticmethod
    def _get(db,run):
        row=db.execute('SELECT data FROM project_meeting WHERE id=?',(run,)).fetchone()
        if not row: raise ValueError('Unknown project run')
        return json.loads(row[0])

    @staticmethod
    def _save(db,state):
        db.execute('UPDATE project_meeting SET data=? WHERE id=?',(encoded(state),state['id']))

    @staticmethod
    def _event(state,speaker,text,kind='contribution'):
        state['history'].append(dict(id=len(state['history'])+1,speaker=speaker,text=text,kind=kind,epoch=state['epoch']))

    def list_runs(self):
        with self.db() as db:
            return [json.loads(row[0]) for row in db.execute('SELECT data FROM project_meeting ORDER BY rowid')]

    def create(self):
        snapshot=inspect_project(self.project['source_root'])
        with self.db() as db:
            for row in db.execute('SELECT data FROM project_meeting'):
                state=json.loads(row[0])
                if state['phase']!='ARTIFACTS_APPROVED' and state['status']!='ARCHIVED':
                    raise ValueError('Continue or explicitly archive the existing run first')
            state=dict(id=uuid4().hex,project_id=self.project['id'],phase='MEETING',status='RUNNING',epoch=1,
                queue=[['staffing','Orchestrator']],cursor=0,agents=[],skills={},history=[],questions=[],
                answers={},decisions=[],disputes=[],spec=None,reviews={},artifacts=[],artifact_versions=[],inflight=None,error=None,
                repository_snapshot=snapshot)
            db.execute('INSERT INTO project_meeting VALUES(?,?)',(state['id'],encoded(state)))
            return state

    def state(self,run):
        with self.db() as db:
            state=self._get(db,run)
            changed=self._changed_artifacts(state)
            if changed and any(a['approved'] for a in state['artifacts']):
                for artifact in state['artifacts']: artifact['approved']=False
                state.update(phase='AWAITING_ARTIFACT_APPROVAL',status='PAUSED',error='Artifact edited externally: '+', '.join(changed))
                self._save(db,state)
            return state

    @staticmethod
    def _changed_artifacts(state):
        changed=[]
        for artifact in state['artifacts']:
            if not artifact['required']: continue
            path=Path(artifact['path'])
            try:
                if path.is_symlink() or sha256(path.read_bytes()).hexdigest()!=artifact['digest']:
                    changed.append(artifact['name'])
            except OSError: changed.append(artifact['name'])
        return changed

    def interrupt(self,run,kind,text,epoch):
        if kind not in {'question','insight','change','stop'} or not text.strip():
            raise ValueError('Provide an interaction kind and message')
        with self.db() as db:
            state=self._get(db,run)
            if state['epoch']!=epoch: raise ValueError('Stale run; refresh before interacting')
            state['epoch']+=1; state['status']='PAUSING' if state['inflight'] else 'PAUSED'
            self._event(state,'human',text,kind)
            if state['artifacts']:
                state['artifact_versions'].append(deepcopy(state['artifacts']))
                state['artifacts']=[]; state['phase']='MEETING'
                state['queue']=state['queue'][:state['cursor']]+[['conversation',a] for a in state['agents']]+[['decisions','Orchestrator'],['synthesis','Orchestrator']]+[['review',a] for a in state['agents']]+[['verification','controller']]
            self._save(db,state); return state

    def answer(self,run,question_id,text,epoch):
        if not text.strip(): raise ValueError('Enter an answer')
        with self.db() as db:
            state=self._get(db,run)
            if state['epoch']!=epoch: raise ValueError('Stale question; refresh')
            question=next((q for q in state['questions'] if q['id']==question_id),None)
            if not question: raise ValueError('Unknown pending question')
            state['answers'][question['text']]=text
            state['questions']=[q for q in state['questions'] if q['id']!=question_id]
            self._event(state,'human',question['text']+'\nAnswer: '+text,'answer')
            self._save(db,state); return state

    def resume(self,run,epoch):
        with self.db() as db:
            state=self._get(db,run)
            if state['epoch']!=epoch or state['inflight']: raise ValueError('Wait for active call to settle before resuming')
            if db.execute("SELECT 1 FROM api_turn WHERE id LIKE ? AND status='SENDING'",(run+':%',)).fetchone():
                raise ValueError('Uncertain provider submission needs reconciliation before resuming')
            if state['questions']: raise ValueError('Answer pending questions first')
            if state['status'] not in {'PAUSED','FAILED'}: raise ValueError('Run is not safely resumable')
            if state['status']=='FAILED' and state['reviews'] and not all(state['reviews'].values()):
                state['queue']=state['queue'][:state['cursor']]+[['synthesis','Orchestrator']]+[['review',a] for a in state['agents']]+[['verification','controller']]
                state['reviews']={}
            state['repair_feedback']=state['error']
            state['epoch']+=1; state['status']='RUNNING'; state['error']=None
            self._save(db,state); return state

    def _ask(self,state,questions,speaker):
        if not isinstance(questions,list): raise ValueError('Invalid questions')
        for item in questions[:5]:
            if isinstance(item,str): item={'text':item,'options':[]}
            if not isinstance(item,dict) or not isinstance(item.get('text'),str) or not item['text'].strip():
                raise ValueError('Question needs public text')
            text=item['text'].strip()
            if text in state['answers'] or any(q['text']==text for q in state['questions']): continue
            options=item.get('options',[])
            if not isinstance(options,list) or any(not isinstance(o,str) for o in options): raise ValueError('Invalid question options')
            state['questions'].append(dict(id=uuid4().hex,text=text,options=options[:5],speaker=speaker))
        if state['questions']: state['status']='PAUSED'

    def advance(self,run):
        if not self.lock.acquire(blocking=False): return self.state(run)
        try:
            while self.state(run)['status']=='RUNNING':
                if not self._step(run): break
            return self.state(run)
        finally: self.lock.release()

    def _step(self,run):
        with self.db() as db:
            state=self._get(db,run)
            if state['status']!='RUNNING' or state['cursor']>=len(state['queue']): return False
            stage,agent=state['queue'][state['cursor']]
            epoch=state['epoch']; cursor=state['cursor']
            if stage=='verification':
                if set(state['reviews'])!=set(state['agents']) or not all(state['reviews'].values()):
                    state.update(status='FAILED',error='Design review missing or rejected; revised meeting required')
                else:
                    docs=render_documents(state['spec'],state['history'])
                    state['artifacts']=[]
                    for name,content in docs.items():
                        digest=sha256(content.encode()).hexdigest()
                        path=self.path.parent/'artifacts'/run/name
                        private_directory(path.parent)
                        atomic_private_write(path,content.encode())
                        state['artifacts'].append(dict(name=name,digest=digest,path=str(path),content=content,
                            approved=False,required=name in {'PRD.md','Technical_Approach.md','Design.md'}))
                    state.update(phase='AWAITING_ARTIFACT_APPROVAL',status='PAUSED')
                    state['cursor']+=1
                self._save(db,state); return False
            if self.provider is None: raise ValueError('CONFIGURATION_REQUIRED: provider missing')
            context=dict(stage=stage,agent=agent,skill=state['skills'].get(agent),project=self.project,
                public_history=[] if stage=='blind' else state['history'],answers=state['answers'],
                decisions=state['decisions'],disputes=state['disputes'],spec=state['spec'])
            # Model context never includes controller paths or stored credentials.
            context['project']={key:self.project[key] for key in ('name','description','attachment_manifest')}
            context['repository_snapshot']=state['repository_snapshot']
            if state.get('repair_feedback'): context['repair_feedback']=state['repair_feedback']
            call_id=f'{run}:{epoch}:{cursor}'
            fingerprint=sha256(encoded(context).encode()).hexdigest()
            prior=db.execute('SELECT fingerprint,status,result FROM api_turn WHERE id=?',(call_id,)).fetchone()
            if not prior:
                prior=db.execute("SELECT fingerprint,status,result FROM api_turn WHERE id LIKE ? AND fingerprint=? AND status='COMPLETED' ORDER BY rowid DESC LIMIT 1",
                                 (run+':%:'+str(cursor),fingerprint)).fetchone()
            if prior and (prior[0]!=fingerprint or prior[1]!='COMPLETED'):
                state.update(status='NEEDS_RECONCILIATION',error='Prior provider submission is uncertain; do not replay')
                self._save(db,state); return False
            if not prior: db.execute('INSERT INTO api_turn VALUES(?,?,?,NULL)',(call_id,fingerprint,'SENDING'))
            state['inflight']=call_id; self._save(db,state)
        try:
            result=json.loads(prior[2]) if prior else asyncio.run(self.provider.generate(instructions(stage),context,contract(stage),orchestrator=agent=='Orchestrator'))
            with self.db() as db:
                db.execute('UPDATE api_turn SET status=?,result=? WHERE id=?',('COMPLETED',encoded(result),call_id))
                state=self._get(db,run); state['inflight']=None
                if state['epoch']!=epoch or state['status']!='RUNNING':
                    state['status']='PAUSED'; self._save(db,state); return False
                self._apply(state,stage,agent,result['output'])
                state['cursor']+=1; self._save(db,state)
            return True
        except Exception as exc:
            with self.db() as db:
                state=self._get(db,run); state['inflight']=None
                if isinstance(exc,ProviderFailure) and not exc.uncertain:
                    db.execute('UPDATE api_turn SET status=?,result=? WHERE id=?',
                               ('REJECTED',encoded(dict(error=str(exc),usage=exc.usage)),call_id))
                row=db.execute('SELECT status FROM api_turn WHERE id=?',(call_id,)).fetchone()
                complete=row and row[0] in {'COMPLETED','REJECTED'}
                state['status']='FAILED' if complete else 'NEEDS_RECONCILIATION'
                # Never persist endpoint exception strings that may contain secrets.
                state['error']=str(exc)[:500] if complete else 'Provider call did not yield a durable validated result. Reconcile before retrying.'
                self._save(db,state)
            return False

    def _apply(self,state,stage,agent,output):
        schema=contract(stage)
        if not isinstance(output,dict) or any(type(output.get(k)) is not t for k,t in schema.items()):
            raise ValueError('Invalid structured stage result')
        self._event(state,agent,encoded(output),stage)
        if stage=='staffing':
            agents=output['agents']
            if not 1<=len(agents)<=3 or len(set(agents))!=len(agents) or any(a not in {'D1','D2','D3'} for a in agents):
                raise ValueError('Staffing must select 1–3 distinct available developers')
            state['agents']=agents; state['skills']=output['skills']
            for phase in ('blind','proposals','conversation'):
                state['queue'] += [[phase,a] for a in agents]
            state['queue'] += [['questions','Orchestrator']]+[['rediscussion',a] for a in agents]+[['decisions','Orchestrator'],['synthesis','Orchestrator']]+[['review',a] for a in agents]+[['verification','controller']]
        elif stage=='decisions':
            resolved=output.get('resolved_disputes',[])
            if not isinstance(resolved,list) or any(not isinstance(r,dict) or not isinstance(r.get('id'),str) or not isinstance(r.get('rationale'),str) or not r['rationale'].strip() for r in resolved):
                raise ValueError('Dispute resolutions need exact IDs and rationale')
            accounted={r['id'] for r in resolved}
            for dispute in state['disputes']:
                question=f'Resolve disputed decision [{dispute["id"]}]: {dispute["text"]}'
                if dispute['id'] not in accounted and question not in state['answers']:
                    self._ask(state,[dict(text=question,options=[])],agent)
            if state['questions']:
                state['queue'].insert(state['cursor']+1,['decisions','Orchestrator'])
            if output['unresolved']:
                self._ask(state,[dict(text='Resolve disputed decision: '+str(d),options=[]) for d in output['unresolved']],agent)
                # Decisions must be reconsidered with the answer before synthesis.
                state['queue'].insert(state['cursor']+1,['decisions','Orchestrator'])
            state['decisions']=output['decisions']
        elif stage=='synthesis':
            render_documents(output,state['history'])
            state['spec']=output; state['reviews']={}
        elif stage=='review':
            state['reviews'][agent]=output['approved'] and not output['requests']
        if output.get('disputes'):
            state['disputes'] += [dict(id=f'DSP-{len(state["disputes"])+i+1:03d}',raised_by=agent,text=str(d)) for i,d in enumerate(output['disputes'])]
        self._ask(state,output.get('questions',[]),agent)

    def approve(self,run,name,digest,epoch):
        with self.db() as db:
            state=self._get(db,run)
            if state['epoch']!=epoch or state['phase']!='AWAITING_ARTIFACT_APPROVAL': raise ValueError('Artifact approval is stale')
            if self._changed_artifacts(state): raise ValueError('Artifact edited externally; import changed files before approval')
            artifact=next((a for a in state['artifacts'] if a['name']==name),None)
            if not artifact or artifact['digest']!=digest: raise ValueError('Artifact revision changed')
            path=Path(artifact['path'])
            if path.is_symlink() or sha256(path.read_bytes()).hexdigest()!=digest:
                raise ValueError('Artifact edited externally; import/revalidate the edit before approval')
            artifact['approved']=True
            self._event(state,'human',name+' '+digest,'approval')
            if all(a['approved'] for a in state['artifacts'] if a['required']):
                state['phase']='ARTIFACTS_APPROVED'
            self._save(db,state); return state

    def import_edit(self,run,name,digest,epoch):
        state=self.state(run)
        if state['epoch']!=epoch: raise ValueError('Stale artifact edit')
        artifact=next((a for a in state['artifacts'] if a['name']==name and a['digest']==digest),None)
        if not artifact: raise ValueError('Unknown artifact revision')
        path=Path(artifact['path'])
        expected=self.path.parent/'artifacts'/run/name
        if path.is_symlink() or path.resolve()!=expected or path.stat().st_size>262144:
            raise ValueError('Unsafe or oversized artifact edit')
        text=path.read_text(encoding='utf-8')
        if not text.strip(): raise ValueError('Artifact cannot be empty')
        return self.interrupt(run,'change','Proposed external artifact edit: '+name+'\n'+text,epoch)
