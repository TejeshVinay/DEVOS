import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from textual.widgets import Static

from devos import local_run as live
from devos.delivery import git
from devos.store import database
from devos.tui import Dashboard


class LocalTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.path = self.directory / "state.db"
        self.project = self.directory / "fixture"
        git(self.directory,"init",str(self.project))
        git(self.project,"commit","--allow-empty","-m","seed")
        self.file = self.directory / "task01.md"
        self.meta = {"id":"task01","files":["new.txt"],"depends":[],"checks":[]}
        self.file.write_text("---\n" + json.dumps(self.meta) + "\n---\nCreate new.txt",encoding="utf-8")

    def prepare(self, db):
        db.executescript(live.SCHEMA)
        live.prepare(db,self.directory / "workers", self.project,self.file)
        return live.taskrow(db,"task01")

    def test_scope_and_identity(self):
        with database(self.path,initialize=True) as db:
            row = self.prepare(db)
            live.activity(db,"task01",{"type":"step_start","sessionID":"ses_test"})
            with self.assertRaisesRegex(ValueError,"session changed"):
                live.activity(db,"task01",{"type":"step_start","sessionID":"ses_other"})
            (Path(row["workspace"]) / "unexpected.txt").write_text("outside scope")
            with self.assertRaisesRegex(ValueError,"out-of-scope"):
                live.capture(db,row,self.meta)
            self.assertIn("unexpected.txt",live.taskrow(db,"task01")["patch"])
            with self.assertRaisesRegex(ValueError,"Approval"):
                live.accept(db,"task01",live.taskrow(db,"task01")["candidate"])

    async def test_exact_acceptance_from_dashboard(self):
        with database(self.path,initialize=True) as db:
            row = self.prepare(db)
            (Path(row["workspace"]) / "new.txt").write_text("hello")
            sha = live.capture(db,row,self.meta)
            db.execute("UPDATE local_task SET state='Awaiting review',session='ses_test'")
            db.commit()
            with self.assertRaisesRegex(ValueError,"Approval"):
                live.accept(db,"task01",row["base"])
        app = Dashboard(self.path)
        async with app.run_test() as pilot:
            self.assertIn(sha[:7],str(app.query_one("#review-info",Static).render()))
            from textual.widgets import Button, Input
            self.assertFalse(app.query_one('#open-session', Button).disabled)
            app.query_one("#btn-accept",Button).press()
            await pilot.pause(0.2)
            app.screen.query_one("#modal-input", Input).value = "ACCEPT"
            await pilot.press("enter")
            await pilot.pause()
            await app.workers.wait_for_complete()
        with database(self.path) as db:
            self.assertEqual(live.taskrow(db,"task01")["state"],"Accepted")
            self.assertEqual(git(self.project,"rev-parse","devos-reviewed"),sha)
            self.assertEqual(git(self.project,"rev-parse","HEAD"),row["base"])

    def test_missing_dependency_and_untrusted_paths(self):
        self.meta["depends"] = ["task00"]
        self.file.write_text("---\n" + json.dumps(self.meta) + "\n---\nBuild", encoding="utf-8")
        with database(self.path,initialize=True) as db:
            with self.assertRaisesRegex(ValueError,"Unknown local task"):
                self.prepare(db)
            self.assertFalse(db.execute("SELECT id FROM local_task").fetchone())
        for name in ("../outside", "C:/temp/x", ".git/config", ".opencode/agent.md"):
            self.meta["files"] = [name]
            with self.assertRaisesRegex(ValueError,"path"):
                live.contract("---\n" + json.dumps(self.meta) + "\n---\nBuild")


    def test_start_from_plain_folder(self):
        project = self.directory / "plain"
        project.mkdir()
        (project / "notes.txt").write_text("keep private")
        with database(self.path, initialize=True) as db:
            db.executescript(live.SCHEMA)
            live.prepare(db, self.directory / "workers", project, self.file)
            row = live.taskrow(db, "task01")
            self.assertEqual(row["base"], git(project,"rev-parse","HEAD"))
            self.assertFalse((Path(row["workspace"]) / "notes.txt").exists())
            self.assertEqual(git(project,"ls-tree","--name-only","HEAD"), "")

    def test_initial_baseline_preserves_index_and_nested_repo(self):
        project = self.directory / "empty"
        project.mkdir()
        git(project,"init")
        (project / "notes.txt").write_text("existing")
        git(project,"add","notes.txt")
        live.ensure_project_base(project)
        self.assertEqual(git(project,"diff","--cached","--name-only"),"notes.txt")
        nested = project / "child"
        nested.mkdir()
        with self.assertRaisesRegex(ValueError,"project root"):
            live.ensure_project_base(nested)
        self.assertFalse((nested / ".git").exists())

    def test_recovers_publication_after_sqlite_failure(self):
        from unittest.mock import patch
        from devos.controller import ControllerAPI
        from devos.journal import read_since

        with database(self.path, initialize=True) as db:
            row = self.prepare(db)
            (Path(row["workspace"]) / "new.txt").write_text("hello")
            candidate = live.capture(db,row,self.meta)
            db.execute("UPDATE local_task SET state='Awaiting review'")
            db.commit()
            with patch("devos.local_run.finish_acceptance",side_effect=RuntimeError("interrupted")):
                with self.assertRaisesRegex(RuntimeError,"interrupted"):
                    live.accept(db,"task01",candidate)
            self.assertEqual(live.taskrow(db,"task01")["state"],"Awaiting review")
            self.assertEqual(git(self.project,"rev-parse","devos-reviewed"),candidate)
        api = ControllerAPI(self.path)
        self.assertEqual(api.dashboard_state()[0]["local_tasks"][0]["state"],"Accepted")
        api.dashboard_state()
        with database(self.path) as db:
            events = [event for event in read_since(db) if event.type == "INTEGRATION_PUBLISHED"]
            self.assertEqual([event.payload for event in events],[{"candidate":candidate}])

    def test_prompt_routes_and_rejects_a_moved_base(self):
        from devos.controller import ControllerAPI

        (self.project / "hello.py").write_text("print('helo')")
        (self.project / "PRD.md").write_text("# Requirements")
        git(self.project,"add","hello.py","PRD.md")
        git(self.project,"commit","-m","Add fixture")
        api = ControllerAPI(self.path)
        api.open_project(self.project,"Fixture")
        planning = api.plan_run("Add an authentication feature in hello.py")
        self.assertEqual(planning["route"],"needs-planning")
        run = api.plan_run("Fix spelling in hello.py")
        self.assertEqual((run["route"],run["files"],run["artifacts"]),
                         ("scoped-build",["hello.py"],["PRD.md"]))
        spec = self.directory / "planned.md"
        import json
        meta = {"id":"task01","files":run["files"],"depends":[],"checks":[],
                "run":run["id"],"base":run["base"]}
        spec.write_text("---\n" + json.dumps(meta) + "\n---\nFix spelling.",encoding="utf8")
        git(self.project,"commit","--allow-empty","-m","Move base")
        with database(self.path) as db:
            with self.assertRaisesRegex(ValueError,"baseline changed"):
                live.prepare(db,self.directory / "work",self.project,spec)
        self.assertTrue(any(event.type == "RUN_ROUTED" for event in api.stream()))

    def test_protected_paths_do_not_lose_their_leading_dot(self):
        for path in (".env", "nested/.env.dev", ".git/config", ".devos/state.db",
                     "src/../hello.py", "C:/outside.py", "src/**"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                live.validate_path(path)
        self.assertEqual(live.validate_path(".gitignore"),".gitignore")

    async def test_confirmed_workspace_task_captures_new_files_and_blocks_protected_paths(self):
        from unittest.mock import patch
        from devos.controller import ControllerAPI
        api = ControllerAPI(self.path)
        api.open_project(self.project, "Fixture")
        run = api.plan_run("Create a simple to-do list")
        self.meta.update(files=[], run=run["id"], base=run["base"])
        text = "---\n" + json.dumps(self.meta) + "\n---\nCreate the app."
        with patch.object(api, "_launch") as launch:
            api.launch_assignment(str(self.project), "task01", text)
            spec = Path(launch.call_args.args[-1])
        with database(self.path) as db:
            db.executescript(live.SCHEMA)
            live.prepare(db, self.directory / "workers", self.project, spec)
            row = live.taskrow(db, "task01")
            self.assertTrue(live.interactive_task(db, "task01"))
            work = Path(row["workspace"])
            (work / "Todo list.html").write_text("<h1>Todo</h1>")
            (work / ".ENV.local").write_text("protected fixture")
            with self.assertRaisesRegex(ValueError, "protected"):
                live.capture(db, row, self.meta)
            self.assertIsNone(live.taskrow(db, "task01")["candidate"])
            (work / ".ENV.local").unlink()
            candidate = live.capture(db, row, self.meta)
            self.assertEqual(git(work, "show", candidate + ":Todo list.html"), "<h1>Todo</h1>")
            self.assertEqual(live.snapshot(db)[0][0]["scope"], "Scope: project workspace (protected paths excluded)")
            self.assertEqual(git(self.project, "branch", "--list", "devos-reviewed"), "")
            db.execute("UPDATE local_task SET state='Awaiting review', session='ses_test'")
            db.commit()
        app = Dashboard(self.path)
        async with app.run_test(size=(110, 40)):
            label = "Scope: project workspace (protected paths excluded)"
            self.assertIn(label, str(app.query_one("#stream", Static).render()))
            self.assertIn(label, str(app.query_one("#review-info", Static).render()))
            self.assertTrue(app.query_one("#open-session").disabled)

    def test_workspace_scope_rejects_link_to_outside(self):
        outside = self.directory / "outside.txt"
        outside.write_text("fixture")
        link = self.project / "outside-link"
        try:
            link.symlink_to(outside)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            import subprocess
            subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(link), str(self.directory)],
                           check=True, capture_output=True)
            link /= outside.name
        with self.assertRaisesRegex(ValueError, "outside checkout"):
            live.FileScope(root=self.project).check(link.relative_to(self.project).as_posix())
