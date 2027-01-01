"""Delivery component tests only. No public network or real user receipts."""
import copy
import hashlib
import json
from pathlib import Path
import re
import runpy
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
gate = runpy.run_path(str(HERE/'delivery.py'))
chat = runpy.run_path(str(HERE/'q09.py'))['check_chat_install']


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def prompts(path):
    return re.findall(r'```text\n(.*?)\n```', path.read_text(encoding='utf8'), re.S)


class Source(unittest.TestCase):
    def setUp(self):
        f = gate['load'](ROOT/'FROZEN-CANDIDATE.json')
        self.pin = pin = dict(commit=f['sourceCommit'], treeSha256=f['sourceTreeSha256'], url=f['source_install'])
        self.messages = prompts(ROOT/'README.md')
        self.guide = sha('separate guide')[:40]
        repos = {k:sha(k)[:40] for k in gate['REPOS']}
        repos['skill'] = pin['commit']
        self.m = m = dict(repos=repos, sourceCommits=repos.copy(), skillSource=pin['commit'],
            distribution=dict(OmniRuntime=repos['runtime'], OmniSkill=pin['commit']),
            engineCommit=repos['runtime'], kit=dict(tag='v1', name='kit.zip'), engine='1', runtimeTag='v1',
            origin='https://example.invalid', skill=pin.copy(), websiteSkill=pin.copy(),
            skillEntry=dict(guideCommit=self.guide, treeSha256=pin['treeSha256'],
                            promptHashes=list(map(sha,self.messages))),
            applicationAPI='1.0', session='synthetic', artifacts={}, sizes={})
        for name in gate['urls'](m):
            m['artifacts'][name] = sha(name)
            m['sizes'][name] = 1234
        m['runtimeLatest'] = {p:dict(schema=gate['OFFICIAL'],manifest=sha(p), relay=sha('relay')) for p in gate['OS']}

    def test_guide_and_source(self):
        gate['check_source'](self.m)
        self.assertEqual(prompts(ROOT/'docs/product/SKILL_INSTALL.md'), self.messages)
        for text in self.messages:
            self.assertIn(self.pin['treeSha256'],text)
            self.assertIn(self.pin['url'],text)
        self.assertNotIn('omni-eeg.zip',gate['urls'](self.m))
        m=copy.deepcopy(self.m)
        m['skillEntry']['guideCommit']=self.pin['commit']
        with self.assertRaises(ValueError):
            gate['check_source'](m)

    def test_guide_inventory_and_text_drift(self):
        # Synthetic Git transport. Read the actual tracked document bytes.
        frozen=gate['load'](ROOT/'FROZEN-CANDIDATE.json')
        changes={}
        def read(args):
            if args[3]=='rev-parse':
                return (frozen['sourceGitTree']+'\n').encode()
            key=args[-1].split(':',1)[1]
            return changes.get(key,(ROOT/key).read_bytes())
        with patch('subprocess.check_output',side_effect=read):
            gate['check_guide'](ROOT,self.m)
            for path in ('SOURCE_PROVENANCE_FIVE.json','FROZEN-CANDIDATE.json',
                         'README.md','docs/product/SKILL_INSTALL.md'):
                raw=(ROOT/path).read_bytes()
                changes[path]=raw.replace(self.pin['treeSha256'].encode(),sha('other').encode())
                with self.subTest(path=path),self.assertRaises(ValueError):
                    gate['check_guide'](ROOT,self.m)
                changes.clear()

    def test_mixed_release(self):
        for field,key in [('repos','skill'),('sourceCommits','skill'),('distribution','OmniSkill'),
                          ('skill','commit'),('websiteSkill','commit')]:
            m=copy.deepcopy(self.m)
            m[field][key]=self.guide
            with self.subTest(field=field), self.assertRaises(ValueError):
                gate['check_source'](m)
        for field,value in [('skillSource',self.guide),('artifacts',{'omni-eeg.zip':sha('zip')}),
                            ('skillEntry',dict(self.m['skillEntry'],promptHashes=[sha('same')]*2)),
                            ('websiteSkill',dict(self.pin,url=self.pin['url'].replace(self.pin['commit'],'main'))),
                            ('websiteSkill',dict(self.pin,treeSha256=sha('old')))]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                gate['check_source'](dict(self.m,**{field:value}))

    def test_preflight_source_required(self):
        m=self.m
        m.update(release=sha('release'), cycle=sha('cycle'), frozenAt='2025-01-01T00:00:00Z',
                 sdk={'README.md':sha('readme')})
        with tempfile.TemporaryDirectory() as tmp, patch.dict(gate['entries'].__globals__,manifest=lambda *a,**kw:m):
            path=Path(tmp)/'release.json'
            path.write_text(json.dumps(m))
            report=dict(manifest=gate['sha'](path),time=m['frozenAt'],cycle=m['cycle'],release=m['release'],
                        skillGuide=self.guide,readmeCommit=m['distribution']['OmniRuntime'],
                        readmeSha256=m['sdk']['README.md'],websiteSkill=self.pin,
                        skillPrompt=sha(self.messages[0]),skillSourceEvidence=dict(self.pin,http=200,browserVisible=True),
                        downloads={k:dict(url=u,http=200,bytes=1234,sha256=m['artifacts'][k]) for k,u in gate['urls'](m).items()})
            gate['entries'](path,report)
            for key,value in [('http',404),('browserVisible',False),('treeSha256',sha('other')),('commit',self.guide)]:
                bad=dict(report['skillSourceEvidence'],**{key:value})
                with self.subTest(key=key), self.assertRaises(ValueError):
                    gate['entries'](path,dict(report,skillSourceEvidence=bad))
            del report['skillSourceEvidence']
            with self.assertRaises(KeyError):
                gate['entries'](path,report)

    def test_cold_source(self):
        m=self.m
        for p in gate['OS']:
            files=(gate['runtime_name'](m,p),gate['channel_name'](p))
            d=dict(skillSource=dict(self.pin,http=200,onHost=True,cacheHit=False,sourceOnly=True),
                   downloads={k:dict(url=gate['urls'](m)[k],http=200,bytes=1234,sha256=sha(k),cacheHit=False,onHost=True) for k in files},
                   loadedSource='online',runtimeRequests=2,runtimeVerification=gate['expected_receipt'](m,p),
                   channel=gate['CLIENTS'][p][0],runtime='1',api='1.0',session=m['session'],build=self.pin['commit'],
                   architecture=gate['ARCH'][p],health=True,instance=sha(p),installs=1,reused=False,
                   preinstalled=False,manualImport=False,cli=False,fileTransfer=False,securityBypass=False,
                   manualPython=False,extraPython=False,foreignState=False)
            check=lambda x:gate['s0_packages'](m,p,'developer',x)
            check(d)
            for field,value in [('cacheHit',True),('sourceOnly',False),('onHost',False),('commit',self.guide)]:
                with self.subTest(platform=p,field=field),self.assertRaises(ValueError):
                    check(dict(d,skillSource=dict(d['skillSource'],**{field:value})))
            with self.assertRaises(ValueError):
                check(dict(d,downloads={**d['downloads'],'omni-eeg.zip':{}}))
            with self.assertRaises(ValueError):
                check(dict(d,runtimeVerification=dict(d['runtimeVerification'],integrityVerified=False)))

    def test_bilingual_guide_chat(self):
        for text in self.messages:
            g=dict(entry='https://github.com/Omni-Intel/OmniSkill/blob/'+self.guide+'/README.md',
                   copies=1,output=text,start=1,end=3,facts=dict(resolvedCommit=self.pin['commit'],http=200,
                   browserVisible=True,bodySha=sha('page'),copiedInBrowser=True,copySha256=sha(text),kind='prompt',copyTime=2))
            b=dict(client='WorkBuddy',entry='ordinary-chat',pasted=True,sent=True,agentInstalled=True,
                   newChatLoaded=True,cleanBefore=True,manualDownload=False,manualImport=False,terminalByUser=False,
                   preinstalled=False,securityBypass=False,loadedSkill='omni-eeg',commit=self.pin['commit'],
                   resolvedSource=self.pin['url'],http=200,fetchedTreeSha256=self.pin['treeSha256'],
                   loadedTreeSha256=self.pin['treeSha256'],sourceOnly=True,pasteSha256=sha(text),
                   pasteTime=5,sentTime=6,installedTime=7,loadedTime=8)
            rows={'B.github':g,'B.host':dict(input=text,start=4,end=9,facts=b)}
            chat(self.m,'Mac',rows)
            for key in ('sourceOnly','loadedTreeSha256','fetchedTreeSha256','newChatLoaded','resolvedSource'):
                old=b.pop(key)
                with self.subTest(key=key),self.assertRaises((ValueError,KeyError)):
                    chat(self.m,'Mac',rows)
                b[key]=old


if __name__=='__main__':
    unittest.main(verbosity=2)
