"""Offline Git file separation for trusted controller-managed sessions, not a sandbox.

Callers own the state root, serialize lifecycle operations, and stop writers before
cleanup. Failed/partial sessions are left for inspection, never reset or adopted.
"""

from dataclasses import dataclass
import json
import os
from pathlib import Path, PureWindowsPath
import re
import subprocess


class WorkspaceError(RuntimeError):
    pass


@dataclass(frozen=True)
class Workspace:
    session_id: str
    base_sha: str
    clone: Path
    worktree: Path


def _local_path(value):
    if PureWindowsPath(value).drive.startswith('\\\\') or str(value).startswith('//'):
        raise WorkspaceError('expected a local filesystem path')
    path = Path(value).absolute()
    if path.resolve() != path or '..' in path.parts:
        raise WorkspaceError('indirect workspace path')
    return path


def _layout(root, session_id, base_sha):
    if (not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}', session_id)
            or PureWindowsPath(session_id).is_reserved()):
        raise WorkspaceError('invalid session id')
    if not re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})', base_sha):
        raise WorkspaceError('expected a full lowercase commit SHA')
    directory = _local_path(root) / session_id
    return Workspace(session_id, base_sha, _local_path(directory / 'private.git'),
                     _local_path(directory / 'worktree'))


def _git(cwd, *args):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1',
               GIT_ALLOW_PROTOCOL='file', GIT_TERMINAL_PROMPT='0', GIT_NO_REPLACE_OBJECTS='1')
    try:
        proc = subprocess.run(['git', '-c', 'core.hooksPath=' + os.devnull,
                               '-c', 'core.fsmonitor=false', '-C', str(cwd), *map(str, args)],
                              env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise WorkspaceError('could not run local Git') from exc
    if proc.returncode:
        raise WorkspaceError(proc.stderr.decode('utf-8', 'replace').strip() or 'Git failed')
    return proc.stdout


def _identity(w):
    return {'version': 1, 'session_id': w.session_id, 'base_sha': w.base_sha,
            'directory': str(w.clone.parent)}


def provision_workspace(root, source, session_id, base_sha) -> Workspace:
    """Create once from a local repository and a full commit object ID."""
    w = _layout(root, session_id, base_sha)
    source = _local_path(source)
    directory = w.clone.parent
    if not source.is_dir() or directory.is_relative_to(source) or source.is_relative_to(directory):
        raise WorkspaceError('expected separate local source and workspace directories')
    if _git(source, 'cat-file', '-t', base_sha).strip() != b'commit':
        raise WorkspaceError('base must be a commit')
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    except OSError as exc:
        raise WorkspaceError('session directory unavailable or already exists') from exc
    _git(directory, 'clone', '--bare', '--no-local', '--template=', '--', source, w.clone)
    _git(w.clone, 'fetch', '--no-tags', 'origin', base_sha)
    _git(w.clone, 'remote', 'remove', 'origin')
    _git(w.clone, 'worktree', 'add', '--detach', '--', w.worktree, base_sha)
    (directory / 'workspace.json').write_text(json.dumps(_identity(w)), encoding='utf-8')
    return resume_workspace(root, session_id, base_sha)


def resume_workspace(root, session_id, base_sha, *, expected_head=None) -> Workspace:
    """Validate the existing detached checkout without touching its index or files."""
    w = _layout(root, session_id, base_sha)
    head = expected_head or base_sha
    manifest = _local_path(w.clone.parent / 'workspace.json')
    try:
        record = json.loads(manifest.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise WorkspaceError('missing or invalid workspace record') from exc
    if record != _identity(w):
        raise WorkspaceError('workspace identity mismatch')
    admin = _local_path(w.clone / 'worktrees' / 'worktree')
    dotgit = _local_path(w.worktree / '.git')
    try:
        # Check both directions; a copied .git file can identify a sibling checkout.
        if (not dotgit.is_file() or not dotgit.read_text(encoding='utf-8').startswith('gitdir: ')
                or Path(os.fsdecode(_git(w.worktree, 'rev-parse', '--absolute-git-dir').rstrip())) != admin
                or Path(_local_path(admin / 'gitdir').read_text(encoding='utf-8').rstrip()) != dotgit
                or Path(os.fsdecode(_git(w.worktree, 'rev-parse', '--path-format=absolute',
                                          '--git-common-dir').rstrip())) != w.clone
                or _local_path(admin / 'HEAD').read_text(encoding='ascii').strip() != head
                or _git(w.worktree, 'rev-parse', '--verify', 'HEAD^{commit}').strip() != head.encode()):
            raise WorkspaceError('worktree ownership or pinned HEAD mismatch')
    except (OSError, ValueError) as exc:
        raise WorkspaceError('invalid worktree metadata') from exc
    return w


def cleanup_workspace(root, session_id, base_sha, *, confirmed=False) -> None:
    """Remove only a verified clean worktree. Retain clone, refs and session record."""
    if confirmed is not True:
        raise WorkspaceError('explicit cleanup confirmation required')
    w = resume_workspace(root, session_id, base_sha)
    if (any(row and (row[:1].islower() or row.startswith(b'S ')) for row in
            _git(w.worktree, 'ls-files', '-v', '-z').split(b'\0')) or
            _git(w.worktree, 'status', '--porcelain=v1', '-z', '--ignored',
                 '--untracked-files=all', '--ignore-submodules=none')):
        raise WorkspaceError('dirty or partially hidden worktree; cleanup refused')
    _git(w.clone, 'worktree', 'remove', '--', w.worktree)
