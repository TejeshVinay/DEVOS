"""Controller-owned Scrum records; no model turns or automatic policy promotion.

`decision` is a trusted controller reference, not proof derived from agent text.
The public ControllerAPI must resolve it to an approved meeting before planning.
"""
import json
import time
from uuid import uuid4

from . import journal
from .store import database


class AgileBoard:
    def __init__(self, path):
        self.path = path
        with database(path, initialize=True) as db, db:
            db.execute('''CREATE TABLE IF NOT EXISTS agile_record(
                kind TEXT NOT NULL, id TEXT NOT NULL, revision INTEGER NOT NULL,
                body TEXT NOT NULL, PRIMARY KEY(kind,id,revision))''')

    @staticmethod
    def _read(db, kind, key):
        row = db.execute('SELECT revision,body FROM agile_record WHERE kind=? AND id=? ORDER BY revision DESC LIMIT 1',
                         (kind,key)).fetchone()
        if not row:
            raise ValueError('Unknown '+kind)
        return dict(json.loads(row['body']), id=key, revision=row['revision'])

    @staticmethod
    def _write(db, kind, key, value, expected):
        row = db.execute('SELECT max(revision) FROM agile_record WHERE kind=? AND id=?', (kind,key)).fetchone()
        if (row[0] or 0) != expected:
            raise ValueError('Stale '+kind+' revision')
        body = {k:v for k,v in value.items() if k not in ('id','revision')}
        db.execute('INSERT INTO agile_record VALUES(?,?,?,?)', (kind,key,expected+1,json.dumps(body,sort_keys=True)))
        journal.append(db,actor_kind='operator',actor_id='human',type='AGILE_'+kind.upper()+'_RECORDED',
                       payload={'id':key,'revision':expected+1,'state':body.get('state')})
        return dict(body,id=key,revision=expected+1)

    def add_story(self, key, title, acceptance, *, priority, task_ids=()):
        if not all(isinstance(v,str) and v.strip() for v in (key,title,*acceptance)) or not acceptance:
            raise ValueError('Story needs an ID, title and acceptance criteria')
        if type(priority) is not int or priority < 0:
            raise ValueError('Priority must be nonnegative')
        with database(self.path) as db, db:
            db.execute('BEGIN IMMEDIATE')
            return self._write(db,'story',key,dict(title=title,acceptance=list(acceptance),priority=priority,
                                                   task_ids=list(task_ids),state='backlog'),0)

    def plan(self, key, goal, items, *, decision, timebox_seconds):
        if not goal.strip() or not decision or type(timebox_seconds) is not int or not 1 <= timebox_seconds <= 2678400:
            raise ValueError('Goal, ratified decision and bounded sprint timebox required')
        if not items or len(set(items)) != len(items):
            raise ValueError('Nonempty unique sprint scope required')
        with database(self.path) as db, db:
            db.execute('BEGIN IMMEDIATE')
            scope = [self._read(db,'story',item) for item in items]
            return self._write(db,'sprint',key,dict(goal=goal,scope=scope,decision=decision,
                               timebox_seconds=timebox_seconds,state='planned',accepted=[],carryover=[]),0)

    def _mutate(self, key, expected, change):
        with database(self.path) as db, db:
            db.execute('BEGIN IMMEDIATE')
            record = self._read(db,'sprint',key)
            if record['revision'] != expected:
                raise ValueError('Stale sprint revision')
            change(db,record)
            return self._write(db,'sprint',key,record,expected)

    def start(self, key, *, expected):
        def change(db, record):
            if record['state'] != 'planned':
                raise ValueError('Sprint already started')
            current = db.execute("SELECT body FROM agile_record WHERE kind='sprint' AND (kind,id,revision) IN "
                                 "(SELECT kind,id,max(revision) FROM agile_record GROUP BY kind,id)")
            if any(json.loads(row[0])['state'] in ('active','reviewed') for row in current):
                raise ValueError('Another sprint is active')
            record.update(state='active',started=time.time(),deadline=time.time()+record['timebox_seconds'])
        return self._mutate(key,expected,change)

    def review(self, key, *, expected, feedback, evidence):
        if not feedback.strip() or not evidence or not all(isinstance(e,str) and e.strip() for e in evidence):
            raise ValueError('Record feedback and demonstration evidence')
        def change(db, record):
            if record['state'] != 'active':
                raise ValueError('Only an active sprint can be reviewed')
            accepted = []
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='local_task'").fetchone():
                for story in record['scope']:
                    from .local_run import contract
                    covered = set()
                    for task in story.get('task_ids',[]):
                        outcome = db.execute("SELECT contract,candidate FROM local_task WHERE id=? AND state='Accepted' AND candidate IS NOT NULL",
                                             (task,)).fetchone()
                        if not outcome:
                            continue
                        task_run = contract(outcome['contract']).get('run')
                        if task_run != record['decision'].split(':',1)[0]:
                            continue
                        published = [json.loads(r[0]) for r in db.execute("SELECT payload FROM journal WHERE task=? AND type='INTEGRATION_PUBLISHED' AND actor_kind='controller'",(task,))]
                        if not any(p.get('candidate') == outcome['candidate'] for p in published):
                            continue
                        proofs = db.execute("SELECT payload FROM journal WHERE task=? AND type='STORY_CRITERION_VERIFIED' AND actor_kind='controller'",(task,))
                        for proof in proofs:
                            p = json.loads(proof[0])
                            if (p.get('story') == story['id'] and p.get('revision') == story['revision']
                                    and p.get('sprint') == key and p.get('run') == task_run
                                    and p.get('candidate') == outcome['candidate'] and p.get('environment')
                                    and p.get('source') and p.get('verdict') == 'PASS'):
                                covered.add(p.get('criterion'))
                    if story['acceptance'] and set(story['acceptance']) <= covered:
                        accepted.append(story['id'])
            record.update(state='reviewed',feedback=feedback,evidence=list(evidence),accepted=accepted)
        return self._mutate(key,expected,change)

    def close(self, key, *, expected):
        def change(db, record):
            if record['state'] != 'reviewed':
                raise ValueError('Record sprint review before closing')
            record.update(state='closed',closed=time.time(),carryover=[s['id'] for s in record['scope']
                                                                     if s['id'] not in record['accepted']])
        return self._mutate(key,expected,change)

    def retro(self, key, text, *, owner, followup, measure):
        if not all(isinstance(s,str) and s.strip() for s in (text,owner,followup,measure)):
            raise ValueError('Improvement needs an owner, followup sprint and success measure')
        with database(self.path) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if self._read(db,'sprint',key)['state'] != 'closed':
                raise ValueError('Close the sprint before recording its retrospective')
            return self._write(db,'improvement',uuid4().hex,dict(sprint=key,text=text,owner=owner,
                               followup=followup,measure=measure,state='proposed'),0)

    def snapshot(self):
        with database(self.path) as db:
            db.execute('BEGIN')
            rows = [dict(json.loads(r['body']),id=r['id'],revision=r['revision'],kind=r['kind']) for r in
                    db.execute('SELECT * FROM agile_record WHERE (kind,id,revision) IN '
                               '(SELECT kind,id,max(revision) FROM agile_record GROUP BY kind,id) ORDER BY rowid')]
            return {'stories':sorted((r for r in rows if r['kind']=='story'),key=lambda r:r['priority']),
                    'sprints':[r for r in rows if r['kind']=='sprint'],
                    'improvements':[r for r in rows if r['kind']=='improvement']}
