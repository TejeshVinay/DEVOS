from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from devos.projects import ProjectRegistry


class ProjectTests(unittest.TestCase):
    def test_register_reopen_and_preserve_existing_source(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'source'; source.mkdir()
            (source/'work.txt').write_text('unfinished')
            registry=ProjectRegistry(root/'control')
            first=registry.register('Example',source,'Build an issue tracker',[],None)
            second=registry.register('Example',source,'Build an issue tracker',[],None)
            self.assertEqual(first['id'],second['id'])
            self.assertNotEqual(Path(first['state_db']).parent,source)
            self.assertEqual((source/'work.txt').read_text(),'unfinished')
            self.assertEqual(ProjectRegistry(root/'control').list_projects(),[first])

    def test_attachments_are_bounded_and_secrets_rejected(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'source'; source.mkdir()
            secret=source/'.env'; secret.write_text('TOKEN=synthetic')
            registry=ProjectRegistry(root/'control')
            with self.assertRaisesRegex(ValueError,'sensitive'):
                registry.register('Example',source,'Description',[secret],None)
            with self.assertRaisesRegex(ValueError,'URL'):
                registry.register('Example',source,'Description',[],'https://token@example.com/repo')
            self.assertEqual(registry.list_projects(),[])

    def test_json_and_yaml_credentials_are_rejected_before_storage(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'source'; source.mkdir()
            registry=ProjectRegistry(root/'control')
            for name,text in [('config.json','{"api_key":"fixture-secret"}'),('config.yml','password: fixture-secret'),
                              ('notes.txt','OPENROUTER_API_KEY = fixture-secret')]:
                path=source/name; path.write_text(text)
                with self.subTest(name=name), self.assertRaisesRegex(ValueError,'sensitive'):
                    registry.register('Example',source,'Description',[path],None)
            self.assertEqual(registry.list_projects(),[])
