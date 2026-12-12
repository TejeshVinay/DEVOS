"""Reserve compatible approved context without starting a process or granting tools."""
import json

from .context import require_current
from .memory import digest, canonical


def reserve_task(memory, owner, project, developer, invocation):
    # Fixed lock order: project context first, then shared owner DB. A caller
    # must revalidate this same manifest at submission/integration as well.
    with memory.transaction():
        pack = require_current(memory,project,invocation)
        document = json.loads(pack.serialized)
        if document['purpose'] != 'implementation':
            raise ValueError('Only an implementation context can reserve coding resources')
        record = memory.get(project,document['subject'])
        if record['kind'] != 'task':
            raise ValueError('Expected an approved task contract')
        body = record['body']
        if not body.get('checks'):
            raise ValueError('A task needs an explicit acceptance evidence plan')
        # Dependency records in the manifest must already be approved/current.
        # Unfinished implementation dependencies are a separate readiness gate.
        if body.get('depends_on'):
            raise ValueError('Resolve implementation dependencies before reservation')
        scope = body['scope']
        if not scope or 'workspace-scoped' in scope:
            scope = ['*']
        return owner.acquire(project,developer,'implementation',
                             command_id=digest(canonical([project,invocation])),
                             resources=scope,task=record['key'],revision=pack.digest)
