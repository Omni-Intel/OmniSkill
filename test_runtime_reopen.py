import unittest, tempfile, subprocess, os, sys, json, time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

class Reopen(unittest.TestCase):
    @unittest.skipIf(os.name=='nt','POSIX test browser shim')
    def test_start_then_reopen(self):
        brain=Path(__file__).resolve().parent/'skills/quanyu-eeg/scripts/brain'
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            b=root/'browser'
            b.write_text('#!/bin/sh\necho "$1" > "$HOME/url"\n')
            b.chmod(0o700)
            def launch(mode):
                proc=subprocess.run([sys.executable,'-IB',brain,'runtime','view','--source',mode],
                     cwd=root,env=dict(os.environ,HOME=tmp,BROWSER=str(b)),capture_output=True,timeout=14)
                self.assertEqual(proc.returncode,0,proc.stderr)
                self.assertNotIn(b'http://',proc.stdout)
                for _ in range(40):
                    if (root/'url').exists() and mode in (root/'url').read_text():break
                    time.sleep(.05)
                return json.loads(proc.stdout)['settings'],urlsplit((root/'url').read_text().strip())
            status,u=launch('virtual')
            origin='http://'+u.netloc
            headers={'Authorization':'Bearer '+u.fragment,'Origin':origin}
            try:
                self.assertEqual(status,'started')
                self.assertIn('已选虚拟设备',urlopen(u.geturl()).read().decode())
                status,v=launch('real')
                self.assertEqual((status,v.port,v.query),('reused',u.port,'source=real'))
                info=json.load(urlopen(Request(origin+'/scope',headers=headers)))
                self.assertNotIn('wave',info)
                from contextlib import redirect_stdout
                from io import StringIO
                from unittest.mock import patch
                from urllib.error import HTTPError
                with patch.object(sys,'path',[str(brain.parent),*sys.path]):
                    from runtime_home import reopen_settings
                (root/'url').unlink()
                with patch.object(Path,'home',return_value=root),redirect_stdout(StringIO()) as events:
                    self.assertTrue(reopen_settings(app='a'*64,embedded=True))
                kind,port,ticket,app=events.getvalue().strip().split()
                self.assertEqual((kind,int(port),app),('OMNI_SETTINGS',u.port,'a'*64))
                endpoint=origin+'/?app='+app
                self.assertFalse(u.fragment in urlopen(endpoint).read().decode())
                req=Request(endpoint,headers={'X-Omni-Ticket':ticket})
                self.assertTrue(u.fragment in urlopen(req).read().decode())
                with self.assertRaises(HTTPError) as rejected:
                    urlopen(req)
                self.assertEqual(rejected.exception.code,403)
                self.assertFalse((root/'url').exists())
            finally:
                urlopen(Request(origin+'/quit',data=b'{}',headers=headers))
