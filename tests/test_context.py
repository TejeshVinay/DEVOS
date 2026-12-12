import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from devos.context import BudgetExceeded, compile_context, replay_context, require_current
from devos.memory import MemoryStore, StaleRevision


class ContextTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'state.db'
        self.store = MemoryStore(self.path)
        self.addCleanup(lambda: self.store.close())

    def add(self, kind, key, text, *, project='issues', **kwargs):
        return self.store.append(project, kind, key, text, author='D1', source='meeting:1',
                                 status=kwargs.pop('status', 'approved'), **kwargs)

    def subject(self, key, deps=(), kind='task'):
        return self.add(kind, key, {'scope': [key], 'acceptance': ['AC-1'],
                        'safety': ['protected checks'], 'base_sha': 'a'*40,
                        'permissions': ['read']}, dependencies=deps)

    def compile(self, task, invocation, purpose='implementation', budget=10000):
        return compile_context(self.store, 'issues', purpose, task, invocation=invocation,
                               budget_bytes=budget)

    def test_revision_fences_only_consumers_and_preserves_exact_input(self):
        rule = self.add('interface', 'status', 'OPEN or CLOSED')
        api = self.subject('api', [rule]); ui = self.subject('ui', [api]); docs = self.subject('docs')
        proof = self.add('evidence', 'result', 'check:ok', dependencies=[ui])
        packs = [self.compile(t, i) for t, i in zip([api, ui, docs], 'AUD')]
        self.assertIn('OPEN or CLOSED', packs[1].serialized)
        self.assertEqual(hashlib.sha256(packs[1].serialized.encode()).hexdigest(), packs[1].digest)
        self.assertEqual(self.compile(ui, 'repeat'), packs[1])
        self.add('interface', 'status', 'SECRET ALTERNATIVE', status='rejected', previous=rule)
        self.assertEqual(self.compile(ui, 'unchanged'), packs[1])
        self.add('interface', 'status', 'CLOSED only', previous=self.store.latest('issues', 'interface', 'status'))
        self.store.close(); self.store = MemoryStore(self.path)
        for inv, pack in zip('AUD', packs):
            self.assertEqual(replay_context(self.store, 'issues', inv), pack)
        for inv in 'AU':
            with self.assertRaises(StaleRevision): require_current(self.store, 'issues', inv)
        require_current(self.store, 'issues', 'D')
        self.assertIn(proof, self.store.dependents('issues', rule))
        with self.assertRaises(StaleRevision): self.compile(ui, 'new')
        with self.assertRaises(KeyError): replay_context(self.store, 'other', 'A')

    def test_meeting_rounds_only_share_public_discussion_for_that_subject(self):
        meeting = self.subject('meeting1', kind='meeting'); other = self.subject('meeting2', kind='meeting')
        self.add('message', 'turn1', 'PEER OPENING', status='public', dependencies=[meeting])
        self.add('proposal', 'alt', 'ALT TEXT', status='rejected', dependencies=[meeting])
        self.add('message', 'turn2', 'OTHER MEETING', status='public', dependencies=[other])
        self.assertNotIn('PEER OPENING', self.compile(meeting, 'O', 'opening').serialized)
        for p in ['debate', 'synthesis']:
            parts = json.loads(self.compile(meeting, p, p).serialized)
            self.assertIn('PEER OPENING', str(parts['discussion']))
            self.assertIn('ALT TEXT', str(parts['discussion']))
            self.assertNotIn('ALT TEXT', str(parts['instructions']))
            self.assertNotIn('OTHER MEETING', str(parts))
        with self.assertRaises(ValueError): self.compile(meeting, 'synthesis', 'opening')

    def test_budget_is_exact_and_does_not_publish_partial_inputs(self):
        evidence = self.add('evidence', 'log', 'large detail'*2000)
        task = self.subject('api', [evidence]); pack = self.compile(task, 'review', 'review')
        self.assertIn(evidence, pack.serialized); self.assertNotIn('large detail', pack.serialized)
        with self.assertRaises(BudgetExceeded): self.compile(task, 'short', budget=20)
        with self.assertRaises(KeyError): replay_context(self.store, 'issues', 'short')
        incomplete = self.add('task', 'missing', {'scope': ['api']})
        with self.assertRaises(ValueError): self.compile(incomplete, 'invalid')

    def test_projection_provenance_and_ingress_boundaries(self):
        rule = self.add('decision', 'policy', 'first'); updated = self.add('decision', 'policy', 'second', previous=rule)
        self.add('decision', 'policy', 'other project', project='other')
        self.add('proposal', 'replace', 'UNAPPROVED', status='proposed')
        md = self.store.export_markdown('issues', self.root)
        self.assertEqual(md.name, 'PROJECT_MEMORY.md'); text = md.read_text(encoding='utf-8')
        self.assertIn('second', text); self.assertIn(rule, text); self.assertNotIn('other project', text)
        self.assertNotIn('UNAPPROVED', text)
        record = self.store.get('issues', updated)
        self.assertEqual((record['author'], record['source'], record['previous']), ('D1', 'meeting:1', rule))
        with self.assertRaises(KeyError): self.store.get('other', rule)
        with self.assertRaises(KeyError): self.add('task', 'cross', 'copy', project='other', dependencies=[rule])
        with self.assertRaises(ValueError): self.add('proposal', 'no', 'policy')
        with self.assertRaises(ValueError): self.add('private_history', 'no', 'transcript')
        with self.assertRaises(ValueError): self.add('artifact', 'no', {'api_key': 'synthetic'})
        with self.assertRaises(StaleRevision): self.add('decision', 'policy', 'race', previous=rule)

    def test_implementation_links_artifact_without_loading_unrelated_documents(self):
        bundle = self.add('artifact','approved-bundle',{'documents':{'other-feature.md':'UNRELATED DETAIL'*2000}})
        task = self.subject('api',[bundle])
        pack = self.compile(task,'bounded',budget=4000)
        self.assertIn(bundle,pack.serialized)
        self.assertNotIn('UNRELATED DETAIL',pack.serialized)
