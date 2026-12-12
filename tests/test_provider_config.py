from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from devos.provider_config import load_provider_config


class ConfigTests(unittest.TestCase):
    def test_openrouter_alias_and_environment_precedence_without_disclosing_key(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'.env'; path.write_text('OPENROUTER_API_KEY=fixture-secret\n')
            config=load_provider_config(path,{'DEVOS_MEETING_MODEL':'explicit/model'})
            self.assertEqual(config.model,'explicit/model')
            self.assertEqual(config.api_key,'fixture-secret')
            self.assertNotIn('fixture-secret',repr(config))
            self.assertEqual(config.base_url,'https://openrouter.ai/api/v1')
            with self.assertRaisesRegex(ValueError,'CONFIGURATION_REQUIRED'):
                load_provider_config(Path(tmp)/'absent',{})
