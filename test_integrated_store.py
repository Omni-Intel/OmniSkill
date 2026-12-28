"""The unified entry must ship every scene asset and preserve visibility consent."""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import test_store_skill as standalone

ROOT = Path(__file__).parent.resolve()
SKILL = ROOT / 'skills/omni-eeg'


class IntegratedStore(unittest.TestCase):
    def test_source_neutral_template(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "demo"
            subprocess.run([sys.executable, "-IB", SKILL/"scripts/brain", "platform",
                            "create", app, "--id", "lab.demo.sample", "--name", "示例",
                            "--author", "QA", "--kind", "trigger"], check=True)
            meta = json.loads((app/"manifest.json").read_text())
            self.assertEqual(meta["permissions"], ["events"])
            self.assertIn("授权", meta["manual"])
            self.assertNotRegex(meta["manual"], "虚拟|真实|真机")

    def test_scene(self):
        with patch.object(standalone, 'SKILL', SKILL):
            standalone.StoreSkill('test_scene').test_scene()

    def test_legacy_beta_never_expands_audience(self):
        p = subprocess.run([sys.executable, '-IB', SKILL/'scripts/brain', 'platform',
                            'submit', 'missing.omniapp', '--channel', 'beta', '--confirm-rights'],
                           text=True, capture_output=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn('--confirm-open-beta', p.stderr)

    def test_unified_skill(self):
        self.assertIn('官网授权', (SKILL/'SKILL.md').read_text(encoding='utf8'))
        for name in ('scripts/scene.py', 'scripts/recipe.py', 'scripts/eeg_input.py',
                     'scripts/runtime_control.py', 'scripts/cover.jpg', 'references/example.html'):
            self.assertEqual((SKILL/name).read_bytes(), (standalone.SKILL/name).read_bytes())
