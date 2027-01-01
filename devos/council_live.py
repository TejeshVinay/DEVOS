"""Local, authenticated Council frontend with a meetings-only backend."""
from dataclasses import replace
from pathlib import Path
import os
import secrets
import sys


def secure_browser_app(app, settings):
    from fastapi.responses import HTMLResponse, JSONResponse
    from .council_plan import CouncilController
    settings.handoff = CouncilController(settings.data_dir)
    from .council_routes import register
    register(app, settings)
    origin=f'http://127.0.0.1:{settings.port}'
    used=False
    cookie=secrets.token_urlsafe(32)

    @app.middleware('http')
    async def local_browser(request, call_next):
        nonlocal used
        def denied(code=403): return JSONResponse({'detail':'Private local Council session required'},status_code=code)
        if request.headers.get('host')!=f'127.0.0.1:{settings.port}': return denied()
        if request.headers.get('origin') not in (None,origin): return denied()
        if request.url.path.startswith('/launch/'):
            token=request.url.path.removeprefix('/launch/')
            if used or not secrets.compare_digest(token,settings.token): return denied(401)
            used=True
            response=HTMLResponse('<!doctype html><meta name="referrer" content="no-referrer"><meta http-equiv="refresh" content="0;url=/"><a href="/">Open Council</a>')
            response.set_cookie('council_session',cookie,httponly=True,samesite='strict')
        else:
            if request.method=='POST' and (request.headers.get('origin')!=origin or not request.headers.get('content-type','').startswith('application/json')): return denied()
            authenticated = secrets.compare_digest(request.cookies.get('council_session',''),cookie)
            if request.url.path.startswith('/devos/') and not authenticated:
                return denied(401)
            if authenticated:
                request.scope['headers']=[(k,v) for k,v in request.scope['headers'] if k!=b'authorization']+[(b'authorization',f'Bearer {settings.token}'.encode())]
            response=await call_next(request)
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Content-Security-Policy']="frame-ancestors 'none'; base-uri 'self'"
        return response
    return app


def meeting_settings():
    from meetings.config import load_settings
    return replace(load_settings(env_file=Path(__file__).resolve().parents[1]/'.env'),
                   max_concurrency=3, max_attempts=1, max_quota_waits=0, allow_paid_retries=False,
                   conversation_max_turns=6, parallel_technical_spec=True, max_output_tokens=32768, max_turn_tokens=8192)


def configure():
    root=Path(__file__).resolve().parents[1]
    council=root/'engineering-council-main'
    sys.path.insert(0,str(council))
    from dotenv import load_dotenv
    load_dotenv(root/'.env',override=False)
    if not os.environ.get('OPENROUTER_API_KEY'): raise RuntimeError('Root .env needs OPENROUTER_API_KEY')
    os.environ['LLM_PROVIDER']='openrouter'
    os.environ['LLM_MODEL']='google/gemini-4-argon'
    os.environ['LLM_BASE_URL']='https://openrouter.ai/api/v1'
    # No inherited alternate provider key; OpenRouter resolves its own variable.
    os.environ['LLM_API_KEY']=os.environ['OPENROUTER_API_KEY']
    os.environ['COUNCIL_RUNLOG']='off'
    return root, council


def main(recover_plan=None):
    root, council = configure()
    from gateway.app import create_app
    from gateway.config import GatewaySettings
    from gateway.runner import Deps
    from meetings.llm_client import connect
    static=council/'frontend'/'agentic-scrum-control-plane'/'dist'
    if not (static/'index.html').exists(): raise RuntimeError('Build the Council frontend in live mode first; see docs/COUNCIL_LIVE_GUIDE.md')
    settings=GatewaySettings(meetings_only=True,meeting_team_size=3,memory=False,a2a=False,unattended=False,
                             token=secrets.token_urlsafe(32),cors_origins=(),static_dir=static,
                             output_dir=root/'.devos'/'council-output',data_dir=root/'.devos'/'council-gateway')
    settings.recover_plan = recover_plan
    app=secure_browser_app(create_app(settings,Deps(meeting_settings,connect)),settings)
    print(f'Private Council launch URL (open in a new tab): http://127.0.0.1:{settings.port}/launch/{settings.token}',flush=True)
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=settings.port,access_log=False)


if __name__=='__main__': main()
