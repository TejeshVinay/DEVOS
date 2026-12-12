import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from devos.roster import Roster, RosterError


class RosterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / 'owner.sqlite'
        self.owner = Roster(self.db)

    def test_durable_project_rosters(self):
        a = self.owner.identities('a')
        self.assertEqual([i['name'] for i in a], ['D1', 'D2', 'D3'])
        self.assertNotEqual(a[0]['id'], self.owner.identities('b')[0]['id'])
        bench = self.owner.add('a', 'D4')
        self.assertEqual(bench['state'], 'bench')
        self.assertEqual(self.owner.add('a', 'D4'), bench)
        for _ in range(2):
            self.assertEqual(self.owner.activate('a', 'D4')['state'], 'active')
        lease = self.owner.acquire('a', 'D4', 'review')
        for _ in range(2):
            self.assertEqual(self.owner.drain('a', 'D4')['state'], 'drained')
        self.owner.outcome('a', 'D4', lease['token'], 'completed')
        reopened = Roster(self.db)
        self.assertEqual(reopened.identities('a')[:3], a)
        self.assertEqual(reopened.add('a', 'D4')['state'], 'drained')
        with self.assertRaisesRegex(RosterError, 'INACTIVE'):
            reopened.acquire('a', 'D4', 'meeting')

    def race(self, requests):
        gate = Barrier(len(requests))

        def run(request):
            peer = Roster(self.db)
            gate.wait(timeout=10)
            try:
                return peer.acquire(*request)
            except RosterError as exc:
                return exc.code

        with ThreadPoolExecutor(len(requests)) as pool:
            return list(pool.map(run, requests))

    def test_concurrent_global_limit_across_projects(self):
        results = self.race([(p, d, 'task') for p in ('a', 'b') for d in ('D1', 'D2', 'D3')])
        self.assertEqual(results.count('CAPACITY'), 3)
        winners = [r for r in results if isinstance(r, dict)]
        self.assertEqual(len({r['slot'] for r in winners}), 3)

    def test_concurrent_purposes_cannot_share_identity(self):
        results = self.race([('a', 'D1', purpose) for purpose in ('meeting', 'review', 'task')])
        self.assertEqual(results.count('IDENTITY_BUSY'), 2)

    def test_uncertain_stop_and_fenced_late_results(self):
        first = self.owner.acquire('a', 'D1', 'task')['token']
        self.owner.acquire('a', 'D2', 'meeting')
        self.owner.acquire('b', 'D1', 'review')
        self.owner.outcome('a', 'D1', first, 'stop_unconfirmed')
        peer = Roster(self.db)
        self.assertEqual(peer.leases('a')[0]['state'], 'stop_unconfirmed')
        with self.assertRaisesRegex(RosterError, 'CAPACITY'):
            peer.acquire('b', 'D2', 'task')
        for project, name in [('b', 'D1'), ('a', 'D2')]:
            with self.assertRaisesRegex(RosterError, 'STALE'):
                peer.outcome(project, name, first, 'stopped')
        with self.assertRaisesRegex(RosterError, 'STOP_UNCONFIRMED'):
            peer.outcome('a', 'D1', first, 'failed')
        peer.outcome('a', 'D1', first, 'stopped')
        second = peer.acquire('a', 'D1', 'review')['token']
        with self.assertRaisesRegex(RosterError, 'STALE'):
            self.owner.outcome('a', 'D1', first, 'completed')
        self.assertEqual(peer.outcome('a', 'D1', second, 'failed')['state'], 'failed')

    def test_retried_command_never_reserves_twice(self):
        first = self.owner.acquire('a','D1','meeting',command_id='turn-1')
        peer = Roster(self.db)
        self.assertEqual(peer.acquire('a','D1','meeting',command_id='turn-1'),first)
        with self.assertRaisesRegex(RosterError,'COMMAND_CONFLICT'):
            peer.acquire('a','D2','meeting',command_id='turn-1')
        peer.outcome('a','D1',first['token'],'completed')
        self.assertEqual(peer.acquire('a','D1','meeting',command_id='turn-1')['state'],'completed')
        self.assertFalse(peer.leases('a'))
