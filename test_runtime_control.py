"""No physical device or live desktop account."""
import math
import sys
from pathlib import Path
import threading
import time
import json
from types import SimpleNamespace
from urllib.request import urlopen,Request
from urllib.error import HTTPError
import unittest

sys.path.insert(0,str(Path(__file__).parent.resolve()/'skills/omni-eeg/scripts'))
from runtime_control import Control, Gate, Stream, measure, declaration
from runtime_view import Sources,Scope,ThreadingHTTPServer,Page
import runtime_sources
import runtime_play


def fixture(source='virtual'):
    src=Sources()
    scope=Scope()
    scope.montage=dict(sites={'O1':'CH7','O2':'CH8'},reference=None,
                       evidence='synthetic' if source=='virtual' else 'fixed')
    src.runtime=SimpleNamespace(valid=lambda:True,monitor=scope,
            stream=SimpleNamespace(source=source,session='s'))
    return src,scope


class Controls(unittest.TestCase):
    def test_cross_stage(self):
        gate=Gate()
        self.assertEqual([gate.step(v) for v in [.4,.8,.65,.75,.5,.8,.9,.9]],
                         ['release','trigger','idle','idle','release','trigger','idle','idle'])
        self.assertEqual(Gate().step(.99),'idle')

    def test_quality(self):
        for x,reason in [(0,'平线'),(-187500,'饱和'),(187500,'饱和'),(None,'缺失')]:
            self.assertIn(reason,measure([[x]]*250,250)[1])
        for freq in [1,10,40,50,60]:
            wave=[[12*math.sin(i*freq*math.tau/250)] for i in range(250)]
            x,reason=measure(wave,250)
            if freq==10:self.assertAlmostEqual(x,1)
            else:self.assertTrue(reason)

    def test_primary_and_unused(self):
        src,scope=fixture('sdk')
        s=Stream()
        names=['CH'+str(i+1) for i in range(8)]
        for j in range(36):
            for i in range(50):
                val=math.sin(math.tau*(i+j*50)*10/250)
                scope.push(250,names,[187500]*6+[val,val])
            e=s.read(src)
        self.assertIsNotNone(e['value'])
        self.assertNotIn('rows',e)
        scope.push(250,names,[0]*7+[-187500])
        self.assertIn('饱和',s.read(src)['reason'])
        scope.at=time.monotonic()-1
        self.assertEqual(s.read(src)['state'],'unavailable')
        scope.clear()
        scope.push(250,names,list(range(8)))
        self.assertEqual(s.read(src)['state'],'unavailable')

    def test_source_evidence(self):
        src,scope=fixture('replay')
        scope.push(250,['CH7','CH8'],[1,1])
        self.assertEqual(Stream().read(src)['state'],'unavailable')
        scope.montage['evidence']='recording'
        self.assertEqual(Stream().read(src)['state'],'calibrating')

    def test_public_events(self):
        src,scope=fixture()
        with ThreadingHTTPServer(('127.0.0.1',0),Page) as server:
            server.host='127.0.0.1:%d'%server.server_port
            server.sources=src
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                seen=set()
                for i in range(6):
                    b=runtime_sources.window('omni-8ch','alpha' if i%2==0 else 'beta',i)
                    for j,row in enumerate(zip(*b['data'])):
                        scope.push(250,b['channels'],row)
                        if j%50==49:
                            with urlopen(Request('http://'+server.host+'/v1/control',headers={'X-Settings':src.access.owner}),timeout=2) as r:
                                event=json.load(r)
                            self.assertNotIn('rows',event)
                            self.assertEqual(event['schema'],'omni.control.v1')
                            seen.add(event['state'])
                self.assertTrue({'release','trigger','idle','calibrating'}<=seen)
                self.assertEqual(src.control()['event_id'],event['event_id'])
            finally:server.shutdown()

    def test_private_boundary(self):
        with ThreadingHTTPServer(('127.0.0.1',0),runtime_play.Settings) as server:
            server.host='127.0.0.1:%d'%server.server_port
            server.key='private'
            server.sources=Sources()
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                for path in ('/','/scope','/v1/eeg','/?access=invalid'):
                    with self.assertRaises(HTTPError) as error:
                        urlopen('http://'+server.host+path,timeout=2)
                    self.assertEqual(error.exception.code,403)
                with urlopen('http://'+server.host+'/?access=private') as r:
                    self.assertIn('X-Settings',r.read().decode())
            finally:server.shutdown()

    def test_shared_disconnect_keeps_owner(self):
        from unittest.mock import patch
        src,scope=fixture()
        scope.push(250,['CH7','CH8'],[1,1])
        cap=src.capabilities()
        self.assertEqual(cap['schema'],'omni.device.v1')
        self.assertNotIn('rows',cap)
        with ThreadingHTTPServer(('127.0.0.1',0),Page) as server:
            server.host='127.0.0.1:%d'%server.server_port
            server.sources=src
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                app=runtime_play.Session(SimpleNamespace(sources=Sources()),runtime_play.POSTERIOR)
                with patch.object(runtime_play,'device_page',return_value={'port':server.server_port}), patch('runtime_client.desktop_service',return_value={'port':server.server_port,'discovery':src.access.discovery}):
                    app.switch('shared')
                    self.assertEqual(app.snapshot()['state'],'unavailable')
                    pending=src.access.listing(src)[0]
                    self.assertEqual(pending['scope'],'control')
                    src.access.decide(src,dict(id=pending['id'],allow=True))
                    data=app.snapshot()
                    self.assertEqual(data['schema'],'omni.control.v1')
                    self.assertTrue(data['shared'])
                    self.assertNotIn('rows',data)
                    app.switch('stop')
                    self.assertTrue(src.active().valid())
                    self.assertEqual(app.snapshot()['state'],'unavailable')
            finally:server.shutdown()

    def test_stream_break_recalibrates(self):
        src,scope=fixture()
        for i in range(33):
            for j in range(50):
                scope.push(250,['CH7','CH8'],[math.sin(math.tau*(j+i*50)*10/250)]*2)
            e=src.control()
        self.assertIsNotNone(e['value'])
        old=e['epoch']
        scope.device_layout(dict(layout_id='test',revision='2',montage=dict(
            evidence='synthetic',reference=None,sites={'O1':'CH8','O2':'CH7'})))
        self.assertIsNone(src.control()['value'])
        scope.push(250,['CH7','CH8'],[12,13])
        self.assertNotEqual(old,src.control()['epoch'])
        self.assertEqual(src.control()['state'],'calibrating')
