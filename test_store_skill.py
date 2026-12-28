"""Offline smoke test using only the standalone distribution, with no account."""
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent / 'skills/omni-eeg-store-pilot'

class StoreSkill(unittest.TestCase):
    def test_scene(self):
        with tempfile.TemporaryDirectory() as tmp:
            def run(script, *args):
                return subprocess.run([sys.executable, '-IB', SKILL/'scripts'/script, *args],
                                      cwd=tmp, check=True, capture_output=True)
            def platform(*args):
                return run('brain', 'platform', *args)
            platform('create', 'demo', '--id', 'lab.example.scene', '--name', 'Demo',
                     '--author', 'Example', '--kind', 'continuous')
            run('scene.py', SKILL/'references/example.html', 'demo')
            platform('check', 'demo')
            platform('pack', 'demo', '--out', 'demo.omniapp')
            platform('check', 'demo.omniapp')
            with zipfile.ZipFile(Path(tmp)/'demo.omniapp') as archive:
                self.assertEqual(json.loads(archive.read('index.html'))['schema'], 'omni.scene.v1')
                self.assertEqual(json.loads(archive.read('manifest.json'))['permissions'], ['events'])
            (Path(tmp)/'demo/index.html').write_text('<script>alert(1)</script>')
            with self.assertRaises(subprocess.CalledProcessError):
                platform('check', 'demo')

if __name__ == '__main__':
    unittest.main()
