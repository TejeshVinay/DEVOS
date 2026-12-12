from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from devos.controller import ControllerAPI


class RosterControllerTests(unittest.TestCase):
    def test_roster_mutations_and_preferences_survive_reopen(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'project.sqlite'
            api = ControllerAPI(path)
            api.open_project(Path(tmp), 'fixture')
            self.assertEqual([x['name'] for x in api.roster_state()], ['D1','D2','D3'])
            extra = api.add_developer('D4')
            self.assertEqual(extra['state'], 'bench')
            api.save_terminal_state('D4', 'draft\nwith text', (1, 3))
            new = ControllerAPI(path)
            self.assertEqual(new.terminal_state()['selected'], 'D4')
            self.assertEqual(new.terminal_state()['drafts']['D4']['text'], 'draft\nwith text')
            self.assertEqual(new.roster_state()[-1]['id'], extra['id'])
            self.assertEqual(new.set_developer_available('D4', True)['state'], 'active')
            self.assertEqual(new.set_developer_available('D4', False)['state'], 'drained')

    def test_invalid_selected_identity_never_writes_preference(self):
        with TemporaryDirectory() as tmp:
            api = ControllerAPI(Path(tmp)/'state.sqlite')
            api.open_project(Path(tmp), 'fixture')
            with self.assertRaises(ValueError):
                api.save_terminal_state('not-a-developer', 'draft', (0,0))

    def test_sprint_requires_actual_approved_meeting(self):
        with TemporaryDirectory() as tmp:
            api = ControllerAPI(Path(tmp)/'state.sqlite')
            api.open_project(Path(tmp),'fixture')
            self.assertEqual(api.agile_state()['sprints'],[])
            api.add_story('US-1','Goal',['Works'],priority=1)
            with self.assertRaises(ValueError):
                api.plan_sprint('S-1','Goal',['US-1'],run='invented',timebox_seconds=3600)

    def test_private_terminal_drafts_are_not_in_snapshot_exports(self):
        with TemporaryDirectory() as tmp:
            api = ControllerAPI(Path(tmp)/'state.sqlite')
            api.open_project(Path(tmp),'fixture')
            api.save_terminal_state('D1','PRIVATE DRAFT CONTENT',(0,0))
            self.assertNotIn('terminal_state',api.snapshot_dict()['settings'])
            self.assertNotIn('PRIVATE DRAFT CONTENT',str(api.snapshot_dict()))

    def test_memory_export_requires_a_project_without_poisoning_database(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'state.sqlite'
            api = ControllerAPI(path)
            with self.assertRaises(ValueError):
                api.export_project_memory()
            self.assertFalse(path.exists())
            api.open_project(Path(tmp),'fixture')
            self.assertTrue(api.export_project_memory().exists())
