from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from devos.meeting_llm import Reply
from devos.meeting_transport import SessionMeetingAdapter, TurnResult
from devos.roster import Roster
from devos.controller import ControllerAPI, BlockedError
from unittest.mock import patch


class Runtime:
    def __init__(self, name):
        self.session_id = 'ses_' + name
        self.calls = []
    def submit(self, text):
        self.calls.append(text)
        return True
    def collect(self, cap):
        return TurnResult(Reply('{"message":"public reply"}', 12, 8), confirmed_idle=True)


class SessionMeetingTests(unittest.TestCase):
    def test_default_skill_selection_does_not_read_operator_private_directory(self):
        from devos import meeting
        with patch('devos.meeting.Path.home',side_effect=AssertionError('private home accessed')):
            self.assertEqual(meeting._skills({'prompt':'Plan a database'}),{seat:[] for seat in meeting.SEATS})

    def test_unconfigured_native_meeting_never_falls_back_to_direct_provider(self):
        with TemporaryDirectory() as tmp, patch('devos.meeting_llm.HTTPAdapter.from_env') as legacy:
            api = ControllerAPI(Path(tmp)/'state.db')
            with self.assertRaisesRegex(BlockedError,'native'):
                api.advance_meeting('pending')
            legacy.assert_not_called()

    def test_native_participants_share_pool_and_scribe_is_not_fourth_caller(self):
        with TemporaryDirectory() as tmp:
            owner = Roster(Path(tmp)/'owner.db')
            runtimes = {name:Runtime(name) for name in ('D1','D2','D3')}
            adapter = SessionMeetingAdapter(Path(tmp)/'turns.db',owner,'project',runtimes)
            context = dict(run_id='meeting1',ordinal=0,seat='Product',turns=[])
            reply = adapter.complete('Discuss',context,cap=100)
            self.assertEqual(reply.completion_count,8)
            self.assertEqual(len(runtimes['D1'].calls),1)
            self.assertFalse(owner.leases('project'))
            adapter.complete('Draft',dict(context,seat='Synthesizer',ordinal=6),cap=100)
            self.assertEqual(len(runtimes['D1'].calls),2)
            self.assertEqual(len(runtimes),3)
            self.assertEqual(adapter.complete('Discuss',context,cap=100),reply)
            with self.assertRaises(ValueError):
                adapter.complete('Changed input',context,cap=100)
            self.assertEqual(len(runtimes['D1'].calls),2)

    def test_result_survives_crash_before_slot_release(self):
        with TemporaryDirectory() as tmp:
            owner = Roster(Path(tmp)/'owner.db'); runtime = Runtime('D1')
            path = Path(tmp)/'turns.db'
            adapter = SessionMeetingAdapter(path,owner,'p',{'D1':runtime})
            context = dict(run_id='m',ordinal=0,seat='Product')
            with patch.object(owner,'outcome',side_effect=OSError('crash after result storage')):
                with self.assertRaises(OSError):
                    adapter.complete('Discuss',context,cap=100)
            recovered = SessionMeetingAdapter(path,owner,'p',{'D1':runtime})
            self.assertEqual(recovered.complete('Discuss',context,cap=100).completion_count,8)
            self.assertEqual(len(runtime.calls),1)
            self.assertFalse(owner.leases('p'))

    def test_uncertain_runtime_retains_capacity(self):
        with TemporaryDirectory() as tmp:
            owner = Roster(Path(tmp)/'owner.db')
            runtime = Runtime('D1')
            runtime.collect = lambda cap: TurnResult(Reply('{}',None,None),confirmed_idle=False)
            adapter = SessionMeetingAdapter(Path(tmp)/'turns.db',owner,'project',{'D1':runtime})
            with self.assertRaises(ValueError):
                adapter.complete('Discuss',dict(run_id='m',ordinal=0,seat='Product'),cap=100)
            self.assertEqual(owner.leases('project')[0]['state'],'stop_unconfirmed')
