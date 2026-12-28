import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess

from .store import database, start, status, transition


WINDOWS_X64_SHA256 = "b12b0613e9b4a491e5b12d90a5e9bbae6d261fe9688c82bf73125a036963d399"


def doctor(binary=None):
    report = {"mode":"offline", "opencode":bool(shutil.which("opencode")), "git":bool(shutil.which("git")),
            "sqlite_version":sqlite3.sqlite_version, "live_enabled":False,
            "sandbox":"unverified", "provider_readiness":"unchecked"}
    if binary is not None:
        digest = None
        try:
            if binary.is_file():
                with binary.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
        except OSError:
            pass
        report["executor_sha256"] = digest
        report["pin_matches"] = digest == WINDOWS_X64_SHA256
        report["verified_version"] = "2.1.4" if report["pin_matches"] else None
    return report


def main():
    parser = argparse.ArgumentParser(prog="devos")
    parser.add_argument("--db", type=Path, default=Path(".devos/state.db"))
    commands = parser.add_subparsers(dest="command")
    diagnostics = commands.add_parser("doctor")
    diagnostics.add_argument("--executor-binary", type=Path, help="verify the observed Windows x64 release digest")
    for command in (diagnostics, commands.add_parser("status")):
        command.add_argument("--json", action="store_true", help="emit JSON (default)")
    worker = commands.add_parser("worker-probe", help="inspect a pinned local image without provider access")
    worker.add_argument("--image", required=True)
    worker.add_argument("--binary-sha", required=True)
    snapshot = commands.add_parser("snapshot", help="show the controller snapshot")
    snapshot.add_argument("--json", action="store_true")
    commands.add_parser("init")
    commands.add_parser("council", help="start Council React, the meeting gateway and OpenCode delivery")
    terminal=commands.add_parser("tui")
    terminal.add_argument('--controller-state',type=Path,help='connect to an explicitly started local controller')
    web=commands.add_parser('web',help='open the local FastAPI/browser meeting interface')
    web.add_argument('--port',type=int,default=8765)
    web.add_argument('--controller-state',type=Path)
    service=commands.add_parser('serve',help='run the authenticated local controller; no implicit model launch')
    service.add_argument('--controller-state',type=Path,required=True)
    service.add_argument('--owner-db',type=Path,required=True,help='one shared owner database for all projects')
    stop_service=commands.add_parser('controller-stop',help='explicitly stop the local controller')
    stop_service.add_argument('--controller-state',type=Path,required=True)
    for name in ("demo", "demo-step"):
        demo = commands.add_parser(name, help="run the offline Git fixture or advance one step")
        demo.add_argument("--scenario", choices=("single", "conflict"), help="choose on first run")
    launch = commands.add_parser("fake-start")
    launch.add_argument("developer", choices=("D1","D2","D3"))
    launch.add_argument("purpose", choices=("meeting","implementation","review","learning"))
    launch.add_argument("--seconds", type=int, default=900)
    for name in ("cancel","confirm"):
        command = commands.add_parser(name)
        command.add_argument("attempt")
        if name == "confirm":
            command.add_argument("--tokens", type=int)
    local = commands.add_parser("local-start", help="approve a task for non-isolated Windows execution")
    local.add_argument("--ask-edits", action="store_true", help="route in-scope edit permissions through the TUI")
    local.add_argument("project", type=Path)
    local.add_argument("task_file", type=Path)
    local = commands.add_parser("local-revise")
    local.add_argument("task")
    local.add_argument("feedback")
    local.add_argument("--expected-candidate")
    local = commands.add_parser("local-accept")
    local.add_argument("task")
    local.add_argument("candidate")
    args = parser.parse_args()
    if args.command == "council":
        from .council_live import main as launch_council
        launch_council()
        return
    if args.command=='web':
        from .api.app import serve_web
        serve_web(args.controller_state,args.port)
        return
    if args.command in (None, "tui"):
        import sys
        if '--db' not in sys.argv and not any(arg.startswith('--db=') for arg in sys.argv):
            from .tui.meetings import MeetingsApp
            MeetingsApp(getattr(args,'controller_state',None)).run()
            return
        from .tui import Dashboard
        Dashboard(args.db,controller_state=getattr(args,'controller_state',None)).run()
        return
    if args.command == "doctor":
        report = doctor(args.executor_binary)
        print(json.dumps(report))
        return int(report.get("pin_matches") is False)
    try:
        if args.command in ('serve','controller-stop'):
            from .ipc import ControllerService, LocalClient, IPCError
            try:
                if args.command == 'serve':
                    ControllerService(args.controller_state,{str(args.db.resolve()):args.db},args.owner_db).run()
                else:
                    print(json.dumps(LocalClient(args.controller_state,str(args.db.resolve())).call('shutdown')))
            except IPCError as exc:
                parser.exit(1,f'DevOS controller: {exc}\n')
            return
        if args.command == "snapshot":
            from .controller import ControllerAPI, ControllerError
            try:
                print(json.dumps(ControllerAPI(args.db).snapshot_dict()))
            except ControllerError as exc:
                parser.exit(1, f"DevOS {exc.code}: {exc}\n")
            return
        if args.command == "worker-probe":
            from .worker_probe import probe
            print(json.dumps(probe(args.image, args.binary_sha)))
            return
        with database(args.db, initialize=args.command in ("init", "demo", "demo-step", "local-start")) as db:
            if args.command.startswith("local-"):
                from . import local_run
                db.executescript(local_run.SCHEMA)
                if args.command == "local-start":
                    task = local_run.prepare(db, args.db.resolve().parent / "local-work", args.project, args.task_file, interactive=args.ask_edits)
                    local_run.turn(db, task)
                elif args.command == "local-revise":
                    local_run.turn(db, args.task, args.feedback, args.expected_candidate)
                else:
                    local_run.accept(db, args.task, args.candidate)
                result = status(db)
            elif args.command in ("demo", "demo-step"):
                from .delivery import step
                directory = args.db.resolve().parent / "delivery-workspaces"
                action = step(db, directory, args.scenario)
                while args.command == "demo" and action != "complete":
                    action = step(db, directory, args.scenario)
                result = {**status(db), "step": action}
            elif args.command == "fake-start":
                result = {"attempt":start(db,args.developer,args.purpose,args.seconds)}
            elif args.command in ("confirm","cancel"):
                transition(db,args.attempt,args.command,getattr(args,"tokens",None))
                result = status(db)
            else:
                result = status(db)
        print(json.dumps(result))
    except (ValueError, sqlite3.Error, OSError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"DevOS: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
