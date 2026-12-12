import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from devos.projects import ProjectRegistry
from devos.run_control import RunDriver


class FakeProvider:
    def __init__(self):
        self.calls=[]
    async def generate(self,instructions,context,schema,*,orchestrator=False):
        self.calls.append((context['stage'],context['agent'],context))
        stage=context['stage']
        if stage=='staffing':
            result=dict(agents=['D1','D2'],skills={'D1':'requirements','D2':'design'},reason='Small project')
        elif stage=='questions':
            result=dict(questions=[dict(text='Which greeting?',options=['Hello','Hi'])])
        elif stage=='decisions':
            result=dict(decisions=['Use the human-selected greeting'],unresolved=[])
        elif stage=='synthesis':
            result=dict(goal='A greeting application',requirements=[dict(description='Print greeting',acceptance=['Print Hello'])],
                components=[dict(name='Greeting',purpose='Print approved greeting',files=['hello.py'],depends_on=[])],
                technical_approach='Use a simple Python command-line application with no external runtime dependencies.',
                design='The command prints the approved greeting and returns a successful exit status.')
        elif stage=='review':
            result=dict(approved=True,requests=[])
        else:
            result=dict(text='Propose a minimal greeting program; respect the human answer.',questions=[],disputes=[])
        return dict(output=result,usage={'total_tokens':10},request_id='fake')


class MeetingFlowTests(unittest.TestCase):
    def test_meeting_pauses_for_human_then_generates_individual_artifacts(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'source'; source.mkdir()
            project=ProjectRegistry(root/'control').register('Greeting',source,'Create greeting application')
            provider=FakeProvider(); driver=RunDriver(project,provider)
            run=driver.create()
            driver.advance(run['id'])
            state=driver.state(run['id'])
            self.assertEqual(state['status'],'PAUSED')
            self.assertEqual(state['questions'][0]['text'],'Which greeting?')
            driver.answer(run['id'],state['questions'][0]['id'],'Hello',state['epoch'])
            state=driver.state(run['id']); self.assertEqual(state['status'],'PAUSED')
            driver.resume(run['id'],state['epoch']); driver.advance(run['id'])
            state=driver.state(run['id'])
            self.assertEqual(state['phase'],'AWAITING_ARTIFACT_APPROVAL')
            self.assertEqual(len(state['artifacts']),5)
            for artifact in state['artifacts']:
                if artifact['required']:
                    driver.approve(run['id'],artifact['name'],artifact['digest'],state['epoch'])
            self.assertEqual(driver.state(run['id'])['phase'],'ARTIFACTS_APPROVED')
            self.assertEqual(RunDriver(project,provider).state(run['id'])['phase'],'ARTIFACTS_APPROVED')
            challenges=[context for stage,agent,context in provider.calls if stage=='conversation']
            self.assertTrue(challenges[0]['public_history'])
            self.assertFalse(list(source.iterdir()),'Meetings must not write source or launch coding')

    def test_failed_review_cannot_approve_and_interruption_fences_late_result(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'source'; source.mkdir()
            project=ProjectRegistry(root/'control').register('Greeting',source,'Create greeting')
            provider=FakeProvider(); driver=RunDriver(project,provider); run=driver.create()
            original=provider.generate
            async def interrupt(*args,**kwargs):
                state=driver.state(run['id'])
                driver.interrupt(run['id'],'insight','Change the requirement',state['epoch'])
                return await original(*args,**kwargs)
            provider.generate=interrupt
            driver.advance(run['id'])
            state=driver.state(run['id'])
            self.assertEqual(state['status'],'PAUSED')
            self.assertEqual(state['cursor'],0)
            self.assertTrue(any(event['speaker']=='human' for event in state['history']))
