import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from textual.widgets import Static

from devos.delivery import git, step, verify
from devos.store import database, status
from devos.tui import Dashboard


class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.path = self.directory / "state.db"

    def advance(self):
        with database(self.path, initialize=True) as db:
            return step(db, self.directory)

    async def test_reopen_conflict_publish_recovery_and_view(self):
        while self.advance() != "verify-ui":
            pass
        with database(self.path) as db:
            task = db.execute("SELECT * FROM delivery_task WHERE id='ui-v2'").fetchone()
            root = Path(db.execute("SELECT root FROM delivery_run").fetchone()[0])
            repo = root / "integration.git"
            # Simulate the crash boundary after Git publishes but before SQLite commits.
            git(repo, "update-ref", "refs/heads/main", task["candidate"], task["base"])
        self.assertEqual(self.advance(), "publish-ui")
        self.assertEqual(self.advance(), "complete")
        with database(self.path) as db:
            rows = status(db)["delivery"]
            self.assertEqual(rows[-1]["detail"], git(repo, "rev-parse", "main"))
            self.assertEqual(sum(row["state"] == "INTEGRATED" for row in rows), 2)
            self.assertEqual(json.loads(git(repo, "show", "main:issue.json")), {"summary":"Fix search"})
            self.assertTrue(any(row["task"] == "ui-v1" and row["state"] == "BLOCKED" for row in rows))
            self.assertEqual(status(db)["active"], 0)
        app = Dashboard(self.path)
        async with app.run_test():
            rendered = str(app.query_one("#stream", Static).render())
            for expected in ("BLOCKED", "INTEGRATED", task["candidate"], "diff --git"):
                self.assertIn(expected, rendered)

    def test_reject_unowned_file_and_bad_candidate(self):
        self.advance()
        with database(self.path) as db:
            root = Path(db.execute("SELECT root FROM delivery_run").fetchone()[0])
            task = db.execute("SELECT * FROM delivery_task WHERE id='ui-v1'").fetchone()
            (root / task["attempt"] / "unowned").write_text("unapproved")
            with self.assertRaisesRegex(ValueError, "scope"):
                step(db, self.directory)
            repo = root / "integration.git"
            self.assertEqual(git(repo, "rev-parse", "main"), task["base"])
            with self.assertRaisesRegex(ValueError, "contract check failed"):
                verify(repo, {"candidate":task["base"], "scope":"issue.json"})


    def test_single_developer(self):
        with database(self.path, initialize=True) as db:
            while step(db, self.directory, "single") != "complete":
                pass
            report = status(db)
            self.assertEqual(len(report["attempts"]), 1)
            self.assertEqual(report["delivery"][-1]["state"], "INTEGRATED")
            with self.assertRaisesRegex(ValueError, "different demo"):
                step(db, self.directory, "conflict")
