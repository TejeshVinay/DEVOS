"""Disposable Phase 0 probe. The JSONL fixture has its own synthetic schema."""

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import rmtree
import stat
import subprocess
from time import sleep
from uuid import uuid4


SPIKE = Path(__file__).resolve().parent
STREAM = SPIKE / "events.jsonl"
SESSIONS = {"fake-d1": "d1", "fake-d2": "d2"}
TRANSITIONS = {
    ("uncreated", "created"): "idle",
    ("idle", "prompt_started"): "running",
    ("running", "turn_finished"): "idle",
    ("running", "cancel_requested"): "cancelling",
    ("cancelling", "stop_confirmed"): "stopped",
}
OBSERVATIONS = {"tool", "usage"}


@dataclass(frozen=True)
class Event:
    event_id: str
    session_id: str
    kind: str
    tokens: tuple[int, int] | None = None  # Per-event delta in the synthetic stream.
    tool: str | None = None


def normalize(line):
    raw = json.loads(line)
    if not isinstance(raw, dict):
        raise ValueError("Expected a fixture event object")
    event_id, session, kind = (raw.get(key) for key in ("id", "session", "type"))
    if not all(isinstance(value, str) and value for value in (event_id, session, kind)):
        raise ValueError("Expected a fixture event ID, session and type")
    if kind == "usage":
        tokens = (raw.get("input"), raw.get("output"))
        if any(type(count) is not int or count < 0 for count in tokens):
            raise ValueError("Expected nonnegative fixture token deltas")
        return Event(event_id, session, kind, tokens=tokens)
    if kind == "tool":
        tool = raw.get("tool")
        if tool not in ("read", "edit", "test", "skill"):
            raise ValueError("Unknown fixture tool")
        return Event(event_id, session, kind, tool=tool)
    return Event(event_id, session, kind)


def replay(lines):
    states = {session: "uncreated" for session in SESSIONS}
    turns = dict.fromkeys(SESSIONS, 0)
    usage = dict.fromkeys(SESSIONS)
    seen = {}
    for line in lines:
        event = normalize(line)
        session = event.session_id
        if session not in states:
            raise ValueError("Unknown fixture session")
        key = (session, event.event_id)
        if key in seen:
            if seen[key] != event:
                raise ValueError("Conflicting fixture event ID")
            continue
        state = states[session]
        if event.kind in OBSERVATIONS and state in ("running", "cancelling"):
            if event.tokens is not None:
                input_total, output_total = usage[session] or (0, 0)
                input_delta, output_delta = event.tokens
                usage[session] = (input_total + input_delta, output_total + output_delta)
        else:
            next_state = TRANSITIONS.get((state, event.kind))
            if next_state is None:
                raise ValueError("Invalid fixture lifecycle transition")
            states[session] = next_state
            if event.kind == "prompt_started":
                turns[session] += 1
        seen[key] = event
    return {
        "event_ids_by_session": {
            session: [event_id for owner, event_id in seen if owner == session]
            for session in SESSIONS
        },
        "sessions": {
            session: {
                "workspace": workspace,
                "state": states[session],
                "turns": turns[session],
                "usage": (
                    {"observed_delta_tokens": usage[session]}
                    if usage[session] is not None
                    else {"state": "UNKNOWN"}
                ),
            }
            for session, workspace in SESSIONS.items()
        },
    }


def local_environment():
    # Preserve OS essentials and executable lookup, and omit inherited tool config.
    return {
        name: os.environ[name]
        for name in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR")
        if name in os.environ
    }


@contextmanager
def scratch_directory():
    # Use inherited workspace ACLs so the Windows runner can access and clean the directory.
    directory = SPIKE / f"run-{uuid4().hex}"
    directory.mkdir()
    try:
        yield directory
    finally:
        if directory.resolve() != directory:
            raise RuntimeError("Scratch path changed during probe")
        rmtree(directory, onerror=retry_windows_cleanup)


def retry_windows_cleanup(operation, path, exc_info):
    error = exc_info[1]
    if os.name != "nt" or not isinstance(error, PermissionError):
        raise error
    # Git objects can be read-only, and Windows can briefly hold directory handles.
    if operation is os.unlink and error.winerror == 5:
        os.chmod(path, stat.S_IWRITE)
    for delay in (0.05, 0.1, 0.2, 0.4, 0.8):
        try:
            operation(path)
            return
        except PermissionError as retry_error:
            if retry_error.winerror != 32:
                raise
            sleep(delay)
    operation(path)


def git(directory, *args):
    env = local_environment()
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_AUTHOR_DATE="2000-01-01T00:00:00Z",
        GIT_COMMITTER_DATE="2000-01-01T00:00:00Z",
    )
    return subprocess.run(
        ["git", "-c", "user.name=DevOS Fixture", "-c", "user.email=fixture@example.invalid",
         "-c", "commit.gpgSign=false", "-c", "core.autocrlf=false", *args],
        cwd=directory, env=env, check=True, capture_output=True, text=True, timeout=15,
    ).stdout.strip()


def create_workspaces(root):
    template = root / "empty-git-template"
    template.mkdir()
    workspaces = {}
    for name in SESSIONS.values():
        directory = root / name
        directory.mkdir()
        git(directory, "init", "--initial-branch=fixture", f"--template={template}")
        for filename, content in {
            "contract.md": "# Fixture contract\nEach module exposes a label string.\n",
            "left.py": 'LABEL = "left"\n',
            "right.py": 'LABEL = "right"\n',
        }.items():
            (directory / filename).write_bytes(content.encode("utf-8"))
        git(directory, "add", "--", "contract.md", "left.py", "right.py")
        git(directory, "commit", "-m", "Fixture baseline")
        workspaces[name] = directory
    return workspaces


def offline_report(root):
    workspaces = create_workspaces(root)
    source = STREAM.read_bytes()
    report = replay(source.decode("utf-8").splitlines())
    report.update(
        mode="fake",
        provider_calls=0,
        stream_sha256=sha256(source).hexdigest(),
        base_commits={name: git(path, "rev-parse", "HEAD") for name, path in workspaces.items()},
    )
    return report


def metadata_report(root, executable):
    env = local_environment()
    env.update({f"XDG_{key}_HOME": str(root / key.lower())
                for key in ("CONFIG", "DATA", "CACHE", "STATE")})
    env["OPENCODE_DISABLE_AUTOUPDATE"] = "true"
    commands = [
        ("--version",),
        ("--help",),
        ("run", "--help"),
        ("serve", "--help"),
        ("session", "--help"),
    ]
    checks = []
    for args in commands:
        result = subprocess.run(
            [str(executable), *args], cwd=root, env=env, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
        )
        checks.append({
            "args": list(args),
            "exit_code": result.returncode,
            "stdout_lines": result.stdout.splitlines(),
        })
    return {"mode": "real_metadata", "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--real-metadata", type=Path, metavar="EXECUTABLE",
                       help="opt in to version/help only using a trusted native binary")
    modes.add_argument("--live", action="store_true", help="report live dispatch gate")
    args = parser.parse_args()
    if args.live:
        parser.error("Live dispatch blocked pending bootstrap approval and a verified sandbox")
    with scratch_directory() as root:
        if args.real_metadata:
            executable = args.real_metadata
            if not executable.is_absolute() or not executable.is_file():
                parser.error("--real-metadata requires an absolute path to a trusted native binary")
            report = metadata_report(root, executable)
        else:
            report = offline_report(root)
    print(json.dumps(report, indent=2))
    return int(any(check["exit_code"] for check in report.get("checks", [])))


if __name__ == "__main__":
    raise SystemExit(main())
