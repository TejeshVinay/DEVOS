from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from textual.widgets import Button, Static
from devos.controller import ControllerAPI
from devos.ipc import ControllerService, LocalClient
from devos.tui.app import DevOSApp
from devos.tui.components import Composer


class RemoteTUITests(unittest.IsolatedAsyncioTestCase):
    async def test_project_command_keeps_unknown_project_terminal_open(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); registered=root/'registered.db'; requested=root/'requested.db'; state=root/'controller'
            ControllerAPI(registered).open_project(root,'Registered fixture')
            ControllerAPI(requested).open_project(root,'Unregistered fixture')
            before=requested.read_bytes()
            service=ControllerService(state,{str(registered.resolve()):registered},root/'owner.db')
            thread=Thread(target=service.run,daemon=True); thread.start()
            self.assertTrue(service.ready.wait(5))
            try:
                app=DevOSApp(requested,controller_state=state)
                async with app.run_test(size=(100,36)) as pilot:
                    composer=app.query_one('#prompt',Composer)
                    composer.load_text('/project')
                    composer.focus()
                    await pilot.press('enter')
                    await pilot.pause()
                    self.assertTrue(app.is_running)
                    self.assertEqual(len(app.screen_stack),1,'Rejected project must not open a setup form')
                    self.assertTrue(any('UNKNOWN_PROJECT' in line for line in app.inline_notices))
                    attention=str(app.query_one('#attention',Static).render())
                    self.assertIn(str(requested),attention)
                    self.assertIn(str(registered),attention)
                    self.assertIn('--db',attention)
                    composer.load_text('Still editable')
                    await pilot.pause()
                    self.assertEqual(composer.text,'Still editable')
                self.assertEqual(requested.read_bytes(),before)
                self.assertTrue(thread.is_alive())
            finally:
                LocalClient(state,str(registered.resolve())).call('shutdown')
                thread.join(5)
                self.assertFalse(thread.is_alive())

    async def test_terminal_reconnect_preserves_state_without_stopping_controller(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); path=root/'state.db'; state=root/'controller'
            ControllerAPI(path).open_project(root,'Remote terminal fixture')
            service=ControllerService(state,{str(path.resolve()):path},root/'owner.db')
            thread=Thread(target=service.run,daemon=True); thread.start()
            self.assertTrue(service.ready.wait(5))
            try:
                app=DevOSApp(path,controller_state=state)
                async with app.run_test(size=(90,36)) as pilot:
                    composer=app.query_one('#prompt',Composer)
                    composer.load_text('Retain my remote draft')
                    app.query_one('#add-developer',Button).press()
                    await pilot.pause(0.2)
                self.assertTrue(thread.is_alive())
                self.assertEqual(len(LocalClient(state,str(path.resolve())).call('roster_state')),4)
                reopened=DevOSApp(path,controller_state=state)
                async with reopened.run_test(size=(70,30)) as pilot:
                    self.assertEqual(reopened.query_one('#prompt',Composer).text,'Retain my remote draft')
                    LocalClient(state,str(path.resolve())).call('shutdown')
                    thread.join(5)
                    reopened.query_one('#prompt',Composer).load_text('Keep my draft while controller is offline')
                    await pilot.pause(0.1)
                    self.assertTrue(reopened.draft_persistence_error)
                    reopened.action_select_worker(2)
                    reopened.action_select_worker(0)
                    self.assertEqual(reopened.query_one('#prompt',Composer).text,'Keep my draft while controller is offline')
            finally:
                if thread.is_alive():
                    LocalClient(state,str(path.resolve())).call('shutdown')
                thread.join(5)
                self.assertFalse(thread.is_alive())
