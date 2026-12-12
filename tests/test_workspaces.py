import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from devos.workspaces import WorkspaceError, cleanup_workspace, provision_workspace, resume_workspace


def git(path, *args):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
    return subprocess.check_output(['git', '-c', 'user.name=Fixture', '-c',
        'user.email=test@example.invalid', '-c', 'core.hooksPath=' + os.devnull,
        '-C', str(path), *args], env=env, text=True).strip()


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / 'source'
        self.root = Path(tmp.name) / 'state'
        self.source.mkdir()
        git(self.source, 'init', '-q', '--template=')
        (self.source / 'file').write_text('base')
        (self.source / '.gitignore').write_text('ignored\n')
        git(self.source, 'add', '.')
        git(self.source, 'commit', '-qm', 'base')
        self.sha = git(self.source, 'rev-parse', 'HEAD')

    def create(self, session='first', sha=None):
        return provision_workspace(self.root, self.source, session, sha or self.sha)

    def test_pinned_and_private(self):
        (self.source / 'file').write_text('later')
        git(self.source, 'commit', '-qam', 'later')
        a, b = self.create(), self.create('second')
        self.assertEqual((a.worktree / 'file').read_text(), 'base')
        self.assertEqual(git(a.worktree, 'rev-parse', 'HEAD'), self.sha)
        self.assertTrue((a.worktree / '.git').is_file())
        self.assertNotEqual(a.clone, b.clone)
        self.assertEqual(git(a.worktree, 'remote'), '')
        self.assertNotIn(str(a.worktree), git(self.source, 'worktree', 'list'))

    def test_resume_and_cleanup(self):
        w = self.create()
        (w.worktree / 'file').write_text('unfinished')
        (w.worktree / 'ignored').touch()
        self.assertEqual(resume_workspace(self.root, 'first', self.sha), w)
        self.assertEqual((w.worktree / 'file').read_text(), 'unfinished')
        with self.assertRaises(WorkspaceError):
            cleanup_workspace(self.root, 'first', self.sha, confirmed=True)
        (w.worktree / 'file').write_text('base')
        with self.assertRaises(WorkspaceError):
            cleanup_workspace(self.root, 'first', self.sha, confirmed=True)
        (w.worktree / 'ignored').unlink()
        with self.assertRaises(WorkspaceError):
            cleanup_workspace(self.root, 'first', self.sha)
        cleanup_workspace(self.root, 'first', self.sha, confirmed=True)
        self.assertFalse(w.worktree.exists())
        self.assertTrue(self.source.is_dir())

    def test_rejects_wrong_identity_or_reuse(self):
        w = self.create()
        with self.assertRaises(WorkspaceError):
            self.create()
        with self.assertRaises(WorkspaceError):
            resume_workspace(self.root, 'first', '1' * 40)
        other = self.create('second')
        # Git marks .git hidden on Windows: replacing simulates tampering without
        # truncating a hidden file (which Win32 rejects before validation runs).
        (w.worktree / '.git').unlink()
        (w.worktree / '.git').write_bytes((other.worktree / '.git').read_bytes())
        with self.assertRaises(WorkspaceError):
            cleanup_workspace(self.root, 'first', self.sha, confirmed=True)
        self.assertTrue(other.worktree.exists())

    def test_rejects_unsafe_inputs(self):
        for session, sha in [('../escape', self.sha), ('NUL', self.sha), ('first', 'HEAD')]:
            with self.subTest(session=session), self.assertRaises(WorkspaceError):
                self.create(session, sha)
        with self.assertRaises(WorkspaceError):
            provision_workspace(self.source / 'state', self.source, 'first', self.sha)
