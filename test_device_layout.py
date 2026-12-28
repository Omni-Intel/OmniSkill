"""Contract tests exercise the SDK seam with deterministic non-human samples."""
import sys, unittest, json
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

scripts=Path(__file__).resolve().parent/'skills/omni-eeg/scripts'
if not scripts.exists():
    scripts=Path(__file__).resolve().parents[3]/'开发者平台/OmniSkill/skills/omni-eeg/scripts'
sys.path.insert(0,str(scripts))
from layout_protocol import negotiate,LayoutError
from runtime_control import POSTERIOR
import eeg_input, omni_device
from runtime_view import Scope


class Device:
    def __init__(self):
        self.table=json.loads((scripts.parent/'references/layout.example.json').read_text())
        self.start_count=0
        self.ok=True
        self.stale=False
    def negotiate_layout(self,offer,timeout):
        self.table['nonce']='wrong' if self.stale else offer['nonce']
        return self.table
    def accept_layout(self,ack,timeout):
        return self.ok and all(ack[k]==self.table[k] for k in ('nonce','revision','layout_id'))
    def connect(self,*a,**kw):return self
    def __enter__(self):return self
    def __exit__(self,*a):pass
    def start(self):self.start_count+=1
    def stop(self):pass
    def read(self,count,timeout):
        return NS(sample_rate_hz=250,layout_id=self.table['layout_id'],revision='changed',
                  eeg_uv=[[1]*8],sample_indices=[1],valid=[True])


class TestLayout8(unittest.TestCase):
    def setUp(self):self.d=Device()
    def bind(self):
        return eeg_input.bind(POSTERIOR,dict(source='sdk',hz=250,names=['CH'+str(i) for i in range(1,9)],
                montage=negotiate(self.d)['montage'],rows=[list(range(1,9))]))
    def test_order(self):
        self.assertEqual(self.bind()['rows'],[[6,2]])
        c=self.d.table['channels']
        c[1]['site'],c[5]['site']='O1','O2'
        self.assertEqual(self.bind()['rows'],[[2,6]])
    def test_unknown(self):
        self.assertIsNone(negotiate(object()))
        self.d.table['channels'][1].update(site=None,enabled=False)
        with self.assertRaisesRegex(ValueError,'O2'):self.bind()
    def test_invalid(self):
        for field,value in [('unit','mV'),('model','other'),('hz',125),('schema','omni.layout.v2'),
                            ('wiring','unknown'),('reference',''),('revision',1),('channels',[])]:
            with self.subTest(field=field):
                d=Device()
                d.table[field]=value
                with self.assertRaises(LayoutError):negotiate(d)
        for field,value in [('site','O1'),('channel','CH7'),('site','xyz'),('enabled',1)]:
            d=Device()
            d.table['channels'][1][field]=value
            with self.assertRaises(LayoutError):negotiate(d)
    def test_stale(self):
        self.d.stale=True
        with self.assertRaises(LayoutError):negotiate(self.d)
    def test_reject_before_start(self):
        self.d.ok=False
        with patch.object(omni_device,'board_api',return_value=self.d):
            with self.assertRaises(LayoutError):
                with omni_device.source('ble://test',1):pass
        self.assertEqual(self.d.start_count,0)
    def test_changed_batch(self):
        with patch.object(omni_device,'board_api',return_value=self.d):
            with omni_device.source('ble://test',1) as (_,__,samples):
                with self.assertRaises(LayoutError):next(samples)
    def test_device_table_reaches_both_transports(self):
        for uri in ('serial://fixture','ble://fixture'):
            scope=Scope()
            with patch.object(omni_device,'board_api',return_value=self.d):
                with omni_device.source(uri,1,on_layout=scope.device_layout):
                    self.assertEqual(scope.montage['sites']['O1'],'CH6')
                    self.assertEqual(scope.montage['sites']['O2'],'CH2')
                    self.assertEqual(scope.montage['evidence'],'fixed')

    def test_reconnect(self):
        scope=Scope()
        scope.device_layout(negotiate(self.d))
        epoch=scope.epoch
        scope.push(250,['CH1'],[12])
        scope.device_layout(None)
        self.assertNotEqual(scope.epoch,epoch)
        self.assertFalse(scope.samples)
        self.assertIsNone(scope.montage)
if __name__=='__main__':unittest.main()
