import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parent/'skills/omni-eeg/scripts'
sys.path.insert(0,str(ROOT))
import eeg_input as api
from runtime_view import Scope, Sources
from app_package import app_files
from mobile_project import export

SPEC=dict(api.DEFAULT,mode='sites',regions=[dict(region='枕区',sites=['O1','O2'])],min_hz=250)
NAMES=['CH1','CH2','CH3','CH4','CH5','CH6','CH7','CH8']


class Mapping(unittest.TestCase):
    def setUp(self):
        self.src=Sources()
        self.scope=Scope()
        self.src.runtime=SimpleNamespace(valid=lambda:True,monitor=self.scope,
                  stream=SimpleNamespace(source='sdk',session='s'))
        self.scope.push(250,NAMES,[0]*8)

    def set_layout(self,mapping):
        self.scope.device_layout(dict(layout_id='fixture',revision='1',
                                      montage=dict(sites=mapping,evidence='fixed',reference=None)))
        self.scope.push(250,NAMES,list(range(1,9)))
        return self.src.samples('',0)

    def test_two_devices_and_order(self):
        adapter=api.Input(SPEC)
        events=[]
        for mapping,want in [({'O1':'CH7','O2':'CH2'},[7,2]),({'O1':'CH1','O2':'CH3'},[1,3])]:
            self.src.runtime.stream.session='device-'+mapping['O1']
            f=self.set_layout(mapping)
            adapter.accept(f,events.append)
            self.assertEqual(events[-1]['rows'],[want])
            self.assertEqual(events[-1]['positions'],['O1','O2'])
            self.assertEqual(f['rows'],[list(range(1,9))])
        self.assertEqual(len(events),3)
        self.assertIsNone(events[1])
        self.scope.clear()
        self.scope.push(250,NAMES,[0]*8)
        adapter.accept(self.src.samples('',0),events.append)
        self.assertIsNone(events[-1])

    def test_refusals(self):
        old=self.scope.epoch
        f=self.set_layout({'O1':'CH7','O2':'CH2'})
        for sites in ({'O1':'CH3','O2':'CH3'},{'O9':'CH1'},{'O2':'CH9'}):
            with self.assertRaises(ValueError):api.bind(SPEC,self.set_layout(sites))
        self.assertNotEqual(old,self.scope.epoch)
        self.assertFalse(hasattr(self.src,'set_montage'))
        with self.assertRaises(ValueError):
            api.bind(SPEC,dict(f,montage=dict(f['montage'],evidence='confirmed')))
        for change in [dict(source='replay'),dict(source='virtual'),dict(hz=128),dict(stale=True),
                       dict(montage={}),dict(rows=[[None]*8]),dict(quality=[])]:
            with self.assertRaises(ValueError):api.bind(SPEC,dict(f,**change))
        with self.assertRaises(ValueError):api.bind(dict(SPEC,reference='A1'),f)
        with self.assertRaisesRegex(ValueError,'O2'):api.bind(SPEC,self.set_layout({'O1':'CH2'}))
        with self.assertRaises(ValueError):api.validate(dict(SPEC,regions=[dict(region='枕区',sites=['CH1'])]))
        self.src.runtime.stream.source='replay'
        with self.assertRaises(ValueError):api.bind(SPEC,self.set_layout({}))

    def test_cleaned_alignment(self):
        f=self.set_layout({'O1':'CH7','O2':'CH2'})
        q=[dict(name=n,valid=n!='CH1') for n in NAMES]
        out=api.bind(SPEC,dict(f,quality=q,flags=[list(range(8))]))
        self.assertEqual(out['flags'],[[6,1]])
        self.assertEqual(out['quality'],[q[6],q[1]])
        q[1]['valid']=False
        with self.assertRaises(ValueError):api.bind(SPEC,dict(f,quality=q))

    def test_generated_project(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            path=root/'rules.json'
            path.write_text(json.dumps(SPEC))
            project=root/'demo'
            result=json.loads(subprocess.check_output([sys.executable,'-IB',ROOT/'brain','runtime','app',
                          '--input-spec',path,'--out',project],cwd=root))
            self.assertEqual(api.load(project/'eeg-input.json'),SPEC)
            dest=root/'desktop'
            app_files(SimpleNamespace(project=project,entry='runtime_app.py',html='runtime_app.html',
                name=result['name'],app_id=result['app_id'],target='windows'),dest)
            self.assertEqual(api.load(dest/'eeg-input.json'),SPEC)
            self.assertTrue((dest/'runtime/eeg_input.py').exists())
            code="""import runtime_app as app
assert app.get_eeg_requirements()['mode']=='sites'
a=app.Analysis()
f=dict(names=['CH1','CH2','CH3'],source='sdk',rows=[[1,2,3]],hz=250,cursor=1)
assert a.add(f)['mode']=='waiting'
f['montage']=dict(evidence='fixed',sites={'O1':'CH3','O2':'CH1'})
a.processor.add=lambda x:x['rows']
assert a.add(f)==[[3,1]]
"""
            subprocess.run([sys.executable,'-B','-c',code],cwd=dest,check=True)
            export(ROOT/'mobile/mobile.html',root/'phone',result['name'],result['app_id'],project)
            for name in ('iOS/index.html','Android/app/src/main/assets/index.html'):
                self.assertIn('window.omniInputSpec=',(root/'phone'/name).read_text())
