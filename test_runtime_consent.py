"""Exercise the real/virtual boundary with synthetic inputs only."""
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent/'skills/omni-eeg/scripts'))
from runtime_view import Sources


class Consent(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        worker=patch('runtime_view.serve',lambda rt:rt.done.wait(10))
        worker.start()
        self.addCleanup(worker.stop)
        self.src=Sources()
        self.addCleanup(self.src.close)
        self.src.candidates['test']=('ble://fixture','fixture',time.monotonic())
        self.a=dict(name='Fish',id='a'*64)
        self.b=dict(name='Other',id='b'*64)
        self.real=dict(mode='real',confirm=True,id='test')

    def push(self):
        self.src.runtime.monitor.push(250,['CH1'],[2.0])

    def test_two_apps_switch_stop_and_restart(self):
        old=self.root/'grants.json'
        old.write_text('{"old":{"status":"denied"}}')
        self.src.change(dict(mode='virtual'))
        self.assertEqual(self.src.samples('',0)['source'],'virtual')
        self.src.change(self.real)
        self.push()
        first=self.src.samples('',0)
        self.assertEqual(first['rows'],[[2.0]])
        self.src.change(dict(mode='stop'))
        self.assertRaises(PermissionError,self.src.samples,'',0)
        self.src.change(self.real)
        self.push()
        self.assertNotEqual(first['epoch'],self.src.samples('',0)['epoch'])
        self.assertEqual(old.read_text(),'{"old":{"status":"denied"}}')

    def test_device_confirmation_still_required(self):
        self.assertRaises(ValueError,self.src.change,dict(self.real,confirm=False))
        self.assertIsNone(self.src.runtime)
        self.src.change(self.real)
        self.push()
        self.assertEqual(self.src.samples('',0)['rows'],[[2.0]])
        self.assertFalse((self.root/'grants.json').exists())

    def test_loopback_closed_and_foreign_origins_denied(self):
        from http.client import HTTPConnection
        from http.server import ThreadingHTTPServer
        from runtime_view import Page
        import threading
        self.src.change(self.real)
        self.push()
        with ThreadingHTTPServer(('127.0.0.1',0),Page) as server:
            server.host='127.0.0.1:'+str(server.server_port)
            server.sources=self.src
            server.ws='ws://127.0.0.1:1/v1/eeg'
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                headers={'X-Settings':self.src.access.owner}
                def status(path='/v1/eeg',options=headers,method='GET'):
                    conn=HTTPConnection('127.0.0.1',server.server_port,timeout=3)
                    try:
                        conn.request(method,path,body=b'{}' if method=='POST' else None,headers=options)
                        return conn.getresponse().status
                    finally:
                        conn.close()
                for route in ('/scope','/v1/info','/v1/eeg','/v1/control','/v1/capabilities'):
                    self.assertEqual(status(route,{}),403)
                for route in ('/source','/v1/selection','/v1/montage','/quit','/v1/grant'):
                    self.assertEqual(status(route,{},'POST'),403)
                self.assertEqual(status('/v1/montage',headers,'POST'),404)
                self.assertEqual(status(),200)
                self.assertEqual(status('/scope'),200)
                self.assertEqual(status(options=dict(headers,Origin='https://example.org')),403)
                self.assertEqual(status(options=dict(headers,Host='example.org')),403)
                self.assertEqual(status('/quit',{'Origin':'https://example.org'},'POST'),403)
                self.assertEqual(status('/scope',{'Sec-Fetch-Site':'cross-site'}),403)
                self.assertEqual(status('/access',{},'POST'),403)
                self.src.change({'mode':'stop'})
                self.assertEqual(status(),409)
            finally:
                server.shutdown()
                worker.join(3)

    def test_access_expiry_and_scope(self):
        from email.message import Message
        self.src.change(self.real)
        self.push()
        access=self.src.access
        headers=Message()
        headers['Authorization']='Bearer '+'A'*43
        body=dict(name='fixture',scope='raw')
        self.assertRaises(PermissionError,access.request,self.src,headers,body)
        headers['X-Discovery']=access.discovery
        self.assertEqual(access.request(self.src,headers,body)['status'],'pending')
        row=access.listing(self.src)[0]
        access.decide(self.src,dict(id=row['id'],allow=True))
        self.assertTrue(access.permits(self.src,headers,'raw'))
        self.assertFalse(access.permits(self.src,headers,'control'))
        self.assertRaises(PermissionError,access.request,self.src,headers,dict(body,name='other'))
        with patch('runtime_links.time.monotonic',return_value=time.monotonic()+901):
            self.assertFalse(access.permits(self.src,headers,'raw'))
            self.assertFalse(access.listing(self.src))
