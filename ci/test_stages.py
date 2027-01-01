"""Exercise isolated gate fixtures only. No user acceptance receipts."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ci import test_delivery as fixtures

gate = fixtures.gate


class ParallelFixtures(fixtures.TestParallel):
    def setUp(self):
        m = {k: fixtures.token(k) for k in ('cycle','change','release','session')}
        m.update(origin='https://example.org',engine='1',hardware=False,artifacts={})
        for os in gate['OS']:
            for name in ('wave_name','runtime_name'):
                key = gate[name](m,os)
                m['artifacts'][key] = fixtures.token(key)
        with patch.dict(gate,manifest=lambda path:m), patch.object(sys,'argv',['test',__file__]):
            super().setUp()


class Bindings(unittest.TestCase):
    def test_cloud(self):
        repos = dict(website=fixtures.token('a')[:40],cloud=fixtures.token('a')[:40])
        trees = dict(website=fixtures.token('b')[:40],cloud=fixtures.token('c')[:40])
        gate['check_cloud'](dict(repos=repos,waveCloudTrees=trees))
        for r,t in [(dict(repos,cloud=fixtures.token('d')[:40]),trees),({'website':fixtures.token('a')[:40]},trees),
                    (repos,{}),(repos,dict(trees,website=fixtures.token('c')[:40])),(repos,dict(trees,cloud='bad'))]:
            with self.assertRaises((ValueError,KeyError)):
                gate['check_cloud'](dict(repos=r,waveCloudTrees=t))

    def test_raw_cmd(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(['git',*args],cwd=root).decode().strip()
            git('init','-q')
            path='skills/omni-eeg/scripts/python-windows.cmd'
            (root/'.git/info/attributes').write_text(path+' -text\n')
            item=root/path
            item.parent.mkdir(parents=True)
            item.write_bytes(b'@echo off\r\n')
            git('add',path)
            tree=git('write-tree')
            gate['check_cmd'](root,tree)
            for data in (b'@echo off\n',b'@echo on\r\n'):
                item.write_bytes(data)
                with self.assertRaises(ValueError):
                    gate['check_cmd'](root,tree)

    def test_creator_cold_paths(self):
        token=fixtures.token
        m=dict(engine='1',runtimeTag='v1',kit=dict(name='kit',tag='v1'),origin='https://example.org',
               session=token('session'),applicationAPI='1.0',repos=dict(skill=token('skill')[:40]),
               artifacts={'OmniWave-Windows.exe':gate['V3_EXE']},websiteSkill=dict(url='https://example.org/skill'),
               runtimeLatest={p:dict(schema='omni.runtime.latest/2',relay=token(p),manifest=token('manifest'+p))
                              for p in gate['OS']})
        links=gate['urls'](m)
        m['sizes']={name:123 for name in links}
        for name in links:
            m['artifacts'].setdefault(name,token(name))
        for os in gate['OS']:
            client=gate['wave_name'](m,os)
            online=(gate['runtime_name'](m,os),gate['channel_name'](os))
            cold=dict(channel='Codex' if os=='Windows' else 'WorkBuddy',runtime='1',api='1.0',
                      session=m['session'],build=m['repos']['skill'],architecture=gate['ARCH'][os],
                      health=True,instance=token('instance'+os),installs=1,reused=False,
                      runtimeVerification=gate['expected_receipt'](m,os),
                      skillSource=dict(m['websiteSkill'],http=200,onHost=True,cacheHit=False,sourceOnly=True),
                      preinstalled=False,manualImport=False,cli=False,fileTransfer=False,securityBypass=False,
                      manualPython=False,extraPython=False,foreignState=False)
            for mode,names in [('online',online),('bundled',(client,))]:
                cold.update(loadedSource=mode,runtimeRequests=2 if mode=='online' else 0,
                            downloads={k:dict(url=links[k],http=200,bytes=123,sha256=m['artifacts'][k],
                                              cacheHit=False,onHost=True) for k in names})
                if mode=='bundled':
                    cold['container']=m['artifacts'][client]
                gate['s0_packages'](m,os,'developer',cold)
                for bad in [dict(runtimeRequests=1),dict(downloads={}),dict(cli=True),dict(manualImport=True),
                            dict(runtimeVerification=dict(cold['runtimeVerification'],digest=token('wrong')))]:
                    with self.assertRaises(ValueError):
                        gate['s0_packages'](m,os,'developer',dict(cold,**bad))


class SoftwareScope(unittest.TestCase):
    def test_formal_scope_reaches_release_check(self):
        # Deliberately wrong contract digest. Only exercise the formal scope precondition.
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'contract.json').write_text('{}')
            path=root/'release.json'
            for hardware in (False,True,0,'yes',None):
                path.write_text(json.dumps(dict(rule='Q09/1.5',delivery='1.0',
                    platforms=list(gate['OS']),hardware=hardware,frozenAt='2021-01-01T00:00:00Z',
                    release='invalid',cohort='invalid')))
                with self.assertRaisesRegex(ValueError,'^release$' if type(hardware) is bool else 'hardware claim'):
                    gate['manifest'](path)
