from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from threading import Event, Thread
from devos.projects import ProjectRegistry
from devos.run_control import RunDriver
from devos.meeting_service import MeetingService
from test_meetings_e2e import FakeProvider


class RecoveryTests(unittest.TestCase):
    def fixture(self,root):
        source=root/'source'; source.mkdir()
        return ProjectRegistry(root/'control').register('Greeting',source,'Build greeting')

    def artifacts(self,driver,run):
        driver.advance(run['id']); state=driver.state(run['id'])
        driver.answer(run['id'],state['questions'][0]['id'],'Hello',state['epoch'])
        driver.resume(run['id'],state['epoch']); driver.advance(run['id'])
        return driver.state(run['id'])

    def test_unknown_provider_admission_is_not_replayed(self):
        with TemporaryDirectory() as tmp:
            project=self.fixture(Path(tmp)); provider=FakeProvider(); driver=RunDriver(project,provider); run=driver.create()
            async def lost(*args,**kwargs):
                provider.calls.append('submitted')
                raise OSError('simulated lost response')
            provider.generate=lost
            driver.advance(run['id'])
            self.assertEqual(driver.state(run['id'])['status'],'NEEDS_RECONCILIATION')
            RunDriver(project,provider).advance(run['id'])
            self.assertEqual(provider.calls,['submitted'])

    def test_external_edit_invalidates_approval_and_reenters_meeting(self):
        with TemporaryDirectory() as tmp:
            project=self.fixture(Path(tmp)); driver=RunDriver(project,FakeProvider()); run=driver.create()
            state=self.artifacts(driver,run); artifact=state['artifacts'][0]
            Path(artifact['path']).write_text('# Proposed changed requirements\nUse Hi instead of Hello.')
            with self.assertRaisesRegex(ValueError,'edited externally'):
                driver.approve(run['id'],artifact['name'],artifact['digest'],state['epoch'])
            revised=driver.import_edit(run['id'],artifact['name'],artifact['digest'],state['epoch'])
            self.assertEqual(revised['phase'],'MEETING')
            self.assertFalse(revised['artifacts'])
            self.assertTrue(revised['artifact_versions'])
            self.assertTrue(any('Use Hi' in e['text'] for e in revised['history']))

    def test_unresolved_dispute_cannot_be_silently_dropped(self):
        with TemporaryDirectory() as tmp:
            project=self.fixture(Path(tmp)); provider=FakeProvider(); original=provider.generate
            async def disputed(instructions,context,schema,**kwargs):
                result=await original(instructions,context,schema,**kwargs)
                if context['stage']=='conversation': result['output']['disputes']=['Unresolved storage consistency risk']
                return result
            provider.generate=disputed; driver=RunDriver(project,provider); run=driver.create()
            state=self.artifacts(driver,run)
            self.assertNotEqual(state['phase'],'AWAITING_ARTIFACT_APPROVAL')
            self.assertTrue(state['questions'])

    def test_edit_resume_reconsiders_instead_of_overwriting_old_spec(self):
        with TemporaryDirectory() as tmp:
            project=self.fixture(Path(tmp)); provider=FakeProvider(); driver=RunDriver(project,provider); run=driver.create()
            state=self.artifacts(driver,run); artifact=state['artifacts'][0]
            Path(artifact['path']).write_text('Proposed revision: say Hi instead.')
            revised=driver.import_edit(run['id'],artifact['name'],artifact['digest'],state['epoch'])
            count=len(provider.calls)
            driver.resume(run['id'],revised['epoch']); driver.advance(run['id'])
            self.assertGreater(len(provider.calls),count)
            self.assertEqual(provider.calls[count][0],'conversation')
            self.assertTrue(any('say Hi' in e['text'] for e in provider.calls[count][2]['public_history']))

    def test_approval_rechecks_all_previously_approved_artifacts(self):
        with TemporaryDirectory() as tmp:
            project=self.fixture(Path(tmp)); driver=RunDriver(project,FakeProvider()); run=driver.create()
            state=self.artifacts(driver,run); prd=state['artifacts'][0]
            driver.approve(run['id'],prd['name'],prd['digest'],state['epoch'])
            Path(prd['path']).write_text('Changed after approval')
            remaining=[a for a in state['artifacts'] if a['required'] and a['name']!=prd['name']]
            with self.assertRaisesRegex(ValueError,'edited|changed'):
                for artifact in remaining:
                    driver.approve(run['id'],artifact['name'],artifact['digest'],state['epoch'])
            self.assertNotEqual(driver.state(run['id'])['phase'],'ARTIFACTS_APPROVED')

    def test_continue_then_resume_cannot_replay_uncertain_provider_turn(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); project=self.fixture(root); provider=FakeProvider()
            async def lost(*args,**kwargs):
                provider.calls.append('submitted'); raise OSError('lost response')
            provider.generate=lost
            service=MeetingService(root/'control',provider)
            run=service.driver(project['id']).create(); service.driver(project['id']).advance(run['id'])
            with self.assertRaisesRegex(ValueError,'uncertain|Uncertain|reconciliation'):
                service.recover_run(project['id'],run['id'],'continue')
            self.assertEqual(provider.calls,['submitted'])

    def test_rejected_review_resumes_through_revision_and_fresh_votes(self):
        with TemporaryDirectory() as tmp:
            project=self.fixture(Path(tmp)); provider=FakeProvider(); original=provider.generate
            reject=[True]
            async def review(instructions,context,schema,**kwargs):
                result=await original(instructions,context,schema,**kwargs)
                if context['stage']=='review' and reject[0]:
                    result['output']=dict(approved=False,requests=['Clarify error handling'])
                return result
            provider.generate=review; driver=RunDriver(project,provider); run=driver.create()
            state=self.artifacts(driver,run); self.assertEqual(state['status'],'FAILED')
            reject[0]=False; count=len(provider.calls)
            driver.resume(run['id'],state['epoch']); driver.advance(run['id'])
            self.assertEqual(driver.state(run['id'])['phase'],'AWAITING_ARTIFACT_APPROVAL')
            self.assertTrue(any(stage=='synthesis' for stage,_,_ in provider.calls[count:]))

    def test_capacity_rejection_preserves_paused_run(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); project=self.fixture(root); service=MeetingService(root/'control',FakeProvider())
            driver=service.driver(project['id']); run=driver.create(); driver.advance(run['id'])
            state=driver.state(run['id'])
            driver.answer(run['id'],state['questions'][0]['id'],'Hello',state['epoch'])
            release=Event(); busy=Thread(target=release.wait,daemon=True); busy.start(); service.jobs['busy']=busy
            try:
                with self.assertRaisesRegex(ValueError,'active'):
                    service.resume_run(project['id'],run['id'],state['epoch'])
                self.assertEqual(driver.state(run['id'])['status'],'PAUSED')
            finally:
                release.set(); busy.join(5)
