import unittest, tempfile, subprocess, os, sys, json, time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

class Reopen(unittest.TestCase):
    @unittest.skipIf(os.name=='nt','POSIX test browser shim')
    def test_start_then_reopen(self):
        brain=Path(__file__).resolve().parent/'skills/omni-eeg/scripts/brain'
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            b=root/'browser'
            b.write_text('#!/bin/sh\necho "$1" > "$HOME/url"\n')
            b.chmod(0o700)
            def launch(mode):
                proc=subprocess.run([sys.executable,'-IB',brain,'runtime','view','--source',mode],
                     cwd=root,env=dict(os.environ,HOME=tmp,BROWSER=str(b)),capture_output=True,timeout=14)
                self.assertEqual(proc.returncode,0,proc.stderr)
                page=json.loads(proc.stdout)
                for _ in range(40):
                    if (root/'url').exists() and mode in (root/'url').read_text():break
                    time.sleep(.05)
                self.assertEqual(page['url'],(root/'url').read_text().strip())
                return page['settings'],urlsplit(page['url'])
            status,u=launch('virtual')
            origin='http://'+u.netloc
            headers={'Origin':origin}
            self.assertFalse(u.fragment)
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
                with patch.object(sys,'path',[str(brain.parent),*sys.path]):
                    from runtime_home import reopen_settings
                (root/'url').unlink()
                with patch.object(Path,'home',return_value=root),redirect_stdout(StringIO()) as events:
                    self.assertTrue(reopen_settings(embedded=True))
                self.assertEqual(events.getvalue().split(),['OMNI_SETTINGS',str(u.port)])
                self.assertFalse(v.fragment)
                html=urlopen(origin+'/').read().decode()
                for old in ['Authorization','location.hash','复制只读令牌','重置令牌']:
                    self.assertNotIn(old,html)
                self.assertFalse((root/'url').exists())
            finally:
                urlopen(Request(origin+'/quit',data=b'{}',headers=headers))

    @unittest.skipIf(os.name=='nt','POSIX legacy lock fixture')
    def test_selector_alongside_legacy_session(self):
        import fcntl
        brain=Path(__file__).resolve().parent/'skills/omni-eeg/scripts/brain'
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)/'.quanyu-eeg'
            old=base/'links'
            old.mkdir(parents=True)
            service=old/'service.json'
            legacy='{"port":1,"read_token":"fixture"}'
            service.write_text(legacy)
            def run(flag):
                return json.loads(subprocess.check_output(
                    [sys.executable,'-IB',brain,'runtime','view',flag],cwd=tmp,
                    env=dict(os.environ,HOME=tmp,BROWSER='/usr/bin/false'),timeout=14))
            with (old/'owner.lock').open('a+b') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                page=run('--link')
                url=page['url']
                def post(path,**kwargs):
                    with urlopen(Request(url+path,data=json.dumps(kwargs).encode(),
                                         headers={'Origin':url.rstrip('/')}),timeout=4) as res:
                        return json.load(res)
                try:
                    self.assertRegex(url,r'^http://127\.0\.0\.1:\d+/$')
                    self.assertEqual(page['link'],f'[打开 Runtime，选择设备]({url})')
                    self.assertIsNone(page['selected'])
                    self.assertEqual(run('--link')['url'],url)
                    self.assertEqual(service.read_text(),legacy)
                    for choice in ['real','virtual']:
                        post('v1/selection',source=choice)
                        status=run('--status')
                        self.assertEqual(status['selected'],choice)
                        self.assertIsNone(status['active'])
                        self.assertNotIn('wave',json.load(urlopen(url+'scope')))
                    post('source',mode='virtual')
                    self.assertEqual(run('--status')['active'],'virtual')
                    post('source',mode='stop')
                    self.assertIsNone(run('--status')['active'])
                finally:
                    post('quit')
                self.assertEqual(service.read_text(),legacy)
