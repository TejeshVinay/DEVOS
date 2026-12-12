from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from contextlib import closing

from devos.controller import ControllerAPI
from devos.delivery import git
from devos.meeting_llm import ScriptedAdapter
from devos.memory import MemoryStore, StaleRevision
from devos.context import require_current
from test_meeting import BUNDLE, approve, turn


class ContractContextTests(unittest.TestCase):
    def test_only_approved_artifacts_compile_replayable_task_context(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root/'repo'
            git(root, 'init', str(repo))
            (repo/'README.md').write_text('fixture')
            git(repo,'add','README.md'); git(repo,'commit','-m','baseline')
            path = root/'state.db'
            adapter = ScriptedAdapter([turn('propose',proposal={'scope':'greeting'}), turn('critique'),
                                       turn('critique'), turn('critique',decision=dict(
                                           chosen_option='No external database', rejected_alternatives=['Hosted storage'],
                                           rationale='Local-only fixture', question_id=None)), approve, approve, approve, BUNDLE])
            api = ControllerAPI(path, adapter)
            api.open_project(repo,'fixture')
            run = api.plan_run('Plan a greeting')['id']
            api.start_meeting(run); api.advance_meeting(run)
            with self.assertRaises(ValueError):
                api.task_context(run,'TASK-001','attempt-1')
            api.verify_meeting(run,api.meeting_state(run)['bundle_digest'])
            pack = api.task_context(run,'TASK-001','attempt-1')
            self.assertIn('AC-001', pack['serialized'])
            self.assertIn('hello.py', pack['serialized'])
            self.assertIn('No external database', pack['serialized'])
            self.assertEqual(pack, ControllerAPI(path).task_context(run,'TASK-001','attempt-1'))
            prepared=api.prepare_task_session(run,'TASK-001','D2','workspace-attempt')
            self.assertTrue((Path(prepared['workspace'])/'.git').is_file())
            self.assertIsNone(prepared['native_session'])
            self.assertEqual(api.session_bindings()[0]['developer'],'D2')
            self.assertNotIn('lease',api.session_bindings()[0])
            export = api.export_project_memory()
            self.assertTrue(export.is_file())
            self.assertIn('artifact', export.read_text(encoding='utf-8'))
            with self.assertRaises(ValueError):
                api.task_context(run,'TASK-999','attempt-2')
            api.approve_plan_check(run,'TASK-001','AC-001',['python','hello.py'],api.meeting_state(run)['bundle_digest'])
            with closing(MemoryStore(path)) as memory:
                with self.assertRaises(StaleRevision):
                    require_current(memory,str(path.resolve()),'attempt-1')
            api.task_context(run,'TASK-001','attempt-new')
            api.stop_meeting(run)
            with closing(MemoryStore(path)) as memory:
                with self.assertRaises(StaleRevision):
                    require_current(memory,str(path.resolve()),'attempt-new')
