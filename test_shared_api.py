"""Offline checks of Skill's API and browser boundary. No installation or user data."""
from pathlib import Path
from types import SimpleNamespace
import hashlib
import http.client
import json
import sys
import tempfile
import threading
import unittest

ROOT=Path(__file__).parent/'skills/omni-eeg/scripts'
sys.path.insert(0,str(ROOT.resolve()))
from runtime_probe import API,ApiError,request,response,LINK_SHA256
from shared_device import ControlStream
from preview_host import Preview,PreviewPage,Local,project
from runtime_control import POSTERIOR,declaration


class Shared(unittest.TestCase):
    def test_pinned_version_and_scope(self):
        from runtime_probe import link_args
        from preview_host import ASSETS
        link=ROOT/'runtime_link.pyc'
        self.assertEqual(hashlib.sha256(link.read_bytes()).hexdigest(),LINK_SHA256)
        self.assertFalse(link.with_suffix('.py').exists())
        self.assertIn(link.name,ASSETS)
        self.assertEqual(Path(link_args(sys.executable,ROOT)[4]),link.resolve())
        self.assertEqual(json.loads(request(1,'hello')),dict(api='1.0',id=1,method='runtime.negotiate',
                                                            params={'versions':['1.0']}))
        for bad in (False,1,'yes',None):
            with self.assertRaises(ValueError):request(2,'allow','key',confirmed=bad)
        self.assertEqual(json.loads(request(3,'allow','key',confirmed=True))['params'],
                         dict(key='key',purpose='play',scopes=['control.read'],consent=True))

    def test_fail_closed(self):
        for bad in ('{"api":"1.0","id":1,"result":true}',
                    '{"api":"1.0","id":2,"result":NaN}',
                    '{"api":"1.0","id":2,"id":2,"result":true}',
                    '{"api":"1.0","id":2,"result":true,"error":{}}',
                    '{"api":"2.0","id":2,"result":true}'):
            with self.assertRaises((ValueError,RuntimeError)):response(bad,2)
        with self.assertRaises(RuntimeError):response('{"api":"1.0","id":1,"result":{}}',1)
        with self.assertRaises(ApiError) as result:
            response(json.dumps(dict(api=API,id=2,error=dict(code='EXPIRED',message='secret',retryable=False))),2)
        self.assertNotIn('secret',str(result.exception))
        self.assertEqual(result.exception.code,'EXPIRED')

    def test_stream(self):
        row=dict(schema='omni.control.v1',session='s',epoch='e',source='virtual',generation=1,
                 subscription='private',positions=['O1','O2'],hz=250,sequence=3,event_id=3,remaining_ms=400,
                 signal_quality='usable',state='idle',abstain=False,value=.4,metric='relative-alpha-v1',
                 metric_version='1.0',rows=[[1]])
        stream=ControlStream()
        def read(**changes):
            return stream.read(SimpleNamespace(send=lambda op,key:dict(row,**changes),last_error=None),'key')
        sample=read()
        self.assertNotIn('rows',sample)
        self.assertNotIn('subscription',sample)
        for bad in (dict(hz=100),dict(positions=['C3','C4']),dict(abstain=True),
                    dict(state='reject'),dict(signal_quality='poor'),dict(metric_version='2.0'),
                    dict(session='t'),dict(subscription='other'),dict(generation=2),
                    dict(value=float('nan')),dict(remaining_ms=0),dict(sequence=2,event_id=2)):
            with self.assertRaises(ValueError):read(**bad)

    def test_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            for name,data in {'runtime_app.html':'<h1>OK</h1>','app-id.txt':'lab.demo.example',
                              'app-name.txt':'本机演练','eeg-input.json':json.dumps(POSTERIOR),
                              'control.json':json.dumps({'default':declaration('trigger')})}.items():
                (folder/name).write_text(data,encoding='utf8')
            first=project(folder)
            (folder/'runtime_app.py').write_text('raise AssertionError()')
            self.assertEqual(first,project(folder))
            (folder/'runtime_app.html').write_text('<h2>OK</h2>')
            self.assertNotEqual(first[0],project(folder)[0])
            (folder/'eeg-input.json').write_text(json.dumps(dict(POSTERIOR,min_hz=500)))
            with self.assertRaises(ValueError):project(folder)

    def test_loopback(self):
        with Local(('127.0.0.1',0),PreviewPage) as server:
            server.game=Preview(None,None,'key',dict(name='Test'))
            server.ticket='one-time'
            server.authority='127.0.0.1:'+str(server.server_port)
            server.claimed=False
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            def post(body,token='one-time',origin=None):
                conn=http.client.HTTPConnection(server.authority,timeout=3)
                try:
                    conn.request('POST','/play',body,{'X-Omni-View':token,'Content-Type':'text/plain',
                                 'Origin':origin or 'http://'+server.authority})
                    reply=conn.getresponse()
                    return reply.status,json.loads(reply.read() or b'{}')
                finally:conn.close()
            try:
                self.assertEqual(post('load',origin='null')[0],403)
                self.assertEqual(post('allow')[0],403)
                status,info=post('load')
                self.assertEqual(status,200)
                self.assertEqual(post('load')[0],403)
                self.assertEqual(post('event')[0],403)
                ticket=info['ticket']
                self.assertNotEqual(ticket,'one-time')
                self.assertIn('error',post('allow',ticket)[1])
                self.assertIn('error',post('event',ticket)[1])
                self.assertIsNone(server.game.child)
                self.assertEqual(post('stop',ticket)[1],{'released':True})
            finally:server.shutdown();worker.join()


if __name__=='__main__':unittest.main()
