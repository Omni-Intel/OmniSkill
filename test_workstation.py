import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parent / 'skills/omni-eeg'
sys.path.insert(0,str(ROOT/'scripts'))
import signal_io


class Recording(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'test.bdf'
        self.meta = dict(status='complete',files=['test.bdf'],lost_samples=0,invalid_frames=0,
                         gap_events=0,received_frames=550,timeline_samples=550,padding_samples=50,
                         config=dict(channel_count=1,sample_rate_hz=200,transport='VIRTUAL_DEMO'))
        pre = bytearray(b' '*256)
        pre[:8] = b'\xffBIOSEMI'
        pre[184:188] = b'1024'
        pre[192:197] = b'BDF+C'
        pre[236],pre[244],pre[252] = 51,49,51
        def cols(width, *values):
            return ''.join(str(v).ljust(width) for v in values).encode()
        header = pre+cols(16,'O1','Status','BDF Annotations')+b' '*240+cols(8,'uV','','')
        header += b''.join(cols(8,x,x,x) for x in [-100,100,-100,100])
        header += b' '*240 + cols(8,200,200,32) + b' '*96
        record = b''.join((i%40-20).to_bytes(3,'little',signed=True) for i in range(200))+bytes(232*3)
        self.path.write_bytes(header+record*3)

    def read(self):
        self.path.with_suffix('.json').write_text(json.dumps(self.meta))
        return signal_io.read(self.path)

    def test_padding_and_source(self):
        s = self.read()
        self.assertEqual((s['source'],len(s['t']),s['data'][0][0]),('模拟回放',550,-20))
        self.assertEqual(len(signal_io.features(signal_io.process(s,'basic'))),1)
        self.assertFalse(any(s['labels']))
        self.meta['config']['transport']='USB'
        self.assertEqual(self.read()['source'],'工作站回放')

    def test_bad_recording(self):
        for key,value in [('status','recording'),('lost_samples',1),('invalid_frames',1),
                          ('padding_samples',51),('files',['other.bdf'])]:
            with self.subTest(key=key):
                old=self.meta[key]
                self.meta[key]=value
                with self.assertRaises(ValueError):
                    self.read()
                self.meta[key]=old
        self.path.write_bytes(self.path.read_bytes()[:-1])
        with self.assertRaises(ValueError):
            self.read()

    def test_flow(self):
        text=(ROOT/'SKILL.md').read_text(encoding='utf8')
        import re
        self.assertEqual(re.findall(r'^(\d\d) ',text,re.M),[f'{n:02}' for n in range(1,12)])
        self.assertNotIn('/5 步',text)
        guide=(ROOT.parents[1]/'新手指南.md').read_text(encoding='utf8')
        headings=re.findall(r'^### (\d\d)　(.+)$',guide,re.M)
        self.assertEqual(len(headings),11)
        for number,title in headings:
            self.assertIn(number+' '+title,text)
        acquisition=text.split('\n03 ',1)[1].split('\n04 ',1)[0]
        for term in ('runtime view --link','连接并采集','开始模拟','开始回放','runtime view --status','跳过安装'):
            self.assertIn(term,acquisition)
        mapping=text.split('\n04 ',1)[1].split('\n05 ',1)[0]
        for placeholder in ('O1=CH__','O2=CH__'):
            self.assertNotIn(placeholder,mapping)
            self.assertNotIn(placeholder,guide)
        for term in ('设备上报','只读展示','不请用户填写','不能从编号','原始波形免问'):
            self.assertIn(term,mapping)
        self.assertIn('references/devices.md',text)
        self.assertIn('OmniBCI-DEMO',(ROOT/'references/devices.md').read_text(encoding='utf8'))
        self.assertIn('runtime view --source virtual',text)
        self.assertGreater(text.index('runtime model install'),text.index('\n07 '))
