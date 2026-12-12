from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import json

from devos.agile import AgileBoard
from devos import local_run, journal
from devos.store import database


class AgileTests(unittest.TestCase):
    def test_historical_task_needs_matching_criterion_run_and_publication(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'state.db'; board = AgileBoard(path)
            run, candidate = 'a'*32, 'c'*40
            board.add_story('US-1','New behavior',['New criterion'],priority=1,task_ids=['task01'])
            with database(path) as db, db:
                db.executescript(local_run.SCHEMA)
                contract = '---\n'+json.dumps(dict(id='task01',files=['a.py'],depends=[],checks=[],run=run))+'\n---\nOld work'
                db.execute("INSERT INTO local_task(id,project,workspace,base,contract,digest,state,candidate) VALUES(?,?,?,?,?,?,'Accepted',?)",
                           ('task01',tmp,tmp,'b'*40,contract,'d',candidate))
                journal.append(db,actor_kind='controller',actor_id='devos',type='INTEGRATION_PUBLISHED',task='task01',payload={'candidate':candidate})
            board.plan('S-1','New behavior',['US-1'],decision='different-run:approval',timebox_seconds=100)
            board.start('S-1',expected=1)
            result = board.review('S-1',expected=2,feedback='Inspect',evidence=['demo'])
            self.assertEqual(result['accepted'],[])
            board.close('S-1',expected=3)
            board.plan('S-2','Demonstrate mapped criterion',['US-1'],decision=run+':approval',timebox_seconds=100)
            board.start('S-2',expected=1)
            with database(path) as db, db:
                journal.append(db,actor_kind='controller',actor_id='verifier',type='STORY_CRITERION_VERIFIED',task='task01',
                               payload=dict(story='US-1',revision=1,sprint='S-2',run=run,criterion='New criterion',
                                            candidate=candidate,environment='fixture',source='protected-check',verdict='PASS'))
            self.assertEqual(board.review('S-2',expected=2,feedback='Observed',evidence=['demo'])['accepted'],['US-1'])

    def test_sprint_carryover_review_and_retro_do_not_invent_completion(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'project.db'
            board = AgileBoard(path)
            board.add_story('US-1','Create issues',['An issue can be saved'],priority=1)
            board.add_story('US-2','Update status',['Closed status is shown'],priority=2)
            sprint = board.plan('S-1','Useful issues',['US-1','US-2'],decision='approved-record:1',timebox_seconds=3600)
            self.assertEqual(sprint['state'],'planned')
            board.start('S-1',expected=1)
            with self.assertRaises(ValueError):
                board.start('S-1',expected=1)
            with self.assertRaises(ValueError):
                board.close('S-1',expected=2)
            reviewed = board.review('S-1',expected=2,feedback='Need status next sprint',evidence=['demo:sha'])
            self.assertEqual(reviewed['accepted'],[])  # no confirmed outcomes were supplied
            closed = board.close('S-1',expected=3)
            self.assertEqual(closed['carryover'],['US-1','US-2'])
            board.retro('S-1','Add a consumer contract check',owner='D2',followup='S-2',measure='Detect incompatible status')
            reopened = AgileBoard(path)
            self.assertEqual(reopened.snapshot()['sprints'][0]['carryover'],['US-1','US-2'])
            self.assertEqual(reopened.snapshot()['improvements'][0]['state'],'proposed')
            self.assertEqual(len(reopened.snapshot()['stories']),2)

    def test_one_active_sprint_and_invalid_scope_are_rejected(self):
        with TemporaryDirectory() as tmp:
            board = AgileBoard(Path(tmp)/'p.db')
            board.add_story('US-1','Title',['AC'],priority=1)
            with self.assertRaises(ValueError):
                board.plan('bad','Goal',['missing'],decision='record',timebox_seconds=1)
            board.plan('S-1','G',['US-1'],decision='record',timebox_seconds=1)
            board.start('S-1',expected=1)
            board.plan('S-2','G',['US-1'],decision='record',timebox_seconds=1)
            with self.assertRaises(ValueError):
                board.start('S-2',expected=1)
