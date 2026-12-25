"""An upgrade must not leave two discoverable skills or overwrite local edits."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import install_global as setup


class Upgrade(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.legacy = self.home/'.agents/skills'/setup.LEGACY_NAME
        self.current = self.legacy.with_name('omni-eeg')
        self.legacy.mkdir(parents=True)
        (self.legacy/'SKILL.md').write_text('old')
        (self.legacy/setup.LEGACY_MARKER).write_text(json.dumps(setup.manifest(self.legacy)))

    def install(self):
        with patch.object(Path, 'home', return_value=self.home), patch.dict(
                'os.environ', CODEX_HOME=str(self.home/'.codex')):
            setup.install()

    def test_upgrade(self):
        self.install()
        self.install()
        self.assertFalse(self.legacy.exists())
        self.assertIn('name: omni-eeg', (self.current/'SKILL.md').read_text(encoding='utf8'))
        self.assertIn('$omni-eeg', (self.current/'agents/openai.yaml').read_text(encoding='utf8'))
        backups = list((self.home/'.agents/omni-eeg-backups').rglob('SKILL.md'))
        self.assertEqual([p.read_text() for p in backups], ['old'])

    def test_modified(self):
        (self.legacy/'SKILL.md').write_text('edited')
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual((self.legacy/'SKILL.md').read_text(),'edited')
        self.assertFalse(self.current.exists())

    def test_registered(self):
        (self.home/'.codex').mkdir()
        (self.home/'.codex/hooks.json').write_text(json.dumps({'command':str(self.legacy)}))
        with self.assertRaises(ValueError):
            self.install()
        self.assertTrue(self.legacy.exists())
        self.assertFalse(self.current.exists())
