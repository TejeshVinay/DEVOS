from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from devos.context import compile_context
from devos.memory import MemoryStore, StaleRevision
from devos.roster import Roster
from devos.supervisor import SessionBindings
from test_workspaces import git


class BindingTests(unittest.TestCase):
    def setUp(self):
        temporary=TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name); self.repo=self.root/'repo'; self.repo.mkdir()
        git(self.repo,'init','-q'); (self.repo/'code.py').write_text('base')
        git(self.repo,'add','.'); git(self.repo,'commit','-qm','base')
        self.base=git(self.repo,'rev-parse','HEAD')
        self.memory=MemoryStore(self.root/'memory.db'); self.addCleanup(self.memory.close)
        self.owner=Roster(self.root/'owner.db')
        self.bindings=SessionBindings(self.owner,self.root/'workspaces')

    def context(self,invocation,scope):
        ref=self.memory.append('p','task',invocation,dict(scope=scope,base_sha=self.base,
            acceptance=['AC-1'],safety=['protected checks'],permissions=['read'],checks=['manual']),
            author='controller',source='ratified-fixture:1',status='approved')
        pack=compile_context(self.memory,'p','implementation',ref,invocation=invocation,budget_bytes=10000)
        return ref,pack

    def prepare(self,key,developer,invocation):
        return self.bindings.prepare(self.memory,'p',developer,'implementation',self.repo,invocation,request_id=key)

    def test_bindings_are_durable_worktrees_and_do_not_start_inference(self):
        self.context('api',['src/api.py']); self.context('ui',['src/ui.py'])
        first=self.prepare('bind-api','D1','api'); second=self.prepare('bind-ui','D2','ui')
        self.assertEqual(first['state'],'ready')
        self.assertNotEqual(first['workspace'],second['workspace'])
        self.assertTrue((Path(first['workspace'])/'.git').is_file())
        (Path(first['workspace'])/'code.py').write_text('unfinished')
        reopened=SessionBindings(self.owner,self.root/'workspaces')
        self.assertEqual(reopened.prepare(self.memory,'p','D1','implementation',self.repo,'api',request_id='bind-api'),first)
        self.assertEqual((Path(first['workspace'])/'code.py').read_text(),'unfinished')
        self.assertFalse(self.owner.leases('p'))
        with self.assertRaises(ValueError):
            self.prepare('bind-api','D2','api')

    def test_reservation_rechecks_context_and_uncertain_stop_keeps_capacity(self):
        ref,_=self.context('api',['src/api.py']); binding=self.prepare('bind-api','D1','api')
        reserved=self.bindings.reserve(self.memory,'p',binding['id'])
        self.assertEqual(len(self.owner.leases('p')),1)
        with self.assertRaises(ValueError):
            self.bindings.record_stop('p',binding['id'],'wrong-fence',confirmed=True)
        self.bindings.record_stop('p',binding['id'],reserved['lease'],confirmed=False)
        self.assertEqual(self.owner.leases('p')[0]['state'],'stop_unconfirmed')
        self.bindings.record_stop('p',binding['id'],reserved['lease'],confirmed=True)
        self.assertFalse(self.owner.leases('p'))
        self.assertTrue(Path(binding['workspace']).exists())
        self.context('ui',['src/ui.py']); newer=self.prepare('bind-ui','D2','ui')
        current=self.memory.latest('p','task','ui')
        self.memory.append('p','task','ui',{'changed':True},author='controller',source='ratified:2',
                           status='approved',previous=current)
        with self.assertRaises(StaleRevision):
            self.bindings.reserve(self.memory,'p',newer['id'])

    def test_reservation_cannot_overwrite_concurrent_uncertain_stop(self):
        self.context('api',['src/api.py']); binding=self.prepare('bind-api','D1','api')
        first=self.bindings.reserve(self.memory,'p',binding['id'])
        acquire=self.owner.acquire
        def interleaved(*args,**kwargs):
            result=acquire(*args,**kwargs)
            self.bindings.record_stop('p',binding['id'],first['lease'],confirmed=False)
            return result
        with patch.object(self.owner,'acquire',interleaved):
            with self.assertRaises(ValueError):
                self.bindings.reserve(self.memory,'p',binding['id'])
        self.assertEqual(self.bindings.get('p',binding['id'])['state'],'unknown')

    def test_workspace_reconciliation_cannot_overwrite_concurrent_reservation(self):
        self.context('api',['src/api.py']); binding=self.prepare('bind-api','D1','api')
        from devos.supervisor import resume_workspace
        def interleaved(*args,**kwargs):
            value=resume_workspace(*args,**kwargs)
            self.bindings.reserve(self.memory,'p',binding['id'])
            return value
        # The nested reserve uses the real workspace validator, avoiding recursion.
        calls=0
        def once(*args,**kwargs):
            nonlocal calls
            calls+=1
            return interleaved(*args,**kwargs) if calls==1 else resume_workspace(*args,**kwargs)
        with patch('devos.supervisor.resume_workspace',side_effect=once):
            with self.assertRaises(ValueError):
                self.bindings.reconcile_workspace(self.memory,'p',binding['id'])
        self.assertEqual(self.bindings.get('p',binding['id'])['state'],'reserved')
