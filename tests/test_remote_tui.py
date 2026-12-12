from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from textual.widgets import Button
from devos.controller import ControllerAPI
from devos.ipc import ControllerService, LocalClient
from devos.tui.app import DevOSApp
from devos.tui.components import Composer


class RemoteTUITests(unittest.IsolatedAsyncioTestCase):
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
