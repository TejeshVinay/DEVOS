"""Local-controller key protection. No provider credentials are read or stored."""
import base64
import os
from pathlib import Path
import stat


def _check_windows_acl(path):
    """Validate, never rewrite, an existing operator state directory's DACL."""
    import ctypes
    from ctypes import wintypes as w
    api = ctypes.WinDLL('advapi32',use_last_error=True)
    kernel = ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=w.HANDLE
    kernel.CloseHandle.argtypes=[w.HANDLE]
    kernel.LocalFree.argtypes=[ctypes.c_void_p]
    kernel.LocalFree.restype=ctypes.c_void_p
    api.OpenProcessToken.argtypes=[w.HANDLE,w.DWORD,ctypes.POINTER(w.HANDLE)]
    api.GetTokenInformation.argtypes=[w.HANDLE,w.DWORD,ctypes.c_void_p,w.DWORD,ctypes.POINTER(w.DWORD)]
    api.ConvertSidToStringSidW.argtypes=[ctypes.c_void_p,ctypes.POINTER(w.LPWSTR)]
    def sid_text(sid):
        text=w.LPWSTR()
        if not api.ConvertSidToStringSidW(sid,ctypes.byref(text)):
            raise PermissionError('Cannot inspect controller state principal')
        try:
            return text.value
        finally:
            kernel.LocalFree(ctypes.cast(text,ctypes.c_void_p))
    token=w.HANDLE()
    if not api.OpenProcessToken(kernel.GetCurrentProcess(),8,ctypes.byref(token)):
        raise PermissionError('Cannot inspect operator identity')
    try:
        size=w.DWORD()
        api.GetTokenInformation(token,1,None,0,ctypes.byref(size))
        buffer=ctypes.create_string_buffer(size.value)
        if not api.GetTokenInformation(token,1,buffer,size,ctypes.byref(size)):
            raise PermissionError('Cannot inspect operator identity')
        user=sid_text(ctypes.cast(buffer,ctypes.POINTER(ctypes.c_void_p)).contents.value)
    finally:
        kernel.CloseHandle(token)
    owner,dacl,descriptor=ctypes.c_void_p(),ctypes.c_void_p(),ctypes.c_void_p()
    api.GetNamedSecurityInfoW.argtypes=[w.LPWSTR,w.DWORD,w.DWORD,ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,ctypes.POINTER(ctypes.c_void_p),ctypes.c_void_p,ctypes.POINTER(ctypes.c_void_p)]
    api.GetNamedSecurityInfoW.restype=w.DWORD
    if api.GetNamedSecurityInfoW(str(path),1,5,ctypes.byref(owner),None,ctypes.byref(dacl),None,ctypes.byref(descriptor)):
        raise PermissionError('Cannot inspect controller state permissions')
    try:
        if not dacl.value or sid_text(owner) != user:
            raise PermissionError('Controller state must be owned by the operator with a private DACL')
        class ACL(ctypes.Structure):
            _fields_=[('revision',w.BYTE),('unused',w.BYTE),('size',w.WORD),('count',w.WORD),('unused2',w.WORD)]
        count=ctypes.cast(dacl,ctypes.POINTER(ACL)).contents.count
        api.GetAce.argtypes=[ctypes.c_void_p,w.DWORD,ctypes.POINTER(ctypes.c_void_p)]
        for index in range(count):
            ace=ctypes.c_void_p()
            if not api.GetAce(dacl,index,ctypes.byref(ace)):
                raise PermissionError('Cannot inspect controller state access rule')
            kind=ctypes.c_ubyte.from_address(ace.value).value
            if kind == 1:  # deny rule cannot grant new access
                continue
            # Python's Windows mode-700 directory uses OWNER RIGHTS rather
            # than a literal user ACE. Owner equality was checked above.
            if kind != 0 or sid_text(ace.value+8) not in (user,'S-1-3-4','S-1-5-18','S-1-5-32-544'):
                raise PermissionError('Controller state grants access beyond operator, SYSTEM and administrators')
    finally:
        kernel.LocalFree(descriptor)


def private_directory(path):
    path = Path(path).resolve()
    path.mkdir(mode=0o700,parents=True,exist_ok=True)
    if os.name == 'nt':
        _check_windows_acl(path)
    if os.name != 'nt' and (path.stat().st_uid != os.getuid() or stat.S_IMODE(path.stat().st_mode) & 0o077):
        raise PermissionError('Controller directory must belong exclusively to the current user')
    return path


def private_file(path):
    path=Path(path)
    if not path.exists():
        return
    if path.is_symlink() or not path.is_file():
        raise PermissionError('Expected a regular controller state file')
    if os.name=='nt':
        _check_windows_acl(path)
    elif path.stat().st_uid!=os.getuid() or stat.S_IMODE(path.stat().st_mode)&0o077:
        raise PermissionError('Controller state file must be private to its operator')


def _dpapi(data, entropy, *, decrypt=False):
    import ctypes
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_ = [('size',wintypes.DWORD),('data',ctypes.POINTER(ctypes.c_ubyte))]
    def blob(value):
        buffer = ctypes.create_string_buffer(value)
        return buffer,Blob(len(value),ctypes.cast(buffer,ctypes.POINTER(ctypes.c_ubyte)))
    data_buffer, source = blob(data)
    entropy_buffer, extra = blob(entropy)
    result = Blob()
    crypt = ctypes.WinDLL('crypt32',use_last_error=True)
    kernel = ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if decrypt:
        function = crypt.CryptUnprotectData
        function.argtypes = [ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.POINTER(Blob),ctypes.c_void_p,
                             ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
        function.restype = wintypes.BOOL
        ok = function(ctypes.byref(source),None,ctypes.byref(extra),None,None,1,ctypes.byref(result))
    else:
        function = crypt.CryptProtectData
        function.argtypes = [ctypes.POINTER(Blob),wintypes.LPCWSTR,ctypes.POINTER(Blob),ctypes.c_void_p,
                             ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
        function.restype = wintypes.BOOL
        ok = function(ctypes.byref(source),'DevOS local controller',ctypes.byref(extra),None,None,1,ctypes.byref(result))
    if not ok:
        raise OSError(ctypes.get_last_error(),'Controller authentication key protection failed')
    try:
        return ctypes.string_at(result.data,result.size)
    finally:
        kernel.LocalFree(result.data)


def wrap_key(key, directory, instance):
    entropy = (str(Path(directory).resolve())+':'+instance).encode()
    if os.name == 'nt':
        return dict(mode='windows-current-user-dpapi',data=base64.b64encode(_dpapi(key,entropy)).decode())
    private_directory(directory)
    return dict(mode='user-private-file',data=base64.b64encode(key).decode())


def unwrap_key(record, directory, instance):
    entropy = (str(Path(directory).resolve())+':'+instance).encode()
    data = base64.b64decode(record['data'],validate=True)
    if os.name == 'nt' and record['mode'] == 'windows-current-user-dpapi':
        return _dpapi(data,entropy,decrypt=True)
    if os.name != 'nt' and record['mode'] == 'user-private-file':
        private_directory(directory)
        return data
    raise PermissionError('Unsupported local authentication protection')


def atomic_private_write(path, data):
    from uuid import uuid4
    path = Path(path)
    temporary = path.with_name(path.name+'.'+uuid4().hex)
    try:
        descriptor = os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(descriptor,'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary,path)
    finally:
        if temporary.exists():
            temporary.unlink()
