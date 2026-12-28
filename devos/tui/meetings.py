"""Artifacts-first entry point using the same persistent local controller."""
import os
from pathlib import Path

from textual.app import App, ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Static, TextArea, ListView, ListItem, Label, Collapsible

from ..ipc import OperatorClient, ensure_controller
from .project_setup import ProjectSetup


class MeetingsApp(App):
    TITLE='DevOS'
    CSS='''
    Screen { background: #0d1117; color: #c9d1d9; overflow-y: auto; }
    #title { height: 2; padding: 0 2; background: #161b22; }
    #run-status { height: auto; max-height: 8; padding: 0 2; color: #d29922; }
    #activity-scroll { height: 1fr; min-height: 5; border: solid #30363d; }
    #activity { height: auto; padding: 1 2; }
    #artifact-list { height: 7; border: solid #30363d; }
    #artifact-pane { display: none; height: auto; }
    #artifact-preview { height: 6; }
    #human-input { height: 3; }
    .actions { height: 3; }
    .actions Button { min-width: 6; width: auto; padding: 0 1; }
    #notice { height: auto; max-height: 4; color: #f85149; }
    '''
    BINDINGS=[('ctrl+q','quit','Quit'),('ctrl+p','project','Project'),('ctrl+x','pause','Pause')]

    def __init__(self,state_dir=None,*,bootstrap=True):
        super().__init__()
        self.state_dir=Path(state_dir or Path(os.environ.get('LOCALAPPDATA',Path.home()/'.local/share'))/'DevOS'/'controller')
        self.bootstrap=bootstrap; self.client=None; self.project=None; self.run_snapshot=None; self.artifact=None; self.rendered=None
        self.agent_filter=None

    def compose(self)->ComposeResult:
        yield Static('DevOS · API meeting team / dedicated orchestrator · coding not started',id='title',markup=False)
        yield Static('',id='notice',markup=False)
        with Horizontal(classes='actions'):
            yield Button('Project',id='project')
            yield Button('Continue',id='continue-run')
            yield Button('New meeting',id='new-run')
            yield Button('Pause',id='pause-run',variant='warning')
            yield Button('Resume',id='resume-run',variant='success')
        yield Static('No project selected',id='run-status',markup=False)
        with VerticalScroll(id='activity-scroll'):
            yield Static('',id='activity',markup=False)
        with Collapsible(title='Artifacts · expand to view and approve',collapsed=True,id='artifact-pane'):
            yield ListView(id='artifact-list')
            yield TextArea(read_only=True,id='artifact-preview')
            with Horizontal(classes='actions'):
                yield Button('Open in editor',id='open-artifact')
                yield Button('Import edit',id='import-artifact')
                yield Button('Approve selected',id='approve-artifact',variant='success')
        yield Static('Question, insight or answer · Send pauses the whole run. Answer pending questions, then Resume.',markup=False)
        yield TextArea(id='human-input')
        with Horizontal(classes='actions'):
            yield Button('Send / answer',id='send-human',variant='primary')
            yield Button('Meeting',id='view-all')
            for name in ('Orchestrator','D1','D2','D3'): yield Button(name,id='view-'+name.lower())

    def notice(self,text):
        if self.query('#notice'):
            self.query_one('#notice',Static).update(str(text))

    def on_mount(self):
        try:
            self.client=ensure_controller(self.state_dir) if self.bootstrap else OperatorClient(self.state_dir)
            projects=self.client.list_projects()
            if projects:
                self.project=projects[-1]
                runs=self.client.list_project_runs(self.project['id'])
                if runs:
                    self.run_snapshot=runs[-1]
                    self.notice('Saved run loaded. Choose Continue saved run or New meeting; no API call resumes automatically.')
                    self.refresh_run()
                else: self.action_project()
            else: self.action_project()
            self.set_interval(.5,self.refresh_run)
        except Exception as exc: self.notice(exc)

    def action_project(self): self.push_screen(ProjectSetup(),self.save_project)

    def save_project(self,result):
        if not result: return
        try:
            self.project=self.client.register_project(*result)
            runs=self.client.list_project_runs(self.project['id'])
            if runs and runs[-1]['phase']!='ARTIFACTS_APPROVED' and runs[-1]['status']!='ARCHIVED':
                self.run_snapshot=runs[-1]; self.notice('Existing run loaded; choose Continue or New meeting.')
            else: self.run_snapshot=self.client.start_project_run(self.project['id'])
            self.rendered=None; self.refresh_run()
        except Exception as exc:
            self.notice(exc)
            self.query_one('#run-status',Static).update('Meeting has not started. Resolve the error above and submit the project again.')

    def refresh_run(self):
        if not self.run_snapshot or not self.project or not self.query('#run-status'): return
        try:
            state=self.client.run_state(self.project['id'],self.run_snapshot['id']); self.run_snapshot=state
            questions='\n'.join(q['speaker']+': '+q['text']+(' ['+' / '.join(q['options'])+']' if q['options'] else '') for q in state['questions'])
            stage=state['queue'][state['cursor']][0] if state['cursor']<len(state['queue']) else 'complete'
            self.query_one('#run-status',Static).update(f'{self.project["name"]} · {state["phase"]} · {state["status"]} · {stage}\n'+questions+'\n'+(state['error'] or ''))
            activity='\n\n'.join(f'{e["speaker"]} · {e["kind"]}\n{e["text"]}' for e in state['history'][-100:]
                                 if self.agent_filter is None or e['speaker'].lower()==self.agent_filter)
            if state['inflight']:
                agent=state['queue'][state['cursor']][1]
                activity+=f'\n\n{agent} · {stage} · waiting for the external provider response. Pause remains available.'
            elif not activity:
                activity='Project registered. Meeting is starting; waiting for the orchestrator to prepare the team.'
            self.query_one('#activity',Static).update(activity)
            self.query_one('#artifact-pane').display=bool(state['artifacts'])
            signature=[(a['name'],a['digest'],a['approved']) for a in state['artifacts']]
            if signature!=self.rendered:
                self.rendered=signature
                listing=self.query_one('#artifact-list',ListView); listing.clear()
                for a in state['artifacts']:
                    listing.append(ListItem(Label(a['name']+(' · APPROVED' if a['approved'] else ' · awaiting approval' if a['required'] else ' · evidence'),markup=False)))
        except Exception as exc: self.notice(exc)

    def on_list_view_selected(self,event):
        if event.list_view.id=='artifact-list' and self.run_snapshot and event.list_view.index is not None:
            self.artifact=self.run_snapshot['artifacts'][event.list_view.index]
            self.query_one('#artifact-preview',TextArea).load_text(self.artifact['content'])

    def action_pause(self):
        if self.run_snapshot:
            state=self.run_snapshot
            self.client.interrupt_run(self.project['id'],state['id'],'stop','Human requested pause',state['epoch'])
            self.refresh_run()

    def on_button_pressed(self,event):
        try:
            name=event.button.id
            if name=='project': self.action_project(); return
            if not self.run_snapshot: return
            state=self.run_snapshot; args=(self.project['id'],state['id'])
            if name=='pause-run': self.action_pause()
            elif name=='resume-run': self.client.resume_run(*args,state['epoch'])
            elif name=='continue-run':
                self.client.recover_run(*args,'continue')
                self.refresh_run(); self.notice('Run recovered. Answer questions if present, then select Resume.')
            elif name=='new-run':
                self.client.recover_run(*args,'new')
                self.run_snapshot=self.client.start_project_run(self.project['id'])
            elif name=='send-human':
                box=self.query_one('#human-input',TextArea); text=box.text
                if not text.strip(): return
                if state['questions']:
                    self.client.answer_run_question(*args,state['questions'][0]['id'],text,state['epoch'])
                else: self.client.interrupt_run(*args,'insight',text,state['epoch'])
                box.clear()
            elif name=='approve-artifact' and self.artifact:
                self.client.approve_artifact(*args,self.artifact['name'],self.artifact['digest'],state['epoch'])
            elif name=='import-artifact' and self.artifact:
                self.client.import_artifact_edit(*args,self.artifact['name'],self.artifact['digest'],state['epoch'])
                self.artifact=None
                self.notice('Edit recorded as a proposal; Resume to regenerate and review affected artifacts.')
            elif name=='open-artifact' and self.artifact:
                result=self.client.open_artifact(*args,self.artifact['name'])
                if not result['opened']:
                    self.notice('VS Code command unavailable; use the preview or open '+result['path'])
            elif name and name.startswith('view-'):
                who=name[5:]
                self.agent_filter=None if who=='all' else who
            self.refresh_run()
        except Exception as exc: self.notice(exc)
