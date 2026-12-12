from pathlib import Path
import json
import time

from rich.markup import escape
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, HorizontalScroll, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.screen import ModalScreen
from textual.widgets import Button, Collapsible, Input, Static, TextArea

from ..controller import ControllerAPI, ControllerError, StorageError
from .prompt import parse_prompt
from .components import Composer, CommandScreen, AssignmentScreen, HistoryScreen, ContextScreen, COMMANDS


class ReviewInput(ModalScreen):
    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(self, instruction: str):
        super().__init__()
        self.instruction = instruction

    def compose(self) -> ComposeResult:
        with Vertical(id="modal-box"):
            yield Static(self.instruction, markup=False)
            yield Input(placeholder="Enter to submit, Escape to cancel", id="modal-input")

    def on_mount(self):
        self.query_one("#modal-input", Input).focus()

    def on_input_submitted(self, event: Input.Submitted):
        self.dismiss(event.value.strip())


class InitScreen(ModalScreen):
    BINDINGS = [
        ("escape", "dismiss", "Cancel"),
        Binding("ctrl+s", "save", "Save project", priority=True),
    ]

    def __init__(self, folder: str = "", description: str = ""):
        super().__init__()
        self.folder = folder
        self.description = description

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="setup"):
            yield Static("[bold #58a6ff]◆ Open Project[/]")
            report = ControllerAPI.doctor()
            oc = "[#3fb950]available[/]" if report["opencode"] else "[#f85149]unavailable[/]"
            yield Static(f"OpenCode {oc} · [#d29922]Local Windows (non-isolated)[/] · Usage [#d29922]UNKNOWN[/]")
            yield Static("Project folder", classes="field-label")
            yield Input(value=self.folder, placeholder="Project folder path", id="folder")
            yield Static("Project description", classes="field-label")
            yield TextArea(self.description, id="description")
            yield Static("", id="setup-error", markup=False)
            yield Button("Open project (Ctrl+S)", variant="primary", id="save")

    def on_mount(self):
        self.query_one("#description" if self.folder else "#folder").focus()

    def on_button_pressed(self):
        self.action_save()

    def action_save(self):
        try:
            raw_folder = self.query_one("#folder", Input).value.strip().strip('"')
            folder = Path(raw_folder).expanduser()
            description = self.query_one("#description", TextArea).text.strip()
            if not raw_folder or not folder.is_dir() or not description:
                raise ValueError("Enter an existing project folder and a project description.")
            self.dismiss((str(folder.resolve()), description))
        except (ValueError, OSError, RuntimeError) as exc:
            self.query_one("#setup-error", Static).update(str(exc))


class DiffScreen(ModalScreen):
    BINDINGS = [("escape", "dismiss", "Close diff")]

    def __init__(self, candidate: str, patch: str):
        super().__init__()
        self.candidate = candidate
        self.patch = patch

    def compose(self) -> ComposeResult:
        yield Static(f"[bold #58a6ff]Candidate {escape(self.candidate[:7])}[/]  [#8b949e](Esc to close)[/]", id="diff-header")
        with VerticalScroll(id="diff-scroll"):
            yield Static(_format_diff(self.patch))


class ArtifactScreen(ModalScreen):
    BINDINGS = [("escape", "dismiss", "Close")]

    def __init__(self, identity, content, can_verify):
        super().__init__()
        self.identity, self.content, self.can_verify = identity, content, can_verify

    def compose(self):
        yield Static("Artifact bundle " + self.identity[:12] + " · Escape to close", id="diff-header")
        with VerticalScroll(id="diff-scroll"):
            yield Static(_format_diff(self.content))
        yield Button("Verify this bundle", id="verify-bundle", variant="success", disabled=not self.can_verify)

    def on_button_pressed(self):
        self.dismiss(self.identity)


def _format_diff(patch: str, max_lines: int | None = None) -> str:
    lines = patch.splitlines()
    truncated = False
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        truncated = True
    out = []
    for line in lines:
        safe = escape(line)
        if line.startswith("+++") or line.startswith("---"):
            out.append(f"[bold #8b949e]{safe}[/]")
        elif line.startswith("+"):
            out.append(f"[#3fb950]{safe}[/]")
        elif line.startswith("-"):
            out.append(f"[#f85149]{safe}[/]")
        elif line.startswith("@@"):
            out.append(f"[#58a6ff]{safe}[/]")
        else:
            out.append(f"[#c9d1d9]{safe}[/]")
    if truncated:
        out.append("[#8b949e]... (press D or /diff for full diff)[/]")
    return "\n".join(out)


class DevOSApp(App):
    TITLE = "DevOS"
    AUTO_FOCUS = "#prompt"
    CSS = """
    Screen { background: #0d1117; color: #c9d1d9; }

    /* 2-line top chrome */
    #chrome-top { height: 1; padding: 0 2; background: #161b22; color: #c9d1d9; }
    #worker-bar { height: auto; padding: 0 2; background: #161b22; color: #8b949e; border-bottom: solid #30363d; }
    #attention  { height: auto; padding: 0 2; background: #2d2006; color: #d29922; display: none; }
    #attention.visible { display: block; }

    /* Borderless scrolling stream */
    #stream-scroll { height: 1fr; padding: 1 2; background: #0d1117; }
    #stream { height: auto; }

    /* Inline cards inside the stream */
    .inline-card {
        height: auto;
        margin: 1 0;
        padding: 1 2;
        background: #161b22;
        display: none;
    }
    .inline-card.visible { display: block; }
    #permission-card { border-left: thick #d29922; }
    #review-card     { border-left: thick #58a6ff; }
    .card-actions { height: auto; margin-top: 1; }
    .card-actions Button { margin-right: 1; height: 3; min-width: 14; }

    /* Persistent bottom prompt bar */
    #prompt-wrap {
        dock: bottom;
        height: auto;
        background: #0d1117;
        border-top: solid #30363d;
        padding: 0 1;
    }
    #prompt {
        border: none;
        background: #0d1117;
        color: #f0f6fc;
        padding: 0 1;
        height: 3;
    }
    #prompt:focus { border: round #58a6ff; }
    #prompt { height: 5; border: round #30363d; }
    #environment { height: 1; padding: 0 2; color: #8b949e; background: #161b22; }
    #worker-bar { height: 3; border: none; padding: 0 1; }
    #worker-bar Button { height: 3; min-width: 10; width: 1fr; border: none; margin: 0 1 0 0; }
    #worker-bar Button.selected { background: #1c3553; color: #79c0ff; text-style: bold; }
    #stream-toolbar { height: 3; padding: 0 2; background: #0d1117; }
    #stream-heading { width: 1fr; padding-top: 1; color: #8b949e; }
    #stream-toolbar Button { height: 3; min-width: 12; border: none; }
    #triage-card { border-left: thick #a371f7; }
    #context-line, #suggestions { height: auto; max-height: 4; padding: 0 2; color: #8b949e; }
    #hints { height: auto; max-height: 2; }
    .dialog { width: 84; max-width: 95%; height: auto; max-height: 90%; padding: 1 2; background: #161b22; border: round #30363d; }
    .dialog-title { color: #79c0ff; text-style: bold; margin-bottom: 1; }
    .muted { color: #8b949e; }
    CommandScreen, AssignmentScreen, HistoryScreen, ContextScreen { align: center middle; background: rgba(13,17,23,0.85); }
    #command-list { height: 14; margin: 1 0; }
    #history-list { height: 9; margin: 1 0; }
    #history-detail-scroll { height: 12; }
    #task-description { height: 6; }
    #assignment-dialog { height: 30; }
    #assignment-fields { height: 1fr; }
    #task-files, #context-files { height: 5; }
    #assignment-error, #context-error { color: #f85149; height: auto; }
    .card-actions { layout: grid; grid-size: 3; grid-columns: 1fr 1fr 1fr; height: auto; grid-rows: 3; }
    .card-actions Button { min-width: 8; width: 100%; margin-right: 1; }
    
    #hints { height: auto; max-height: 2; padding: 0 2; color: #8b949e; background: #0d1117; }
    #worker-activity { display: none; margin: 1 0; background: #0d1117; border: none; padding: 0; }
    #worker-activity.visible { display: block; }
    Screen.narrow #stream-heading { display: none; }
    Screen.narrow #stream-toolbar Button { min-width: 8; width: 1fr; }
    Screen.narrow #worker-bar Button { min-width: 6; }

    /* Modals */
    InitScreen, ReviewInput { align: center middle; background: rgba(13, 17, 23, 0.85); }
    #setup, #modal-box {
        width: 74; max-width: 95%; height: auto; max-height: 90%;
        padding: 1 2; background: #161b22; border: solid #30363d;
    }
    .field-label { margin-top: 1; color: #8b949e; }
    #description { height: 5; }
    #setup-error { color: #f85149; margin: 1 0; }
    #diff-header { padding: 1 2; background: #161b22; border-bottom: solid #30363d; }
    #diff-scroll { padding: 1 2; }
    """

    BINDINGS = [
        Binding("ctrl+c,ctrl+x", "stop", "Stop", priority=True),
        Binding("0", "select_worker(0)", "Orch", show=False),
        Binding("1", "select_worker(1)", "D1", show=False),
        Binding("2", "select_worker(2)", "D2", show=False),
        Binding("3", "select_worker(3)", "D3", show=False),
        Binding("ctrl+k", "commands", "Commands", priority=True),
        Binding("ctrl+h", "history", "Runs", priority=True),
        Binding("ctrl+p", "project", "Project", show=False),
        Binding("ctrl+d", "open_diff", "Diff", show=False),
        Binding("ctrl+q", "quit", "Quit", show=False),
    ]

    def __init__(self, path: Path, *, controller_state=None):
        super().__init__()
        self.path = path
        self.api = ControllerAPI.connect(path,controller_state) if controller_state else ControllerAPI(path)
        self.review = None
        self.selected_task = None
        self.permission_key = None
        self.latest_seq = 0
        self.stream_blocks: list[str] = []
        self.inline_notices: list[str] = []
        self.stream_key = None
        self.selected_worker = 0
        self.context_files = []
        self.pending_run = None
        self.meeting_run = None
        self.meeting_running = False
        self.pending_description = ''
        self.dispatching = False
        self.last_rendered = None
        self.restored_run = False
        self.selected_diff = None
        self.worker_names = {0:'Orchestrator', 1:'D1', 2:'D2', 3:'D3'}
        self.tab_drafts = {}
        self.draft_persistence_error = False
        self.dispatch_origins = {}
        self.draft_versions = {}

    def compose(self) -> ComposeResult:
        yield Static(id="chrome-top")
        yield Static("Local Windows \u00b7 Non-isolated \u00b7 D1 / OpenCode", id="environment")
        yield Static('', id='progress-line', markup=False)
        with Horizontal(id="stream-toolbar"):
            yield Static("RUN ACTIVITY", id="stream-heading")
            yield Button("Session", id="open-session")
            yield Button("Workspace", id="open-code")
            yield Button("Run history", id="run-history")
            yield Button("Latest", id="jump-latest")
        yield Static(id="attention", markup=False)
        with VerticalScroll(id="stream-scroll"):
            yield Static(id="stream")
            with Collapsible(title='D1 · Observed session output (latest 200 entries)', collapsed=False, id='worker-activity'):
                yield Static(id='worker-output', markup=False)
            with Vertical(id="triage-card", classes="inline-card"):
                yield Static(id="triage-info", markup=False)
                with Horizontal(classes="card-actions"):
                    yield Button("Full Cycle", id="full-cycle")
                    yield Button("Direct Build", id="direct-build", variant="primary")
                    yield Button("Dismiss", id="dismiss-triage")
            with Vertical(id="meeting-card", classes="inline-card"):
                yield Static(id="meeting-info", markup=False)
                with Vertical(id='meeting-options'):
                    for i in range(5):
                        yield Button('',id=f'meeting-option-{i}')
                with Horizontal(classes="card-actions"):
                    yield Button("Answer", id="meeting-answer", variant="primary")
                    yield Button("Resume", id="meeting-resume")
                    yield Button("Review artifacts", id="meeting-review")
                    yield Button("Start D1", id="meeting-d1", variant="primary")
                    yield Button("Stop meeting", id="meeting-stop")
            with Vertical(id="permission-card", classes="inline-card"):
                yield Static(id="permission-info")
                with Horizontal(classes="card-actions"):
                    yield Button("Allow once (/allow)", id="allow-once", variant="warning")
                    yield Button("Deny (/deny)", id="deny-edit", variant="error")
            with Vertical(id="review-card", classes="inline-card"):
                yield Static(id="review-info")
                with Horizontal(classes="card-actions"):
                    yield Button("Publish (/publish)", id="btn-accept", variant="success")
                    yield Button("Revise (/revise)", id="btn-revise")
                    yield Button("Full diff (/diff)", id="show-diff")
        with Vertical(id="prompt-wrap"):
            yield Static("Describe a change \u00b7 / commands \u00b7 @file context", id="context-line", markup=False)
            yield Composer(id="prompt")
            with HorizontalScroll(id="worker-bar"):
                yield Button("Orchestrator", id="worker-0", classes="selected")
                yield Button("D1 · IDLE", id="worker-1")
                yield Button("D2 · NO SESSION", id="worker-2")
                yield Button("D3 · NO SESSION", id="worker-3")
                yield Button('+', id='add-developer')
            yield Static("", id="suggestions", markup=False)
            yield Static(
                "Enter Send \u00b7 Alt+Enter New line \u00b7 Ctrl+K Commands \u00b7 Ctrl+H Runs \u00b7 Ctrl+X Stop",
                id="hints",
            )

    def on_mount(self):
        self.action_reload()
        try:
            state = self.api.terminal_state()
        except ControllerError:
            state = {'selected':'Orchestrator','drafts':{}}
        if state['drafts']:
            self.tab_drafts = state['drafts']
            self.selected_worker = next((key for key, name in self.worker_names.items()
                                         if name == state['selected']), 0)
            self._restore_tab_draft()
        self.set_interval(0.5, self.action_reload)
        if not self.path.exists():
            self.action_project()

    def _save_tab_draft(self):
        composer = self.query_one('#prompt', Composer)
        name = self.worker_names[self.selected_worker]
        value = dict(text=composer.text, cursor=list(composer.cursor_location))
        if self.tab_drafts.get(name,{}).get('text') != value['text']:
            self.draft_versions[name] = self.draft_versions.get(name,0)+1
        self.tab_drafts[name] = value
        if self.path.exists():
            try:
                self.api.save_terminal_state(name, value['text'], value['cursor'])
                self.draft_persistence_error = False
            except (ControllerError,StorageError,OSError,ValueError):
                self.draft_persistence_error = True

    def _restore_tab_draft(self):
        composer = self.query_one('#prompt', Composer)
        value = self.tab_drafts.get(self.worker_names[self.selected_worker], {})
        composer.load_text(value.get('text', ''))
        composer.move_cursor(tuple(value.get('cursor', (0,0))))
        composer.focus()

    def on_unmount(self):
        if self.query('#prompt'):
            self._save_tab_draft()

    def on_resize(self, event):
        self.screen.set_class(event.size.width < 90, 'narrow')

    def _add_notice(self, markup_line: str):
        self.inline_notices.append(markup_line)
        self._render_stream()

    def action_commands(self):
        def selected(command):
            if command:
                composer = self.query_one('#prompt', Composer)
                if composer.text.strip() and not composer.text.startswith('/'):
                    self._add_notice('[#8b949e]Draft preserved. Submit or clear it before inserting a command.[/]')
                else:
                    composer.load_text('/' + command + ' ')
                composer.focus()
        self.push_screen(CommandScreen(), selected)

    def action_history(self):
        try:
            self.push_screen(HistoryScreen(self.api.run_history()))
        except (ControllerError, StorageError, ValueError, OSError) as exc:
            self._add_notice(f'[#f85149]{escape(str(exc))}[/]')

    def save_context(self, files):
        if files is not None:
            self.context_files = files
            self.query_one('#context-line', Static).update(
                'Context: ' + ' · '.join('@' + f for f in files) if files else 'Describe a change · / commands · @file context')
        self.query_one('#prompt', Composer).focus()

    def on_text_area_changed(self, event: TextArea.Changed):
        if event.text_area.id == 'prompt' and self.query('#prompt'):
            text = event.text_area.text
            if self.path.exists():
                self._save_tab_draft()
            matches = [f'/{name} — {detail}' for name, detail in COMMANDS.items()
                       if name.startswith(text[1:])] if text.startswith('/') and not any(c.isspace() for c in text) else []
            self.query_one('#suggestions', Static).update('\n'.join(matches[:3]))

    def _render_stream(self):
        combined = self.stream_blocks + self.inline_notices
        text = "\n".join(combined) if combined else "[#8b949e]Project ready. Type a task below to start a run.[/]"
        scroll = self.query_one("#stream-scroll", VerticalScroll)
        following = scroll.scroll_y >= scroll.max_scroll_y - 1
        if text != self.last_rendered:
            self.query_one("#stream", Static).update(text)
            self.last_rendered = text
            if following:
                self.call_after_refresh(scroll.scroll_end, animate=False)
        self.query_one("#jump-latest", Button).label = "Following" if following else "Latest"

    # --- Project Init ---
    def action_project(self):
        folder, description = str(Path.cwd()), ""
        if self.path.exists():
            try:
                report, setup = self.api.dashboard_state()
            except (ControllerError, StorageError, ValueError, OSError) as exc:
                self._add_notice(f'[#f85149]{escape(str(exc))}[/]')
                return
            if setup:
                folder, description = setup
            elif report["local_tasks"]:
                folder = report["local_tasks"][-1]["project"]
        self.push_screen(InitScreen(folder, description), self.save_project)

    saved_project = staticmethod(ControllerAPI.saved_project)

    def save_project(self, result):
        if not result:
            return
        try:
            self.api.open_project(*result)
        except (ControllerError, ValueError, OSError, StorageError) as exc:
            self._add_notice(f"[#f85149]! Error: {escape(str(exc))}[/]")
        self.action_reload()
        self.query_one("#prompt", Composer).focus()

    # --- Reconnaissance and explicit workflow gate ---
    def dispatch_direct(self, description: str, mentions=()):
        if not self.path.exists():
            self.action_project()
            return
        if self.dispatching or self.pending_run or self.meeting_run:
            self._add_notice("[#d29922]Resolve the current workflow before starting another.[/]")
            return
        try:
            report, setup = self.api.dashboard_state()
            if any(t["state"] != "Accepted" for t in report["local_tasks"]):
                self._add_notice("[#d29922]Finish or review the current task before starting another.[/]")
                return
            references = tuple(dict.fromkeys((*self.context_files, *mentions)))
            self.pending_run = self.api.plan_run(description, references)
            self.pending_run["references"] = references
            self.pending_description = description
            if references:
                self.pending_description += "\n\nContext reference files:\n" + "\n".join(references)
            if setup and setup[1]:
                self.pending_description += "\n\nProject description:\n" + setup[1]
            self._show_triage()
            self.action_reload()
        except (ControllerError, StorageError, ValueError, OSError) as exc:
            self._add_notice(f"[#f85149]{escape(str(exc))}[/]")

    def _show_triage(self):
        run = self.pending_run
        if not run:
            return
        artifacts = ', '.join(run['artifacts']) or 'None found'
        self.query_one('#triage-info', Static).update(
            f"Repository reconnaissance \u00b7 Select workflow\n"
            f"Baseline: {run['base'][:12] if run['base'] else 'Not initialized'} · Artifacts: {artifacts}\n"
            f"Suggested scope: {', '.join(run['files']) or 'Project workspace (protected paths excluded)'}\n"
            f"Full Cycle discusses the requirements and prepares artifacts for your review.\n"
            f"Direct Build uses your description and an explicitly confirmed file scope.")
        self.query_one('#triage-card').add_class('visible')

    def begin_assignment(self):
        if not self.pending_run:
            return
        report, _ = self.api.dashboard_state()
        task = 'task%02d' % (max((int(t['id'][4:]) for t in report['local_tasks']), default=0) + 1)
        run = self.pending_run
        def submitted(text):
            if text:
                self.dispatching = True
                self.query_one('#triage-card').remove_class('visible')
                self.capture_dispatch_draft(task)
                self.launch_assignment(run['folder'], task, text)
        self.push_screen(AssignmentScreen(task, self.pending_description, run['files'], run), submitted)

    def open_meeting(self):
        if self.pending_run:
            run = self.pending_run["id"]
            try:
                self.api.start_meeting(run, self.pending_run.get("references", self.context_files))
            except (ControllerError, StorageError, ValueError, OSError) as exc:
                self._add_notice(f"[#f85149]{escape(str(exc))}[/]")
                return
            self.meeting_run = run
            self.pending_run = None
            self.query_one("#triage-card").remove_class("visible")
        if self.meeting_run and not self.meeting_running:
            self.meeting_running = True
            self.run_meeting(self.meeting_run)

    @work(thread=True, exit_on_error=False)
    def run_meeting(self, run):
        problem = None
        try:
            self.api.advance_meeting(run, listening=lambda: self.is_running)
        except (ControllerError, StorageError, ValueError, OSError) as exc:
            problem = str(exc)
        finally:
            if self.is_running:
                self.call_from_thread(self.meeting_finished, problem)

    def meeting_finished(self, problem):
        self.meeting_running = False
        if problem:
            self._add_notice(f"[#f85149]{escape(problem)}[/]")
        self.action_reload()

    def meeting_action(self, action):
        run = self.meeting_run
        if not run:
            return
        try:
            state = self.api.meeting_state(run)
            if action == "answer" and state["question"]:
                question = state["question"]
                self.push_screen(ReviewInput(question["text"]), lambda answer:
                                 self.submit_meeting_action(self.api.answer_meeting, run, question["id"], answer,
                                                            resume=True) if answer else None)
            elif action == "review":
                identity, content = self.api.meeting_review(run)
                self.push_screen(ArtifactScreen(identity, content, state["state"] == "AWAITING_VERIFICATION"),
                                 lambda result: self.submit_meeting_action(self.api.verify_meeting, run, result)
                                 if result else None)
            elif action == "resume":
                self.submit_meeting_action(self.api.retry_meeting, run, resume=True)
            elif action == "stop":
                self.push_screen(ReviewInput("Type STOP to stop this meeting"), lambda answer:
                                 self.submit_meeting_action(self.api.stop_meeting, run) if answer == "STOP" else None)
            elif action == "d1":
                handoff = self.api.d1_handoff(run)
                plan = state.get("task_plan")
                next_task = next((task for task in plan["tasks"] if task["state"] == "READY"), None) if plan else None
                label = f" for {next_task['task_id']} · {next_task['title']}" if next_task else ""
                self.push_screen(ReviewInput(f"Type BUILD to start D1{label} with the verified file scope and checks"),
                                 lambda answer: self.start_verified_d1(handoff) if answer == "BUILD" else None)
        except (ControllerError, StorageError, ValueError, OSError) as exc:
            self._add_notice(f"[#f85149]{escape(str(exc))}[/]")

    def submit_meeting_action(self, operation, *args, resume=False):
        try:
            operation(*args)
            if resume:
                self.open_meeting()
        except (ControllerError, StorageError, ValueError, OSError) as exc:
            self._add_notice(f"[#f85149]{escape(str(exc))}[/]")
        self.action_reload()

    def start_verified_d1(self, handoff):
        if not self.dispatching:
            self.dispatching = True
            self.capture_dispatch_draft(handoff[1])
            self.launch_assignment(*handoff)

    def render_meeting(self, current_run):
        planning = current_run and current_run["state"] in (
            "DISCUSSING", "SYNTHESIZING", "AWAITING_HUMAN", "PAUSED_LIMIT",
            "PAUSED_ERROR", "PAUSED_INVALID_SPEC", "AWAITING_VERIFICATION", "VERIFIED")
        self.meeting_run = current_run["id"] if planning else None
        self.query_one("#meeting-card").set_class(bool(planning), "visible")
        if not planning:
            return
        state = self.api.meeting_state(self.meeting_run)
        phase = state["state"]
        lines = [f"Full Cycle · {phase.replace('_', ' ').title()}",
                 f"Completion tokens used or reserved: {state['used']} · baseline {state['brief']['baseline'][:12]}"]
        if state.get("stage"):
            lines.append("Stage: " + state["stage"].replace("_", " ").title())
        for decision in state["decisions"]:
            lines.append("Decision: " + decision.get("chosen_option", decision["answer"])
                         + " · " + decision.get("rationale", "Recorded answer"))
            if decision.get("rejected_alternatives"):
                lines.append("Rejected: " + ", ".join(decision["rejected_alternatives"]))
        if state["question"]:
            lines.append(state["question"]["text"])
        options = (state.get('question') or {}).get('options',[])
        for i in range(5):
            button = self.query_one(f'#meeting-option-{i}',Button)
            button.display = phase == 'AWAITING_HUMAN' and i < len(options)
            if i < len(options):
                button.label = options[i]
                button.tooltip = state['question']['id']
        self.query_one('#meeting-answer',Button).label = 'Write my own answer' if options else 'Answer'
        if state["error"]:
            lines.append(state["error"])
        if phase == "PAUSED_LIMIT":
            lines.append("Stop this meeting to start a new run with a narrower request.")
        if phase == "PAUSED_INVALID_SPEC":
            lines.append("The spec still failed after one repair. Stop this meeting to start a new run.")
        plan = state.get("task_plan")
        if plan:
            for task in plan["tasks"]:
                lines.append(f"{task['task_id']} · {task['state']} · {task['title']}")
                lines.append("  Files: " + (", ".join(task["allowed_files"]) or "Workspace")
                             + " · Criteria: " + ", ".join(task["acceptance_criteria_ids"]))
                if task["depends_on"]:
                    lines.append("  Depends on: " + ", ".join(task["depends_on"]))
                for check in task["checks"]:
                    label = json.dumps(check["argv"]) if check["kind"] == "command" else "manual evidence"
                    lines.append(f"  {check['criterion_id']}: {label}")
            for overlap in plan["overlaps"]:
                lines.append("Overlapping scope: " + ", ".join(overlap["tasks"]) + " · "
                             + (", ".join(overlap["files"]) or "Workspace"))
        elif phase == "VERIFIED":
            lines.append("Verified. D1 will receive the saved handoff.")
        self.query_one("#meeting-info", Static).update("\n".join(lines))
        for action, visible in {
            "answer": phase == "AWAITING_HUMAN",
            "review": phase in ("AWAITING_VERIFICATION", "VERIFIED"),
            "resume": phase in ("DISCUSSING", "SYNTHESIZING", "PAUSED_ERROR") and not self.meeting_running,
            "d1": phase == "VERIFIED" and not self.dispatching and
                  (not plan or any(task["state"] == "READY" for task in plan["tasks"])),
            "stop": True,
        }.items():
            self.query_one(f"#meeting-{action}", Button).display = visible

    @work(thread=True, exit_on_error=False)
    def launch_assignment(self, folder: str, task: str, text: str):
        try:
            process, errors = self.api.launch_assignment(folder, task, text)
            self.call_from_thread(self.assignment_started, task)
            self.api.await_controller(process, errors, lambda: self.is_running)
            if not self.is_running:
                return
        except (ControllerError, StorageError, ValueError, OSError) as exc:
            self.call_from_thread(self._add_notice, f"[#f85149]! Dispatch failed: {escape(str(exc))}[/]")
            self.call_from_thread(self.restore_failed_draft, task)
        self.dispatching = False
        self.call_from_thread(self.action_reload)

    def capture_dispatch_draft(self, task):
        self._save_tab_draft()
        name = self.worker_names[self.selected_worker]
        self.dispatch_origins[task] = dict(name=name, submitted=dict(self.tab_drafts[name]),
                                           version=self.draft_versions.get(name,0), cleared=False)

    def _dispatch_draft(self, task, *, failed=False):
        origin = self.dispatch_origins.get(task)
        if origin is None:
            return
        name = origin['name']
        selected = self.worker_names[self.selected_worker] == name
        if selected:
            self._save_tab_draft()
        current = self.tab_drafts.get(name, {})
        if failed:
            if (not origin['cleared'] or current.get('text') or
                    self.draft_versions.get(name,0) != origin['cleared_version']):
                return
            value = origin['submitted']
        else:
            if current != origin['submitted'] or self.draft_versions.get(name,0) != origin['version']:
                return  # the operator already revised the submitted draft
            value = dict(text='',cursor=[0,0])
            origin['cleared'] = True
            origin['cleared_version'] = self.draft_versions.get(name,0)+1
        self.draft_versions[name] = self.draft_versions.get(name,0)+1
        self.tab_drafts[name] = dict(value)
        if self.path.exists():
            try:
                self.api.save_terminal_state(name,value['text'],value['cursor'],focus=False)
                self.draft_persistence_error = False
            except (ControllerError,StorageError,OSError,ValueError):
                self.draft_persistence_error = True
        if selected:
            self._restore_tab_draft()

    def restore_failed_draft(self, task):
        self._dispatch_draft(task,failed=True)

    def assignment_started(self, task):
        self.selected_task = task
        self.pending_run = None
        self.context_files = []
        self._dispatch_draft(task)
        self.query_one('#context-line', Static).update('Describe a change · / commands · @file context')
        self._add_notice(f"[#58a6ff]Dispatched {escape(task)} → D1[/]")

    # --- Prompt & Slash Commands ---
    def on_composer_submitted(self, event: Composer.Submitted):
        if event.input.id != "prompt":
            return
        raw = event.value.strip()
        if not raw:
            return

        prompt = parse_prompt(raw)
        cmd = prompt.command
        if cmd is not None and cmd not in ('task', 'run', 'new'):
            event.input.clear()
        cmd = {'project':'init', 'publish':'accept', 'session':'opencode', 'checkout':'code'}.get(cmd, cmd)

        if cmd is None:
            self.dispatch_direct(prompt.text, prompt.mentions)
        elif cmd in ("task", "run", "new"):
            if prompt.text:
                self.dispatch_direct(prompt.text, prompt.mentions)
            elif cmd == 'new':
                self.dispatch_direct('Describe the development task')
                self.begin_assignment()
            else:
                self._add_notice("[#8b949e]Usage: type your task directly or /task <description>[/]")
        elif cmd == 'runs':
            self.action_history()
        elif cmd == 'progress':
            try:
                runs = self.api.run_history()
                if not runs:
                    self._add_notice('No project runs yet.')
                    return
                report = self.api.progress(prompt.text or runs[-1]['id'])
                total = report['scope'] if report['scope'] is not None else 'scope not set'
                self._add_notice(f"{escape(report['goal'])} · accepted {report['accepted']}/{total}"
                                 f" · {len(report['blocked'])} blocked · {len(report['candidates'])} awaiting review")
            except (ControllerError, StorageError, ValueError, OSError) as exc:
                self._add_notice(escape(str(exc)))
        elif cmd == 'agent':
            if prompt.text.isdigit() and int(prompt.text) in self.worker_names:
                self.action_select_worker(int(prompt.text))
            else:
                self._add_notice('Use /agent 0 for Orchestrator or an existing developer number.')
        elif cmd in ('memory','why','backlog','sprints'):
            try:
                if cmd == 'memory':
                    self._add_notice(escape(str(self.api.export_project_memory())))
                elif cmd in ('backlog','sprints'):
                    records = self.api.agile_state()['stories' if cmd=='backlog' else 'sprints']
                    self._add_notice(escape(json.dumps(records,ensure_ascii=False,indent=2)) if records else 'No '+cmd+' recorded.')
                else:
                    runs = self.api.run_history()
                    if not runs:
                        raise ValueError('No planned run')
                    plan = self.api.task_plan(runs[-1]['id'])
                    task = next((t for t in plan['tasks'] if t['task_id']==prompt.text),None)
                    if task is None:
                        raise ValueError('Unknown planned task; use /why TASK-001')
                    self._add_notice(escape(json.dumps(dict(task,artifact_digest=plan['bundle_digest'],base=plan['base']),indent=2)))
            except (ControllerError,StorageError,ValueError,OSError) as exc:
                self._add_notice(escape(str(exc)))
        elif cmd == 'context':
            self.push_screen(ContextScreen(self.context_files), self.save_context)
        elif cmd == 'refresh':
            self.action_reload()
        elif cmd == "init":
            self.action_project()
        elif cmd in ("stop", "cancel"):
            self.action_stop()
        elif cmd == "allow":
            self._answer_permission("once")
        elif cmd == "deny":
            self._answer_permission("reject")
        elif cmd == "accept":
            self.request_review("accept")
        elif cmd == "revise":
            if prompt.text and self.review:
                task, sha = self.review
                self.apply_review("revise", task, sha, prompt.text)
            else:
                self.request_review("revise")
        elif cmd == "diff":
            self.action_open_diff()
        elif cmd == "code":
            self._open_workspace(session=False)
        elif cmd == "opencode":
            self._open_workspace(session=True)
        elif cmd == "doctor":
            self._add_notice(f"[#8b949e]│ Doctor: {escape(str(self.api.snapshot().doctor))}[/]")
        elif cmd == "export":
            try:
                self._add_notice(f"[#3fb950]✓ Exported snapshot to {escape(str(self.api.export_report()))}[/]")
            except (ControllerError, OSError, StorageError) as exc:
                self._add_notice(f"[#f85149]! {escape(str(exc))}[/]")
        elif cmd in ("meeting", "plan"):
            if self.pending_run or self.meeting_run:
                self.open_meeting()
            else:
                self._add_notice("Submit a project requirement to start a meeting.")
        elif cmd == "artifacts":
            if prompt.text == "export":
                try:
                    destination = self.api.export_meeting(self.meeting_run)
                    self._add_notice(f"Exported verified artifacts to {escape(str(destination))}")
                except (ControllerError, OSError, StorageError, ValueError) as exc:
                    self._add_notice(f"[#f85149]{escape(str(exc))}[/]")
            elif self.meeting_run:
                self.meeting_action("review")
            else:
                self._add_notice("No active meeting artifacts.")
        elif cmd == "plancheck":
            try:
                if not self.meeting_run:
                    raise ValueError("Open a verified Full Cycle plan first.")
                task_id, criterion_id, command = raw.split(maxsplit=1)[1].split(maxsplit=2)
                argv = json.loads(command)
                if not isinstance(argv, list) or not argv or not all(isinstance(arg, str) and arg for arg in argv):
                    raise ValueError("Provide a nonempty JSON array of command arguments.")
                run = self.meeting_run
                identity = self.api.meeting_state(run)["bundle_digest"]
                self.push_screen(ReviewInput(f"Type APPROVE to run {json.dumps(argv)} as a candidate check"),
                                 lambda answer: self.submit_meeting_action(
                                     self.api.approve_plan_check, run, task_id, criterion_id, argv, identity)
                                 if answer == "APPROVE" else None)
            except (IndexError, ControllerError, StorageError, ValueError, OSError) as exc:
                self._add_notice(f"[#f85149]{escape(str(exc))}[/]")
        elif cmd == "skills":
            state = self.api.meeting_state(self.meeting_run) if self.meeting_run else None
            for seat, skills in (state["skills"] if state else {}).items():
                self._add_notice(f"{seat}: {escape(', '.join(skill['id'] for skill in skills) or 'No matched skills')}")
        elif cmd in ('help', ''):
            self.action_commands()
        else:
            self._add_notice(f"[#d29922]! Unknown command /{escape(cmd)}. Type /help.[/]")

    # --- Actions & Inline Buttons ---
    def on_button_pressed(self, event: Button.Pressed):
        bid = event.button.id
        if bid and bid.startswith('worker-'):
            self.action_select_worker(int(bid.split('-')[1]))
        elif bid and bid.startswith('meeting-option-'):
            index = int(bid.rsplit('-',1)[1])
            state = self.api.meeting_state(self.meeting_run)
            question = state and state.get('question')
            if question and question['id'] == event.button.tooltip:
                self.submit_meeting_action(self.api.answer_meeting,self.meeting_run,
                                           question['id'],question['options'][index])
        elif bid == 'add-developer':
            try:
                existing = {row['name'] for row in self.api.roster_state()}
                number = next(n for n in range(4,10000) if f'D{n}' not in existing)
                self.api.add_developer(f'D{number}')
                self._add_notice(f'D{number} added to bench · no native session started.')
                self.action_reload()
            except (ValueError, OSError, StorageError) as exc:
                self._add_notice(escape(str(exc)))
        elif bid == 'run-history':
            self.action_history()
        elif bid == 'jump-latest':
            self.query_one('#stream-scroll', VerticalScroll).scroll_end(animate=False)
        elif bid == 'open-session':
            self._open_workspace(session=True)
        elif bid == 'open-code':
            self._open_workspace(session=False)
        elif bid == 'full-cycle':
            self.open_meeting()
        elif bid and bid.startswith("meeting-"):
            self.meeting_action(bid.removeprefix("meeting-"))
        elif bid == 'direct-build':
            self.api.select_workflow(self.pending_run['id'], 'direct')
            self.begin_assignment()
        elif bid == 'dismiss-triage':
            self.api.select_workflow(self.pending_run['id'], 'dismiss')
            self.pending_run = None
            self.query_one('#triage-card').remove_class('visible')
        if bid == "allow-once":
            self._answer_permission("once")
        elif bid == "deny-edit":
            self._answer_permission("reject")
        elif bid == "btn-accept":
            self.request_review("accept")
        elif bid == "btn-revise":
            self.request_review("revise")
        elif bid == "show-diff":
            self.action_open_diff()

    def _answer_permission(self, decision: str):
        if not self.permission_key:
            self._add_notice("[#8b949e]No pending permission request.[/]")
            return
        try:
            self.api.answer_permission(self.permission_key, decision)
        except (ControllerError, ValueError, StorageError) as exc:
            self._add_notice(f"[#f85149]! {escape(str(exc))}[/]")
        self.action_reload()

    def _open_workspace(self, session: bool):
        if not self.selected_task:
            self._add_notice("[#8b949e]No active task workspace yet.[/]")
            return
        try:
            self.api.open_workspace(self.selected_task, session=session)
        except (ControllerError, StorageError, ValueError, OSError) as exc:
            self._add_notice(f"[#f85149]! {escape(str(exc))}[/]")

    def action_select_worker(self, worker: int):
        if worker not in self.worker_names:
            return
        if not isinstance(self.screen, ModalScreen):
            self._save_tab_draft()
            self.selected_worker = worker
            if worker > 1:
                self.selected_task = None
            self._restore_tab_draft()
            self._save_tab_draft()
            self.action_reload()

    def action_open_diff(self):
        if self.selected_diff:
            self.push_screen(DiffScreen(*self.selected_diff))
        else:
            self._add_notice("[#8b949e]No candidate diff available.[/]")

    def action_stop(self):
        if isinstance(self.screen, ModalScreen) or not self.path.exists():
            return
        if self.meeting_run:
            self.meeting_action("stop")
            return
        self.push_screen(
            ReviewInput("Type STOP to interrupt active DevOS sessions"),
            self.confirm_stop,
        )

    def confirm_stop(self, answer: str | None):
        if answer != "STOP":
            return
        try:
            result = self.api.stop_all()
            if any(item["state"] == "CANCELLED_UNCONFIRMED" for item in result):
                self._add_notice("[#d29922]! CANCELLED_UNCONFIRMED — slot remains occupied.[/]")
            else:
                self._add_notice("[#d29922]Stop requested. Waiting for session confirmation.[/]" if result else "[#8b949e]No active session.[/]")
        except (ControllerError, ValueError, StorageError) as exc:
            self._add_notice(f"[#f85149]! {escape(str(exc))}[/]")
        self.action_reload()

    def request_review(self, action: str):
        if not self.review:
            self._add_notice("[#8b949e]No candidate is awaiting review.[/]")
            return
        task, sha = self.review
        instruction = (
            f"Revision feedback for {task}"
            if action == "revise"
            else f"Type ACCEPT to publish {task} at {sha[:7]} to devos-reviewed"
        )

        def submitted(answer):
            if answer and (action == "revise" or answer == "ACCEPT"):
                self.apply_review(action, task, sha, answer)

        self.push_screen(ReviewInput(instruction), submitted)

    @work(thread=True, exit_on_error=False)
    def apply_review(self, action: str, task: str, sha: str, answer: str):
        try:
            if action == "accept":
                self.api.accept_task(task, sha)
            else:
                self.api.launch_revision(task, answer, sha)
        except (ValueError, OSError, StorageError) as exc:
            self.call_from_thread(self._add_notice, f"[#f85149]! {escape(str(exc))}[/]")
        self.call_from_thread(self.action_reload)

    # --- Journal Poller & Projection ---
    def _update_stream_from_journal(self):
        report, _ = self.api.dashboard_state()
        accepted = {t['id'] for t in report['local_tasks'] if t['state'] == 'Accepted'}
        key = (self.selected_worker, self.selected_task, tuple(sorted(accepted)))
        if self.stream_key != key:
            self.stream_key = key
            self.latest_seq = 0
            self.stream_blocks = []
            self.journal_blocks = []

        while events := self.api.stream(self.latest_seq):
            for ev in events:
                if ev.task not in accepted and (self.selected_worker == 0 or (self.selected_worker == 1 and ev.task == self.selected_task)):
                    self.journal_blocks.append(self._format_event(ev))
            self.latest_seq = events[-1].seq
        summaries = [f"[#3fb950]✓ {escape(t['id'])} · Published {escape((t['candidate'] or '')[:7])}[/]"
                     for t in report['local_tasks'] if t['id'] in accepted]
        runs = self.api.run_history()
        if runs:
            numbered = [r for r in runs if r['state'] == 'Accepted']
            summaries = [f"[#3fb950]▸ Run #{r['number']} · Published {(r['candidate'] or '')[:7]}[/]  {escape(r['request'].splitlines()[0][:80])}"
                         for r in numbered] + [line for t, line in zip((t for t in report['local_tasks'] if t['id'] in accepted), summaries)
                                                if t['id'] not in {r['task'] for r in numbered}]
            latest = runs[-1]
            if latest['state'] != 'Accepted':
                summaries += [f"\n[bold]You · Run #{latest['number']}[/]\n{escape(latest['request'])}\n"]
        if self.selected_worker > 1:
            summaries = [f'{self.worker_names[self.selected_worker]} · No native session bound. Live execution currently supports D1 only.']
        activity = self.api.task_activity(self.selected_task) if self.selected_worker <= 1 and self.selected_task not in accepted else []
        self.stream_blocks = summaries + self.journal_blocks[-200:]
        if report.get('delivery'):
            self.stream_blocks += ['\n[bold]Offline delivery history[/]']
            self.stream_blocks += [escape(f"{item.get('task', '')} · {item['state']} · {item.get('detail', '')}")
                                   for item in report['delivery']]
        self.query_one('#worker-activity').set_class(bool(activity), 'visible')
        self.query_one('#worker-output', Static).update('\n'.join(activity))
        self._render_stream()

    def _format_event(self, ev) -> str:
        t = ev.type
        p = ev.payload or {}
        summary = " ".join(
            str(p[k]) for k in ("seat", "message", "tool", "state", "resources", "decision", "exit", "base", "tracked_count", "artifacts", "scope") if k in p
        )
        if "candidate" in p:
            summary = f"{summary} cand:{str(p['candidate'])[:7]}".strip()
        label = escape(t.replace("_", " ").title())
        detail = escape(summary)

        if t == "TOOL_OBSERVED":
            return f"  [#8b949e]▸ {detail or label}[/]"
        if t == "INTEGRATION_PUBLISHED":
            return f"[#3fb950]✓ {label}[/]  [#8b949e]{detail}[/]"
        if t in ("PERMISSION_REQUESTED", "TASK_BLOCKED", "CANCEL_UNCONFIRMED"):
            return f"[#d29922]! {label}[/]  {detail}"
        return f"[#58a6ff]● {label}[/]  [#8b949e]{detail}[/]"

    def action_reload(self):
        if isinstance(self.screen, ModalScreen) or not self.query('#attention'):
            return
        self.review = None
        self.selected_diff = None
        attention = self.query_one("#attention", Static)
        attention.remove_class("visible")

        if not self.path.exists():
            self.query_one("#chrome-top", Static).update("[bold #58a6ff]◆ devos[/] · [#8b949e]No project open (Ctrl+P)[/]")
            self._render_stream()
            return

        try:
            report, setup = self.api.dashboard_state()
            snap = self.api.snapshot()
            tasks = report["local_tasks"]
            if self.selected_worker <= 1 and tasks and (self.selected_task not in {t["id"] for t in tasks} or tasks[-1]["state"] != "Accepted"):
                self.selected_task = tasks[-1]["id"]

            proj_name = Path(setup[0]).name if setup else (Path(tasks[-1]["project"]).name if tasks else "unnamed")
            active_task = next((t for t in tasks if t["id"] == self.selected_task), None)
            runs = self.api.run_history()
            current_run = runs[-1] if runs else None
            if current_run:
                progress = self.api.progress(current_run['id'])
                scope = progress['scope'] if progress['scope'] is not None else '?'
                self.query_one('#progress-line', Static).update(
                    f"Accepted tasks {progress['accepted']}/{scope} · {len(progress['blocked'])} blocked · "
                    f"{len(progress['candidates'])} awaiting review")
            else:
                self.query_one('#progress-line', Static).update('No run · scope not set')
            self.render_meeting(current_run)
            if not self.restored_run:
                self.restored_run = True
                if current_run and current_run['state'] in ('Awaiting workflow', 'BLOCKED_NOT_IMPLEMENTED'):
                    self.pending_run = dict(current_run, folder=current_run['project'],
                                            files=json.loads(current_run['scopes']), artifacts=json.loads(current_run['artifacts']))
                    self.pending_description = current_run['request']
                    self.query_one('#prompt', Composer).load_text(current_run['request'])
            run_label = f"Run #{current_run['number']}" if current_run else 'Ready'
            sha_str = ""
            if active_task:
                base = (active_task["base"] or "")[:7]
                cand = (active_task["candidate"] or "pending")[:7]
                sha_str = f" · [#8b949e]head:{cand}[/]" if active_task['state'] == 'Accepted' else f" · [#8b949e]base:{base} → cand:{cand}[/]"
            elif current_run and current_run.get('base'):
                sha_str = f" · head:{current_run['base'][:7]}"

            usage_color = "#d29922" if str(snap.usage).upper() == "UNKNOWN" else "#3fb950"
            self.query_one("#chrome-top", Static).update(
                f"[bold #58a6ff]◆ devos[/] · [bold]{escape(proj_name)}[/] · "
                f"{run_label} · {escape(current_run['state'] if current_run else snap.phase.title())}{sha_str} · usage [{usage_color}]{escape(str(snap.usage))}[/]"
            )

            for row in self.api.roster_state():
                idx = int(row['name'][1:])
                if idx not in self.worker_names:
                    self.worker_names[idx] = row['name']
                    self.query_one('#worker-bar').mount(Button(f"{row['name']} · {row['state'].upper()}", id=f'worker-{idx}'))
            for idx in self.worker_names:
                if not self.query(f'#worker-{idx}'):
                    continue
                button = self.query_one(f'#worker-{idx}', Button)
                button.set_class(self.selected_worker == idx, 'selected')
                if idx == 1:
                    w = snap.workers[idx - 1]
                    button.label = f"{w['id']} \u00b7 {w['state']}"
            self.query_one('#stream-heading', Static).update(
                'ORCHESTRATOR · RUN ACTIVITY' if self.selected_worker == 0 else f"{self.worker_names[self.selected_worker]} · {self.selected_task or 'No assigned task'}")
            session_button = self.query_one('#open-session', Button)
            session_button.disabled = not bool(active_task and active_task.get('session')) or bool(
                active_task and active_task.get('workspace_scope'))
            session_button.tooltip = ('Workspace edit approvals run through DevOS. Select D1 to view the session activity.'
                                      if active_task and active_task.get('workspace_scope') else None)
            self.query_one('#open-code', Button).disabled = not bool(active_task)

            # Inline Permission Card
            perm_card = self.query_one("#permission-card")
            self.permission_key = None
            perm_lines = []
            for row in self.api.read_permissions(self.selected_task):
                if row["state"] == "pending":
                    if time.time() - row["observed"] > 10:
                        perm_lines.append(f"[#d29922]Connection unconfirmed[/] · {escape(row['action'])}")
                    elif self.permission_key is None:
                        self.permission_key = (row["server"], row["session"], row["request"])
                        perm_lines.append(
                            f"[bold #d29922]Permission Required[/] · {escape(row['task'])} ({escape(row['session'])})\n"
                            f"Action: [bold]{escape(row['action'])}[/] {escape(str(row['resources']))}"
                        )
            if perm_lines:
                self.query_one("#permission-info", Static).update("\n".join(perm_lines))
                perm_card.add_class("visible")
            else:
                perm_card.remove_class("visible")

            self.query_one('#allow-once', Button).disabled = self.permission_key is None
            self.query_one('#deny-edit', Button).disabled = self.permission_key is None

            # Inline Candidate Review Card
            rev_card = self.query_one("#review-card")
            if active_task and active_task["state"] == "Awaiting review":
                self.review = (active_task["id"], active_task["candidate"])
                if active_task["candidate"] and active_task["patch"]:
                    self.selected_diff = (active_task["candidate"], active_task["patch"])
                header = (
                    f"[bold #58a6ff]Candidate Review[/] · {escape(active_task['id'])} · "
                    f"base {escape(active_task['base'][:7])} → cand {escape(active_task['candidate'][:7])}\n"
                )
                checks = self.api.candidate_checks(active_task['id'], active_task['candidate'])
                if active_task.get("scope"):
                    header += escape(active_task["scope"]) + "\n"
                header += ('Checks: ' + ' · '.join('PASS' if check.get('exit') == 0 else f"FAIL (exit {check.get('exit')})" for check in checks) + '\n') if checks else 'Checks: no results recorded for this candidate\n'
                diff_preview = _format_diff(active_task["patch"] or "", max_lines=14)
                self.query_one("#review-info", Static).update(header + diff_preview)
                rev_card.add_class("visible")
            else:
                rev_card.remove_class("visible")

            self._update_stream_from_journal()
            if self.pending_run and not self.dispatching:
                self._show_triage()
        except NoMatches:
            return
        except ControllerError as exc:
            attention.update(f"{exc.code}: {exc}")
            attention.add_class("visible")
        except StorageError as exc:
            msg = "DB_BUSY — waiting for controller database" if any(w in str(exc).lower() for w in ("locked", "busy")) else str(exc)
            attention.update(msg)
            attention.add_class("visible")
        except (ValueError, OSError) as exc:
            attention.update(f"Project unavailable: {exc}")
            attention.add_class("visible")


Dashboard = DevOSApp
