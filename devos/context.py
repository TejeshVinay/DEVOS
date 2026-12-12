"""Deterministic context packs. Only approved, current records become instructions."""
from dataclasses import dataclass
import json

from .memory import canonical, digest


class BudgetExceeded(ValueError):
    pass


@dataclass(frozen=True)
class ContextPack:
    digest: str
    serialized: str


PURPOSES = frozenset(('opening', 'debate', 'synthesis', 'implementation', 'review', 'learning'))


def replay_context(store, project, invocation):
    row = store.db.execute('SELECT p.digest,p.serialized FROM memory_invocation i '
                           'JOIN memory_pack p ON p.digest=i.digest '
                           'WHERE i.project=? AND i.invocation=?', (project, invocation)).fetchone()
    if row is None:
        raise KeyError(invocation)
    return ContextPack(*row)


def require_current(store, project, invocation):
    pack = replay_context(store, project, invocation)
    for ref in json.loads(pack.serialized)['pins']:
        store.require_approved(project, ref)
    return pack


def compile_context(store, project, purpose, subject_revision, *, invocation, budget_bytes):
    if purpose not in PURPOSES or not isinstance(invocation, str) or not invocation.strip():
        raise ValueError('known purpose and invocation required')
    if type(budget_bytes) is not int or budget_bytes < 1:
        raise ValueError('positive context budget required')
    request = canonical(dict(purpose=purpose, subject=subject_revision, budget=budget_bytes))
    with store.transaction():
        prior = store.db.execute('SELECT request FROM memory_invocation WHERE project=? AND invocation=?',
                                 (project, invocation)).fetchone()
        if prior:
            if prior[0] != request:
                raise ValueError('invocation already bound to different context')
            return require_current(store, project, invocation)
        pins = store.require_approved(project, subject_revision)
        subject = pins[subject_revision]
        body = subject['body']
        required = ('scope', 'acceptance', 'safety', 'base_sha', 'permissions')
        if not isinstance(body, dict) or any(not body.get(k) for k in required):
            raise ValueError('subject lacks mandatory contract context')
        instructions = []
        for ref in sorted(pins):
            record = pins[ref]
            link_only = record['kind'] == 'evidence' or (record['kind'] == 'artifact' and purpose in ('implementation','review'))
            instructions.append(dict(record) if not link_only else
                                {k:record[k] for k in ('digest', 'kind', 'key', 'revision', 'source')})
        discussion = []
        if purpose in ('debate', 'synthesis'):
            if subject['kind'] != 'meeting':
                raise ValueError('discussion requires a meeting subject')
            rows = store.db.execute('SELECT r.digest FROM memory_revision r '
                                    'JOIN memory_edge e ON e.child=r.digest '
                                    "WHERE r.project=? AND e.parent=? AND r.kind IN ('message','proposal') "
                                    'ORDER BY r.rowid', (project, subject_revision))
            discussion = [store.get(project, r[0]) for r in rows]
        text = canonical(dict(version=1, project=project, purpose=purpose, subject=subject_revision,
                              pins=sorted(pins), instructions=instructions, discussion=discussion))
        if len(text.encode('utf-8')) > budget_bytes:
            raise BudgetExceeded('required context does not fit; split task or increase approved budget')
        ref = digest(text)
        store.db.execute('INSERT OR IGNORE INTO memory_pack VALUES(?,?)', (ref, text))
        store.db.execute('INSERT INTO memory_invocation VALUES(?,?,?,?)', (project, invocation, request, ref))
        store.db.executemany('INSERT OR IGNORE INTO memory_pin VALUES(?,?)', [(ref, pin) for pin in pins])
        return ContextPack(ref, text)
