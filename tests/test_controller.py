import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch
from uuid import uuid4

from textual.widgets import Button, Input, Static, TextArea

from devos.__main__ import doctor
from devos.store import database, start, status, transition
from devos.tui import Dashboard
from devos.tui.components import Composer


class ControllerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path.cwd() / ("test-" + uuid4().hex)
        self.root.mkdir()
        self.addCleanup(shutil.rmtree, self.root)
        self.path = self.root / "project.db"

    def command(self, *args):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "devos", "--db", str(self.path), *args],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_doctor_without_tools(self):
        with patch.dict(os.environ, {"PATH": ""}, clear=True):
            report = doctor()
        self.assertFalse(report["opencode"])
        self.assertFalse(report["live_enabled"])
        self.assertEqual(report["mode"], "offline")
        self.assertFalse(self.path.exists())

    def test_failed_event_rolls_back_reservation(self):
        with database(self.path, initialize=True) as db:
            db.execute("CREATE TRIGGER fail BEFORE INSERT ON event BEGIN SELECT RAISE(ABORT,'test'); END")
            with self.assertRaises(sqlite3.IntegrityError):
                start(db, "D1", "meeting", 60)
        with database(self.path) as db:
            self.assertEqual(status(db)["attempts"], [])

    def test_doctor_rejects_unverified_binary(self):
        binary = self.root / "executor"
        for present in (False, True):
            if present:
                binary.write_bytes(b"fixture")
            result = subprocess.run(
                [sys.executable, "-B", "-m", "devos", "doctor", "--executor-binary", str(binary)],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(result.returncode, 1)
            self.assertFalse(json.loads(result.stdout)["pin_matches"])

    def test_confirmation_survives_restart_and_replay(self):
        self.command("init")
        attempt = self.command("fake-start", "D1", "implementation")["attempt"]
        self.command("cancel", attempt)
        self.command("confirm", attempt, "--tokens", "7")
        report = self.command("confirm", attempt, "--tokens", "7")
        self.assertEqual(len(report["events"]), 3)
        self.assertEqual(report["attempts"][0]["tokens"], 7)
        with database(self.path) as db:
            with self.assertRaises(ValueError):
                transition(db, attempt, "cancel")
            with self.assertRaises(ValueError):
                transition(db, attempt, "confirm", tokens=8)

    def test_deadline_holds_slots_across_purposes(self):
        with database(self.path, initialize=True) as db:
            with patch("devos.store.time.time", return_value=100):
                first = start(db, "D1", "meeting", 10)
                start(db, "D2", "review", 60)
                start(db, "D3", "learning", 60)
            with patch("devos.store.time.time", return_value=111):
                report = status(db)
                self.assertEqual(report["active"], 3)
                self.assertEqual(report["attempts"][0]["state"], "cancelling")
                self.assertIsNone(report["attempts"][0]["tokens"])
                for identity in ("D1", "D4"):
                    with self.assertRaises(sqlite3.IntegrityError):
                        start(db, identity, "implementation", 60)
                transition(db, first, "confirm")
                start(db, "D1", "implementation", 60)

    async def test_tui_reads_cli_state_on_refresh(self):
        app = Dashboard(self.path)
        async with app.run_test(size=(100,40)) as pilot:
            await pilot.pause()
            app.screen.query_one("#folder", Input).value = str(self.root)
            app.screen.query_one("#description", TextArea).text = "Build a demo"
            app.screen.query_one(Button).press()
            await pilot.pause()
            with database(self.path) as db:
                self.assertEqual(tuple(app.saved_project(db)), (str(self.root), "Build a demo"))
            app.query_one("#prompt",Composer).value = "/refresh"
            await pilot.press("enter")
            self.assertIn("UNKNOWN", str(app.query_one("#chrome-top",Static).render()))
            self.assertFalse(app.query_one("#worker-2",Button).disabled)

    async def test_assignment_requires_explicit_start_and_valid_paths(self):
        app = Dashboard(self.path)
        with patch.object(app, "launch_assignment") as launch:
            async with app.run_test(size=(100,40)) as pilot:
                await pilot.pause()
                app.screen.query_one("#folder", Input).value = str(self.root)
                app.screen.query_one("#description", TextArea).text = "Project context"
                app.screen.query_one(Button).press()
                await pilot.pause()
                app.query_one("#prompt",Composer).value = "/new"
                await pilot.press("enter")
                await pilot.pause()
                app.screen.query_one("#task-description", TextArea).text = "Implement my task"
                app.screen.query_one("#task-files", TextArea).text = "../outside"
                await pilot.click("#dispatch")
                launch.assert_not_called()
                app.screen.query_one("#task-files", TextArea).text = "hello.py"
                await pilot.pause(0.4)
                await pilot.click("#dispatch")
                await pilot.pause()
                launch.assert_called_once()
                folder, task, text = launch.call_args.args
                self.assertEqual((folder,task), (str(self.root),"task01"))
                from devos.local_run import contract
                self.assertEqual(contract(text)["files"], ["hello.py"])
                self.assertIn("Implement my task",text)
                self.assertIn("Implement my task",text)
