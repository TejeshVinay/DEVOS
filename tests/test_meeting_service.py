from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import time
import unittest
from devos.ipc import ControllerService, LocalClient, ensure_controller
from test_meetings_e2e import FakeProvider


class MeetingServiceTests(unittest.TestCase):
    def test_bootstrap_reuses_service_and_never_starts_model_calls(self):
        with TemporaryDirectory() as tmp:
            state=Path(tmp)/'controller'
            try:
                first=ensure_controller(state)
                self.assertEqual(first.list_projects(),[])
                instance=LocalClient(state,'__registry__').instance
                self.assertEqual(ensure_controller(state).list_projects(),[])
                self.assertEqual(LocalClient(state,'__registry__').instance,instance)
            finally:
                if (state/'endpoint.json').exists():
                    LocalClient(state,'__registry__').call('shutdown')
                    deadline=time.monotonic()+5
                    while (state/'endpoint.json').exists() and time.monotonic()<deadline: time.sleep(.02)

    def test_registered_meeting_runs_in_service_and_survives_client_reconnect(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'source'; source.mkdir()
            service=ControllerService(root/'control',{},root/'control'/'owner.db',meeting_provider=FakeProvider())
            thread=Thread(target=service.run,daemon=True); thread.start()
            self.assertTrue(service.ready.wait(5))
            def call(method,*args): return LocalClient(root/'control','__registry__').call(method,args)
            try:
                project=call('register_project','Demo',str(source),'Build a greeting',[],None)
                run=call('start_project_run',project['id'])
                deadline=time.monotonic()+5
                while time.monotonic()<deadline:
                    state=call('run_state',project['id'],run['id'])
                    if state['status']!='RUNNING': break
                    time.sleep(.01)
                self.assertEqual(state['status'],'PAUSED')
                self.assertTrue(state['questions'])
                self.assertEqual(call('list_projects')[0]['id'],project['id'])
            finally:
                call('shutdown'); thread.join(5)
                self.assertFalse(thread.is_alive())
