from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
import unittest
from devos.roster import Roster, RosterError
from devos.memory import MemoryStore, StaleRevision
from devos.context import compile_context
from devos.scheduler import reserve_task


class SchedulerTests(unittest.TestCase):
    def test_compatible_tasks_reserve_and_conflicts_wait(self):
        with TemporaryDirectory() as tmp, closing(MemoryStore(Path(tmp)/'memory.db')) as memory:
            root = Path(tmp)
            owner = Roster(root/'owner.db')
            def contract(key, scope):
                ref = memory.append('p','task',key,dict(scope=scope,acceptance=['AC-1'],safety=['protected'],
                    base_sha='a'*40,permissions=['read'],checks=['manual evidence']),
                    author='controller',source='ratified:meeting-1',status='approved')
                compile_context(memory,'p','implementation',ref,invocation=key,budget_bytes=10000)
                return ref
            first = contract('API',['src/api.py'])
            contract('UI',['src/ui.py'])
            contract('API-again',['src/api.py'])
            a = reserve_task(memory,owner,'p','D1','API')
            b = reserve_task(memory,owner,'p','D2','UI')
            self.assertNotEqual(a['slot'],b['slot'])
            with self.assertRaisesRegex(RosterError,'RESOURCE_BUSY'):
                reserve_task(memory,owner,'p','D3','API-again')
            self.assertEqual(len(owner.leases('p')),2)
            memory.append('p','task','API',dict(scope=['src/new.py']),author='controller',source='ratified:2',
                          previous=first,status='approved')
            with self.assertRaises(StaleRevision):
                reserve_task(memory,owner,'p','D3','API')
            owner.outcome('p','D1',a['token'],'stopped')
            self.assertEqual(reserve_task(memory,owner,'p','D3','API-again')['state'],'held')
