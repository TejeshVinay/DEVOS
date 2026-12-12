from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from devos.opencode_executor import OpenCodeSession


class NativeContractTests(unittest.TestCase):
    def fixture(self):
        calls = []
        session = dict(id='ses_fixture', location={'directory':str(Path.cwd())},
                       permissions=['deny-tools'], model={'providerID':'opencode','id':'fixture'}, outcome='succeeded')
        messages = []
        def api(path, payload=None, timeout=8):
            calls.append((path,payload))
            if path.endswith('/message'):
                return {'data':list(messages)}
            if path.endswith('/prompt'):
                messages.append({'info':{'id':f'assistant-{len(messages)+1}','role':'assistant','tokens':{'input':12,'output':8}},
                                 'parts':[{'type':'text','text':'{"message":"answer"}'}]})
                return None
            if path.endswith('/wait'):
                return None
            return {'data':dict(session)}
        runtime = OpenCodeSession(api,'ses_fixture',Path.cwd(),['deny-tools'],'opencode/fixture')
        return runtime,session,calls

    def test_api_prompt_collect_and_actual_usage(self):
        runtime,_,calls = self.fixture()
        self.assertTrue(runtime.submit('question'))
        result = runtime.collect(100)
        self.assertTrue(result.confirmed_idle)
        self.assertEqual((result.reply.prompt_count,result.reply.completion_count),(12,8))
        self.assertEqual(result.reply.content,'{"message":"answer"}')
        self.assertIn(('/api/session/ses_fixture/prompt',{'text':'question'}),calls)

    def test_resume_rejects_wrong_workspace_before_prompt(self):
        runtime,session,calls = self.fixture()
        session['location'] = {'directory':str(Path.cwd().parent)}
        with self.assertRaises(ValueError):
            runtime.submit('must not send')
        self.assertFalse(any(path.endswith('/prompt') for path,_ in calls))

    def test_restart_cannot_attribute_old_output_to_new_turn(self):
        runtime,_,_ = self.fixture()
        runtime.submit('old'); runtime.collect(100)
        fresh = OpenCodeSession(runtime.api,'ses_fixture',Path.cwd(),['deny-tools'],'opencode/fixture')
        with self.assertRaises(ValueError):
            fresh.collect(100)
        with TemporaryDirectory() as tmp:
            cursor_db = Path(tmp)/'cursor.db'
            second = OpenCodeSession(runtime.api,'ses_fixture',Path.cwd(),['deny-tools'],'opencode/fixture',cursor_db=cursor_db)
            second.submit('new')
            recovered = OpenCodeSession(runtime.api,'ses_fixture',Path.cwd(),['deny-tools'],'opencode/fixture',cursor_db=cursor_db)
            self.assertEqual(recovered.collect(100).reply.completion_count,8)
