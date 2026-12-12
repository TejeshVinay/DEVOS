"""Offline contract pilot. Scripted replies are not evidence of live model work."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from devos.controller import ControllerAPI
from devos.meeting_llm import ScriptedAdapter
from devos.meeting_transport import SessionMeetingAdapter, TurnResult
from devos.roster import Roster
from devos.workspaces import provision_workspace
from test_meeting import BUNDLE, approve, turn
from test_workspaces import git
from devos import meeting
from devos.store import database


class FixtureSession:
    def __init__(self, name, workspace, script):
        self.session_id = 'ses_fixture_' + name
        self.workspace, self.script = workspace, script
    def submit(self, text):
        self.prompt = json.loads(text)
        return True
    def collect(self, cap):
        return TurnResult(self.script.complete(self.prompt['instructions'],self.prompt['context'],cap=cap),True)


class OfflineCycleTests(unittest.TestCase):
    def test_native_repair_and_crash_before_meeting_apply_do_not_resend(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); repo=root/'repo'; repo.mkdir()
            git(repo,'init','-q'); (repo/'README.md').write_text('fixture')
            git(repo,'add','.'); git(repo,'commit','-qm','base')
            script=ScriptedAdapter([{},turn('propose',proposal={'scope':'greeting'}),
                                   turn('critique'),turn('critique'),approve,approve,approve,BUNDLE])
            path=root/'state.db'; owner=Roster(root/'owner.db')
            runtimes={name:FixtureSession(name,root,script) for name in ('D1','D2','D3')}
            adapter=SessionMeetingAdapter(root/'admission.db',owner,str(path.resolve()),runtimes)
            api=ControllerAPI(path,adapter); api.open_project(repo,'fixture')
            run=api.plan_run('Plan greeting')['id']; api.start_meeting(run)
            api.advance_meeting(run)
            self.assertEqual(api.meeting_state(run)['state'],'PAUSED_ERROR')
            api.retry_meeting(run)
            original_save=meeting.save
            def crash(db,run_id,state,data):
                if data['cursor']==1 and state=='DISCUSSING':
                    raise RuntimeError('crash after native result, before meeting apply')
                return original_save(db,run_id,state,data)
            with patch('devos.meeting.save',side_effect=crash):
                with self.assertRaises(RuntimeError):
                    api.advance_meeting(run)
            with database(path) as db, db:
                db.execute('UPDATE meeting SET lease_until=0 WHERE run=?',(run,))
            api.advance_meeting(run)
            self.assertEqual(api.meeting_state(run)['state'],'AWAITING_VERIFICATION')
            self.assertEqual(len(script.calls),8)

    def test_meeting_worktrees_human_decision_memory_and_sprint_followup(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp); repo = root/'repo'; repo.mkdir()
            git(repo,'init','-q'); (repo/'README.md').write_text('fixture')
            git(repo,'add','.'); git(repo,'commit','-qm','baseline')
            base = git(repo,'rev-parse','HEAD')
            path = root/'state.db'; owner = Roster(root/'owner.db')
            api = ControllerAPI(path,owner_db=root/'owner.db')
            api.open_project(repo,'Offline two-cycle pilot')
            for cycle in (1,2):
                script = ScriptedAdapter([turn('propose',proposal={'scope':'greeting'}),
                    turn('ask_human',human_question={'text':'Which greeting?', 'options':['Hello','Hi']}),
                    turn('critique'),approve,approve,approve,{},BUNDLE])
                runtimes = {name:FixtureSession(f'{name}_{cycle}',
                    provision_workspace(root/'workspaces',repo,f'{name}_{cycle}',base),script)
                    for name in ('D1','D2','D3')}
                api.meeting_adapter = SessionMeetingAdapter(root/'admission.db',owner,str(path.resolve()),runtimes)
                run = api.plan_run('Plan a greeting')['id']
                api.start_meeting(run); api.advance_meeting(run)
                question = api.meeting_state(run)['question']
                api.answer_meeting(run,question['id'],'Hello')
                api.advance_meeting(run)
                self.assertEqual(api.meeting_state(run)['state'],'AWAITING_VERIFICATION')
                self.assertEqual(script.calls[1][1]['turns'],[])  # independent opening
                self.assertEqual(len(script.calls[3][1]['turns']),3)  # public discussion
                self.assertFalse(owner.leases(str(path.resolve())))
                api.verify_meeting(run,api.meeting_state(run)['bundle_digest'])
                pack = api.task_context(run,'TASK-001',f'implementation-{cycle}')
                self.assertIn('AC-001',pack['serialized'])
                key = f'S-{cycle}'
                if cycle == 1:
                    api.add_story('US-1','Greet the user',['Print Hello'],priority=1)
                api.plan_sprint(key,'Useful greeting',['US-1'],run=run,timebox_seconds=3600)
                api.sprint_action(key,'start',expected=1)
                api.sprint_action(key,'review',expected=2,feedback='Coding not run in this fixture',evidence=['offline-meeting-trace'])
                closed = api.sprint_action(key,'close',expected=3)
                self.assertEqual(closed['accepted'],[])
                self.assertEqual(closed['carryover'],['US-1'])
                if cycle == 1:
                    api.record_retrospective(key,'Add an executable acceptance check',owner='D2',followup='S-2',measure='Criterion has evidence')
            history = ControllerAPI(path).agile_state()
            self.assertEqual(len(history['sprints']),2)
            self.assertEqual(history['improvements'][0]['state'],'proposed')
            self.assertTrue(api.export_project_memory().is_file())
