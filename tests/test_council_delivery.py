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
from unittest.mock import patch
from urllib.request import urlopen

COUNCIL = Path(__file__).resolve().parents[1] / "engineering-council-main"
sys.path.insert(0, str(COUNCIL))
from meetings.config import Settings
from meetings.meeting import run_meeting, Reporter
from meetings.models import MeetingInput
from tests.meetings.fakes import FakeLLM

from devos.council_delivery import Delivery
from devos.council_plan import CouncilController, Plan, schedule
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

    def exercise_delivery(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        state = self.prepare(proposal(port))
        identity = state["plan"]["id"]
        if not self.inp.repo_path:
            self.assertIsNone(state["plan"]["base"])
            self.assertFalse((self.controller.root / "opencode" / identity).exists())
        delivery = Delivery(self.controller, self.meeting,
                            self.controller.authorize(self.meeting, identity, dispatch=True))
        self.assertEqual(git(delivery.source, "rev-parse", "HEAD"), delivery.base)
        sessions = []

        @contextmanager
        def native(work):
            session = {}
            messages = []
            def api(path, payload=None, timeout=8):
                if path == "/api/session":
                    session.update(payload, id="ses_" + work.parent.name, outcome="succeeded")
                    sessions.append(session)
                    return {"data": session}
                if path.endswith("/prompt"):
                    messages.append({"id": str(len(messages)), "type": "assistant", "content": []})
                if path.endswith("/prompt") and "assignment" in payload["text"]:
                    task = json.loads(payload["text"].split("\n", 1)[1])["assignment"]["task"]
                    if task["id"] == "client":
                        self.assertTrue((work / "contract.txt").exists())
                        self.assertFalse((work / "api.txt").exists())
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
            try:
                result = wait("awaiting integration")
                self.assertEqual(len(result["completed"]), 4)
                delivery.update(integrate=True)
                result = wait("preview")
                self.assertEqual(len(sessions), 3)
                with urlopen(result["preview"], timeout=2) as response:
                    self.assertEqual(response.read(), b"client")
                self.assertEqual(git(delivery.source, "rev-parse", "HEAD"), delivery.base)
                self.assertEqual(result["base"], delivery.base)
            finally:
                delivery.failed.set()
                delivery.thread.join(10)
