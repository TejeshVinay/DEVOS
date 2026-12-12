import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from textual.widgets import Button, Input

from devos import local_run, meeting, planner
from devos.controller import ControllerAPI
from devos.delivery import git
from devos.meeting_llm import HTTPAdapter, Reply, ScriptedAdapter
from devos.store import database
from devos.tui.app import DevOSApp
from devos.tui.components import Composer


def turn(stance, **fields):
    return dict(stance=stance, message="Public rationale", proposal=None,
                blocking_objections=[], resolves=[], human_question=None,
                approved_digest=None) | fields


def approve(context):
    return turn("approve", approved_digest=context["proposal_digest"])


BUNDLE = {
    "requirements": [{"description": "Print a greeting.",
                      "acceptance": ["Running the script prints Hello."]}],
    "components": [{"name": "Greeting", "description": "Create a greeting script.",
                    "files": ["hello.py"], "requirements": [1], "depends_on": [], "interfaces": []}],
    "directory_tree": ["hello.py"],
}


class MeetingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / "repo"
        git(self.root, "init", str(self.repo))
        (self.repo / "PRD.md").write_text("# Prior requirements\n", encoding="utf-8")
        git(self.repo, "add", "PRD.md")
        git(self.repo, "commit", "-m", "Baseline")
        self.path = self.root / "state.db"
        ControllerAPI(self.path).open_project(self.repo, "Meeting fixture")

    def draft(self, *responses):
        adapter = ScriptedAdapter([
            turn("propose", proposal={"scope": "greeting"}), turn("critique"), turn("critique"),
            approve, approve, approve, *responses])
        api = ControllerAPI(self.path, adapter)
        run = api.plan_run("Plan a greeting")["id"]
        api.start_meeting(run)
        api.advance_meeting(run)
        return api, run, adapter

    def test_suggested_answers_allow_custom_text_and_idempotent_replies(self):
        api = ControllerAPI(self.path, ScriptedAdapter([
            turn('ask_human',human_question={'text':'Persist issues?', 'options':['Memory only','SQLite']})]))
        run = api.plan_run('Plan persistence')['id']
        api.start_meeting(run); api.advance_meeting(run)
        state = api.meeting_state(run)
        self.assertEqual(state['state'],'AWAITING_HUMAN')
        self.assertEqual(state['question']['options'],['Memory only','SQLite'])
        question = state['question']['id']
        api.answer_meeting(run,question,'Use a local append-only file')
        api.answer_meeting(run,question,'Use a local append-only file')
        with self.assertRaises(ValueError):
            api.answer_meeting(run,question,'SQLite')
        state = api.meeting_state(run)
        self.assertEqual(len(state['decisions']),1)
        self.assertFalse(state['verified_digest'])

    async def test_suggested_answer_is_inline_without_launching_another_turn(self):
        api = ControllerAPI(self.path,ScriptedAdapter([
            turn('ask_human',human_question={'text':'Persist issues?', 'options':['Memory only','SQLite']})]))
        run = api.plan_run('Plan persistence')['id']
        api.start_meeting(run); api.advance_meeting(run)
        app = DevOSApp(self.path)
        with patch.object(app.api,'advance_meeting') as advance:
            async with app.run_test(size=(100,40)) as pilot:
                self.assertEqual(str(app.query_one('#meeting-option-1',Button).label),'SQLite')
                app.query_one('#meeting-option-1',Button).press()
                await pilot.pause(0.3)
                state = api.meeting_state(run)
                self.assertEqual(state['decisions'][0]['answer'],'SQLite')
                self.assertFalse(state['verified_digest'])
                advance.assert_not_called()

    def test_failed_verification_repairs_once_and_blocks_handoff(self):
        bad = {**BUNDLE, "components": [{**BUNDLE["components"][0], "requirements": []}]}
        api, run, adapter = self.draft(bad, bad)
        self.assertEqual(len(adapter.calls), 8)
        self.assertIn("Components must cover", adapter.calls[-1][1]["verification_feedback"])
        self.assertEqual(api.meeting_state(run)["state"], "PAUSED_INVALID_SPEC")
        api.retry_meeting(run)
        api.advance_meeting(run)
        self.assertEqual(len(adapter.calls), 8)
        with self.assertRaises(ValueError):
            api.verify_meeting(run, "unverified")
        with self.assertRaisesRegex(ValueError, "Verify"):
            api.d1_handoff(run)

    def test_reopen_verification_and_tampered_bundle_blocks_plan(self):
        api, run, adapter = self.draft(BUNDLE)
        state = api.meeting_state(run)
        reopened = ControllerAPI(self.path, ScriptedAdapter([]))
        reopened.advance_meeting(run)
        self.assertEqual(api.meeting_review(run), reopened.meeting_review(run))
        self.assertEqual(len(reopened.meeting_adapter.calls), 0)
        reopened.verify_meeting(run, state["bundle_digest"])
        first, second = api.export_meeting(run), reopened.export_meeting(run)
        for name in ("minutes.md", "verification_report.md"):
            self.assertEqual((first / name).read_bytes(), (second / name).read_bytes())
        with database(self.path) as db, db:
            row = meeting.get(db, run)
            data = json.loads(row["data"])
            data["bundle"]["documents"]["PRD.md"] += "tampered"
            meeting.save(db, run, "VERIFIED", data)
        with self.assertRaisesRegex(ValueError, "Verify"):
            reopened.task_plan(run)
        with self.assertRaisesRegex(ValueError, "Verify"):
            reopened.d1_handoff(run)

    def test_serial_planner_checks_and_next_task_follow_accepted_head(self):
        bundle = {**BUNDLE, "requirements": [*BUNDLE["requirements"], {
            "description": "Provide a runner.", "acceptance": ["Runner invokes the greeting."],
        }], "components": [*BUNDLE["components"], {
            "name": "Runner", "description": "Provide a runner for the greeting.", "files": ["runner.py"],
            "requirements": [2], "depends_on": [1], "interfaces": ["Call the greeting entry point."],
        }], "directory_tree": ["hello.py", "runner.py"]}
        api, run, _ = self.draft(bundle)
        state = api.meeting_state(run)
        api.verify_meeting(run, state["bundle_digest"])
        plan = api.task_plan(run)
        first, second = plan["tasks"]
        spec = state["bundle"]["spec"]
        self.assertEqual([first["state"], second["state"]], ["READY", "BLOCKED"])
        validations = [
            ([{**first, "depends_on": [second["task_id"]]}, second], "cycle"),
            ([first], "uncovered requirements"),
            ([{**first, "allowed_files": [".env"]}, second], "protected"),
            ([{**first, "acceptance_criteria_ids": []}, second], "acceptance"),
        ]
        for tasks, error in validations:
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                planner.validate(tasks, spec)
        api.approve_plan_check(run, first["task_id"], "AC-001",
                               ["python", "hello.py"], state["bundle_digest"])
        _, task, contract = api.d1_handoff(run)
        self.assertEqual(local_run.contract(contract)["checks"], [["python", "hello.py"]])
        assignment = self.root / "handoff.md"
        assignment.write_text(contract, encoding="utf-8")
        with database(self.path) as db:
            db.executescript(local_run.SCHEMA)
            local_run.prepare(db, self.root / "workers", self.repo, assignment)
            row = local_run.taskrow(db, task)
            with self.assertRaisesRegex(ValueError, "Finish"):
                api.d1_handoff(run)
            self.assertEqual(api.task_plan(run)["tasks"][0]["state"], "IN_PROGRESS")
            with self.assertRaisesRegex(ValueError, "undispatched"):
                api.approve_plan_check(run, first["task_id"], "AC-001",
                                       ["python", "changed.py"], state["bundle_digest"])
            (Path(row["workspace"]) / "hello.py").write_text("print('Hello')\n", encoding="utf-8")
            candidate = local_run.capture(db, row, local_run.contract(contract))
            with db:
                db.execute("UPDATE local_task SET state='Awaiting review' WHERE id=?", (task,))
            local_run.accept(db, task, candidate)
        self.assertEqual([item["state"] for item in api.task_plan(run)["tasks"]], ["COMPLETED", "READY"])
        self.assertEqual(api.run_history()[-1]["state"], "VERIFIED")
        next_contract = local_run.contract(api.d1_handoff(run)[2])
        self.assertEqual((next_contract["base"], next_contract["depends"], next_contract["files"]),
                         (candidate, [task], ["runner.py"]))
        git(self.repo, "update-ref", "refs/heads/devos-reviewed", state["bundle"]["base"], candidate)
        with self.assertRaisesRegex(ValueError, "baseline changed"):
            api.d1_handoff(run)

    async def test_full_cycle_reopens_question_and_verifies_before_d1(self):
        first = ScriptedAdapter([
            turn("propose", proposal={"scope": "one greeting script"}),
            turn("ask_human", human_question="Which language should the script use?"),
        ])
        app = DevOSApp(self.path)
        app.api.meeting_adapter = first
        async with app.run_test(size=(110, 40)) as pilot:
            app.query_one("#prompt", Composer).load_text("Create a greeting")
            await pilot.press("enter")
            run = app.pending_run["id"]
            app.query_one("#full-cycle", Button).press()
            await pilot.pause()
            await app.workers.wait_for_complete()
        api = ControllerAPI(self.path)
        saved = api.meeting_state(run)
        self.assertEqual(saved["state"], "AWAITING_HUMAN")
        self.assertEqual(saved["cursor"], 2)
        with self.assertRaisesRegex(ValueError, "Verify"):
            api.d1_handoff(run)
        incomplete = {**BUNDLE, "requirements": [{"description": "Print a greeting.", "acceptance": []}]}
        second = ScriptedAdapter([turn("critique"), approve, approve, approve, incomplete, BUNDLE])
        reopened = DevOSApp(self.path)
        reopened.api.meeting_adapter = second
        with patch.object(reopened, "launch_assignment") as launch:
            async with reopened.run_test(size=(110, 40)) as pilot:
                self.assertTrue(reopened.query_one("#meeting-answer", Button).display)
                self.assertFalse(reopened.query_one("#meeting-d1", Button).display)
                reopened.query_one("#meeting-answer", Button).press()
                await pilot.pause(0.2)
                reopened.screen.query_one("#modal-input", Input).value = "Python"
                await pilot.press("enter")
                await pilot.pause()
                await reopened.workers.wait_for_complete()
                state = api.meeting_state(run)
                self.assertEqual(state["state"], "AWAITING_VERIFICATION")
                self.assertEqual(second.calls[0][1]["seat"], "Critic")
                self.assertEqual(first.calls[1][1]["turns"], [])
                self.assertEqual(second.calls[0][1]["decisions"], [])
                self.assertEqual(second.calls[0][1]["turns"], [])
                self.assertEqual(second.calls[1][1]["decisions"][0]["answer"], "Python")
                self.assertEqual(len(second.calls[1][1]["turns"]), 3)
                self.assertIn("at least one acceptance criterion", second.calls[-1][1]["verification_feedback"])
                self.assertEqual(len(state["turns"]), 6)
                with self.assertRaisesRegex(ValueError, "before exporting"):
                    api.export_meeting(run)
                with self.assertRaisesRegex(ValueError, "no longer pending"):
                    api.answer_meeting(run, saved["question"]["id"], "Another answer")
                with self.assertRaisesRegex(ValueError, "changed"):
                    api.verify_meeting(run, "stale")
                reopened.action_reload()
                reopened.query_one("#meeting-review", Button).press()
                await pilot.pause(0.2)
                self.assertIn("-# Prior requirements", reopened.screen.content)
                reopened.screen.query_one("#verify-bundle", Button).press()
                await pilot.pause()
                self.assertEqual(api.meeting_state(run)["state"], "VERIFIED")
                export = api.export_meeting(run)
                self.assertIn("AC-001", (export / "PRD.md").read_text(encoding="utf-8"))
                self.assertIn("Python", (export / "minutes.md").read_text(encoding="utf-8"))
                launch.assert_not_called()
                reopened.query_one("#meeting-d1", Button).press()
                await pilot.pause(0.2)
                reopened.screen.query_one("#modal-input", Input).value = "BUILD"
                await pilot.press("enter")
                await pilot.pause()
                folder, task, text = launch.call_args.args
        self.assertEqual(local_run.contract(text)["files"], ["hello.py"])
        self.assertIn("AC-001", text)
        with patch.object(api, "_launch") as launch_process:
            with self.assertRaisesRegex(ValueError, "differs"):
                api.launch_assignment(folder, task, text + "\nDifferent task")
            api.launch_assignment(folder, task, text)
            spec = Path(launch_process.call_args.args[-1])
        with database(self.path) as db:
            db.executescript(local_run.SCHEMA)
            self.assertEqual(local_run.prepare(db, self.root / "workers", self.repo, spec), task)
        self.assertEqual(api.run_history()[0]["task"], task)

    def test_reserves_completion_cap_and_stops_at_limit(self):
        adapter = ScriptedAdapter([Reply(json.dumps(turn("critique")), 100, 30)])
        api = ControllerAPI(self.path, adapter)
        run = api.plan_run("Test caps")["id"]
        api.start_meeting(run)
        with patch.object(meeting, "BUDGET", 30):
            api.advance_meeting(run)
        self.assertEqual([call[2] for call in adapter.calls], [30])
        self.assertEqual(api.meeting_state(run)["state"], "PAUSED_LIMIT")
        with database(self.path) as db:
            self.assertEqual(tuple(db.execute("SELECT reserved,input_count,completion_count FROM meeting_turn").fetchone()),
                             (30, 100, 30))

    def test_recon_excludes_sensitive_and_oversized_references(self):
        (self.repo / "example.cfg").write_text("api_key=fixture-sensitive\nport=8000", encoding="utf-8")
        (self.repo / "private.key").write_text("fixture-private", encoding="utf-8")
        (self.repo / "large.txt").write_text("x" * (meeting.RECON_FILE_BYTES + 1), encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", "Add recon fixtures")
        api = ControllerAPI(self.path)
        run = api.plan_run("Plan a greeting", ("example.cfg", "private.key", "large.txt"))["id"]
        api.start_meeting(run)
        docs = api.meeting_state(run)["brief"]["documents"]
        self.assertEqual(docs["example.cfg"], "api_key= [REDACTED]\nport=8000")
        self.assertNotIn("private.key", docs)
        self.assertNotIn("large.txt", docs)

    def test_round_one_approval_is_rejected_and_cursor_stays_put(self):
        adapter = ScriptedAdapter([approve])
        api = ControllerAPI(self.path, adapter)
        run = api.plan_run("Test objections")["id"]
        api.start_meeting(run)
        api.advance_meeting(run)
        state = api.meeting_state(run)
        self.assertEqual((state["state"], state["cursor"], state["used"]), ("PAUSED_ERROR", 0, 20))

    def test_provider_completion_overrun_cannot_advance_turn(self):
        adapter = ScriptedAdapter([Reply(json.dumps(turn("critique")), 100, 31)])
        api = ControllerAPI(self.path, adapter)
        run = api.plan_run("Test provider overrun")["id"]
        api.start_meeting(run)
        with patch.object(meeting, "BUDGET", 30):
            api.advance_meeting(run)
        state = api.meeting_state(run)
        self.assertEqual((state["state"], state["cursor"], state["used"]), ("PAUSED_ERROR", 0, 31))


class HTTPMeetingTests(unittest.TestCase):
    def test_groq_defaults_and_custom_provider_credentials_are_separate(self):
        with patch("devos.meeting_llm.read_settings", return_value={}), patch.dict(
                "os.environ", {"GROQ_API_KEY": "fixture"}, clear=True):
            adapter = HTTPAdapter.from_env()
            self.assertEqual(adapter.model, "openai/gpt-oss-20b")
            self.assertEqual(adapter.temperature, 0.2)
            self.assertEqual(adapter.url, "https://api.groq.com/openai/v1/chat/completions")
        with patch.dict("os.environ", {"GROQ_API_KEY": "fixture",
                                      "DEVOS_MEETING_BASE_URL": "https://example.test/v1",
                                      "DEVOS_MEETING_MODEL": "custom"}, clear=True):
            with self.assertRaisesRegex(ValueError, "DEVOS_MEETING_API_KEY"):
                HTTPAdapter.from_env()

    def test_local_dotenv_loads_key_without_exporting_it(self):
        import os

        with TemporaryDirectory() as directory:
            config = Path(directory) / ".env"
            config.write_text('GROQ_API_KEY="fixture=key"\nGROQ_MODEL=file-model\nGROQ_TEMPERATURE=0.2\n',
                              encoding="utf-8")
            with patch("devos.meeting_llm.MEETING_ENV_FILE", config), patch.dict(
                    "os.environ", {"GROQ_MODEL": "env-model"}, clear=True):
                adapter = HTTPAdapter.from_env()
                self.assertEqual((adapter.api_key, adapter.model, adapter.temperature),
                                 ("fixture=key", "env-model", 0.2))
                self.assertNotIn("GROQ_API_KEY", os.environ)

    def test_wire_cap_uses_completion_total_including_reasoning(self):
        adapter = HTTPAdapter("https://example.test/v1", "model", "fixture", temperature=0.2)
        with patch("devos.meeting_llm.build_opener") as opener:
            response = MagicMock()
            response.read.return_value = json.dumps({
                "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 15, "completion_tokens": 32,
                          "completion_tokens_details": {"reasoning_tokens": 28}},
            }).encode()
            opener.return_value.open.return_value.__enter__.return_value = response
            result = adapter.complete("System", {"task": "Fixture"}, cap=40)
        request = opener.return_value.open.call_args.args[0]
        self.assertEqual(json.loads(request.data)["max_completion_tokens"], 40)
        self.assertEqual(json.loads(request.data)["temperature"], 0.2)
        self.assertNotIn("max_tokens", json.loads(request.data))
        self.assertEqual(result, Reply("{}", 15, 32))
