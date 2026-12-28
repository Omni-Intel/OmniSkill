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
    def test_restart_and_scoped_access(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(Path,'home',return_value=Path(folder)):
            service=Path(folder)/'.quanyu-eeg/links/service.json'
            for _ in range(2):
                tickets=[]
                ready=threading.Event()
                with patch('runtime_view.webbrowser.open',side_effect=lambda url:(tickets.append(url.split('#')[1]),ready.set())), \
                     patch('runtime_view.serve',lambda rt:serve(rt,root=Path(folder)/'runtime')):
                    thread=threading.Thread(target=open_view,daemon=True)
                    thread.start()
                    self.assertTrue(ready.wait(5))
                    info=json.loads(service.read_text())
                    base='http://127.0.0.1:'+str(info['port'])
                    owner={}
                    def post(path,data):
                        with urlopen(Request(base+path,data=json.dumps(data).encode(),headers=owner),timeout=4) as res:
                            return json.load(res)
                    owner['X-Settings']=post('/v1/console',dict(ticket=tickets[0]))['key']
                    try:
                        self.assertEqual(set(info),{'port','protocol','ws','discovery'})
                        self.assertEqual(_discover('test',None)[1],'waiting')
                        post('/source',{'mode':'virtual'})
                        from urllib.error import HTTPError
                        from websockets.exceptions import InvalidStatus
                        with self.assertRaises(InvalidStatus):connect(info['ws'],proxy=None)
                        def listing():
                            with urlopen(Request(base+'/scope',headers=owner)) as r:return json.load(r)['grants']
                        _,status,token=_discover('test',None)
                        self.assertEqual(status,'pending')
                        auth={'Authorization':'Bearer '+token}
                        with self.assertRaises(HTTPError):urlopen(Request(base+'/v1/eeg',headers=auth))
                        post('/v1/grant',dict(id=listing()[0]['id'],allow=True))
                        with self.assertRaises(HTTPError):urlopen(Request(base+'/v1/control',headers=auth))
                        with connect(info['ws'],proxy=None,additional_headers=auth) as ws:
                            frame=json.loads(ws.recv(timeout=4))
                            self.assertEqual(frame['source'],'virtual')
                            self.assertTrue(next(f for f in batches(base+'/v1/eeg',token) if f)['rows'])
                        for mode in ('filtered','cleaned'):
                            with connect(info['ws']+'?mode='+mode,proxy=None,additional_headers=auth) as ws:
                                first=json.loads(ws.recv(timeout=4))
                                second=json.loads(ws.recv(timeout=4))
                                self.assertEqual(first['mode'],mode)
                                self.assertEqual(first['cursor'],second['start'])
                                poll=next(f for f in batches(base+'/v1/eeg',token,mode=mode) if f)
                                self.assertEqual(poll['session_id'],first['session_id'])
                                self.assertEqual(poll['rows'][:first['cursor']],first['rows'])
                                if mode=='cleaned':
                                    self.assertEqual(len(poll['quality']),8)
                                    self.assertEqual(len(poll['flags']),len(poll['rows']))
                        from websockets.exceptions import InvalidStatus
                        with self.assertRaises(InvalidStatus):
                            with connect(info['ws'],origin='https://example.org',proxy=None,additional_headers=auth):
                                pass
                        _,_,second=_discover('other',None)
                        post('/v1/grant',dict(id=listing()[1]['id'],allow=True))
                        from websockets.exceptions import ConnectionClosed
                        with connect(info['ws'],proxy=None,additional_headers=auth) as active:
                            active.recv(timeout=2)
                            post('/v1/grant',dict(id=listing()[0]['id'],allow=False))
                            with self.assertRaises(ConnectionClosed):
                                for _ in range(30):active.recv(timeout=2)
                        with self.assertRaises(HTTPError):urlopen(Request(base+'/v1/eeg',headers=auth))
                        self.assertTrue(next(f for f in batches(base+'/v1/eeg',second) if f))
                        post('/source',{'mode':'stop'})
                        post('/source',{'mode':'virtual'})
                        with self.assertRaises(PermissionError):next(batches(base+'/v1/eeg',second))
                        post('/source',{'mode':'stop'})
                    finally:
                        post('/quit',{})
                        thread.join(4)
                    self.assertFalse(thread.is_alive())
                    self.assertFalse(service.exists())
