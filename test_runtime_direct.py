"""Exercise the full Board read path without accessing hardware."""
import contextlib
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent/'skills/quanyu-eeg/scripts'))
from runtime_core import Runtime
import runtime_sources as src


class Lost(Exception):
    pass


class Direct(unittest.TestCase):
    def setUp(self):
        self.runtime=Runtime(port='ble://fixture',seconds=30)
        self.calls=[]
        self.stops=[]
        self.windows=[]
        self.block=src.window('omni-8ch','normal',12)['data']
        self.limit=1
        self.sdk=SimpleNamespace(DisconnectedError=Lost,DeviceTimeoutError=Lost,TransportError=Lost,
                                 Board=SimpleNamespace(connect=self.connect))

    @contextlib.contextmanager
    def connect(self,endpoint,timeout):
        self.calls.append(endpoint)
        self.index=0
        if len(self.calls)>1:
            state=self.runtime.handle('state')
            self.assertTrue(state['abstain'])
            self.assertEqual(state['reason'],'reconnecting')
            self.assertNotIn('bands',state)
        yield SimpleNamespace(start=lambda:None,read=self.read,stop=lambda:self.stops.append(endpoint))

    def read(self,n,timeout):
        if self.index>=5000 and len(self.calls)<=self.limit:
            raise Lost()
        ids=range(self.index,self.index+n)
        self.index+=n
        return SimpleNamespace(sample_rate_hz=250,sample_indices=ids,valid=[True]*n,
            eeg_uv=[[ch[i%500] for ch in self.block] for i in ids])

    def exercise(self):
        publish=self.runtime.publish
        def observe(block):
            publish(block)
            self.windows.append(self.runtime.handle('state'))
        with patch.dict(sys.modules,omnibci=self.sdk), patch.object(self.runtime,'publish',observe), \
                patch.object(self.runtime.done,'wait',return_value=False):
            self.runtime.produce()
        self.assertEqual(self.calls,self.stops)
        self.assertEqual(set(self.calls),{'ble://fixture'})

    def test_fresh_baseline_after_disconnect(self):
        self.exercise()
        self.assertIsNone(self.runtime.failure)
        self.assertEqual(len(self.calls),2)
        self.assertEqual(self.windows[9]['reason'],'ready')
        self.assertEqual(self.windows[10]['baseline_windows'],1)
        self.assertTrue(self.windows[10]['abstain'])
        self.assertEqual(self.windows[19]['reason'],'ready')
        self.assertTrue(all(s['source']=='sdk' for s in self.windows))

    def test_retries_bounded(self):
        self.limit=4
        self.exercise()
        self.assertIsInstance(self.runtime.failure,Lost)
        self.assertEqual(len(self.calls),3)

    def test_stopped_never_connects(self):
        self.runtime.done.set()
        with patch.dict(sys.modules,omnibci=self.sdk):
            self.runtime.produce()
        self.assertFalse(self.calls)
