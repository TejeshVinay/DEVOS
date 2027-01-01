"""Local Council-only endpoints, behind the launch cookie and same-origin middleware."""
import asyncio
import subprocess
from uuid import uuid4

from contextlib import asynccontextmanager
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from llm.errors import LLMError

from .council_delivery import Delivery
from . import council_ship, council_usage
from .council_plan import Plan, Service, requirement_details, schedule
from .opencode_planner import OpenCodePlanner, available_models
from .local_run import MODEL


class Tariff(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    input: float = Field(ge=0)
    output: float = Field(ge=0)
    cache_read: float | None = Field(default=None, ge=0)
    cache_write: float | None = Field(default=None, ge=0)


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run: str
    identity: str = ""
    document: str = ""
    feedback: str = Field(default="", max_length=4000)
    model: str = MODEL
    skill: str = "implementation-plan"
    rates: Tariff | None = None
    revision: int = 0
    domain: str = ""
    task: str = ""
    remote: str = ""
    branch: str = ""
    services: list[Service] = Field(default_factory=list, max_length=6)


def register(app, settings):
    controller = settings.handoff
    delivery = None
    agent_preview = None
    planning = asyncio.Lock()
    router = APIRouter()

    async def close_previous():
        for active in (delivery, agent_preview):
            if active and active.thread.is_alive():
                if active is delivery and controller.read(active.meeting)["execution"]["status"] != "preview":
                    raise ValueError("Stop the active delivery before starting a new project")
                active.failed.set()
                await asyncio.to_thread(active.thread.join, 15)
                if active.thread.is_alive():
                    raise ValueError("The previous preview is still stopping")

    settings.close_previous = close_previous

    def start_delivery(meeting, identity, *, recover=False):
        nonlocal delivery
        if delivery and delivery.thread.is_alive():
            raise ValueError("Another delivery is active")
        state = controller.authorize(meeting, identity, dispatch=not recover, recover=recover)
        delivery = Delivery(controller, meeting, state)
        delivery.thread.start()

    def current(request):
        run = request.app.state.hub.get(settings.workspace_id)
        if run.state in ("awaiting_artifact_review", "building", "done", "failed") and run.meeting_dir:
            return run, run.meeting_dir
        return run, controller.latest() if run.state == "idle" else None

    def snapshot(request):
        run, meeting = current(request)
        if not meeting:
            pending = {"status": run.state}
            if run.state == "meeting" and run.meeting_dir:
                client = getattr(run, "meeting_client", None)
                pending["usage"] = council_usage.report(controller.db, run.meeting_dir, {},
                                                        live=getattr(client, "usage", []))
            return pending
        state = controller.read(meeting)
        state["status"] = "review"
        state["usage"] = council_usage.report(controller.db, meeting, state)
        if state.get("agentRun") and not (agent_preview and agent_preview.meeting == meeting and agent_preview.thread.is_alive()):
            state["agentRun"].update(preview=None, links=[], previewStarting=False)
        if state.get("agentRun", {}).get("status") == "running" and not run.active:
            state["agentRun"]["status"] = "interrupted"
        state["planning"] = planning.locked()
        execution = state["execution"]
        if state["plan"]:
            plan = Plan.model_validate(state["plan"]["work"])
            state["reviewNotes"] = {task.id: task.review_notes() for task in plan.tasks}
            if not state["plan"]["stale"]:
                state["requirements"] = requirement_details(state["documents"]["PRD.md"])
        if execution:
            if (not delivery or delivery.meeting != meeting) and execution["status"] == "preview":
                execution.update(status="verified", preview=None, links=[])
            if (not delivery or delivery.meeting != meeting) and execution["status"] not in ("blocked", "verified"):
                execution.update(status="interrupted", preview=None)
                for worker in execution["workers"].values():
                    worker["permissions"] = []
                    if worker["status"] == "running":
                        worker["status"] = "interrupted"
            if state["plan"]["stale"]:
                execution["preview"] = None
                execution["links"] = []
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

    @router.post("/devos/models/check")
    async def check_model(body: Action):
        if body.model not in await models():
            raise HTTPException(409, "Select an available OpenCode model")
        probe = OpenCodePlanner(body.model, timeout=45)
        try:
            await probe.probe()
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            raise HTTPException(409, str(exc)) from exc
        finally:
            if probe.session:
                rows = council_usage.worker_rows(probe.session, "Model check", "Kickoff", probe.messages)
                council_usage.record(controller.db, "pending", (dict(row, phase="Model checks") for row in rows))
        return {"model": body.model, "ready": True}

    @router.post("/devos/plan/{action}")
    async def change(request: Request, action: str, body: Action):
        nonlocal delivery, agent_preview
        run, meeting = current(request)
        try:
            if not meeting or controller.read(meeting)["run"] != body.run:
                raise ValueError("Meeting changed")
            if action == "set-rates":
                if not body.rates or not body.model.strip():
                    raise ValueError("Enter a model and its rates")
                council_usage.save_rates(controller.db, meeting, body.model, body.rates.model_dump())
            elif action == "agent-preview":
                if controller.read(meeting)["engine"] != "agent":
                    raise ValueError("Use the approved OpenCode preview commands")
                if agent_preview and agent_preview.thread.is_alive():
                    raise ValueError("Stop the current preview first")
                agent_preview = council_ship.AgentPreview(controller, meeting, body.identity, body.services)
                with controller.transaction(meeting, "start agent preview") as state:
                    state["agentRun"].update(previewStarting=True, previewError=None,
                                             services=[item.model_dump() for item in body.services])
                agent_preview.thread.start()
            elif action == "stop-agent-preview":
                if not agent_preview or agent_preview.meeting != meeting or not agent_preview.thread.is_alive():
                    raise ValueError("No active preview")
                agent_preview.failed.set()
                await asyncio.to_thread(agent_preview.thread.join, 15)
            elif action == "accept":
                await asyncio.to_thread(council_ship.accept, controller, meeting, body.identity)
            elif action == "publish":
                await asyncio.to_thread(council_ship.publish, controller, meeting, body.identity, body.remote, body.branch)
            elif action == "feedback":
                if run.active or planning.locked():
                    raise ValueError("A project is already running")
                args = await asyncio.to_thread(council_ship.followup, controller, meeting, body.identity, body.feedback)
                await run.start(**args, previous_meeting=meeting)
                with controller.transaction(meeting, "feedback sprint") as state:
                    state["feedback"] = body.feedback
                return {"status": "meeting"}
            elif action == "approve-document":
                controller.approve(meeting, body.document, body.identity)
            elif action == "start-preview":
                if (controller.read(meeting).get("execution") or {}).get("status") not in ("preview", "verified"):
                    raise ValueError("Finish integration before launching the preview")
                start_delivery(meeting, body.identity, recover=True)
            elif action == "start-agent":
                if run.active or (delivery and delivery.thread.is_alive()):
                    raise ValueError("A project is already running")
                controller.start_agent(meeting)
                run.start_agent(meeting)
            elif action == "propose":
                if planning.locked():
                    raise ValueError("A proposal is already running")
                async with planning:
                    try:
                        if body.model != MODEL and body.model not in await models():
                            raise ValueError("Select an available OpenCode model")
                        settings_for_plan = run.deps.meeting_settings()
                        planner = run.deps.meeting_llm(settings_for_plan)
                        attempt = uuid4().hex
                        try:
                            await controller.propose(meeting, planner, body.feedback, body.revision,
                                                     worker_model=body.model, skill=body.skill,
                                                     planner_model=settings_for_plan.model)
                        finally:
                            rows = council_usage.api_rows(getattr(planner, "usage", []), "Planning")
                            council_usage.record(controller.db, meeting, (
                                dict(row, key=attempt + "/" + str(index)) for index, row in enumerate(rows)
                            ))
                    except (ValueError, OSError, RuntimeError, LLMError) as exc:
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
            elif action == "stop-preview":
                if controller.read(meeting)["execution"]["status"] != "preview":
                    raise ValueError("No active preview")
                delivery.failed.set()
                await asyncio.to_thread(delivery.thread.join, 15)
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
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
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
                if agent_preview:
                    agent_preview.failed.set()
                    await asyncio.to_thread(agent_preview.thread.join, 15)
                if delivery:
                    delivery.failed.set()
                    await asyncio.to_thread(delivery.thread.join, 15)

    app.router.lifespan_context = supervised_lifespan
