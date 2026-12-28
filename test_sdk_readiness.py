"""Run with a disposable CPython venv. SDK_WHEELS points to verified local
0.3.6 and 0.4.0 wheels for this host, all three drivers and NumPy.
"""
import json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

scripts=Path(__file__).resolve().parent/'skills/omni-eeg/scripts'
sys.path.insert(0,str(scripts))
import environment as env


class Resolution(unittest.TestCase):
    def test_release(self):
        for platform in ('macosx_11_0_arm64','macosx_10_12_x86_64','win_arm64','win_amd64',
                         'manylinux_2_28_aarch64','manylinux_2_28_x86_64'):
            tags=['cp311-abi3-'+platform,'py3-none-any']
            for k in ('eeg8','eeg32','trigger'):
                self.assertEqual(env.match_wheel(env.RELEASE,tags,'omnibci_'+k,'0.4.0'),
                                 f'omnibci_{k}-0.4.0-cp311-abi3-{platform}.whl')
            self.assertEqual(env.match_wheel(env.RELEASE,tags,'omnibci','0.4.0'),'omnibci-0.4.0-py3-none-any.whl')

    def test_reject(self):
        for tag in ('cp310-abi3-win_amd64','cp311-abi3-win32','cp311-abi3-musllinux_1_2_x86_64'):
            with self.assertRaisesRegex(ValueError,'架构'):
                env.match_wheel(env.RELEASE,[tag],'omnibci_eeg8','0.4.0')
        with self.assertRaises(ValueError):
            env.match_wheel(env.RELEASE,['cp311-abi3-win_amd64'],'omnibci_eeg8','0.4.1')

    @patch.object(env,'command',return_value='cp311-abi3-win_arm64\npy3-none-any')
    def test_network(self,_):
        a=SimpleNamespace(wheel=None,wheelhouse=None,backend=['stm32'])
        with patch.object(env.urllib.request,'urlopen',side_effect=OSError('offline')):
            with self.assertRaisesRegex(ValueError,'网络.*wheelhouse'):
                env.sdk_packages(a,'.')
        with patch.object(env,'download',side_effect=lambda asset,*args:Path(asset['name'])) as get:
            paths=env.sdk_packages(a,'.')
            self.assertEqual(len(paths),2)
            self.assertTrue(paths[1].endswith('omnibci_eeg32-0.4.0-cp311-abi3-win_arm64.whl'))
            self.assertTrue(all(c.args[0]['digest'].startswith('sha256:') for c in get.call_args_list))


@unittest.skipUnless(os.getenv('SDK_WHEELS'),'provide verified SDK_WHEELS')
class Entry(unittest.TestCase):
    def setUp(self):
        self.assertNotEqual(sys.prefix,sys.base_prefix)
        self.assertTrue((scripts/'.bundled').exists())
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.wh=Path(os.environ['SDK_WHEELS']).resolve()
        self.core=next(self.wh.glob('omnibci-0.4.0-*'))
        self.old=next(self.wh.glob('omnibci-0.3.6-*'))
        self.off=['--wheelhouse',self.wh,'--wheel',self.core]
        self.py=self.root/'.eeg-env'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')

    def cli(self,action,*args,code=0):
        scope=['--only','sdk'] if action in ('setup','doctor') else ['--need','omni']
        p=subprocess.run([sys.executable,'-IB',scripts/'brain','env',action,'--json',*scope,*args],
                         cwd=self.root,capture_output=True,text=True,timeout=90)
        self.assertEqual(p.returncode,code,p.stdout+p.stderr)
        report=json.loads(p.stdout)
        self.assertFalse(report['hardware_verified'])
        return report

    def test_consent(self):
        opts=[*self.off,'--backend','stm32']
        plan=self.cli('plan',*opts)
        self.assertFalse(plan['network'])
        token=['--approved-plan',plan['plan_id']]
        self.cli('apply',*self.off,*token,code=3)
        self.assertFalse(self.py.exists())
        self.assertEqual(self.cli('apply',*opts,*token)['status'],'ready')
        self.cli('doctor','--backend','eeg32')
        self.assertIn('混装',self.cli('setup','--wheelhouse',self.wh,'--wheel',self.old,code=2)['checks']['sdk']['detail'])
        self.cli('doctor',code=2)
        self.cli('doctor','--backend','trigger',code=2)
        self.cli('setup',*self.off,'--backend','trigger','--backend','esp32')
        self.cli('doctor')
        self.cli('doctor','--backend','trigger','--backend','eeg32')

    def test_legacy(self):
        self.cli('setup','--wheelhouse',self.wh,'--wheel',self.old)
        self.assertIn('0.3.6',self.cli('doctor')['checks']['sdk']['detail'])
        self.assertEqual(self.cli('plan')['actions'],[])
        self.assertEqual(self.cli('plan',*self.off)['status'],'awaiting_consent')
        self.pip(next(self.wh.glob('omnibci_eeg8-*')),'--no-deps')
        self.assertIn('混装',self.cli('doctor',code=2)['checks']['sdk']['detail'])

    def pip(self,wheel,*flags):
        subprocess.run([self.py,'-m','pip','install',*flags,'--no-index','--find-links',self.wh,wheel],
                       check=True,stdout=subprocess.DEVNULL)

    def test_broken(self):
        subprocess.run([sys.executable,'-m','venv',self.py.parent.parent],check=True)
        self.pip(self.core)
        self.assertIn('缺少 omnibci-eeg8',self.cli('doctor',code=2)['checks']['sdk']['detail'])
        self.pip(next(self.wh.glob('omnibci_eeg8-*')))
        self.cli('doctor')
        site=next(self.py.parent.parent.rglob('site-packages'))
        native=next((site/'_omnibci_eeg8').glob('*.so' if os.name!='nt' else '*.pyd'))
        native.rename(native.with_suffix('.disabled'))
        self.assertIn('加载失败',self.cli('doctor',code=2)['checks']['sdk']['detail'])
        meta=next(site.glob('omnibci_eeg8-*.dist-info/METADATA'))
        meta.write_text(meta.read_text().replace('Version: 0.4.0','Version: 0.4.1'))
        self.assertIn('混装',self.cli('doctor',code=2)['checks']['sdk']['detail'])

    def test_offline(self):
        wh=self.root/'offline'
        wh.mkdir()
        shutil.copy(self.core,wh)
        opts=['--wheelhouse',wh]
        self.assertIn('omnibci_eeg8',self.cli('setup',*opts,code=2)['checks']['sdk']['detail'])
        driver=next(self.wh.glob('omnibci_eeg8-*'))
        (wh/driver.name).write_bytes(b'x'*driver.stat().st_size)
        self.assertIn('SHA256',self.cli('setup',*opts,code=2)['checks']['sdk']['detail'])


if __name__=='__main__':
    unittest.main()
