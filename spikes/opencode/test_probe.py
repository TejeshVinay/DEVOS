import json
import subprocess
import sys
import unittest

from probe import SPIKE, STREAM, create_workspaces, git, normalize, replay, scratch_directory


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.lines = STREAM.read_text(encoding="utf-8").splitlines()

    def test_independent_sessions_resume_and_deduplicate_usage(self):
        report = replay(self.lines)
        self.assertEqual(
            report["sessions"]["fake-d1"],
            {"workspace": "d1", "state": "idle", "turns": 2,
             "usage": {"observed_delta_tokens": (12, 3)}},
        )
        self.assertEqual(
            report["sessions"]["fake-d2"],
            {"workspace": "d2", "state": "stopped", "turns": 1,
             "usage": {"state": "UNKNOWN"}},
        )
        self.assertEqual(report["event_ids_by_session"]["fake-d1"].count("e06"), 1)

    def test_cancel_does_not_imply_confirmed_stop(self):
        incomplete = [line for line in self.lines if normalize(line).event_id != "e11"]
        self.assertEqual(replay(incomplete)["sessions"]["fake-d2"]["state"], "cancelling")

    def test_invalid_stream_events_are_rejected(self):
        for bad_line in (
            "{",
            '{"id":"e06","session":"fake-d1","type":"usage","input":13,"output":3}',
            '{"id":"e13","session":"other","type":"created"}',
            '{"id":"e13","session":"fake-d1","type":"future_event"}',
            '{"id":"e13","session":"fake-d1","type":"usage","input":true,"output":3}',
            '{"id":"e13","session":"fake-d2","type":"prompt_started"}',
        ):
            with self.subTest(bad_line=bad_line), self.assertRaises(ValueError):
                replay([*self.lines, bad_line])

    def test_disposable_git_workspaces_have_same_base_and_independent_changes(self):
        with scratch_directory() as directory:
            workspaces = create_workspaces(directory)
            left, right = workspaces["d1"], workspaces["d2"]
            self.assertEqual(git(left, "rev-parse", "HEAD"), git(right, "rev-parse", "HEAD"))
            (left / "left.py").write_text('LABEL = "changed"\n', encoding="utf-8")
            self.assertEqual(git(left, "diff", "--name-only", "HEAD"), "left.py")
            self.assertEqual(git(right, "status", "--porcelain"), "")
            self.assertEqual((right / "left.py").read_text(encoding="utf-8"), 'LABEL = "left"\n')

    def test_real_dispatch_is_blocked(self):
        result = subprocess.run(
            [sys.executable, "-B", str(SPIKE / "probe.py"), "--live"],
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("Live dispatch blocked", result.stderr)

    def test_default_command_reports_fake_evidence(self):
        result = subprocess.run(
            [sys.executable, "-B", str(SPIKE / "probe.py")],
            capture_output=True, text=True, timeout=45,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["mode"], "fake")
        self.assertEqual(report["provider_calls"], 0)
        self.assertEqual(set(report["base_commits"]), {"d1", "d2"})


if __name__ == "__main__":
    unittest.main()
