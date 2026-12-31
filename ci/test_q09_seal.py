"""Isolated runner checks. Git response is simulated, file hashes and SQLite are real."""
import unittest,tempfile,json,os,runpy,subprocess,sqlite3
from unittest.mock import patch
from pathlib import Path as P
g=runpy.run_path(str(P(__file__).with_name('q09.py')))
class Seal(unittest.TestCase):
 def setUp(self):
    t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
    d=P(t.name);self.root=d/'runner';self.root.mkdir();(d/'evidence').mkdir()
    self.m=d/'manifest';self.r=d/'evidence'/'record'
    (self.root/'artifacts').mkdir();self.art=self.root/'artifacts'/'runtime.zip'
    self.art.write_bytes(b'synthetic zip')
    self.auto=self.root/'automation.json';self.auto.write_bytes(b'{}')
    h=g['sha'];self.commit='ab'*20
    self.meta=dict(platforms=['Mac'],repos=dict(skill=self.commit),websiteSkill={'url':'https://github.com/Omni-Intel/OmniSkill/tree/'+self.commit+'/skills/omni-eeg','commit':self.commit,'treeSha256':h(self.art)},skillEntry={'treeSha256':h(self.art)},cycle='c'*64,release='d'*64,change='new',automationSha256=h(self.auto),artifacts={self.art.name:h(self.art)},sizes={self.art.name:self.art.stat().st_size})
    self.cfg=dict(change='new',repos={'skill':'synthetic'},captures={})
    self.data={'reset':{'Mac':{'player':{},'developer':{}}}}
    for name,record in self.data['reset']['Mac'].items():
        for label in ('beforeEvidence','afterEvidence'):
            p=self.r.parent/(name+label);p.write_text(p.name)
            record[label]=dict(file=p.name,sha256=h(p))
    self.bind()
 def bind(self):
    self.m.write_text(json.dumps(self.meta));m=g['sha'](self.m)
    self.data['manifest']=m;self.r.write_text(json.dumps(self.data))
    self.cfg.update(manifest=m,cycle=self.meta['cycle'])
    for v in self.data['reset']['Mac'].values():
        for x in v.values():self.cfg['captures'][x['sha256']]=[self.meta['cycle'],self.meta['release'],m]
    self.write()
 def write(self):(self.root/'freeze.json').write_text(json.dumps(self.cfg))
 def check(self,commit=None,dirty=b''):
    with patch.dict(os.environ,Q09_RUNNER=str(self.root)),patch.object(subprocess,'check_output',side_effect=[(commit or self.commit)+'\n',dirty]),patch.dict(g['delivery'],check_guide=lambda *_:None,tree_sha=lambda *_:self.meta['websiteSkill']['treeSha256']):g['seal'](self.m,self.r)
 def test_replay(self):
    self.check()
    with self.assertRaises(sqlite3.IntegrityError):self.check()
 def test_new_cycle_old_evidence(self):
    self.check();self.meta['cycle']='a'*64;self.bind()
    with self.assertRaises(sqlite3.IntegrityError):self.check()
 def test_pin(self):
    self.meta['websiteSkill']['url']=self.meta['websiteSkill']['url'].replace(self.commit,'b'*40);self.bind()
    with self.assertRaises(ValueError):self.check()
 def test_artifact(self):
    self.art.write_bytes(b'other old zip')
    with self.assertRaises(ValueError):self.check()
 def test_head(self):
    with self.assertRaises(ValueError):self.check(commit='b'*40)
 def test_dirty(self):
    with self.assertRaises(ValueError):self.check(dirty=b'M changed')
 def test_auto(self):
    self.auto.write_bytes(b'changed')
    with self.assertRaises(ValueError):self.check()
 def test_capture(self):
    self.cfg['captures']={};self.write()
    with self.assertRaises(KeyError):self.check()
if __name__=='__main__':unittest.main()
