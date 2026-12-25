"""Exercise the real/virtual boundary with synthetic inputs only."""
import hashlib
import hmac
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent/'skills/omni-eeg/scripts'))
from runtime_links import Links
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
        self.links=self.src.links=Links(self.root)
        self.src.candidates['test']=('ble://fixture','fixture',time.monotonic())
        self.a=dict(name='Fish',id='a'*64)
        self.b=dict(name='Other',id='b'*64)
        self.real=dict(mode='real',confirm=True,id='test')

    def key(self,app):
        return hmac.digest(self.links.boot.encode(),('read:'+app['id']).encode(),hashlib.sha256).hex()

    def request(self,app,virtual=False):
        return self.links.request(dict(app,nonce='0'*32),virtual)['status']

    def push(self):
        self.src.runtime.monitor.push(250,['CH1'],[2.0])

    def test_two_apps_switch_stop_and_restart(self):
        old=self.root/'grants.json'
        old.write_text('{"old":{"status":"denied"}}')
        self.links=self.src.links=Links(self.root)
        self.src.change(dict(mode='virtual'))
        for app in (self.a,self.b):
            self.assertEqual(self.request(app,True),'allowed')
            self.assertEqual(self.src.samples(self.key(app),'',0)['source'],'virtual')
        self.src.change(self.real)
        self.push()
        keys=[self.key(self.a),self.key(self.b),self.links.read_token]
        for key in keys:
            self.assertEqual(self.src.samples(key,'',0)['rows'],[[2.0]])
        self.assertRaises(PermissionError,self.src.samples,'invalid','',0)
        self.src.change(dict(mode='stop'))
        for key in keys:
            self.assertRaises(PermissionError,self.src.samples,key,'',0)
        self.links=self.src.links=Links(self.root)
        self.src.change(self.real)
        self.push()
        for key in keys:
            self.assertRaises(PermissionError,self.src.samples,key,'',0)
        self.assertEqual(self.src.samples(self.links.read_token,'',0)['source'],'sdk')
        self.assertEqual(old.read_text(),'{"old":{"status":"denied"}}')

    def test_device_confirmation_still_required(self):
        self.assertRaises(ValueError,self.src.change,dict(self.real,confirm=False))
        self.assertIsNone(self.src.runtime)
        self.src.change(self.real)
        self.push()
        self.assertEqual(self.request(self.b),'allowed')
        self.assertEqual(self.src.samples(self.key(self.b),'',0)['rows'],[[2.0]])
        self.assertFalse((self.root/'grants.json').exists())

    def test_loopback_reader_cannot_control_or_read_from_web_origin(self):
        from http.client import HTTPConnection
        from http.server import ThreadingHTTPServer
        from runtime_view import Page
        import threading
        self.src.change(self.real)
        self.push()
        with ThreadingHTTPServer(('127.0.0.1',0),Page) as server:
            server.host='127.0.0.1:'+str(server.server_port)
            server.sources=self.src
            server.auth=b'Bearer owner-fixture'
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                headers={'Authorization':'Bearer '+self.links.read_token}
                def status(path='/v1/eeg',options=headers,method='GET'):
                    conn=HTTPConnection('127.0.0.1',server.server_port,timeout=3)
                    try:
                        conn.request(method,path,headers=options)
                        return conn.getresponse().status
                    finally:
                        conn.close()
                self.assertEqual(status(),200)
                self.assertEqual(status(options={}),403)
                self.assertEqual(status(options=dict(headers,Origin='https://example.org')),403)
                self.assertEqual(status(options=dict(headers,Host='example.org')),403)
                self.assertEqual(status('/source',dict(headers,Origin='http://'+server.host),'POST'),403)
                self.src.change({'mode':'stop'})
                self.assertEqual(status(),403)
            finally:
                server.shutdown()
                worker.join(3)
