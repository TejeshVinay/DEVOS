from contextlib import closing
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from devos.journal import append, latest_seq, read_since
from devos.store import SCHEMA, database


class JournalTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "state.db"

    def test_append_read_and_cursor(self):
        with database(self.path, initialize=True) as db:
            first = append(db, actor_kind="operator", actor_id="human",
                           type="PROJECT_OPENED", payload={"folder": "C:/project"}, now=0)
            second = append(db, actor_kind="controller", actor_id="devos",
                            type="TASK_DISPATCHED", task="task01")
            db.commit()
        with database(self.path) as db:
            self.assertEqual(read_since(db, limit=1), [first])
            self.assertEqual(read_since(db, first.seq), [second])
            self.assertEqual(first.occurred, 0)
            self.assertEqual(latest_seq(db), second.seq)

    def test_v2_migration_preserves_state(self):
        from devos.delivery import SCHEMA as delivery_schema

        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript(SCHEMA + delivery_schema + "PRAGMA user_version=2;")
            db.execute("INSERT INTO delivery_run VALUES (1, 'fixture', 2)")
        with database(self.path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
            self.assertEqual(db.execute("SELECT stage FROM delivery_run").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT count(*) FROM project_setting").fetchone()[0], 0)
            self.assertEqual(latest_seq(db), 0)

    def test_unknown_actor_rejected(self):
        with database(self.path, initialize=True) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                append(db, actor_kind="model", actor_id="native", type="TEST")

    def test_sensitive_payload_keys_rejected_at_any_depth(self):
        with database(self.path, initialize=True) as db:
            for payload in ({"api_key": "fixture"}, {"records": [{"Authorization": "fixture"}]}):
                with self.assertRaises(ValueError):
                    append(db, actor_kind="operator", actor_id="human", type="TEST", payload=payload)
            self.assertEqual(latest_seq(db), 0)

    def test_each_connection_sets_busy_timeout(self):
        for initialize in (True, False):
            with database(self.path, initialize=initialize) as db:
                self.assertEqual(db.execute("PRAGMA busy_timeout").fetchone()[0], 5000)

    def test_rollback_keeps_state_and_event_together(self):
        with database(self.path, initialize=True) as db:
            db.execute("INSERT INTO project_setting VALUES ('folder', 'fixture')")
            append(db, actor_kind="operator", actor_id="human", type="PROJECT_OPENED")
            db.rollback()
            self.assertIsNone(db.execute("SELECT * FROM project_setting").fetchone())
            self.assertEqual(latest_seq(db), 0)

