"""Offline smoke test using the unified Skill, with no account."""
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent / 'skills/omni-eeg'

class StoreSkill(unittest.TestCase):
    def test_scene(self):
        with tempfile.TemporaryDirectory() as tmp:
            def run(script, *args):
                return subprocess.run([sys.executable, '-IB', SKILL/'scripts'/script, *args],
                                      cwd=tmp, check=True, capture_output=True)
            def platform(*args):
                return run('brain', 'platform', *args)
            platform('create', 'demo', '--id', 'lab.example.scene', '--name', 'Demo',
                     '--author', 'Example', '--kind', 'continuous', '--sites', 'O2,O1', '--min-hz', '500')
            with self.assertRaises(subprocess.CalledProcessError):
                run('scene.py', 'untrusted.html', 'demo')
            platform('check', 'demo')
            platform('pack', 'demo', '--out', 'demo.omniapp')
            platform('check', 'demo.omniapp')
            with zipfile.ZipFile(Path(tmp)/'demo.omniapp') as archive:
                manifest=json.loads(archive.read('manifest.json'))
                self.assertEqual(manifest['schema'],'omni.app.v3')
                self.assertEqual(manifest['permissions'],['channels.local'])
                self.assertEqual(manifest['input']['names'], ['O2', 'O1'])
                self.assertEqual(manifest['input']['minHz'], 500)
                self.assertIn(manifest['entry'],manifest['files'])
            (Path(tmp)/'demo/main.html').unlink()
            with self.assertRaises(subprocess.CalledProcessError):
                platform('check', 'demo')

if __name__ == '__main__':
    unittest.main()
