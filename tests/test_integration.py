from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from devos.integration import IntegrationQueue
from devos.verification import Evidence
from test_workspaces import git


class IntegrationTests(unittest.TestCase):
    def test_combined_failure_never_advances_reviewed_head(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp); source = root/'source'; source.mkdir()
            git(source,'init','-q')
            (source/'a').write_text('0'); (source/'b').write_text('0')
            git(source,'add','.'); git(source,'commit','-qm','base')
            base = git(source,'rev-parse','HEAD')
            git(source,'update-ref','refs/heads/devos-reviewed',base)
            workers = []
            for name in ('a','b'):
                repo = root/('worker-'+name)
                git(root,'clone','--quiet','--no-local',str(source),str(repo))
                (repo/name).write_text('1')
                git(repo,'commit','-qam','change '+name)
                workers.append((repo,git(repo,'rev-parse','HEAD')))
            def check(worktree, sha):
                valid = sum(int((worktree/n).read_text()) for n in ('a','b')) <= 1
                return [Evidence('AC-1',sha,'fixture-v1','PASS' if valid else 'FAIL','protected-check')]
            queue = IntegrationQueue(root/'queue.db',source,root/'integration','fixture-v1')
            first = queue.prepare('first',*workers[0],base=base,criteria=['AC-1'],verify=check)
            self.assertEqual(first['state'],'verified')
            with self.assertRaises(ValueError):
                IntegrationQueue(root/'queue.db',source,root/'integration','different-environment').publish(
                    'first',approved_sha=first['combined'])
            with self.assertRaises(ValueError):
                queue.publish('first',approved_sha='f'*40)
            from devos.integration import _git
            def crash_after_ref(repo,*args):
                value = _git(repo,*args)
                if args[0] == 'update-ref':
                    raise OSError('crash after Git update, before SQLite finalization')
                return value
            with patch('devos.integration._git',side_effect=crash_after_ref):
                with self.assertRaises(OSError):
                    queue.publish('first',approved_sha=first['combined'])
            self.assertEqual(queue.get('first')['state'],'publishing')
            published = IntegrationQueue(root/'queue.db',source,root/'integration','fixture-v1').publish(
                'first',approved_sha=first['combined'])
            self.assertEqual(published['state'],'published')
            self.assertEqual(queue.publish('first',approved_sha=first['combined']),published)
            second = queue.prepare('second',*workers[1],base=base,criteria=['AC-1'],verify=check)
            self.assertEqual(second['state'],'blocked')
            self.assertEqual(git(source,'rev-parse','devos-reviewed'),first['combined'])
            with self.assertRaises(ValueError):
                queue.publish('second',approved_sha=second['combined'])

    def test_required_evidence_cannot_be_unknown_or_for_another_candidate(self):
        from devos.verification import require_evidence
        for verdict, sha in [('UNKNOWN','a'*40),('PASS','b'*40)]:
            with self.assertRaises(ValueError):
                require_evidence(['AC-1'],[Evidence('AC-1',sha,'e',''+verdict,'s')],'a'*40,'e')
        with self.assertRaises(ValueError):
            require_evidence([],[],'a'*40,'e')
