"""The unified entry must ship every author asset and preserve visibility consent."""
import os,subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import test_store_skill as store
import zipfile

ROOT = Path(__file__).parent.resolve()
SKILL = ROOT / 'skills/omni-eeg'


PACKAGE=Path(os.environ.get("OMNI_SKILL_TEST_ZIP",ROOT/"omni-eeg.zip"))

class IntegratedStore(unittest.TestCase):
    def test_source_neutral_template(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "demo"
            subprocess.run([sys.executable, "-IB", SKILL/"scripts/brain", "platform",
                            "create", app, "--id", "lab.demo.sample", "--name", "示例",
                            "--author", "QA", "--kind", "trigger", "--sites", "C4,C3", "--min-hz", "250"], check=True)
            meta = json.loads((app/"manifest.json").read_text())
            self.assertEqual(meta["permissions"], ["channels.local"])
            self.assertEqual(meta["input"]["names"], ["C4", "C3"])
            self.assertEqual(meta["schema"],"omni.app.v3")
            self.assertNotRegex(json.loads((app/"wave-details.json").read_text())["description"], "虚拟|真实|真机")

    def test_packaged_scene(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(PACKAGE) as package:
                package.extractall(tmp)
            with patch.object(store, 'SKILL', Path(tmp)):
                store.StoreSkill('test_scene').test_scene()

    def test_legacy_beta_never_expands_audience(self):
        p = subprocess.run([sys.executable, '-IB', SKILL/'scripts/brain', 'platform',
                            'submit', 'missing.omniapp', '--channel', 'beta', '--confirm-rights'],
                           text=True, capture_output=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn('旧内测参数不能授权公开', p.stderr)

    def test_unified_skill(self):
        self.assertIn('Wave 本人发布指引', (SKILL/'SKILL.md').read_text(encoding='utf8'))
        self.assertEqual(list((ROOT/'skills').glob('*/SKILL.md')), [SKILL/'SKILL.md'])
        files = {p.relative_to(SKILL).as_posix(): p for p in SKILL.rglob('*')
                 if p.is_file() and '__pycache__' not in p.parts and p.name != '.DS_Store'}
        with zipfile.ZipFile(PACKAGE) as package:
            self.assertCountEqual(package.namelist(), files.keys())
            for name, path in files.items():
                self.assertEqual(package.read(name), path.read_bytes(), name)
