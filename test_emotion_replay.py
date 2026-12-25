"""Offline fixtures. Real recordings are deliberately outside the source tree."""
import csv
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent/'skills/omni-eeg/scripts'))
from emotion_archive import resample
from emotion_plan import parse
from emotion_studio import Recording,generate,rows
from runtime_view import Scope,Sources


class Emotion(unittest.TestCase):
    def test_chinese(self):
        p=parse('生成八通道、二百五十赫兹，持续五分钟，前一分钟平静，接下来两分钟快乐，然后一分钟紧张，最后一分钟恢复平静')
        self.assertEqual((p['channels'],p['hz'],p['samples']),(8,250,75000))
        self.assertEqual([s['start'] for s in p['segments']],[0,15000,45000,60000])
        self.assertEqual(parse('L1 四通道 平静、快乐各3秒')['channels'],4)
        self.assertEqual(parse('L2 通道数为16 采样率500 高兴悲伤共10秒')['seconds'],10)

    def test_ambiguity(self):
        for text in ('L3 9通道开心2秒','GamER 2通道开心3秒','L3 紧张3秒','GamER 开心13秒',
                     'L2 GamER 开心5秒','L4 开心4秒','情绪5秒','L3 开心','8通道 总长9秒 开心2秒 难过2秒',
                     'L2 16通道 -10Hz 开心5秒','平静3秒然后眨眼','L1 开心1.5秒'):
            with self.subTest(text=text),self.assertRaises(ValueError):parse(text)
        p=parse('GamER 开心13秒',loop=True)
        self.assertEqual([s['repeat'] for s in p['segments']],[False,True])

    def test_labels_and_waveform(self):
        def signal(level,label):
            return list(rows(parse(level+' 1通道 '+label+'2秒')))
        self.assertEqual(signal('L1','开心'),signal('L1','难过'))
        def ratio(label):
            samples=signal('L2',label)
            def energy(freq):
                return sum(sum(x[0]*f(2*math.pi*i*freq/250) for i,x in enumerate(samples))**2
                           for f in (math.sin,math.cos))
            return energy(10)/energy(20)
        self.assertLess(ratio('开心'),1)
        self.assertGreater(ratio('难过'),1)

    def test_resample(self):
        for hz in (125,400):
            a=list(resample([[4,-1]]*500,250,hz,hz*2))
            self.assertEqual(len(a),hz*2)
            self.assertTrue(all(abs(x-4)<1e-7 and abs(y+1)<1e-7 for x,y in a))
        wave=[[math.sin(2*math.pi*i*90/250)] for i in range(500)]
        self.assertLess(max(abs(r[0]) for r in list(resample(wave,250,125,250))[30:-30]),.01)

    def test_guard_and_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'record'
            p=parse('GamER 开心13秒',loop=True)
            self.assertRaises(ValueError,generate,p,root,False)
            with patch('emotion_archive.gamer',return_value={'开心':[[i] for i in range(4800)]}):
                generate(p,root,True)
            rec=Recording(root)
            src=Sources(recording=rec)
            self.assertRaises(ValueError,src.scan,'serial')
            self.assertRaises(ValueError,src.change,{'mode':'real'})
            stream=Scope(rec)
            for _ in range(4801):stream.push(400,['CH1'],[0.0])
            self.assertEqual(len(stream.read(stream.epoch,4799)['segments']),2)
            self.assertTrue(stream.read(stream.epoch,4800)['segments'][0]['repeat'])
            with rec.file.open(encoding='utf8') as f:
                data=list(csv.reader(f))
            self.assertEqual(len(data),5201)
            self.assertEqual(data[4801][-1],'L3-2')
            self.assertEqual(data[4801][1],data[1][1])
            rec.file.write_text('edited',encoding='utf8')
            self.assertRaises(ValueError,Recording,root)

    def test_menu_prepare_then_switch(self):
        src=Sources()
        with patch('runtime_view.serve',lambda rt:rt.done.wait(5)):
            try:
                src.change({'mode':'virtual'})
                previous=src.runtime
                self.assertRaises(ValueError,src.prepare,{'source':'GamER','text':'开心2秒'})
                self.assertRaises(ValueError,src.prepare,{'source':'L2','text':'80通道 开心2秒'})
                clip=src.prepare({'source':'L1','text':'8通道 开心3秒'})
                next_clip=src.prepare({'source':'L2','text':'16通道 快乐4秒'})
                self.assertIs(src.runtime,previous)
                self.assertRaises(ValueError,src.change,dict(mode='virtual',prepared=clip['key']))
                self.assertIs(src.runtime,previous)
                src.change(dict(mode='virtual',prepared=next_clip['key']))
                self.assertTrue(previous.done.is_set())
                self.assertEqual(src.runtime.monitor.recording.plan['channels'],16)
                src.change(dict(mode='virtual'))
                self.assertIsNone(src.runtime.monitor.recording)
            finally:
                src.close()
