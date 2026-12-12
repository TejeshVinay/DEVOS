import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from textual.containers import VerticalScroll
from textual.widgets import Button, Input, Static, TextArea

from devos.controller import ControllerAPI
from devos import local_run
from devos.store import database
from devos.tui.app import DevOSApp
from devos.tui.components import AssignmentScreen, CommandScreen, Composer, HistoryScreen


class WorkspaceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / 'state.db'
        self.api = ControllerAPI(self.path)
        self.api.open_project(self.root, 'Test project')

    async def test_triage_preserves_draft_until_dispatch(self):
        app = DevOSApp(self.path)
        with patch.object(app, 'launch_assignment') as launch:
            async with app.run_test(size=(100, 40)) as pilot:
                composer = app.query_one('#prompt', Composer)
                composer.load_text('Create hello.py')
                await pilot.press('enter')
                await pilot.pause()
                self.assertEqual(composer.text, 'Create hello.py')
                self.assertTrue(app.query_one('#triage-card').has_class('visible'))
                launch.assert_not_called()
                app.query_one('#direct-build', Button).press()
                await pilot.pause(0.3)
                self.assertIsInstance(app.screen, AssignmentScreen)
                app.screen.query_one('#task-files', TextArea).load_text('hello.py')
                app.screen.query_one('#dispatch', Button).press()
                await pilot.pause()
                meta = local_run.contract(launch.call_args.args[2])
                self.assertEqual(meta['files'], ['hello.py'])
                self.assertEqual(meta['run'], self.api.run_history()[0]['id'])

    async def test_commands_typing_and_history_do_not_steal_draft(self):
        app = DevOSApp(self.path)
        async with app.run_test(size=(80, 30)) as pilot:
            prompt = app.query_one('#prompt', Composer)
            prompt.focus()
            await pilot.press('1', '2', '3', 'alt+enter', 'x')
            self.assertEqual(prompt.text, '123\nx')
            self.assertEqual(app.selected_worker, 0)
            await pilot.press('ctrl+k')
            self.assertIsInstance(app.screen, CommandScreen)
            app.screen.query_one(Input).value = 'runs'
            await pilot.press('enter')
            await pilot.pause()
            self.assertEqual(prompt.text, '123\nx')
            await pilot.press('ctrl+h')
            self.assertIsInstance(app.screen, HistoryScreen)
            await pilot.press('escape')
            self.assertEqual(prompt.text, '123\nx')
            app.query_one('#worker-1', Button).press()
            await pilot.pause()
            self.assertEqual(app.selected_worker, 1)
            self.assertFalse(app.query_one('#worker-2', Button).disabled)

    async def test_footer_tabs_add_bench_and_preserve_private_drafts(self):
        app = DevOSApp(self.path)
        async with app.run_test(size=(80, 32)) as pilot:
            composer = app.query_one('#prompt', Composer)
            app.action_select_worker(1)
            composer.load_text('D1 unfinished')
            composer.move_cursor((0, 4))
            app.action_select_worker(2)
            self.assertEqual(composer.text, '')
            composer.load_text('D2 inspection')
            app.action_select_worker(1)
            self.assertEqual(composer.text, 'D1 unfinished')
            self.assertEqual(composer.cursor_location, (0, 4))
            self.assertGreater(app.query_one('#worker-bar').region.y, composer.region.y)
            app.query_one('#add-developer', Button).press()
            await pilot.pause()
            self.assertEqual(app.api.roster_state()[-1]['name'], 'D4')
            self.assertEqual(app.api.roster_state()[-1]['state'], 'bench')
            self.assertTrue(app.query('#worker-4'))
        reopened = DevOSApp(self.path)
        async with reopened.run_test(size=(60, 26)):
            self.assertEqual(reopened.selected_worker, 1)
            self.assertEqual(reopened.query_one('#prompt', Composer).text, 'D1 unfinished')

    async def test_locked_preference_store_keeps_draft_in_memory(self):
        app = DevOSApp(self.path)
        async with app.run_test(size=(80,32)) as pilot:
            with database(self.path) as db:
                db.execute('BEGIN IMMEDIATE')
                app.query_one('#prompt',Composer).load_text('Keep this draft')
                await pilot.pause(0.1)
                self.assertEqual(app.query_one('#prompt',Composer).text,'Keep this draft')
                self.assertTrue(app.draft_persistence_error)
            app._save_tab_draft()
            self.assertFalse(app.draft_persistence_error)

    async def test_async_dispatch_never_clears_or_restores_another_tabs_draft(self):
        app = DevOSApp(self.path)
        async with app.run_test(size=(80,32)):
            composer = app.query_one('#prompt',Composer)
            app.action_select_worker(1)
            composer.load_text('Submitted D1 request')
            app.capture_dispatch_draft('task01')
            app.action_select_worker(2)
            composer.load_text('Private D2 draft')
            with database(self.path) as db:
                db.execute('BEGIN IMMEDIATE')
                app.assignment_started('task01')
            self.assertEqual(composer.text,'Private D2 draft')
            app.restore_failed_draft('task01')
            self.assertEqual(composer.text,'Private D2 draft')
            app.action_select_worker(1)
            self.assertEqual(composer.text,'Submitted D1 request')
            app.capture_dispatch_draft('task02')
            composer.load_text('Newer D1 edit')
            app.assignment_started('task02')
            self.assertEqual(composer.text,'Newer D1 edit')

    async def test_direct_build_submits_blank_allowed_files(self):
        app = DevOSApp(self.path)
        with patch.object(app, 'launch_assignment') as launch:
            async with app.run_test(size=(100, 40)) as pilot:
                app.query_one('#prompt', Composer).load_text('Create a simple to-do list')
                await pilot.press('enter')
                app.query_one('#direct-build', Button).press()
                await pilot.pause(0.3)
                self.assertEqual(app.screen.query_one('#task-files', TextArea).text, '')
                app.screen.query_one('#dispatch', Button).press()
                await pilot.pause()
                self.assertEqual(local_run.contract(launch.call_args.args[2])['files'], [])

    async def test_scroll_position_is_preserved_during_updates(self):
        app = DevOSApp(self.path)
        async with app.run_test(size=(80, 30)) as pilot:
            app.inline_notices = [f'Line {i}' for i in range(100)]
            app._render_stream()
            await pilot.pause()
            scroll = app.query_one('#stream-scroll', VerticalScroll)
            scroll.scroll_home(animate=False)
            await pilot.pause()
            app._add_notice('New activity')
            await pilot.pause()
            self.assertEqual(scroll.scroll_y, 0)
            app.query_one('#jump-latest', Button).press()
            await pilot.pause()
            self.assertEqual(scroll.scroll_y, scroll.max_scroll_y)

    def test_history_reopens_and_associates_task(self):
        run = self.api.plan_run('Create hello.py')
        contract = '---\n' + json.dumps(dict(id='task01', files=['hello.py'], depends=[], checks=[], run=run['id'])) + '\n---\nCreate greeting'
        with database(self.path) as db:
            db.executescript(local_run.SCHEMA)
            db.execute('INSERT INTO local_task(id,project,workspace,base,contract,digest,state,candidate) VALUES(?,?,?,?,?,?,?,?)',
                       ('task01', str(self.root), str(self.root), 'a'*40, contract, 'digest', 'Accepted', 'b'*40))
            db.commit()
        row = ControllerAPI(self.path).run_history()[0]
        self.assertEqual((row['number'], row['state'], row['task'], row['candidate']), (1, 'Accepted', 'task01', 'b'*40))

    async def test_pending_workflow_restored_and_context_editable(self):
        run = self.api.plan_run('Build a greeting')
        self.api.select_workflow(run['id'], 'full')
        app = DevOSApp(self.path)
        async with app.run_test(size=(60, 24)) as pilot:
            self.assertEqual(app.pending_run['id'], run['id'])
            self.assertEqual(app.query_one('#prompt', Composer).text, 'Build a greeting')
            self.assertTrue(app.query_one('#triage-card').has_class('visible'))
            app.query_one('#prompt', Composer).load_text('/context')
            await pilot.press('enter')
            await pilot.pause()
            app.screen.query_one('#context-files', TextArea).load_text('README.md\nsrc/main.py')
            app.screen.query_one('#save-context', Button).press()
            await pilot.pause()
            self.assertEqual(app.context_files, ['README.md', 'src/main.py'])
            app.query_one('#dismiss-triage', Button).press()
            await pilot.pause()
            self.assertEqual(self.api.run_history()[0]['state'], 'Deferred')
