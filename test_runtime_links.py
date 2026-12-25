"""Exercise loopback discovery, control, polling, WS and teardown without hardware."""
import json,tempfile,unittest,threading,time
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen,Request
import sys
sys.path.insert(0,str(Path(__file__).parent.resolve()/'skills/omni-eeg/scripts'))
from runtime_view import open_view
from runtime_client import batches,_discover
from runtime_transport import connect,serve


class LocalAccess(unittest.TestCase):
    def test_restart_and_automatic_access(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(Path,'home',return_value=Path(folder)):
            service=Path(folder)/'.quanyu-eeg/links/service.json'
            for _ in range(2):
                ready=threading.Event()
                with patch('runtime_view.webbrowser.open',side_effect=lambda url:ready.set()), \
                     patch('runtime_view.serve',lambda rt:serve(rt,root=Path(folder)/'runtime')):
                    thread=threading.Thread(target=open_view,daemon=True)
                    thread.start()
                    self.assertTrue(ready.wait(5))
                    info=json.loads(service.read_text())
                    base='http://127.0.0.1:'+str(info['port'])
                    def post(path,data):
                        with urlopen(Request(base+path,data=json.dumps(data).encode()),timeout=4) as res:
                            return json.load(res)
                    try:
                        self.assertEqual(set(info),{'port','protocol','ws'})
                        self.assertEqual(_discover('test',None),(base+'/v1/eeg','allowed',None))
                        post('/source',{'mode':'virtual'})
                        with connect(info['ws'],proxy=None) as ws:
                            frame=json.loads(ws.recv(timeout=4))
                            self.assertEqual(frame['source'],'virtual')
                            self.assertTrue(next(f for f in batches(base+'/v1/eeg') if f)['rows'])
                        from websockets.exceptions import InvalidStatus
                        with self.assertRaises(InvalidStatus):
                            with connect(info['ws'],origin='https://example.org',proxy=None):
                                pass
                        post('/source',{'mode':'stop'})
                    finally:
                        post('/quit',{})
                        thread.join(4)
                    self.assertFalse(thread.is_alive())
                    self.assertFalse(service.exists())
