"""Project identity stays independent of local Runtime access."""
import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent/'skills/omni-eeg/scripts'))
from runtime_client import _discover,project_id
from runtime_transport import private_file
from app_profile import profile


class Names(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        home=patch.object(Path,'home',return_value=self.root)
        home.start()
        self.addCleanup(home.stop)
        self.project=self.root/'project'
        self.project.mkdir()

    def test_no_registration_or_keys_after_rename(self):
        root=self.root/'.quanyu-eeg/links'
        root.mkdir(parents=True)
        private_file(root/'service.json',dict(port=18000,protocol='omni.local.v2'))
        name,app_id=profile(self.project,idea='打字时让小鱼游起来')
        self.assertEqual(name,'打字小鱼')
        expected=('http://127.0.0.1:18000/v1/eeg','allowed',None)
        with patch('runtime_client.http.client.HTTPConnection') as conn:
            self.assertEqual(_discover(name,None,app_id,self.project),expected)
            moved=self.project.rename(self.root/'moved')
            self.assertEqual(profile(moved,'月光小鱼',rename=True)[1],app_id)
            self.assertEqual(_discover('月光小鱼',None,app_id,moved),expected)
            self.project.mkdir()
            _,other=profile(self.project,'月光小鱼')
            self.assertNotEqual(app_id,other)
            self.assertEqual(_discover('月光小鱼',None,other,self.project),expected)
            conn.assert_not_called()
        self.assertFalse((root.parent/'app-keys').exists())

    def test_explicit_title_and_stable_id(self):
        self.assertIsNone(project_id(self.project))
        self.assertRaises(ValueError,profile,self.project,'旧项目',rename=True)
        self.assertEqual(profile(self.project,'心湖',app_id='com.example.lake'),('心湖','com.example.lake'))
        self.assertRaises(ValueError,profile,self.project,'新名字',app_id='com.example.changed')
        self.assertRaises(ValueError,profile,self.project,'../bad')
        self.assertEqual(profile(self.project),('心湖','com.example.lake'))
