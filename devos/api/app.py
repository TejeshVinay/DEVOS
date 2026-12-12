"""FastAPI browser adapter; all effects go through the application gateway."""
import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from ..application.gateway import MeetingGateway
from ..controller import ControllerError
from ..ipc import IPCError, ensure_controller
from .security import BrowserSession
from .schemas import Session, Project, Command, EpochCommand, Interaction, Answer, Recovery, Artifact, ArtifactName


def create_app(client=None,*,origin='http://127.0.0.1:8765',state_dir=None):
    root=Path(state_dir or Path(os.environ.get('LOCALAPPDATA',Path.home()/'.local/share'))/'DevOS'/'controller')
    if client is None: client=ensure_controller(root)
    if hasattr(client,'registry'): root=client.registry.root
    gateway=MeetingGateway(client,root/'web-commands.sqlite')
    session=BrowserSession(); app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    app.state.bootstrap_token=session.bootstrap; app.state.gateway=gateway
    assets=Path(__file__).resolve().parents[1]/'web'/'static'
    host=urlsplit(origin).netloc

    @app.middleware('http')
    async def protect(request,call_next):
        if request.headers.get('host')!=host:
            return JSONResponse({'detail':'Invalid Host'},status_code=403)
        supplied=request.headers.get('origin')
        if supplied and supplied!=origin:
            return JSONResponse({'detail':'Cross-origin request denied'},status_code=403)
        if request.url.path.startswith('/api/'):
            bootstrap=request.url.path=='/api/session' and request.method=='POST'
            if not bootstrap and not session.authenticated(request.cookies.get('devos_session')):
                return JSONResponse({'detail':'Open the private launch URL to authenticate'},status_code=401)
            if request.method=='POST':
                if supplied!=origin or not request.headers.get('content-type','').startswith('application/json'):
                    return JSONResponse({'detail':'Same-origin JSON required'},status_code=403)
                if request.url.path!='/api/session' and request.headers.get('x-csrf-token')!=session.csrf:
                    return JSONResponse({'detail':'Invalid CSRF token'},status_code=403)
                chunks=[]; total=0
                async for chunk in request.stream():
                    total+=len(chunk)
                    if total>65536: return JSONResponse({'detail':'Request too large'},status_code=413)
                    chunks.append(chunk)
                request._body=b''.join(chunks)
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='no-referrer'
        return response

    @app.exception_handler(IPCError)
    @app.exception_handler(ControllerError)
    async def controller_error(request,exc):
        return JSONResponse({'detail':str(exc),'code':getattr(exc,'code','CONTROLLER_UNAVAILABLE')},status_code=409)

    @app.exception_handler(ValueError)
    async def invalid(request,exc):
        return JSONResponse({'detail':str(exc)},status_code=400)

    @app.post('/api/session')
    def login(body:Session):
        if not session.exchange(body.token): raise HTTPException(401,'Invalid or already used launch token')
        response=JSONResponse({'csrf':session.csrf})
        response.set_cookie('devos_session',session.cookie,httponly=True,samesite='strict')
        return response

    @app.get('/api/session')
    def current_session(): return {'csrf':session.csrf}

    @app.get('/')
    def index(): return FileResponse(assets/'index.html')

    @app.get('/app.js')
    def js(): return FileResponse(assets/'app.js',media_type='text/javascript')

    @app.get('/app.css')
    def css(): return FileResponse(assets/'app.css',media_type='text/css')

    @app.get('/favicon.ico')
    def favicon(): return Response(status_code=204)

    @app.get('/api/projects')
    def projects(): return gateway.read('list_projects')

    @app.post('/api/projects')
    def register(body:Project):
        return gateway.mutate(body.command_id or uuid4().hex,'register_project',body.name,body.location,body.description,body.attachments,body.repo_url)

    @app.get('/api/projects/{project}/runs')
    def runs(project:str): return gateway.read('list_project_runs',project)

    @app.post('/api/projects/{project}/runs')
    def start(project:str,body:Command): return gateway.mutate(body.command_id,'start_project_run',project)

    @app.get('/api/projects/{project}/runs/{run}')
    def state(project:str,run:str): return gateway.read('run_state',project,run)

    @app.post('/api/projects/{project}/runs/{run}/interrupt')
    def interrupt(project:str,run:str,body:Interaction):
        return gateway.mutate(body.command_id,'interrupt_run',project,run,body.kind,body.text,body.epoch)

    @app.post('/api/projects/{project}/runs/{run}/answer')
    def answer(project:str,run:str,body:Answer):
        return gateway.mutate(body.command_id,'answer_run_question',project,run,body.question_id,body.text,body.epoch)

    @app.post('/api/projects/{project}/runs/{run}/resume')
    def resume(project:str,run:str,body:EpochCommand):
        return gateway.mutate(body.command_id,'resume_run',project,run,body.epoch)

    @app.post('/api/projects/{project}/runs/{run}/recover')
    def recover(project:str,run:str,body:Recovery):
        return gateway.mutate(body.command_id,'recover_run',project,run,body.choice)

    @app.post('/api/projects/{project}/runs/{run}/artifacts/approve')
    def approve(project:str,run:str,body:Artifact):
        return gateway.mutate(body.command_id,'approve_artifact',project,run,body.name,body.digest,body.epoch)

    @app.post('/api/projects/{project}/runs/{run}/artifacts/import')
    def import_edit(project:str,run:str,body:Artifact):
        return gateway.mutate(body.command_id,'import_artifact_edit',project,run,body.name,body.digest,body.epoch)

    @app.post('/api/projects/{project}/runs/{run}/artifacts/open')
    def open_editor(project:str,run:str,body:ArtifactName):
        return gateway.mutate(body.command_id,'open_artifact',project,run,body.name)

    return app


def serve_web(state_dir=None,port=8765):
    import uvicorn
    if not 1024<=port<=65535: raise ValueError('Use a port between 1024 and 65535')
    origin=f'http://127.0.0.1:{port}'
    app=create_app(origin=origin,state_dir=state_dir)
    print('Open this private local URL (do not share):\n'+origin+'/#token='+app.state.bootstrap_token,flush=True)
    uvicorn.run(app,host='127.0.0.1',port=port,access_log=False)
