import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from devos.controller import ControllerAPI
from devos import local_run, store


class ProgressTests(unittest.TestCase):
    def test_awaiting_review_does_not_count_as_accepted_across_runs(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / 'state.db'
            api = ControllerAPI(path)
            api.open_project(root, 'fixture')
            old, new = [api.plan_run(text)['id'] for text in ('First', 'Second')]
            with store.database(path) as db, db:
                db.executescript(local_run.SCHEMA)
                for n, run, state in [(1, old, 'Accepted'), (2, new, 'Awaiting review')]:
                    task = f'task{n}'
                    meta = dict(id=task, files=[], depends=[], checks=[], run=run)
                    db.execute('INSERT INTO local_task(id, project, workspace, base, contract, digest, state, candidate) VALUES(?,?,?,?,?,?,?,?)',
                               (task, str(root), tmp, 'a'*40, '---\n'+json.dumps(meta)+'\n---\nWork', 'digest', state, str(n)*40))
            for controller in (api, ControllerAPI(path)):
                result = controller.progress(new)
                self.assertEqual((result['accepted'], result['scope']), (0, 1))
                self.assertEqual(result['candidates'], {'task2': '2'*40})
                self.assertEqual(controller.progress(old)['accepted'], 1)

    def test_no_plan_means_unknown_scope(self):
        with TemporaryDirectory() as tmp:
            api = ControllerAPI(Path(tmp)/'state.db')
            api.open_project(Path(tmp), 'fixture')
            run = api.plan_run('Plan something')['id']
            self.assertIsNone(api.progress(run)['scope'])
            with self.assertRaises(ValueError):
                api.progress('missing')

    def test_submission_is_not_rendered_as_publication_success(self):
        from types import SimpleNamespace
        from devos.tui.app import DevOSApp
        app = DevOSApp(Path('unused-test-state.db'))
        label = app._format_event(SimpleNamespace(type='CANDIDATE_SUBMITTED',payload={'candidate':'a'*40}))
        self.assertNotIn('✓',label)
        self.assertIn('Candidate Submitted',label)
