"""Single-owner local JSON command service; never unpickle an IPC message.

Windows: local-only named pipe plus current-user DPAPI protected authentication.
Other hosts: Unix socket inside a user-private directory. Both directions are
HMAC authenticated, generation-bound, size-bounded and use finite read deadlines.
"""
from contextlib import contextmanager, closing
from dataclasses import asdict, is_dataclass
from hashlib import sha256
import hmac
import json
from multiprocessing.connection import Client, Listener
import os
from pathlib import Path
import secrets
import sqlite3
from threading import Event
from uuid import uuid4

from .controller import ControllerAPI, ControllerError
from .ipc_security import private_directory, private_file, wrap_key, unwrap_key, atomic_private_write
from .roster import RosterError

MAX_REQUEST = 128*1024
MAX_RESPONSE = 4*1024*1024


class IPCError(RuntimeError):
    def __init__(self,message,*,confirmed=False):
        super().__init__(message)
        self.confirmed = confirmed
        self.code, _, self.detail = message.partition(':')
        self.detail = self.detail.strip()


def _wire(value):
    if is_dataclass(value):
        value = asdict(value)
    if isinstance(value,Path):
        return str(value)
    if isinstance(value,dict):
        return {str(k):_wire(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):
        return [_wire(v) for v in value]
    return value


def _json(value):
    return json.dumps(_wire(value),sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()


def _sign(key, direction, message):
    return _json(dict(message=message,mac=hmac.new(key,direction.encode()+b'\0'+_json(message),sha256).hexdigest()))


def _verify(key, direction, packet):
    envelope = json.loads(packet)
    if not isinstance(envelope,dict) or set(envelope) != {'message','mac'}:
        raise IPCError('AUTH_FAILED')
    expected = hmac.new(key,direction.encode()+b'\0'+_json(envelope['message']),sha256).hexdigest()
    if not isinstance(envelope['mac'],str) or not hmac.compare_digest(expected,envelope['mac']):
        raise IPCError('AUTH_FAILED')
    return envelope['message']


@contextmanager
def _owner_lock(path):
    stream = open(path,'a+b')
    try:
        stream.seek(0,2)
        if stream.tell() == 0:
            stream.write(b'\0'); stream.flush()
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise IPCError('OWNER_BUSY') from exc
        yield
    finally:
        stream.close()  # OS releases ownership even on process death


def _listen(address):
    if os.name != 'nt':
        return Listener(address,family='AF_UNIX',authkey=None)
    # CPython's standard pipe listener supplies overlapped message framing and
    # FIRST_PIPE_INSTANCE. Add REJECT_REMOTE_CLIENTS rather than exposing SMB.
    from multiprocessing.connection import PipeListener
    import _winapi
    class LocalPipe(PipeListener):
        def _new_handle(self, first=False):
            flags = _winapi.PIPE_ACCESS_DUPLEX|_winapi.FILE_FLAG_OVERLAPPED
            if first:
                flags |= _winapi.FILE_FLAG_FIRST_PIPE_INSTANCE
            return _winapi.CreateNamedPipe(self._address,flags,
                _winapi.PIPE_TYPE_MESSAGE|_winapi.PIPE_READMODE_MESSAGE|_winapi.PIPE_WAIT|0x8,
                _winapi.PIPE_UNLIMITED_INSTANCES,65536,65536,_winapi.NMPWAIT_WAIT_FOREVER,_winapi.NULL)
    return LocalPipe(address)


READS = frozenset(('snapshot','snapshot_dict','dashboard_state','progress','run_history','roster_state',
                   'terminal_state','read_permissions','meeting_state','meeting_review','task_plan',
                   'stream','task_activity','candidate_checks','doctor','d1_handoff','session_bindings'))
WRITES = frozenset(('open_project','plan_run','select_workflow','add_developer','set_developer_available',
                    'save_terminal_state','start_meeting','answer_meeting','retry_meeting','stop_meeting',
                    'verify_meeting','approve_plan_check','task_context','export_project_memory',
                    'agile_state','add_story','plan_sprint','sprint_action','record_retrospective',
                    'answer_permission','cancel_task','stop_all','accept_task','export_meeting','export_report',
                    'prepare_task_session'))


class CommandReceipts:
    def __init__(self,path):
        self.path = path
        with self._db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS ipc_command(
                id TEXT PRIMARY KEY, digest TEXT NOT NULL,state TEXT NOT NULL,response TEXT)''')
            db.execute("UPDATE ipc_command SET state='unknown' WHERE state='running'")

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path,timeout=10)
        try:
            with db:
                db.execute('BEGIN IMMEDIATE')
                yield db
        finally:
            db.close()

    def execute(self,key,payload,operation):
        fingerprint = sha256(_json(payload)).hexdigest()
        with self._db() as db:
            prior = db.execute('SELECT digest,state,response FROM ipc_command WHERE id=?',(key,)).fetchone()
            if prior:
                if prior[0] != fingerprint:
                    raise IPCError('COMMAND_CONFLICT')
                if prior[1] in ('running','unknown'):
                    raise IPCError('COMMAND_UNCONFIRMED: reconcile state; do not resend')
                return json.loads(prior[2])
            db.execute("INSERT INTO ipc_command VALUES(?,?,'running',NULL)",(key,fingerprint))
        try:
            response = dict(ok=True,result=_wire(operation()))
        except (ControllerError,RosterError) as exc:
            response = dict(ok=False,error=exc.code,detail=str(exc)[:500])
        except (ValueError,TypeError) as exc:
            response = dict(ok=False,error='INVALID_COMMAND',detail=str(exc)[:500])
        except Exception as exc:
            self._uncertain(key,exc)
        try:
            encoded = _json(response).decode()
            with self._db() as db:
                db.execute("UPDATE ipc_command SET state='finished',response=? WHERE id=?",(encoded,key))
        except Exception as exc:
            self._uncertain(key,exc)
        return response

    def _uncertain(self,key,cause):
        try:
            with self._db() as db:
                db.execute("UPDATE ipc_command SET state='unknown' WHERE id=?",(key,))
        except (OSError,sqlite3.Error):
            pass  # committed 'running' intent will become unknown on restart
        raise IPCError('COMMAND_UNCONFIRMED: reconcile state before retry') from cause


class ControllerService:
    def __init__(self,state_dir,projects,owner_db,*,meeting_provider=None):
        self.state_dir = Path(state_dir).resolve()
        self.projects = {}
        for key,path in projects.items():
            identity=os.path.normcase(key)
            resolved=Path(path).resolve()
            if identity in self.projects and self.projects[identity] != resolved:
                raise IPCError('PROJECT_ALIAS_CONFLICT')
            self.projects[identity]=resolved
        self.owner_db = Path(owner_db).resolve()
        self.ready = Event()
        self.stopping = False
        self.meeting_provider=meeting_provider

    def _dispatch(self, request):
        if not isinstance(request,dict) or request.get('instance') != self.instance:
            raise IPCError('STALE_CONTROLLER')
        project, method = request.get('project'), request.get('method')
        if project=='__registry__':
            from .meeting_service import READS as MREADS, WRITES as MWRITES
            if method=='shutdown':
                self.stopping=True
                return dict(ok=True,result={'stopping':True})
            if method not in MREADS|MWRITES:
                raise IPCError('METHOD_NOT_ALLOWED')
            args,kwargs=request.get('args'),request.get('kwargs')
            key=request.get('id')
            if not isinstance(args,list) or not isinstance(kwargs,dict) or not isinstance(key,str) or not 1<=len(key)<=128:
                raise IPCError('INVALID_ARGUMENTS')
            operation=lambda:getattr(self.meetings,method)(*args,**kwargs)
            if method in MWRITES:
                return self.receipts.execute(key,[project,method,args,kwargs],operation)
            return dict(ok=True,result=_wire(operation()))
        identity=os.path.normcase(project) if isinstance(project,str) else None
        if identity not in self.projects:
            registered=', '.join(str(path) for path in list(self.projects.values())[:5])
            raise IPCError(f'UNKNOWN_PROJECT: Requested database: {project}. Registered databases: {registered}. '
                           'Use the same --db path for serve and tui, or restart the controller with the intended database.')
        if method == 'shutdown':
            self.stopping = True
            return dict(ok=True,result={'stopping':True})
        if method not in READS|WRITES:
            raise IPCError('METHOD_NOT_ALLOWED')
        args, kwargs = request.get('args'),request.get('kwargs')
        if not isinstance(args,list) or not isinstance(kwargs,dict):
            raise IPCError('INVALID_ARGUMENTS')
        key = request.get('id')
        if not isinstance(key,str) or not 1 <= len(key) <= 128:
            raise IPCError('INVALID_COMMAND_ID')
        api = ControllerAPI(self.projects[identity],owner_db=self.owner_db)
        operation = lambda: getattr(api,method)(*args,**kwargs)
        if method in WRITES:
            return self.receipts.execute(key,[project,method,args,kwargs],operation)
        return dict(ok=True,result=_wire(operation()))

    def run(self):
        private_directory(self.state_dir)
        private_directory(self.owner_db.parent)
        for path in (self.owner_db,self.state_dir/'commands.sqlite'):
            for suffix in ('','-wal','-shm','-journal'):
                private_file(Path(str(path)+suffix))
        with _owner_lock(self.state_dir/'controller.lock'), _owner_lock(self.owner_db.with_suffix('.controller.lock')):
            self.instance, self.key = uuid4().hex,secrets.token_bytes(32)
            self.receipts = CommandReceipts(self.state_dir/'commands.sqlite')
            from .meeting_service import MeetingService
            self.meetings=MeetingService(self.state_dir,self.meeting_provider)
            # Random generation prevents stale pipe/socket reuse and squatting.
            address = (r'\\.\pipe\devos-'+self.instance if os.name=='nt' else str(self.state_dir/('ipc-'+self.instance+'.sock')))
            listener = _listen(address)
            descriptor = dict(version=1,address=address,instance=self.instance,
                              key=wrap_key(self.key,self.state_dir,self.instance))
            atomic_private_write(self.state_dir/'endpoint.json',_json(descriptor))
            self.ready.set()
            try:
                while not self.stopping:
                    connection = listener.accept()
                    with connection:
                        request_id = None
                        try:
                            if not connection.poll(2):
                                continue
                            request = _verify(self.key,'request',connection.recv_bytes(MAX_REQUEST))
                            request_id = request.get('id') if isinstance(request,dict) else None
                            response = self._dispatch(request)
                        except (IPCError,ValueError,TypeError,KeyError,OSError,EOFError,RecursionError,ControllerError,RosterError,sqlite3.Error) as exc:
                            response = (dict(ok=False,error=exc.code[:150],detail=exc.detail[:4000])
                                        if isinstance(exc,IPCError) else dict(ok=False,error='REQUEST_FAILED'))
                        response.update(instance=self.instance,id=request_id)
                        try:
                            packet = _sign(self.key,'response',response)
                        except (TypeError,ValueError,RecursionError):
                            packet = _sign(self.key,'response',dict(ok=False,error='RESPONSE_NOT_SERIALIZABLE',instance=self.instance,id=request_id))
                        if len(packet) > MAX_RESPONSE:
                            packet = _sign(self.key,'response',dict(ok=False,error='RESPONSE_TOO_LARGE',instance=self.instance,id=request_id))
                        try:
                            connection.send_bytes(packet)
                        except OSError:
                            pass  # mutation receipt remains durable for reconnect
            finally:
                listener.close()
                descriptor_path = self.state_dir/'endpoint.json'
                if descriptor_path.exists() and json.loads(descriptor_path.read_text())['instance'] == self.instance:
                    descriptor_path.unlink()


class LocalClient:
    def __init__(self,state_dir,project,*,timeout=30):
        self.state_dir, self.project, self.timeout = Path(state_dir).resolve(),project,timeout
        private_directory(self.state_dir)
        private_file(self.state_dir/'endpoint.json')
        descriptor = json.loads((self.state_dir/'endpoint.json').read_text(encoding='utf-8'))
        if descriptor.get('version') != 1:
            raise IPCError('UNSUPPORTED_CONTROLLER')
        self.address, self.instance = descriptor['address'],descriptor['instance']
        if os.name == 'nt' and not self.address.startswith(r'\\.\pipe\devos-'):
            raise IPCError('NONLOCAL_ENDPOINT')
        if os.name != 'nt' and Path(self.address).parent != self.state_dir:
            raise IPCError('NONLOCAL_ENDPOINT')
        self.key = unwrap_key(descriptor['key'],self.state_dir,self.instance)

    def call(self,method,args=(),kwargs=None,*,command_id=None):
        request_id = command_id or uuid4().hex
        request = dict(instance=self.instance,id=request_id,project=self.project,method=method,args=list(args),kwargs=kwargs or {})
        packet = _sign(self.key,'request',request)
        if len(packet) > MAX_REQUEST:
            raise IPCError('REQUEST_TOO_LARGE')
        with Client(self.address,family='AF_PIPE' if os.name=='nt' else 'AF_UNIX',authkey=None) as connection:
            connection.send_bytes(packet)
            if not connection.poll(self.timeout):
                raise IPCError('RESPONSE_UNCONFIRMED: retry only with the original command ID')
            response = _verify(self.key,'response',connection.recv_bytes(MAX_RESPONSE))
        if response.get('instance') != self.instance or response.get('id') != request_id:
            raise IPCError('INVALID_RESPONSE_IDENTITY')
        if not response.get('ok'):
            error = response.get('error','REQUEST_FAILED')
            raise IPCError(error+': '+response.get('detail',''),
                           confirmed=not error.startswith(('COMMAND_UNCONFIRMED','RESPONSE_TOO_LARGE')))
        return response['result']


class RemoteController:
    """Controller-shaped terminal client. Pending mutation IDs survive reconnect."""
    write_methods=WRITES
    read_methods=READS
    def __init__(self,db_path,state_dir):
        self.db_path, self.state_dir = Path(db_path).resolve(),Path(state_dir).resolve()
        self.project = str(self.db_path)
        self.intent_path = self.state_dir/('client-'+sha256(self.project.encode()).hexdigest()[:24]+'.sqlite')

    def _invoke(self,method,*args,**kwargs):
        from .controller import BlockedError
        fingerprint = sha256(_json([self.project,method,args,kwargs])).hexdigest()
        command_id = None
        try:
            if method in self.write_methods:
                private_file(self.intent_path)
                with closing(sqlite3.connect(self.intent_path)) as db, db:
                    db.execute('CREATE TABLE IF NOT EXISTS pending_intent(digest TEXT PRIMARY KEY,id TEXT NOT NULL)')
                    db.execute('BEGIN IMMEDIATE')
                    old = db.execute('SELECT id FROM pending_intent WHERE digest=?',(fingerprint,)).fetchone()
                    command_id = old[0] if old else uuid4().hex
                    db.execute('INSERT OR IGNORE INTO pending_intent VALUES(?,?)',(fingerprint,command_id))
            value = LocalClient(self.state_dir,self.project).call(method,args,kwargs,command_id=command_id)
            if command_id is not None:
                with closing(sqlite3.connect(self.intent_path)) as db, db:
                    db.execute('DELETE FROM pending_intent WHERE digest=? AND id=?',(fingerprint,command_id))
            return value
        except (IPCError,OSError,ValueError,sqlite3.Error) as exc:
            if command_id is not None and isinstance(exc,IPCError) and exc.confirmed:
                with closing(sqlite3.connect(self.intent_path)) as db, db:
                    db.execute('DELETE FROM pending_intent WHERE digest=? AND id=?',(fingerprint,command_id))
            # Retain uncertain intent, so a later client uses the original ID.
            # Server receipts either return the original result or block replay.
            code=exc.code if isinstance(exc,IPCError) else 'CONTROLLER_UNAVAILABLE'
            raise BlockedError(code,str(exc)[:4000]) from exc

    def snapshot(self):
        from .readmodel import ProjectSnapshot
        return ProjectSnapshot(**self._invoke('snapshot'))

    def stream(self,cursor=0):
        from .journal import JournalEvent
        return [JournalEvent(**row) for row in self._invoke('stream',cursor)]

    def advance_meeting(self,*args,**kwargs):
        from .controller import BlockedError
        raise BlockedError('NATIVE_MEETING_UNAVAILABLE','Configure supervised native meeting sessions first')

    def launch_assignment(self,*args,**kwargs):
        from .controller import BlockedError
        raise BlockedError('NATIVE_LAUNCH_UNAVAILABLE','Supervised native launch is not yet configured')

    launch_revision = launch_assignment

    def open_workspace(self,*args,**kwargs):
        from .controller import BlockedError
        raise BlockedError('WORKSPACE_UNAVAILABLE','Inspect the recorded workspace; supervised native launch is not yet configured')

    def __getattr__(self,method):
        if method in self.read_methods|self.write_methods:
            return lambda *args,**kwargs: self._invoke(method,*args,**kwargs)
        raise AttributeError(method)


class OperatorClient(RemoteController):
    def __init__(self,state_dir):
        from .meeting_service import READS as MREADS, WRITES as MWRITES
        super().__init__(Path(state_dir)/'registry',state_dir)
        self.project='__registry__'
        self.intent_path=self.state_dir/'operator-intents.sqlite'
        self.read_methods=MREADS; self.write_methods=MWRITES

    def call_command(self,method,args,command_id):
        if method not in self.write_methods:
            raise IPCError('METHOD_NOT_ALLOWED')
        try:
            return LocalClient(self.state_dir,self.project).call(method,args,command_id=command_id)
        except OSError:
            raise IPCError('CONTROLLER_UNAVAILABLE: reconnect and retry with the original command ID') from None


def ensure_controller(state_dir):
    """Start once under a bootstrap lock. Never starts model work."""
    import subprocess
    import sys
    import time
    root=private_directory(Path(state_dir).resolve())
    with _owner_lock(root/'bootstrap.lock'):
        try:
            LocalClient(root,'__registry__',timeout=2).call('list_projects')
            return OperatorClient(root)
        except IPCError as exc:
            # A reachable older service must be explicitly restarted, not killed.
            if exc.code in {'UNKNOWN_PROJECT','METHOD_NOT_ALLOWED'}:
                raise IPCError('CONTROLLER_RESTART_REQUIRED: stop the existing controller and restart with the updated code') from None
        except (OSError,ValueError):
            pass
        log=root/'startup.log'; private_file(log)
        with log.open('ab') as output:
            process=subprocess.Popen([sys.executable,'-B','-m','devos','serve','--controller-state',str(root),
                '--owner-db',str(root/'owner.sqlite')],cwd=Path(__file__).resolve().parents[1],
                stdin=subprocess.DEVNULL,stdout=output,stderr=output,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        from threading import Thread
        Thread(target=process.wait,daemon=True,name='devos-controller-reaper').start()
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            try:
                LocalClient(root,'__registry__',timeout=2).call('list_projects')
                return OperatorClient(root)
            except (IPCError,OSError,ValueError):
                if process.poll() is not None: break
                time.sleep(.05)
        raise IPCError('CONTROLLER_UNAVAILABLE: controller startup failed; inspect the private startup.log')
