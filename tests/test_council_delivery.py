"""Offline Council → controller → Git → HTTP preview. No model requests."""
import asyncio
from contextlib import contextmanager
import json
from pathlib import Path
import socket
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from urllib.request import urlopen

COUNCIL = Path(__file__).resolve().parents[1] / "engineering-council-main"
sys.path.insert(0, str(COUNCIL))
from meetings.config import Settings
from meetings.meeting import run_meeting, Reporter
from meetings.models import MeetingInput
from tests.meetings.fakes import FakeLLM

from devos.council_delivery import Delivery, Worker
from devos.council_plan import CouncilController, Plan, Service, requirement_details, schedule
from devos import council_ship
from devos.delivery import git


def proposal(port=8023):
    tasks = []
    for key, domain, files, deps, refs in [
        ("contract", "Backend", ["contract.txt"], [], ["FR-001"]),
        ("endpoint", "Backend", ["api.txt"], [], ["NFR-001"]),
        ("client", "Frontend", ["index.html"], ["contract"], ["FR-002"]),
        ("connect", "Frontend", ["client.txt"], ["endpoint"], ["FR-001"]),
    ]:
        tasks.append(dict(id=key, domain=domain, files=files, depends=deps, requirements=refs,
                          description=key, deliverable=files[0],
                          checks=[[sys.executable, "-c", f"open('{files[0]}').read()"]]))
    return Plan(tasks=tasks, port=port, preview=[sys.executable, "-m", "http.server", str(port),
                                                "--bind", "127.0.0.1"],
                regression=[[sys.executable, "-c", "open('client.txt');open('api.txt');open('index.html')"]])


class WorkerPermissionTests(unittest.TestCase):
    def test_automatic_edits_are_scoped_to_the_current_task(self):
        worker = Worker.__new__(Worker)
        worker.delivery = Mock()
        worker.work = Path.cwd()
        worker.sid = "ses_worker"
        worker.domain = "test"
        worker.active = "task"
        worker.path = "/api/session/ses_worker"
        worker.granted = {}
        worker.update = Mock()
        request = {"id": "per_1", "sessionID": worker.sid, "action": "edit", "resources": ["src/app.ts"]}
        worker.api = Mock(return_value={"data": [request]})
        worker.observe(["src/app.ts"])
        worker.observe(["src/app.ts"])
        replies = [call.args for call in worker.api.call_args_list if call.args[0].endswith("/reply")]
        self.assertEqual(replies, [(worker.path + "/permission/per_1/reply", {"decision": "once"})])
        worker.api.reset_mock()
        for changes in ({"resources": ["src/app.ts", "src/other.ts"]}, {"action": "shell"},
                        {"sessionID": "ses_other"}, {"resources": [".env"]}):
            worker.api.return_value = {"data": [dict(request, id="per_2", **changes)]}
            with self.assertRaises(ValueError):
                worker.observe(["src/app.ts"])
        self.assertFalse(any(call.args[0].endswith("/reply") for call in worker.api.call_args_list))


class TaskReviewTests(unittest.TestCase):
    def test_requirement_scenarios_stay_with_their_in_scope_requirement(self):
        prd = r"""| FR-001 | Listing | Filter by all\|active |
| NFR-001 | Latency | Under 20 ms |
### Deferred
| FR-002 | Export | Later |
## 6. Acceptance Criteria
### FR-001 - Listing
- **AC-001**
  - **Then** Active items appear.
- **AC-002**
  - **Then** Completed items are hidden.
### NFR-001 - Latency
_No acceptance criteria recorded._
## 7. Risks
"""
        details = requirement_details(prd)
        self.assertEqual(set(details), {"FR-001", "NFR-001"})
        self.assertEqual(details["FR-001"]["description"], "Filter by all|active")
        self.assertIn("AC-002", details["FR-001"]["criteria"])
        self.assertNotIn("Latency", details["FR-001"]["criteria"])
        self.assertEqual(details["NFR-001"]["criteria"], "")

    def test_review_flags_file_only_outcomes_and_static_checks(self):
        task = proposal().tasks[0]
        task.checks = [["npm", "run", "typecheck"]]
        self.assertEqual(len(task.review_notes()), 2)
        task.deliverable = "Reject an empty title with HTTP 422."
        task.checks.append(["npm", "test"])
        self.assertEqual(task.review_notes(), [])


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        log = patch("meetings.meeting.runlog.ensure")
        log.start()
        self.addCleanup(log.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.repo = root / "repo"
        self.repo.mkdir()
        git(self.repo, "init")
        git(self.repo, "commit", "--allow-empty", "-m", "base")
        self.controller = CouncilController(root / "state")
        self.llm = FakeLLM(team_size=3)
        self.settings = Settings(model="fake", conversation_max_turns=9)
        self.inp = MeetingInput(project_name="Todo", problem="Task list", team_size=3,
                                output_dir=str(root / "meetings"), repo_path=str(self.repo))

    def meet(self, resume=False):
        result = asyncio.run(run_meeting(self.inp, self.settings, self.llm, Reporter(out=lambda _: None),
                                         interactive=False, resume=resume))
        self.assertTrue(result.report.passed)
        self.meeting = result.out_dir
        return self.controller.read(self.meeting)

    def prepare(self, plan):
        state = self.meet()
        for name, version in state["versions"].items():
            self.controller.approve(self.meeting, name, version)
        self.llm.overrides[Plan] = lambda prompt, stage: plan
        asyncio.run(self.controller.propose(self.meeting, self.llm, "", 0))
        identity = self.controller.read(self.meeting)["plan"]["id"]
        return self.controller.authorize(self.meeting, identity)

    def test_agent_runtime_and_ship_gate(self):
        self.inp = self.inp.model_copy(update={"engine": "agent"})
        state = self.meet()
        self.assertEqual(state["engine"], "agent")
        with self.assertRaisesRegex(ValueError, "Approve all"):
            self.controller.start_agent(self.meeting)
        for name, version in state["versions"].items():
            self.controller.approve(self.meeting, name, version)
        with self.assertRaisesRegex(ValueError, "Agent Runtime"):
            asyncio.run(self.controller.propose(self.meeting, self.llm, "", 0))
        self.controller.start_agent(self.meeting)
        commit = git(self.repo, "rev-parse", "HEAD")
        branch = git(self.repo, "branch", "--show-current")
        self.controller.finish_agent(self.meeting, self.repo, branch, True)
        with self.assertRaisesRegex(ValueError, "Approve this commit"):
            council_ship.publish(self.controller, self.meeting, commit, "https://example.org/project", "main")
        next_run = council_ship.followup(self.controller, self.meeting, commit, "Improve search")
        self.assertEqual(next_run["engine"], "agent")
        self.assertEqual(git(next_run["repo"], "rev-parse", "HEAD"), commit)
        self.assertIn("Improve search", next_run["brief"])
        council_ship.accept(self.controller, self.meeting, commit)
        accepted = self.controller.read(self.meeting)["acceptance"]
        target = self.repo.parent / "target"
        target.mkdir()
        git(target, "init", "--bare")
        with patch("devos.council_ship.destination", return_value=str(target)):
            council_ship.publish(self.controller, self.meeting, commit, "https://example.org/project", accepted["branch"])
        self.assertEqual(git(target, "rev-parse", "refs/heads/" + accepted["branch"]), commit)

    def test_project_folder_initialization(self):
        folder = self.repo.parent / "new-project"
        folder.mkdir()
        (folder / "readme.txt").write_text("Project", encoding="utf8")
        self.controller.prepare_project(str(folder))
        self.assertEqual(git(folder, "show", "HEAD:readme.txt"), "Project")
        initial = git(folder, "rev-parse", "HEAD")
        self.controller.prepare_project(str(folder))
        self.assertEqual(git(folder, "rev-parse", "HEAD"), initial)

    def test_checkpoint_and_version_gate(self):
        self.llm.fail_once.add("spec_technical")
        with self.assertRaisesRegex(Exception, "spec_technical"):
            self.meet()
        state = self.meet(resume=True)
        self.assertEqual(self.llm.calls["spec_product"], 1)
        with self.assertRaisesRegex(ValueError, "Approve all"):
            asyncio.run(self.controller.propose(self.meeting, self.llm, "", 0))
        for name, version in state["versions"].items():
            self.controller.approve(self.meeting, name, version)
        self.llm.overrides[Plan] = lambda prompt, stage: proposal()
        asyncio.run(self.controller.propose(self.meeting, self.llm, "", 0))
        identity = self.controller.read(self.meeting)["plan"]["id"]
        self.controller.authorize(self.meeting, identity)
        self.controller = CouncilController(self.controller.root)
        self.assertTrue(self.controller.read(self.meeting)["plan"]["approved"])
        (self.meeting / "Design.md").write_text("Revision", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "Document changed"):
            self.controller.approve(self.meeting, "Design.md", state["versions"]["Design.md"])
        changed = self.controller.read(self.meeting)
        self.assertTrue(changed["plan"]["stale"])
        self.assertEqual(len(changed["approved"]), 2)
        with self.assertRaisesRegex(ValueError, "review"):
            self.controller.authorize(self.meeting, identity, dispatch=True)

    def test_dependencies(self):
        plan = proposal()
        self.assertEqual(schedule(plan, {}, {})["Frontend"]["waiting"], ["contract"])
        slots = schedule(plan, {"contract": "sha"}, {})
        self.assertEqual([s["task"] for s in slots.values()], ["endpoint", "client"])
        slots = schedule(plan, {"contract": "sha", "client": "sha"}, {"endpoint"})
        self.assertEqual(slots["Frontend"]["waiting"], ["endpoint"])
        plan.tasks[0].depends = ["missing"]
        with self.assertRaisesRegex(ValueError, "Unknown"):
            plan.graph()
        plan.tasks[0].depends = ["connect"]
        with self.assertRaisesRegex(ValueError, "cycle"):
            plan.graph()
        plan.tasks[0].depends = []
        plan.tasks[2].files = ["CONTRACT.txt"]
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            plan.graph()

    def test_delivery(self):
        self.exercise_delivery()

    def test_new_project_delivery(self):
        self.inp = self.inp.model_copy(update={"repo_path": None})
        self.exercise_delivery()

    def test_restart_after_gateway_interruption(self):
        self.exercise_delivery(interrupt=True)

    def exercise_delivery(self, interrupt=False):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        plan = proposal(port)
        if interrupt:
            with socket.socket() as other:
                other.bind(("127.0.0.1", 0))
                service_port = other.getsockname()[1]
            plan.services = [Service(name="Backend", port=service_port,
                                     command=[sys.executable, "-m", "http.server", str(service_port), "--bind", "127.0.0.1"])]
        state = self.prepare(plan)
        identity = state["plan"]["id"]
        if not self.inp.repo_path:
            self.assertIsNone(state["plan"]["base"])
            self.assertFalse((self.controller.root / "opencode" / identity).exists())
        delivery = Delivery(self.controller, self.meeting,
                            self.controller.authorize(self.meeting, identity, dispatch=True))
        self.assertEqual(git(delivery.source, "rev-parse", "HEAD"), delivery.base)
        sessions = []
        stopped = False

        @contextmanager
        def native(work):
            session = {}
            messages = []
            def api(path, payload=None, timeout=8):
                nonlocal stopped
                if path == "/api/session":
                    session.update(payload, id="ses_" + work.parent.name, outcome="succeeded")
                    sessions.append(session)
                    return {"data": session}
                if path.endswith("/prompt"):
                    messages.append({"id": str(len(messages)), "type": "assistant", "content": [],
                                     "model": session["model"], "tokens": {"input": 8, "output": 2,
                                     "cache": {"read": 4}, "reasoning": 1}, "cost": 0.01})
                if path.endswith("/prompt") and "assignment" in payload["text"]:
                    context = json.loads(payload["text"].split("\n", 1)[1])
                    self.assertNotIn("approved", context)
                    for file in context["documents"]:
                        self.assertEqual((work / file).read_bytes(), (self.meeting / Path(file).name).read_bytes())
                    assignment = context["assignment"]
                    task = assignment["task"]
                    stored = json.loads((work.parent / (task["id"] + ".json")).read_text("utf8"))
                    self.assertEqual(stored, assignment)
                    self.assertEqual(set(stored["requirements"]), set(task["requirements"]))
                    for details in stored["requirements"].values():
                        self.assertTrue(details["description"])
                    if task["id"] == "client":
                        self.assertTrue((work / "contract.txt").exists())
                        self.assertFalse((work / "api.txt").exists())
                    if interrupt and task["id"] == "connect" and not stopped:
                        stopped = True
                        raise ValueError("Simulated interruption before first edit")
                    if task["id"] == "connect":
                        self.assertTrue((work / "api.txt").exists())
                    (work / task["files"][0]).write_text(task["id"], encoding="utf8")
                if path.endswith("/message"):
                    return {"data": messages}
                if path.endswith("/permission"):
                    return {"data": []}
                return {"data": session}
            yield api, None

        def wait(status):
            for _ in range(200):
                execution = self.controller.read(self.meeting)["execution"]
                if execution["status"] == status:
                    return execution
                if execution["status"] == "blocked":
                    self.fail(execution["error"])
                time.sleep(.1)
            self.fail("Timed out waiting for " + status)

        with patch("devos.council_delivery.server", native):
            delivery.thread.start()
            if interrupt:
                delivery.thread.join(20)
                self.assertFalse(delivery.thread.is_alive())
                with self.controller.transaction(self.meeting, "simulate gateway restart") as current:
                    execution = current["execution"]
                    self.assertEqual(execution["error"], "Simulated interruption before first edit")
                    self.assertEqual(len(execution["completed"]), 3)
                    execution.update(status="running", error=None)
                state = self.controller.authorize(self.meeting, identity, recover=True)
                delivery = Delivery(self.controller, self.meeting, state)
                delivery.thread.start()
            try:
                result = wait("awaiting integration")
                self.assertEqual(len(result["completed"]), 4)
                delivery.update(integrate=True)
                result = wait("preview")
                self.assertEqual(len(sessions), 5 if interrupt else 3)
                with urlopen(result["preview"], timeout=2) as response:
                    self.assertEqual(response.read(), b"client")
                self.assertEqual(git(delivery.source, "rev-parse", "HEAD"), delivery.base)
                self.assertEqual(result["base"], delivery.base)
                self.assertEqual(len(result["links"]), 2 if interrupt else 1)
                self.assertFalse(any(rule["action"] == "edit" for rule in sessions[-1]["permissions"]))
            finally:
                delivery.failed.set()
                delivery.thread.join(10)
            self.assertEqual(self.controller.read(self.meeting)["execution"]["status"], "verified")
            if interrupt:
                retry = Delivery(self.controller, self.meeting,
                                 self.controller.authorize(self.meeting, identity, recover=True))
                with patch("devos.council_delivery.run_services", side_effect=OSError("Port busy")):
                    retry.run()
                failed = self.controller.read(self.meeting)["execution"]
                self.assertEqual(failed["verified"], result["verified"])
                self.assertEqual(failed["status"], "verified")
                self.assertEqual(failed["previewError"], "Port busy")
                restored = Delivery(self.controller, self.meeting,
                                    self.controller.authorize(self.meeting, identity, recover=True))
                restored.thread.start()
                try:
                    self.assertEqual(wait("preview")["verified"], result["verified"])
                    self.assertEqual(len(sessions), 5)
                finally:
                    restored.failed.set()
                    restored.thread.join(10)
