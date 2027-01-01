"""Finalize a verified Council build, publish it, or open another sprint."""
from pathlib import Path
import json
import re
import subprocess
from uuid import uuid4
from urllib.parse import urlsplit

from .delivery import git
from .council_delivery import run_services
from threading import Event, Thread


def verified_result(controller, meeting, state):
    if not state["verified"] or state["versions"] != state["approved"]:
        raise ValueError("The current documents need approval")
    if state["engine"] == "agent":
        result = state.get("agentRun") or {}
        if result.get("status") != "done":
            raise ValueError("Agent Runtime has not verified this build")
        repository = Path(result["repository"])
        ref = "refs/heads/" + result["branch"]
    else:
        result = state.get("execution") or {}
        plan = state.get("plan") or {}
        if not plan.get("approved") or plan.get("stale") or result.get("status") not in ("preview", "verified"):
            raise ValueError("Integration and testing must finish first")
        repository = controller.root / "opencode" / plan["id"] / "Integration" / "worktree"
        ref = "HEAD"
    commit = result.get("verified")
    if not commit or git(repository, "rev-parse", "--verify", ref + "^{commit}") != commit:
        raise ValueError("The verified commit changed")
    return repository, commit


def destination(value):
    value = value.strip()
    url = urlsplit(value)
    if url.scheme == "https" and url.hostname and not url.username and not url.password and not url.query and not url.fragment:
        if re.fullmatch(r"/[A-Za-z0-9._/-]+", url.path) and ".." not in url.path:
            return value
    if re.fullmatch(r"git@[A-Za-z0-9.-]+:[A-Za-z0-9._/-]+", value) and ".." not in value:
        return value
    raise ValueError("Enter an HTTPS or git@ repository URL without embedded credentials")


def origin_for(state):
    root = (state.get("agentRun") or state.get("execution") or {}).get("root")
    if not root:
        return ""
    try:
        return destination(git(root, "remote", "get-url", "origin"))
    except (ValueError, OSError):
        return ""


def accept(controller, meeting, commit):
    with controller.transaction(meeting, "accept project") as state:
        repository, verified = verified_result(controller, meeting, state)
        if commit != verified:
            raise ValueError("Review the current verified commit")
        if state.get("feedback"):
            raise ValueError("A follow-up sprint has started")
        if not state.get("acceptance"):
            result = state.get("agentRun") or state["execution"]
            base = result.get("base")
            revision = base + ".." + commit if base else commit
            commits = git(repository, "log", "--format=%h %s", revision).splitlines()
            state["acceptance"] = {"commit": commit, "branch": "council/" + state["run"][:12],
                                   "remote": origin_for(state), "commits": commits}


def publish(controller, meeting, commit, remote, branch):
    remote = destination(remote)
    with controller.transaction(meeting, "publish project") as state:
        repository, verified = verified_result(controller, meeting, state)
        accepted = state.get("acceptance") or {}
        if commit != verified or accepted.get("commit") != commit or accepted.get("branch") != branch:
            raise ValueError("Approve this commit and branch before publishing")
        if accepted.get("published"):
            raise ValueError("This build has already been published")
        git(repository, "push", "--", remote, commit + ":refs/heads/" + branch)
        accepted.update(remote=remote, published=True)


def followup(controller, meeting, commit, feedback):
    text = feedback.strip()
    if not text:
        raise ValueError("Describe what you want the team to change")
    state = controller.read(meeting)
    repository, verified = verified_result(controller, meeting, state)
    if commit != verified or state.get("acceptance") or state.get("feedback"):
        raise ValueError("This sprint is already closed or its commit has changed")
    inputs = json.loads((meeting / "input.json").read_text("utf8"))
    folder = controller.root / "iterations" / uuid4().hex
    folder.parent.mkdir(parents=True, exist_ok=True)
    git(folder.parent, "clone", "--no-local", "--no-checkout", "--", str(repository), str(folder))
    git(folder, "checkout", "--detach", commit)
    remote = origin_for(state)
    git(folder, "remote", "remove", "origin")
    if remote:
        git(folder, "remote", "add", "origin", remote)
    brief = ("Continue the verified project at commit " + commit + ". Preserve the previous requirements "
             "unless the user's feedback changes them. Treat the previous documents as project context.\n\n"
             "User feedback:\n" + text + "\n\nPrevious requirements:\n" + state["documents"]["PRD.md"])
    return dict(brief=brief, title=inputs["project_name"], repo=str(folder),
                constraints=inputs.get("constraints", []), team_size=inputs.get("team_size"), engine=state["engine"],
                opencode_model=(state.get("plan") or {}).get("model"))


class AgentPreview:
    def __init__(self, controller, meeting, commit, services):
        self.controller, self.meeting = controller, meeting
        self.services = services
        self.failed = Event()
        self.repository, self.commit = verified_result(controller, meeting, controller.read(meeting))
        if self.commit != commit:
            raise ValueError("The verified commit changed")
        if not services or not services[-1].http or len({item.port for item in services}) != len(services):
            raise ValueError("Choose distinct local ports and end with an HTTP service")
        self.thread = Thread(target=self.run, daemon=True)

    def guard(self):
        if verified_result(self.controller, self.meeting, self.controller.read(self.meeting))[1] != self.commit:
            raise ValueError("The verified commit changed")

    def update(self, **fields):
        with self.controller.transaction(self.meeting, "agent preview") as state:
            state["agentRun"].update(preview=fields.get("preview"), links=fields.get("links", []),
                                     previewError=fields.get("error"), previewStarting=False)

    def run(self):
        try:
            folder = self.controller.root / "previews" / uuid4().hex
            folder.mkdir(parents=True)
            checkout = folder / "app"
            git(folder, "clone", "--no-local", "--no-checkout", "--", str(self.repository), str(checkout))
            git(checkout, "checkout", "--detach", self.commit)
            git(checkout, "remote", "remove", "origin")
            run_services(self.services, checkout, folder, self.guard, self.failed, self.update, self.commit)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self.update(error=str(exc))
