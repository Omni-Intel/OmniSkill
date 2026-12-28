"""Synthetic signal checks and real loopback transports, no device or shared service."""
import json
import math
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from urllib.request import urlopen
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).parent.resolve()/'skills/omni-eeg/scripts'))
from runtime_view import Scope, Sources, Page, ThreadingHTTPServer, raw_socket
from runtime_transport import connect
from runtime_signal import Pipeline, EYE, MUSCLE, MOTION, RAIL, FLAT, LOST, UNCERTAIN, quality
from websockets.exceptions import InvalidStatus


def tone(f,t):
    return math.sin(2*math.pi*f*t)


def rms(x):
    return math.sqrt(sum(v*v for v in x)/len(x))


def process(hz,signal,mains=50):
    pipe=Pipeline(hz,mains,['C3'])
    for i in range(8*hz):
        pipe.push([signal(i/hz)])
    return tuple(zip(*[(a[0],b[0],c[0]) for a,b,c in list(pipe.history)[-4*hz:]]))


def rhythms():
    for frequencies,amplitudes in (((1.5,1.8,2,2.3,2.7),(55,80,110)),
                                    ((31,33,35,37,39),(30,45,65))):
        for f in frequencies:
            for a in amplitudes:
                yield f,a


def mixtures():
    def baseline(t):
        return 14*tone(10,t)+6*tone(20,t)+3*tone(7,t)
    def blink(t):
        return 220*math.exp(-((t-5.2)/.11)**2)
    def fast(t):
        return 70*tone(40,t) if 5<=t<6 else 0
    def step(t):
        return 280 if 5.5<=t<6.2 else 0
    yield 'overlap',baseline,lambda t:blink(t)+fast(t)+step(t)
    yield 'slow+muscle',lambda t:baseline(t)+80*tone(1.8,t),fast
    yield 'fast+eye',lambda t:baseline(t)+45*tone(37,t),blink


class Signals(unittest.TestCase):
    def test_mains(self):
        for hz,mains in ((100,50),(125,60),(250,50),(256,60),(500,50),(1000,50)):
            y,_,_=process(hz,lambda t:30000+15*tone(10,t)+sum(
                500*tone(f,t) for f in range(mains,(hz+1)//2,mains)),mains)
            self.assertAlmostEqual(rms(y),15/math.sqrt(2),delta=.1)
            for f in range(mains,(hz+1)//2,mains):
                residual=2*abs(sum(v*tone(f,i/hz) for i,v in enumerate(y)))/len(y)
                self.assertLess(residual,.1)

    def test_artifacts(self):
        hz=250
        def baseline(t):
            return 14*tone(10,t)+6*tone(20,t)+3*tone(7,t)
        ref,clean,flags=process(hz,baseline)
        self.assertEqual(clean,ref)
        self.assertFalse(any(flags))
        print('clean amplitude ratio',rms(clean)/rms([baseline(i/hz) for i in range(len(clean))]))
        for reason,noise in (
            (EYE,lambda t:220*math.exp(-((t-5)/.11)**2)),
            (MUSCLE,lambda t:70*tone(40,t) if 5<=t<6 else 0),
            (MOTION,lambda t:280 if 5<=t<5.7 else 0)):
            y,z,flags=process(hz,lambda t:baseline(t)+noise(t))
            self.assertIn(reason,flags)
            def error(values):
                return rms([a-b for a,b in zip(values,ref)])
            reduction=1-error(z)/error(y)
            print('reason',reason,'residual RMS reduction',round(reduction,4))
            self.assertGreater(reduction,{EYE:.4,MUSCLE:.45,MOTION:.55}[reason])

    def test_specificity(self):
        for f,a in ((10,40),(20,35),(40,20),(50,300)):
            y,z,q=process(250,lambda t:14*tone(10,t)+a*tone(f,t))
            self.assertFalse(any(q))
            self.assertEqual(y,z)
        for f,a in ((2,80),(35,45)):
            y,z,q=process(250,lambda t:14*tone(10,t)+a*tone(f,t))
            self.assertEqual(y,z)
            self.assertIn(UNCERTAIN,q)
            summary=quality([[flag] for flag in q],['C3'])[0]
            self.assertTrue(summary['valid'])
            self.assertEqual(summary['reasons'],['uncertain'])
            self.assertEqual(summary['score'],.8)

    def test_neighbors(self):
        for f,a in rhythms():
            with self.subTest(f=f,a=a):
                y,z,q=process(250,lambda t:14*tone(10,t)+a*tone(f,t))
                self.assertFalse(any(flag & (EYE|MUSCLE|MOTION) for flag in q))
                self.assertEqual(y,z)

    def test_mixed(self):
        for label,baseline,noise in mixtures():
            with self.subTest(case=label):
                ref,_,_=process(250,baseline)
                y,z,q=process(250,lambda t:baseline(t)+noise(t))
                before=rms([a-b for a,b in zip(y,ref)])
                after=rms([a-b for a,b in zip(z,ref)])
                self.assertLess(after,before*.9)
                self.assertTrue(any(flag & (EYE|MUSCLE|MOTION) for flag in q))
                self.assertEqual(y[:200],z[:200])

    def test_sustained_onset(self):
        # The onset can resemble an artifact. The decision must expire.
        for f,a in ((1.8,90),(33,60)):
            y,z,q=process(250,lambda t:14*tone(10,t)+(a*tone(f,t) if t>=5 else 0))
            self.assertIn(UNCERTAIN,q[-250:])
            self.assertEqual(y[-250:],z[-250:])
            print('abrupt clean onset',f,'suppressed fraction',sum(bool(v&7) for v in q[250:])/750)

    def test_continuity(self):
        scope=Scope()
        pipe=Pipeline(250,50,['C3'])
        for i in range(1800):
            row=[tone(12,i/250)]
            scope.push(250,['C3'],row)
            pipe.push(row)
            if i%37==0:
                scope.read('',0,'filtered',60)
                scope.read('',0,'cleaned')
        self.assertEqual(scope.read('',0,'filtered')['rows'],pipe.read('filtered',1250)['rows'])
        self.assertEqual(scope.read('',0,'cleaned')['rows'],pipe.read('cleaned',1250)['rows'])
        epoch=scope.epoch
        scope.push(125,['C4'],[12])
        self.assertNotEqual(scope.epoch,epoch)
        self.assertEqual(scope.read('',0,'filtered')['rows'],[(0.,)])
        scope.clear()
        self.assertFalse(scope.pipelines)

    def test_bad_channels(self):
        pipe=Pipeline(250,50,['A','B','C','D'])
        for i in range(1200):
            pipe.push([10,tone(10,i/250),1,1])
        pipe.push([10,0,187500,3000])
        _,row,flags=pipe.history[-1]
        self.assertEqual(flags,(FLAT,0,RAIL,MOTION|LOST))
        self.assertIsNotNone(row[1])
        self.assertEqual([row[i] for i in (0,2,3)],[None]*3)

    def test_loopback(self):
        src=Sources()
        scope=Scope()
        src.runtime=SimpleNamespace(valid=lambda:True,monitor=scope,
                                    stream=SimpleNamespace(source='virtual',session='isolated'))
        for i in range(1000):
            scope.push(250,['C3'],[14*tone(10,i/250)+45*tone(35,i/250)])
        with ThreadingHTTPServer(('127.0.0.1',0),Page) as server, raw_socket(src) as ws:
            server.sources=src
            server.host='127.0.0.1:%d'%server.server_port
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            self.addCleanup(thread.join,2)
            self.addCleanup(server.shutdown)
            from urllib.request import Request
            from email.message import Message
            token='z'*43
            headers=Message()
            headers['Authorization']='Bearer '+token
            headers['X-Discovery']=src.access.discovery
            src.access.request(src,headers,dict(name='signal test',scope='raw'))
            src.access.decide(src,dict(id=src.access.listing(src)[0]['id'],allow=True))
            auth={'Authorization':'Bearer '+token}
            def get(query):
                with urlopen(Request('http://'+server.host+'/v1/eeg'+query,headers=auth),timeout=3) as r:
                    return json.load(r)
            raw=get('')
            self.assertEqual(raw,get('?mode=raw'))
            self.assertNotIn('mode',raw)
            from runtime_client import batches
            address='http://'+server.host+'/v1/eeg'
            self.assertEqual(next(batches(address,token,mode='cleaned')),get('?mode=cleaned'))
            self.assertEqual(next(batches(address,token,mode='filtered',mains=60)),get('?mode=filtered&mains=60'))
            with connect(ws,proxy=None,additional_headers=auth) as a, connect(ws+'?mode=filtered&mains=60',proxy=None,additional_headers=auth) as b, connect(ws+'?mode=cleaned',proxy=None,additional_headers=auth) as c:
                self.assertEqual(json.loads(a.recv(timeout=2)),raw)
                filtered=get('?mode=filtered&mains=60')
                self.assertNotEqual(filtered['rows'],raw['rows'])
                self.assertEqual(json.loads(b.recv(timeout=2)),filtered)
                self.assertEqual(json.loads(c.recv(timeout=2)),get('?mode=cleaned'))
                scope.push(250,['C3'],[0])
                uncertain=json.loads(c.recv(timeout=2))
                self.assertEqual(uncertain,get('?mode=cleaned&epoch='+raw['epoch']+'&after=1000'))
                self.assertEqual(uncertain['flags'],[[UNCERTAIN]])
                self.assertEqual(uncertain['flag_names']['128'],'uncertain')
                self.assertTrue(uncertain['quality'][0]['valid'])
                self.assertEqual(uncertain['rows'],get('?mode=filtered&epoch='+raw['epoch']+'&after=1000')['rows'])
                self.assertEqual(json.loads(a.recv(timeout=2))['rows'],[[0]])
                scope.push(250,['C3'],[187500])
                frame=json.loads(c.recv(timeout=2))
                self.assertEqual(frame,get('?mode=cleaned&epoch='+raw['epoch']+'&after=1001'))
                self.assertEqual(frame['rows'],[[None]])
                self.assertFalse(frame['quality'][0]['valid'])
                self.assertEqual(json.loads(a.recv(timeout=2))['rows'],[[187500]])
            for query in ('?mode=bad','?mode=','?mode=raw&mode=filtered','?mains=55'):
                with self.assertRaises(HTTPError) as err:
                    get(query)
                self.assertEqual(err.exception.code,400)
                with self.assertRaises(InvalidStatus):
                    connect(ws+query,proxy=None,additional_headers=auth)
