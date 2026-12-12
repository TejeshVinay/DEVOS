from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from devos.executor import AdmissionLedger


class AdmissionTests(unittest.TestCase):
    def test_lost_ack_never_replays_paid_turn(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'admission.sqlite'
            sent = []
            def submit(text):
                sent.append(text)
                raise TimeoutError('ack lost')
            ledger = AdmissionLedger(path)
            result = ledger.submit('turn-1', 'session-A', 'lease-1', 'context', submit)
            self.assertEqual(result['state'], 'unknown')
            reopened = AdmissionLedger(path)
            self.assertEqual(reopened.submit('turn-1','session-A','lease-1','context',submit)['state'], 'unknown')
            self.assertEqual(sent, ['context'])
            with self.assertRaises(ValueError):
                reopened.submit('turn-1','session-A','lease-1','DIFFERENT',submit)
            with self.assertRaises(ValueError):
                reopened.finish('turn-1', 'stale-lease', confirmed=True)
            self.assertEqual(reopened.finish('turn-1','lease-1',confirmed=False)['state'], 'unknown')
            self.assertEqual(reopened.finish('turn-1','lease-1',confirmed=True)['state'], 'stopped')

    def test_one_unfinished_turn_per_session(self):
        with TemporaryDirectory() as tmp:
            ledger = AdmissionLedger(Path(tmp)/'ledger.db')
            self.assertEqual(ledger.submit('a','s','f','prompt',lambda _: True)['state'], 'admitted')
            with self.assertRaises(ValueError):
                ledger.submit('b','s','f','followup',lambda _: True)
            ledger.finish('a','f',confirmed=True)
            self.assertEqual(ledger.submit('b','s','f','followup',lambda _: True)['state'], 'admitted')
