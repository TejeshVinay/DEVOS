from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from textual.widgets import Input, TextArea, Button
from devos.ipc import ControllerService, LocalClient
from devos.tui.meetings import MeetingsApp
from test_meetings_e2e import FakeProvider


class SetupTests(unittest.IsolatedAsyncioTestCase):
    async def test_setup_submit_is_visible_in_compact_terminal(self):
        with TemporaryDirectory() as tmp:
            state=Path(tmp)/'controller'
            service=ControllerService(state,{},state/'owner.db',meeting_provider=FakeProvider())
            thread=Thread(target=service.run,daemon=True); thread.start()
            self.assertTrue(service.ready.wait(5))
            try:
                app=MeetingsApp(state,bootstrap=False)
                async with app.run_test(size=(80,24)) as pilot:
                    await pilot.pause()
                    submit=app.screen.query_one('#start-meeting',Button)
                    self.assertGreaterEqual(submit.region.y,0)
                    self.assertLessEqual(submit.region.bottom,24,'Submit must stay visible without scrolling')
            finally:
                LocalClient(state,'__registry__').call('shutdown'); thread.join(5)

    async def test_meeting_activity_has_space_in_compact_terminal(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'source'; source.mkdir(); state=root/'controller'
            service=ControllerService(state,{},state/'owner.db',meeting_provider=FakeProvider())
            thread=Thread(target=service.run,daemon=True); thread.start()
            self.assertTrue(service.ready.wait(5))
            try:
                client=LocalClient(state,'__registry__')
                client.call('register_project',['Greeting',str(source),'Create a greeting',[],None])
                app=MeetingsApp(state,bootstrap=False)
                async with app.run_test(size=(80,24)) as pilot:
                    await pilot.pause()
                    app.pop_screen()
                    await pilot.pause()
                    self.assertGreaterEqual(app.query_one('#activity-scroll').size.height,5,
                                            'Empty artifact panels must not squeeze out the meeting')
            finally:
                LocalClient(state,'__registry__').call('shutdown'); thread.join(5)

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
                    await pilot.click('#view-d1')
                    self.assertNotIn('D2 ·',str(app.query_one('#activity').render()),
                                     'Agent navigation must show the selected discussion, not a hidden artifact preview')
                    app.query_one('#human-input',TextArea).load_text('Hello')
                    await pilot.click('#send-human')
                    await pilot.click('#resume-run')
                    await pilot.pause(.6); app.refresh_run()
                    self.assertEqual(app.run_snapshot['phase'],'AWAITING_ARTIFACT_APPROVAL')
                    self.assertEqual(len(app.query('#artifact-list ListItem')),5)
                    self.assertTrue(thread.is_alive())
            finally:
                LocalClient(state,'__registry__').call('shutdown'); thread.join(5)
