"""Operator-selected project registry; source folders are never controller storage."""
from contextlib import closing, contextmanager
from hashlib import sha256
import json
import os
import re
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit
from uuid import uuid4

from .ipc_security import private_directory, private_file


class ProjectRegistry:
    def __init__(self, root):
        self.root=private_directory(Path(root).resolve())
        self.path=self.root/'projects.sqlite'
        private_file(self.path)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS registered_project(id TEXT PRIMARY KEY, location TEXT UNIQUE, record TEXT NOT NULL)')

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path,timeout=10)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            yield db

    def list_projects(self):
        with self.db() as db:
            return [json.loads(row[0]) for row in db.execute('SELECT record FROM registered_project ORDER BY rowid')]

    def get(self, identity):
        with self.db() as db:
            row=db.execute('SELECT record FROM registered_project WHERE id=?',(identity,)).fetchone()
            if not row:
                raise ValueError('Unknown registered project')
            return json.loads(row[0])

    def register(self,name,location,description,attachments=(),repo_url=None):
        source=Path(location).expanduser().resolve(strict=True)
        if not source.is_dir() or not name.strip() or not description.strip():
            raise ValueError('Enter a project name, existing folder and description')
        if source==self.root or self.root.is_relative_to(source):
            raise ValueError('Source must not contain private controller storage')
        if len(name)>160 or len(description)>32000 or len(attachments)>20:
            raise ValueError('Project details exceed supported size')
        if repo_url:
            url=urlsplit(repo_url)
            if url.scheme!='https' or not url.hostname or url.username or url.password or url.query or url.fragment:
                raise ValueError('Use a credential-free HTTPS repository URL; cloning/pushing requires separate approval')
        manifest=[]; total=0
        for item in attachments:
            path=Path(item).expanduser().resolve(strict=True)
            if path.name.startswith('.env') or path.suffix.lower() in {'.key','.pem','.pfx','.p12'} or path.name in {'credentials','.npmrc','.netrc'}:
                raise ValueError('Do not attach sensitive credential files')
            if not path.is_file() or path.stat().st_size>65536:
                raise ValueError('Attachments must be regular files no larger than 64 KiB')
            content=path.read_bytes(); total+=len(content)
            if total>262144:
                raise ValueError('Attachments exceed 256 KiB')
            supported=path.suffix.lower() in {'.md','.txt','.json','.yaml','.yml','.py','.ts','.tsx','.js','.html','.css'}
            text=content.decode('utf-8') if supported else None
            sensitive=re.compile(r'''(?i)\b(?:[\w-]*(?:api[_-]?key|password|secret|token))\b[\s"']*[:=]''')
            if text and ('PRIVATE KEY-----' in text or sensitive.search(text)):
                raise ValueError('Attachment contains sensitive credential-like content')
            manifest.append(dict(name=path.name,digest=sha256(content).hexdigest(),text=text,
                                 note=None if supported else 'Reference only; unsupported format was not read into model context'))
        key=os.path.normcase(str(source))
        with self.db() as db:
            prior=db.execute('SELECT record FROM registered_project WHERE location=?',(key,)).fetchone()
            if prior:
                return json.loads(prior[0])
            identity=uuid4().hex
            directory=private_directory(self.root/'projects'/identity)
            record=dict(id=identity,name=name.strip(),source_root=str(source),description=description.strip(),
                        state_db=str(directory/'state.db'),repo_url=repo_url,attachment_manifest=manifest)
            db.execute('INSERT INTO registered_project VALUES(?,?,?)',(identity,key,json.dumps(record)))
            return record
