from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from textual.widgets import Input, TextArea
from devos.ipc import ControllerService, LocalClient
from devos.tui.meetings import MeetingsApp
from test_meetings_e2e import FakeProvider


class SetupTests(unittest.IsolatedAsyncioTestCase):
    async def test_onboarding_meeting_questions_and_artifact_list(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'source'; source.mkdir(); state=root/'controller'
            service=ControllerService(state,{},state/'owner.db',meeting_provider=FakeProvider())
            thread=Thread(target=service.run,daemon=True); thread.start()
            self.assertTrue(service.ready.wait(5))
            try:
                app=MeetingsApp(state,bootstrap=False)
                async with app.run_test(size=(110,45)) as pilot:
                    self.assertTrue(app.screen.query('#project-name'))
                    app.screen.query_one('#project-name',Input).value='Greeting'
                    app.screen.query_one('#project-location',Input).value=str(source)
                    app.screen.query_one('#project-description',TextArea).load_text('Build a greeting')
                    await pilot.click('#start-meeting')
                    await pilot.pause(.6)
                    app.refresh_run()
                    self.assertEqual(app.run_snapshot['status'],'PAUSED')
                    self.assertIn('Which greeting?',str(app.query_one('#run-status').render()))
                    app.query_one('#human-input',TextArea).load_text('Hello')
                    await pilot.click('#send-human')
                    await pilot.click('#resume-run')
                    await pilot.pause(.6); app.refresh_run()
                    self.assertEqual(app.run_snapshot['phase'],'AWAITING_ARTIFACT_APPROVAL')
                    self.assertEqual(len(app.query('#artifact-list ListItem')),5)
                    self.assertTrue(thread.is_alive())
            finally:
                LocalClient(state,'__registry__').call('shutdown'); thread.join(5)
