"""Use temporary profiles and the real Runtime registration endpoint, without EEG."""
import sys,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parent/'skills/quanyu-eeg/scripts'))
from runtime_client import _identity,_discover,project_id
from runtime_view import Page
from runtime_links import Links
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

    def test_rename_move_revoke_and_same_name(self):
        root=self.root/'.quanyu-eeg/links'
        root.mkdir(parents=True)
        links=Links(root)
        with ThreadingHTTPServer(('127.0.0.1',0),Page) as server:
            server.host='127.0.0.1:'+str(server.server_port)
            server.sources=SimpleNamespace(links=links,runtime=None)
            private_file(root/'service.json',dict(port=server.server_port,boot=links.boot))
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                name,app_id=profile(self.project,idea='打字时让小鱼游起来')
                self.assertEqual(name,'打字小鱼')
                user=_identity(name,self.project)
                self.assertEqual(_discover(name,user,app_id)[1],'pending')
                links.decide(user,'allowed')
                moved=self.project.rename(self.root/'moved')
                self.assertEqual(profile(moved,'月光小鱼',rename=True)[1],app_id)
                self.assertEqual(user,_identity('月光小鱼',moved))
                self.assertEqual(_discover('月光小鱼',user,app_id)[1],'allowed')
                self.assertEqual(Links(root).records[user],dict(name='月光小鱼',status='allowed',app_id=app_id))
                self.project.mkdir()
                _,other=profile(self.project,'月光小鱼')
                self.assertNotEqual(app_id,other)
                second=_identity('月光小鱼',self.project)
                self.assertNotEqual(second,user)
                self.assertEqual(_discover('月光小鱼',second,other)[1],'pending')
                self.assertRaises(ConnectionError,_discover,'冒名',user,other)
                self.assertRaises(ConnectionError,_discover,'冒名',user)
                links.decide(user,'denied')
                profile(moved,'小鱼',rename=True)
                self.assertEqual(_discover('小鱼',user,app_id)[1],'denied')
                self.assertEqual(Links(root).records[user]['name'],'小鱼')
                with patch.object(Path,'home',return_value=self.root/'other-user'):
                    self.assertNotEqual(_identity('小鱼',moved),user)
            finally:
                server.shutdown()
                worker.join(3)

    def test_explicit_title_and_stable_id(self):
        self.assertIsNone(project_id(self.project))
        self.assertRaises(ValueError,profile,self.project,'旧项目',rename=True)
        self.assertEqual(profile(self.project,'心湖',app_id='com.example.lake'),('心湖','com.example.lake'))
        self.assertRaises(ValueError,profile,self.project,'新名字',app_id='com.example.changed')
        self.assertRaises(ValueError,profile,self.project,'../bad')
        self.assertEqual(profile(self.project),('心湖','com.example.lake'))
