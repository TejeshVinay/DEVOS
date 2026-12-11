import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from devos.controller import ControllerAPI


class ReadModelTests(unittest.TestCase):
    def test_cli_snapshot_matches_controller_after_reopen(self):
        with TemporaryDirectory() as directory:
            project = Path(directory)
            database = project / "state.db"
            api = ControllerAPI(database)
            empty = api.snapshot()
            self.assertEqual(empty.phase, "INIT")
            self.assertFalse(database.exists())
            api.open_project(project,"Disposable project")
            result = subprocess.run(
                [sys.executable,"-B","-m","devos","--db",str(database),"snapshot","--json"],
                check=True,capture_output=True,text=True,timeout=15,
            )
            report = json.loads(result.stdout)
            self.assertEqual(report,api.snapshot_dict())
            self.assertEqual(report["phase"],"BUILD")
            self.assertEqual(report["cursor"],1)
            self.assertEqual(report["usage"],"UNKNOWN")

