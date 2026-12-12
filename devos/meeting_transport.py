"""Meeting adapter over already-supervised native sessions.

No provider client or process launcher lives here. A trusted caller must provision
read-only, isolated sessions and enforce meeting status, skills and deadlines.
Uncertain admission or idleness retains the shared slot for reconciliation.
"""
from dataclasses import dataclass, asdict

from .executor import AdmissionLedger
from .meeting_llm import Reply
from .memory import canonical, digest


@dataclass(frozen=True)
class TurnResult:
    reply: Reply
    confirmed_idle: bool


class SessionMeetingAdapter:
    def __init__(self, admission_db, owner, project, runtimes, *, responsibilities=None):
        self.ledger = AdmissionLedger(admission_db)
        self.owner, self.project, self.runtimes = owner, project, dict(runtimes)
        self.responsibilities = responsibilities or dict(Product='D1', Architect='D2', Critic='D3', Synthesizer='D1')

    def complete(self, instructions, context, *, cap):
        if not context.get('run_id') or type(context.get('ordinal')) is not int or type(cap) is not int or cap < 1:
            raise ValueError('durable meeting ordinal and bounded turn required')
        name = self.responsibilities.get(context['seat'])
        if name not in self.runtimes:
            raise ValueError('No supervised native participant for this responsibility')
        runtime = self.runtimes[name]
        turn = digest(canonical([self.project,context['run_id'],context['ordinal'],context['seat'],context.get('attempt',0)]))
        prompt = canonical(dict(instructions=instructions,context=context,output_limit=cap))
        cached = self.ledger.result(turn,runtime.session_id,prompt)
        lease = self.owner.acquire(self.project,name,'meeting',command_id=turn)
        if cached is not None:
            if lease['state'] in ('held','stop_unconfirmed'):
                self.ledger.finish(turn,lease['token'],confirmed=True)
                self.owner.outcome(self.project,name,lease['token'],'stopped')
            return Reply(**cached['reply'])
        if lease['state'] != 'held':
            raise ValueError('Prior turn already settled; reconcile the meeting instead of replaying')
        admitted = self.ledger.submit(turn,runtime.session_id,lease['token'],prompt,runtime.submit)
        if admitted['state'] != 'admitted':
            self.owner.outcome(self.project,name,lease['token'],'stop_unconfirmed')
            raise ValueError('Native admission unconfirmed; no automatic retry')
        try:
            result = runtime.collect(cap)
        except (OSError, ValueError, TypeError):
            self.owner.outcome(self.project,name,lease['token'],'stop_unconfirmed')
            raise
        if result.confirmed_idle is not True:
            self.owner.outcome(self.project,name,lease['token'],'stop_unconfirmed')
            raise ValueError('Native turn termination unconfirmed')
        self.ledger.record_result(turn,lease['token'],asdict(result))
        self.ledger.finish(turn,lease['token'],confirmed=True)
        self.owner.outcome(self.project,name,lease['token'],'completed')
        if type(result.reply.completion_count) is not int or not 0 <= result.reply.completion_count <= cap:
            raise ValueError('Native completion usage unknown or outside approved cap')
        return result.reply
