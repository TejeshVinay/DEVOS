"""Authenticated operator facade for registered projects and background meetings."""
from pathlib import Path
from threading import Lock, Thread

from .projects import ProjectRegistry
from .provider_config import load_provider_config
from .orchestration.provider import StructuredProvider
from .run_control import RunDriver

READS={'list_projects','list_project_runs','run_state','artifact_content'}
WRITES={'register_project','start_project_run','interrupt_run','answer_run_question','resume_run','approve_artifact','recover_run','import_artifact_edit','open_artifact'}


class MeetingService:
    def __init__(self,root,provider=None):
        self.registry=ProjectRegistry(root)
        from threading import RLock
        self.provider=provider; self.jobs={}; self.lock=RLock()

    def driver(self,project_id,live=False):
        if live and self.provider is None:
            self.provider=StructuredProvider(load_provider_config())
        return RunDriver(self.registry.get(project_id),self.provider)

    def list_projects(self): return self.registry.list_projects()
    def register_project(self,*args): return self.registry.register(*args)
    def list_project_runs(self,project_id): return self.driver(project_id).list_runs()
    def run_state(self,project_id,run): return self.driver(project_id).state(run)

    def _launch(self,driver,run):
        with self.lock:
            if any(thread.is_alive() for thread in self.jobs.values()):
                raise ValueError('Another meeting call is active; wait for it to settle')
            thread=Thread(target=driver.advance,args=(run,),daemon=True,name='devos-meeting-'+run[:8])
            self.jobs[run]=thread; thread.start()

    def start_project_run(self,project_id):
        with self.lock:
            if any(thread.is_alive() for thread in self.jobs.values()):
                raise ValueError('Another meeting is active; finish or pause it first')
            driver=self.driver(project_id,live=True)
            run=driver.create(); self._launch(driver,run['id']); return run

    def interrupt_run(self,project_id,run,kind,text,epoch):
        return self.driver(project_id).interrupt(run,kind,text,epoch)

    def answer_run_question(self,project_id,run,question,text,epoch):
        return self.driver(project_id).answer(run,question,text,epoch)

    def resume_run(self,project_id,run,epoch):
        with self.lock:
            if any(thread.is_alive() for thread in self.jobs.values()):
                raise ValueError('Another meeting call is active; wait for it to settle')
            driver=self.driver(project_id,live=True)
            state=driver.resume(run,epoch); self._launch(driver,run); return state

    def approve_artifact(self,project_id,run,name,digest,epoch):
        return self.driver(project_id).approve(run,name,digest,epoch)

    def import_artifact_edit(self,project_id,run,name,digest,epoch):
        return self.driver(project_id).import_edit(run,name,digest,epoch)

    def artifact_content(self,project_id,run,name):
        state=self.driver(project_id).state(run)
        artifact=next((a for a in state['artifacts'] if a['name']==name),None)
        if not artifact: raise ValueError('Unknown artifact')
        return artifact

    def open_artifact(self,project_id,run,name):
        import shutil
        import subprocess
        artifact=self.artifact_content(project_id,run,name)
        path=Path(artifact['path'])
        if path.is_symlink() or not path.is_file(): raise ValueError('Artifact projection unavailable')
        code=shutil.which('code')
        if not code: return dict(opened=False,path=str(path))
        subprocess.Popen([code,'--reuse-window',str(path)],shell=False)
        return dict(opened=True,path=str(path))

    def recover_run(self,project_id,run,choice):
        driver=self.driver(project_id)
        with driver.db() as db:
            state=driver._get(db,run)
            if db.execute("SELECT 1 FROM api_turn WHERE id LIKE ? AND status='SENDING'",(run+':%',)).fetchone():
                raise ValueError('Uncertain provider call requires reconciliation; it will not be replayed')
            if state['inflight']:
                record=db.execute('SELECT status FROM api_turn WHERE id=?',(state['inflight'],)).fetchone()
                if not record or record[0]!='COMPLETED':
                    raise ValueError('Uncertain provider call requires reconciliation; it will not be replayed')
                state['inflight']=None
            if choice=='new':
                state['status']='ARCHIVED'; driver._save(db,state)
            elif choice=='continue':
                state['status']='PAUSED'; driver._save(db,state)
            else: raise ValueError('Choose new or continue')
        return state
