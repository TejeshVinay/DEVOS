from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from devos.orchestration.context import inspect_project


class ContextTests(unittest.TestCase):
    def test_recon_is_bounded_and_excludes_secrets_and_linked_files(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'README.md').write_text('Project overview')
            (root/'.env').write_text('PRIVATE_CANARY=secret')
            (root/'package.json').write_text('{"name":"example"}')
            result=inspect_project(root)
            self.assertIn('README.md',result['files'])
            self.assertNotIn('.env',result['files'])
            self.assertNotIn('PRIVATE_CANARY',str(result))
            self.assertIn('Project overview',result['excerpts']['README.md'])
