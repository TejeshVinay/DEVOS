"""Centered project intake; saving is an explicit start of API meeting work."""
from pathlib import Path
from textual.containers import Vertical, Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, TextArea, Static, Button


class ProjectSetup(ModalScreen):
    DEFAULT_CSS='''
    ProjectSetup { align: center middle; }
    #project-setup { width: 82; max-width: 95%; height: 90%; max-height: 34; padding: 1 2; border: solid #58a6ff; background: #161b22; }
    #project-fields { height: 1fr; }
    #project-description { height: 5; }
    #setup-error { color: #f85149; height: auto; }
    #project-actions { height: 3; }
    '''
    def compose(self):
        with Vertical(id='project-setup'):
            yield Static('DevOS · Start a project')
            with VerticalScroll(id='project-fields'):
                yield Static('Project name'); yield Input(id='project-name')
                yield Static('Existing project folder'); yield Input(str(Path.cwd()),id='project-location')
                yield Static('Description / product brief'); yield TextArea(id='project-description')
                yield Static('Related files · paths separated by | (optional)'); yield Input(id='project-attachments')
                yield Static('Git repository URL · metadata only, no automatic clone/push'); yield Input(id='project-repo')
                yield Static('Starts external API meeting calls. No coding workers are launched.')
            yield Static('',id='setup-error',markup=False)
            with Horizontal(id='project-actions'):
                yield Button('Save & start meeting',id='start-meeting',variant='primary')
                yield Button('Cancel',id='cancel-setup')

    def on_button_pressed(self,event):
        if event.button.id=='cancel-setup': self.dismiss(None)
        if event.button.id=='start-meeting':
            result=(self.query_one('#project-name',Input).value,self.query_one('#project-location',Input).value,
                self.query_one('#project-description',TextArea).text,
                [p.strip() for p in self.query_one('#project-attachments',Input).value.split('|') if p.strip()],
                self.query_one('#project-repo',Input).value or None)
            if not all(str(v).strip() for v in result[:3]):
                self.query_one('#setup-error',Static).update('Enter a name, existing folder and description'); return
            self.dismiss(result)
