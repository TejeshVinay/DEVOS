"""Local Council-only endpoints, behind the launch cookie and same-origin middleware."""
import asyncio
import subprocess

from contextlib import asynccontextmanager
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .council_delivery import Delivery
from .council_plan import Plan, requirement_details, schedule
from .opencode_planner import OpenCodePlanner, available_models
from .local_run import MODEL


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run: str
    identity: str = ""
    document: str = ""
    feedback: str = Field(default="", max_length=4000)
    model: str = MODEL
    revision: int = 0
    domain: str = ""
    task: str = ""


def register(app, settings):
    controller = settings.handoff
    delivery = None
    planning = asyncio.Lock()
    router = APIRouter()

    def start_delivery(meeting, identity, *, recover=False):
        nonlocal delivery
        if delivery and delivery.thread.is_alive():
            raise ValueError("Another delivery is active")
        state = controller.authorize(meeting, identity, dispatch=not recover, recover=recover)
        delivery = Delivery(controller, meeting, state)
        delivery.thread.start()

    def current(request):
        run = request.app.state.hub.get(settings.workspace_id)
        if run.state == "awaiting_artifact_review":
            return run, run.meeting_dir
        return run, controller.latest() if run.state == "idle" else None

    def snapshot(request):
        run, meeting = current(request)
        if not meeting:
            return {"status": run.state}
        state = controller.read(meeting)
        state["status"] = "review"
        state["planning"] = planning.locked()
        execution = state["execution"]
        if state["plan"]:
            plan = Plan.model_validate(state["plan"]["work"])
            state["reviewNotes"] = {task.id: task.review_notes() for task in plan.tasks}
            if not state["plan"]["stale"]:
                state["requirements"] = requirement_details(state["documents"]["PRD.md"])
        if execution:
            if (not delivery or delivery.meeting != meeting) and execution["status"] != "blocked":
                execution.update(status="interrupted", preview=None)
                for worker in execution["workers"].values():
                    worker["permissions"] = []
                    if worker["status"] == "running":
                        worker["status"] = "interrupted"
            if state["plan"]["stale"]:
                execution["preview"] = None
            running = {worker.get("task") for worker in execution["workers"].values()
                       if worker.get("status") == "running"}
            execution["queue"] = schedule(plan, execution["completed"], running)
            execution["recoverable"] = (
                execution["status"] == "interrupted" and "Integration" not in execution["workers"]
                and bool(execution["workers"]) and not state["plan"]["stale"]
            )
        return state

    @router.get("/devos/meeting")
    async def saved_meeting(request: Request):
        run, meeting = current(request)
        review = run.p.previous_review
        if not meeting or run.p.phase != "kickoff" or not review:
            return None
        state = controller.read(meeting)
        artifacts = {a["filename"]: a.get("markdownContent") for a in review["artifacts"]}
        if any(artifacts.get(name) != text for name, text in state["documents"].items()):
            return None
        return {"agents": review["agents"], "messages": review["messages"], "meets": review["meets"]}

    @router.get("/devos/plan")
    async def read(request: Request):
        try:
            return snapshot(request)
        except (ValueError, OSError) as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.get("/devos/models")
    async def models():
        try:
            return await asyncio.to_thread(available_models)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            raise HTTPException(503, "Could not list OpenCode models") from exc

    @router.post("/devos/plan/{action}")
    async def change(request: Request, action: str, body: Action):
        nonlocal delivery
        run, meeting = current(request)
        try:
            if not meeting or controller.read(meeting)["run"] != body.run:
                raise ValueError("Meeting changed")
            if action == "approve-document":
                controller.approve(meeting, body.document, body.identity)
            elif action == "propose":
                if planning.locked():
                    raise ValueError("A proposal is already running")
                async with planning:
                    try:
                        if body.model != MODEL and body.model not in await models():
                            raise ValueError("Select an available OpenCode model")
                        await controller.propose(meeting, OpenCodePlanner(body.model), body.feedback, body.revision)
                    except (ValueError, OSError) as exc:
                        with controller.transaction(meeting, "planning failed") as state:
                            if state["revision"] == body.revision:
                                state["planningError"] = str(exc)
                                state["planningModel"] = body.model
                        raise
            elif action == "approve-plan":
                controller.authorize(meeting, body.identity)
            elif action in ("dispatch", "recover"):
                start_delivery(meeting, body.identity, recover=action == "recover")
            elif (not delivery or delivery.meeting != meeting or not delivery.thread.is_alive()
                  or delivery.item["id"] != body.identity):
                raise ValueError("No matching active run")
            elif action == "stop":
                delivery.failed.set()
            elif action == "integrate":
                if controller.read(meeting)["execution"]["status"] != "awaiting integration":
                    raise ValueError("All tasks must pass first")
                delivery.update(integrate=True)
            elif action == "message":
                worker = delivery.workers.get(body.domain)
                if not worker:
                    raise ValueError("Unknown worker")
                worker.message(body.task, body.feedback)
            else:
                raise ValueError("Unknown action")
            return snapshot(request)
        except (OSError, ValueError) as exc:
            raise HTTPException(409, str(exc)) from exc

    # The gateway's SPA mount is a catch-all. Register the controller before it.
    app.router.routes[:0] = router.routes

    lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def supervised_lifespan(application):
        async with lifespan(application):
            try:
                if getattr(settings, "recover_plan", None):
                    start_delivery(controller.latest(), settings.recover_plan, recover=True)
                yield
            finally:
                if delivery:
                    delivery.failed.set()
                    await asyncio.to_thread(delivery.thread.join, 15)

    app.router.lifespan_context = supervised_lifespan
