"""Synthetic negative controls for the admission checker. No product evidence."""
import json
import tempfile
import unittest
from pathlib import Path
import check as gate

def hx(n):return '%032x'%n
PIN='d'*64
MAN='a'*64
CYCLE='synthetic-001'
INV='c'*64
ENGINE='2026.12.30.7'

class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.d=dict(schema=gate.SCHEMA,cycle=CYCLE,manifest_sha256=MAN,link_sha256=PIN,
                    version=ENGINE,protocol=gate.PROTOCOL,platform='macOS',source='virtual',
                    mode='integration',cases=[],checks=dict.fromkeys(gate.CHECKS, True))
        self.evidence(self.d,'root',dict(cycle=CYCLE,link_sha256=PIN))
        for i,name in enumerate(gate.ORDERS):
            c={'name':name}
            for j,role in enumerate(gate.ROLES):
                start=100*(i+1)+(j*10 if i==0 else (1-j)*10 if i==1 else j)
                h=dict(pid=100+i,instance=hx(10+i),session=hx(20+i*2+j),version=ENGINE,
                       protocol=gate.PROTOCOL,link_sha256=PIN,client_pid=300+i*2+j,
                       devices=0,consumers=0,active_sources=0)
                c[role]=dict(health=h,session=h['session'],app='lab.test.'+role+'/1.0.0/'+PIN,
                             start_ns=start,ready_ns=start+5,install_before=INV,install_after=INV,installs=0)
            for idx,key in enumerate(('same','different')):
                c[key]=[dict(c[r]['health'],devices=1,active_sources=idx+1,consumers=2) for r in gate.ROLES]
            self.evidence(c,name,c)
            self.d['cases'].append(c)
        self.case=self.d['cases'][0]
    def evidence(self,d,name,body):
        b=json.dumps(body,sort_keys=True).encode()
        (self.root/name).write_bytes(b)
        d.update(evidence=name,sha256=gate.sha(b))
    def verify(self,integration=True):
        return gate.evaluate(self.d,self.root,MAN,PIN,CYCLE,ENGINE,integration)
    def rejected(self,reason):
        with self.assertRaisesRegex(gate.Blocked,reason):self.verify()
    def test_layer_limits(self):
        result=self.verify()
        self.assertFalse(result['q09_pass'] or result['release_approved'])
        self.assertEqual(result['status'],'SOFTWARE_EVIDENCE_ONLY')
        with self.assertRaisesRegex(gate.Blocked,'native evidence'):self.verify(False)
    def test_unbound_engine(self):
        self.d['version']='not-an-engine';self.rejected('contract')
    def test_health_must_match_frozen_engine(self):
        self.case['same'][0]['version']='unknown';self.rejected('stale SDK')
    def test_invalid_schema(self):
        self.d['schema']='old';self.rejected('contract')
    def test_reused_receipt(self):
        self.d['cycle']='old';self.rejected('cycle')
    def test_mixed_release(self):
        self.d['manifest_sha256']='e'*64;self.rejected('manifest')
    def test_mixed_link(self):
        self.case['different'][0]['link_sha256']='e'*64;self.rejected('stale SDK')
    def test_same_pid(self):
        self.case['skill']['health']['client_pid']=self.case['wave']['health']['client_pid'];self.rejected('separate')
    def test_owner_pid_instead_of_relay(self):
        self.case['skill']['health']['client_pid']=100;self.rejected('separate')
    def test_instance_mismatch(self):
        self.case['same'][1]['instance']=hx(999);self.rejected('split owner')
    def test_session_reuse(self):
        self.case['skill']['session']=self.case['wave']['session'];self.rejected('session reused')
    def test_unannounced_reconnect(self):
        self.case['different'][1]['session']=hx(999);self.rejected('client changed')
    def test_serial_race(self):
        race=self.d['cases'][2]['skill']
        race.update(start_ns=311,ready_ns=319);self.rejected('serialized')
    def test_start_order(self):
        self.case['skill']['start_ns']=102;self.rejected('first client')
    def test_serial_overlap(self):
        self.case['same'][0]['consumers']=1;self.rejected('simultaneous')
    def test_duplicate_acquisition(self):
        self.case['same'][1]['active_sources']=2;self.rejected('simultaneous')
    def test_cross_source(self):
        self.case['different'][1]['active_sources']=1;self.rejected('simultaneous')
    def test_counter_type(self):
        self.case['same'][0]['devices']=True;self.rejected('counters')
    def test_changed_package(self):
        self.case['wave']['install_after']='e'*64;self.rejected('installation')
    def test_reinstalled_identical(self):
        self.case['wave']['installs']=1;self.rejected('installation')
    def test_second_installation(self):
        self.case['wave'].update(install_before='e'*64,install_after='e'*64);self.rejected('multiple installations')
    def test_duplicate_order(self):
        self.case['name']='cold_race';self.rejected('launch orders')
    def test_cli_as_gui(self):
        self.d['mode']='mock';self.rejected('mock')
    def test_no_receipt(self):
        self.d['checks']={};self.rejected('missing')
    def test_all_control_failures(self):
        for k in gate.CHECKS:
            with self.subTest(k=k):
                self.d['checks'][k]=False;self.rejected('controls');self.d['checks'][k]=True
    def test_bool_is_not_count(self):
        self.d['checks']['idle_rejoin']=1;self.rejected('controls')
    def test_wrong_app(self):
        self.case['wave']['app']=self.case['skill']['app'];self.rejected('separate')
    def test_unsafe_path(self):
        self.case['evidence']='../root';self.rejected('unsafe')
    def test_altered_log(self):
        (self.root/'root').write_bytes(b'stale');self.rejected('digest')
    def test_reused_log(self):
        self.case.update(evidence='root',sha256=self.d['sha256']);self.rejected('reused')
    def test_unrelated_log(self):
        self.evidence(self.case,'old',dict(result='PASS'));self.rejected('session')
    def test_empty_controls(self):
        self.d['checks']['wave_read']=None;self.rejected('controls')
    def test_duplicate_key(self):
        with self.assertRaises(gate.Blocked):gate.parse('{"mode":"native","mode":"integration"}')
    def test_nonfinite_number(self):
        with self.assertRaises(gate.Blocked):gate.parse('[NaN]')
    def test_no_gui_receipt(self):
        self.d['mode']='native'
        self.d['native']=dict(clean_start=False,operator_independent=False)
        with self.assertRaisesRegex(gate.Blocked,'not independent'):self.verify(False)


    def native_start(self):
        self.d.update(mode='native', native=dict(clean_start=True,operator_independent=True,
                      python_installs=0,repeat_runtime_installs=0,wave=dict(entry='GUI',cycle=CYCLE,manifest_sha256=MAN)))
        return self.d['native']
    def test_duplicate_python(self):
        self.native_start()['python_installs']=1
        with self.assertRaisesRegex(gate.Blocked,'duplicate dependency'):self.verify(False)
    def test_duplicate_runtime(self):
        self.native_start()['repeat_runtime_installs']=1
        with self.assertRaisesRegex(gate.Blocked,'duplicate dependency'):self.verify(False)
    def test_script_receipt(self):
        self.native_start()['wave']['entry']='CLI'
        with self.assertRaisesRegex(gate.Blocked,'native receipt'):self.verify(False)
    def test_old_gui_receipt(self):
        self.native_start()['wave']['cycle']='old'
        with self.assertRaisesRegex(gate.Blocked,'native receipt'):self.verify(False)
    def test_wrong_gui_manifest(self):
        self.native_start()['wave']['manifest_sha256']='e'*64
        with self.assertRaisesRegex(gate.Blocked,'native receipt'):self.verify(False)
    def test_screenshot_text(self):
        w=self.native_start()['wave']
        self.evidence(w,'wave.log',[CYCLE,MAN,'wave','macOS','virtual'])
        w['screenshot']={}
        self.evidence(w['screenshot'],'screenshot','CLI output only')
        with self.assertRaisesRegex(gate.Blocked,'screenshot'):self.verify(False)
    def test_stale_link(self):
        self.d['link_sha256']='f'*64
        self.rejected('SDK pin')
    def test_cold_race_warm(self):
        race=self.d['cases'][2]
        for h in (*race['same'],*race['different'],race['wave']['health'],race['skill']['health']):
            h['instance']=self.case['wave']['health']['instance']
        self.evidence(race,'warm',race)
        self.rejected('cold race reused')
    def test_symlinked_log(self):
        (self.root/'redirect').symlink_to(self.root/'root')
        self.d['evidence']='redirect';self.rejected('link refused')

if __name__=='__main__':unittest.main()
