"""Exercise the real/virtual boundary with synthetic inputs only."""
import hashlib
import hmac
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent/'skills/quanyu-eeg/scripts'))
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
        self.real=dict(mode='real',confirm=True,id='test',app=self.a)

    def key(self,app):
        return hmac.digest(self.links.boot.encode(),('read:'+app['id']).encode(),hashlib.sha256).hex()

    def request(self,app,virtual=False):
        return self.links.request(dict(app,nonce='0'*32),virtual)['status']

    def push(self):
        self.src.runtime.monitor.push(250,['CH1'],[2.0])

    def test_only_chosen_reader_on_first_sample(self):
        self.src.change(dict(mode='virtual'))
        for app in (self.a,self.b):
            self.assertEqual(self.request(app,True),'allowed')
            self.assertEqual(self.src.samples(self.key(app),'',0)['source'],'virtual')
        self.assertFalse(self.links.path.exists())
        self.src.change(self.real)
        for app in (self.a,self.b):
            self.assertRaises(PermissionError,self.src.samples,self.key(app),'',0)
        self.push()
        self.assertEqual(self.src.samples(self.key(self.a),'',0)['rows'],[[2.0]])
        self.assertRaises(PermissionError,self.src.samples,self.key(self.b),'',0)
        self.src.change(dict(mode='virtual'))
        self.src.change(dict(mode='real',confirm=True,id='test'))
        self.links=self.src.links=Links(self.root)
        self.assertEqual(self.request(self.a),'allowed')
        self.assertEqual(self.request(self.b),'pending')
        self.push()
        self.assertEqual(self.src.samples(self.key(self.a),'',0)['source'],'sdk')
        self.links.decide(self.a['id'],'denied')
        self.assertRaises(PermissionError,self.src.samples,self.key(self.a),'',0)
        self.src.change(dict(mode='virtual'))
        self.assertEqual(self.request(self.a,True),'allowed')
        self.assertEqual(self.src.samples(self.key(self.a),'',0)['source'],'virtual')
        self.assertEqual(self.request(self.a),'denied')
        self.assertRaises(ValueError,self.src.change,self.real)

    def test_cancel_failure_and_revocation_during_connect(self):
        self.request(self.a)
        self.assertRaises(ValueError,self.src.change,dict(self.real,confirm=False))
        self.assertRaises(ValueError,self.src.change,dict(self.real,app=self.b))
        self.assertRaises(ValueError,self.src.change,dict(self.real,app=dict(self.a,name='Other')))
        self.src.change(self.real)
        self.src.change(dict(mode='stop'))
        self.assertFalse(self.links.path.exists())
        self.src.change(self.real)
        self.links.decide(self.a['id'],'denied')
        self.push()
        self.assertEqual(self.request(self.a),'denied')
        self.assertRaises(PermissionError,self.src.samples,self.key(self.a),'',0)
