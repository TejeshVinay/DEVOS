import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from textual.widgets import Button, Static

from devos import local_run
from devos import permissions
from devos.journal import read_since
from devos.store import database
from devos.tui import Dashboard


class PermissionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / "state.db"
        self.item = {"id":"req_1","sessionID":"ses_one","action":"edit","resources":["hello.py"]}
        self.pending = [self.item]
        self.replies = []
        with database(self.path,initialize=True) as db:
            db.executescript(local_run.SCHEMA + permissions.SCHEMA)
            db.execute("""INSERT INTO local_task(id,project,workspace,base,contract,digest,state,session)
                       VALUES('task01','project','workspace','base','contract','digest','Running','ses_one')""")
            db.commit()
            self.sync(db)

    def api(self,path,payload=None):
        if payload is None:
            self.assertEqual(path,"/api/session/ses_one/permission")
            return {"data":self.pending}
        self.assertEqual(path,"/api/session/ses_one/permission/req_1/reply")
        self.replies.append(payload)
        self.pending = []

    def sync(self,db,api=None):
        permissions.reconcile(db,api or self.api,"instance","ses_one","task01",["hello.py"])

    async def test_reopen_tui_and_reply_once(self):
        app = Dashboard(self.path)
        async with app.run_test() as pilot:
            self.assertTrue(app.query_one("#permission-card").display)
            await pilot.pause()
            self.assertIn("hello.py",str(app.query_one("#permission-info",Static).render()))
            app.query_one("#allow-once",Button).press()
            await pilot.pause()
        with database(self.path) as db:
            with self.assertRaisesRegex(ValueError,"already answered"):
                permissions.decide(db,("instance","ses_one","req_1"),"reject")
            decisions = [event for event in read_since(db) if event.type == "PERMISSION_DECISION_QUEUED"]
            self.assertEqual(len(decisions), 1)
            self.assertEqual(decisions[0].payload, {"request":"req_1","decision":"once"})
            self.sync(db)
            self.sync(db)
            self.assertEqual(self.replies,[{"decision":"once"}])
            self.assertEqual(permissions.visible(db,"task01")[0]["state"],"acknowledged")
            self.assertEqual(local_run.taskrow(db,"task01")["state"],"Running")

    def test_ambiguous_rejection_is_not_retried(self):
        def disconnected(path,payload=None):
            response = self.api(path,payload)
            if payload:
                raise ConnectionError("reply lost")
            return response
        with database(self.path) as db:
            permissions.decide(db,("instance","ses_one","req_1"),"reject")
            with self.assertRaises(ConnectionError):
                self.sync(db,disconnected)
            self.sync(db)
            self.assertEqual(self.replies,[{"decision":"reject"}])
            self.assertEqual(permissions.visible(db,"task01")[0]["state"],"unknown")

    def test_expiry_and_scope(self):
        with database(self.path) as db:
            self.item["resources"] = ["elsewhere"]
            with self.assertRaisesRegex(ValueError,"scope"):
                self.sync(db)
            self.pending = []
            self.sync(db)
            with self.assertRaises(ValueError):
                permissions.decide(db,("instance","ses_one","req_1"),"once")

    def test_workspace_permission_for_new_file_requires_operator_and_blocks_protected_path(self):
        self.item.update(id="req_2", resources=["nested/.env.local"])
        with database(self.path) as db:
            with self.assertRaisesRegex(ValueError, "protected"):
                permissions.reconcile(db, self.api, "instance", "ses_one", "task01", [], workspace=self.path.parent)
            self.assertEqual(len(permissions.visible(db, "task01")), 1)
            self.item.update(id="req_1", resources=["hello.py"])
            permissions.reconcile(db, self.api, "instance", "ses_one", "task01", [], workspace=self.path.parent)
            self.assertEqual(self.replies, [])
            permissions.decide(db, ("instance", "ses_one", "req_1"), "once")
            permissions.reconcile(db, self.api, "instance", "ses_one", "task01", [], workspace=self.path.parent)
            self.assertEqual(self.replies, [{"decision": "once"}])


    async def test_stop_shortcuts_from_focused_prompt(self):
        from devos.tui.components import Composer
        from devos.tui.app import ReviewInput

        app = Dashboard(self.path)
        async with app.run_test() as pilot:
            for key in ("ctrl+c","ctrl+x"):
                app.query_one("#prompt",Composer).focus()
                await pilot.press(key)
                self.assertIsInstance(app.screen,ReviewInput)
                await pilot.press("escape")

    def test_active_session_open_is_bound_to_controller_instance(self):
        import time
        from devos.controller import BlockedError, ControllerAPI
        from devos.journal import read_since

        controller = ControllerAPI(self.path)
        with database(self.path) as db, db:
            db.execute("UPDATE local_task SET workspace=?", (str(self.path.parent),))
        with self.assertRaises(BlockedError):
            controller.open_workspace("task01",session=True)
        with database(self.path) as db, db:
            db.execute("INSERT INTO local_owner VALUES ('task01','owner',?)", (time.time(),))
        controller.open_workspace("task01",session=True)
        with database(self.path) as db:
            self.assertEqual(tuple(db.execute("SELECT task,instance FROM local_view").fetchone()),
                             ("task01","owner"))
            event = read_since(db)[-1]
            self.assertEqual((event.type,event.session,event.payload),("SESSION_OPEN_REQUESTED","ses_one",{}))
