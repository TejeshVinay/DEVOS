"""Operator-facing controls; all execution goes through ControllerAPI."""
import json

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, ListItem, ListView, Static, TextArea

from ..controller import ControllerAPI


COMMANDS = {
    'progress': 'Show accepted scope, blockers and candidate reviews for a run',
    'help': 'Browse commands and keyboard shortcuts',
    'project': 'Open or edit project setup',
    'runs': 'Browse persisted run history',
    'agent': 'Inspect a developer: /agent 0 (orchestrator), /agent 2 (D2), etc.',
    'memory': 'Export approved project memory (no model call)',
    'why': 'Show a planned task contract: /why TASK-001',
    'backlog': 'Inspect ordered stories and their acceptance criteria',
    'sprints': 'Inspect sprint goals, accepted scope and carryover',
    'context': 'Attach project-relative reference files',
    'new': 'Prepare a scoped development task',
    'diff': 'Inspect candidate changes',
    'revise': 'Request changes: /revise <feedback>',
    'publish': 'Review and confirm exact candidate publication',
    'session': 'Open the selected OpenCode session',
    'code': 'Open the selected checkout in VS Code',
    'allow': 'Allow the displayed permission once',
    'deny': 'Deny the displayed permission',
    'stop': 'Request execution stop',
    'doctor': 'Inspect environment diagnostics',
    'refresh': 'Refresh controller state',
    'export': 'Export a diagnostic snapshot',
    'meeting': 'Start or resume the current planning discussion',
    'artifacts': 'Review planning artifacts. Use /artifacts export to save verified files.',
    'plancheck': 'Approve a planned check: /plancheck TASK-001 AC-001 ["python", "-m", "unittest"]',
    'skills': 'Show skills bound for the current meeting',
}


class Composer(TextArea):
    """Enter submits; Alt+Enter inserts a newline without losing the draft."""
    BINDINGS = [
        Binding('enter', 'submit', 'Send', priority=True),
        Binding('alt+enter', 'newline', 'New line', priority=True),
    ]

    class Submitted(Message):
        def __init__(self, composer):
            super().__init__()
            self.input = composer
            self.value = composer.text

    @property
    def value(self):
        return self.text

    @value.setter
    def value(self, value):
        self.load_text(value)

    def action_submit(self):
        self.post_message(self.Submitted(self))

    def action_newline(self):
        self.insert('\n')


class CommandScreen(ModalScreen):
    BINDINGS = [('escape', 'dismiss', 'Close')]

    def compose(self) -> ComposeResult:
        with Vertical(id='command-dialog', classes='dialog'):
            yield Static('Command center', classes='dialog-title')
            yield Input(placeholder='Find a command…', id='command-search')
            yield ListView(id='command-list')
            yield Static('↑ ↓ navigate · Enter select · Escape close', classes='muted')

    def on_mount(self):
        self.populate('')
        self.query_one(Input).focus()

    def populate(self, query):
        self.names = [name for name, detail in COMMANDS.items()
                      if query.lower().lstrip('/') in f'{name} {detail}'.lower()]
        listing = self.query_one(ListView)
        listing.clear()
        listing.extend(ListItem(Label(f'/{name}  —  {COMMANDS[name]}', markup=False)) for name in self.names)
        listing.index = 0 if self.names else None

    def on_input_changed(self, event: Input.Changed):
        self.populate(event.value)

    def on_input_submitted(self):
        if self.names:
            self.dismiss(self.names[0])

    def on_key(self, event):
        if event.key == 'down' and isinstance(self.focused, Input):
            self.query_one(ListView).focus()
            event.stop()
            event.prevent_default()

    def on_list_view_selected(self, event: ListView.Selected):
        self.dismiss(self.names[event.list_view.index])


class AssignmentScreen(ModalScreen):
    BINDINGS = [('escape', 'dismiss', 'Cancel')]

    def __init__(self, task, description='', files=(), run=None):
        super().__init__()
        self.task_id, self.description, self.files, self.run_record = task, description, files, run

    def compose(self):
        with Vertical(classes='dialog', id='assignment-dialog'):
            yield Static('Direct Build · Confirm assignment', classes='dialog-title')
            yield Static('D1 · Private checkout · OpenCode configured model', classes='muted')
            with VerticalScroll(id='assignment-fields'):
                yield Static('Task description', classes='field-label')
                yield TextArea(self.description, id='task-description')
                yield Static('Allowed files (optional — leave blank to let D1 create/edit files in this project)', classes='field-label')
                yield TextArea('\n'.join(self.files), id='task-files')
                yield Static('Acceptance checks · JSON argument arrays (optional)', classes='field-label')
                yield Input(value='[]', id='task-checks')
            yield Static('', id='assignment-error', markup=False)
            with Horizontal(classes='card-actions'):
                yield Button('Start build', id='dispatch', variant='primary')
                yield Button('Cancel', id='cancel-assignment')

    def on_button_pressed(self, event):
        if event.button.id == 'cancel-assignment':
            self.dismiss(None)
        elif event.button.id == 'dispatch':
            try:
                body = self.query_one('#task-description', TextArea).text.strip()
                files = self.query_one('#task-files', TextArea).text.splitlines()
                meta = dict(id=self.task_id, files=[p.strip() for p in files if p.strip()], depends=[],
                            checks=json.loads(self.query_one('#task-checks', Input).value))
                if self.run_record:
                    meta['run'] = self.run_record['id']
                    if self.run_record.get('base'):
                        meta['base'] = self.run_record['base']
                text = '---\n' + json.dumps(meta) + '\n---\n' + body
                ControllerAPI.validate_assignment(text)
                self.dismiss(text)
            except ValueError as exc:
                self.query_one('#assignment-error', Static).update(str(exc))


class HistoryScreen(ModalScreen):
    BINDINGS = [('escape', 'dismiss', 'Close')]

    def __init__(self, runs):
        super().__init__()
        self.runs = runs

    def compose(self):
        with Vertical(classes='dialog', id='history-dialog'):
            yield Static('Run history', classes='dialog-title')
            yield Static('Select a run to inspect its saved request and result. Escape returns to live activity.', classes='muted')
            yield ListView(*(ListItem(Label(
                f"Run #{r['number']} · {r['state']} · {(r['candidate'] or r['base'] or 'uninitialized')[:7]}",
                markup=False)) for r in self.runs), id='history-list')
            with VerticalScroll(id='history-detail-scroll'):
                yield Static('No saved runs yet.' if not self.runs else 'Select a run above.',
                             id='history-detail', markup=False)

    def on_list_view_selected(self, event):
        run = self.runs[event.list_view.index]
        self.query_one('#history-detail', Static).update(
            f"Run #{run['number']} · {run['state']}\nBase: {run['base'] or 'Not initialized'}\n"
            f"Candidate: {run['candidate'] or 'None'}\nTask: {run['task'] or 'Not dispatched'}\n\n{run['request']}")


class ContextScreen(ModalScreen):
    BINDINGS = [('escape', 'dismiss', 'Cancel')]

    def __init__(self, files):
        super().__init__()
        self.files = files

    def compose(self):
        with Vertical(classes='dialog'):
            yield Static('Reference context', classes='dialog-title')
            yield Static('One project-relative file per line. References do not grant edit permission.', classes='muted')
            yield TextArea('\n'.join(self.files), id='context-files')
            yield Static('', id='context-error', markup=False)
            yield Button('Save context', id='save-context', variant='primary')

    def on_button_pressed(self):
        files = list(dict.fromkeys(p.strip() for p in self.query_one(TextArea).text.splitlines() if p.strip()))
        if any(p.startswith(('/', '\\')) or ':' in p or '..' in p.replace('\\', '/').split('/') for p in files):
            self.query_one('#context-error', Static).update('Use project-relative files without parent traversal.')
            return
        self.dismiss(files)
