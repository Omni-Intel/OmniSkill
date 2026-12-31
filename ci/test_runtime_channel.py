"""Local contract tests only. No credentials, installation, network or user profiles."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

gate=runpy.run_path(str(Path(__file__).with_name('delivery.py')))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(m,platform,raw):
    index=gate['channel_name'](platform)
    m['artifacts'][index]=digest(raw)
    m['sizes'][index]=len(raw)


def fixture(folder,platform,doc):
    version=doc['version']
    m=dict(engine=version,runtimeTag='v'+version,applicationAPI='1.0',
           runtimeLatest={platform:doc},artifacts={},sizes={},origin='https://example.invalid',
           websiteSkill=dict(url='https://example.invalid/skill'),kit=dict(tag='v'+version,name='kit.zip'))
    name=gate['runtime_name'](m,platform)
    m['runtimeSourceUrls']={platform:gate['urls'](m)[name]}
    m['artifacts'][name]=doc['sha256']
    m['sizes'][name]=doc['size']
    pin(m,platform,(folder/gate['channel_name'](platform)).read_bytes())
    return m


class Channel(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.platform='Windows'
        self.body=b'MZ'+bytes(58)+(64).to_bytes(4,'little')+b'PE\0\0\x64\x86'
        self.doc=dict(api='1.0',schema=gate['OFFICIAL'],version='2026.12.30.7',
                      platform='windows-x64',sha256=digest(self.body),size=len(self.body),
                      relay=digest(b'relay'),manifest=digest(b'manifest'))
        self.raw=json.dumps(self.doc).encode()
        (self.root/gate['channel_name'](self.platform)).write_bytes(self.raw)
        self.m=fixture(self.root,self.platform,self.doc)
        self.asset=self.root/gate['runtime_name'](self.m,self.platform)
        self.asset.write_bytes(self.body)

    def parse(self,raw,m):
        return gate['frozen_latest'](raw,m,self.platform)

    def test_frozen_and_receipt(self):
        self.assertEqual(self.parse(self.raw,self.m),self.doc)
        gate['check_channel'](self.root,self.m,self.platform)
        ok=gate['verified']
        self.assertTrue(ok(self.m,self.platform,dict(integrityVerified=True)))
        for bad in ({},dict(signatureVerified=True),dict(integrityVerified=1),
                    dict(integrityVerified=True,signatureVerified=True)):
            self.assertFalse(ok(self.m,self.platform,bad))

    def test_wrong_source_or_tag(self):
        unbound=self.m.copy()
        del unbound['runtimeSourceUrls']
        with self.assertRaises(ValueError):
            self.parse(self.raw,unbound)
        url=self.m['runtimeSourceUrls'][self.platform]
        for bad in (url.replace('https:','http:'),url.replace('github.com','github.com.invalid'),
                    url.replace('Omni-Intel','fork'),url+'?test',url.replace('windows-x64','mac-arm64')):
            with self.subTest(url=bad), self.assertRaises(ValueError):
                self.parse(self.raw,dict(self.m,runtimeSourceUrls={self.platform:bad}))
        with self.assertRaises(ValueError):
            self.parse(self.raw,dict(self.m,runtimeTag='latest'))

    def test_artifact_and_index_drift(self):
        with self.assertRaises(ValueError):
            self.parse(self.raw+b' ',self.m)
        for body in (self.body[:-1],self.body[:-1]+b'!'):
            self.asset.write_bytes(body)
            with self.assertRaises(ValueError):
                gate['check_channel'](self.root,self.m,self.platform)

    def test_malformed_or_mixed_release(self):
        for k,v in [('platform','mac-arm64'),('version','2026.12.30.6'),('api','2.0'),
                    ('size',True),('size',0),('size',len(self.body)+1),('schema','unknown'),
                    ('sha256',digest(b'other')),('manifest',digest(b'other')),
                    ('relay',digest(b'other')),('signature','ignored')]:
            raw=json.dumps(dict(self.doc,**{k:v})).encode()
            m=copy.deepcopy(self.m)
            pin(m,self.platform,raw)
            with self.subTest(field=k,value=v),self.assertRaises(ValueError):
                self.parse(raw,m)
        for raw in (b'{"api":"1.0",'+self.raw[1:],b'{}',b'[]'):
            m=copy.deepcopy(self.m)
            pin(m,self.platform,raw)
            with self.assertRaises(ValueError):
                self.parse(raw,m)

    def test_bad_signature_never_falls_back(self):
        m=copy.deepcopy(self.m)
        m['runtimeLatest'][self.platform]['schema']=gate['SIGNED']
        with self.assertRaisesRegex(ValueError,'unsigned Runtime'):
            self.parse(self.raw,m)
        envelope=json.dumps(dict(payload=base64.b64encode(self.raw).decode(),
                                 signature=base64.b64encode(bytes(384)).decode())).encode()
        pin(m,self.platform,envelope)
        with self.assertRaisesRegex(ValueError,'Runtime signature mismatch'):
            self.parse(envelope,m)
        self.assertFalse(gate['verified'](m,self.platform,dict(integrityVerified=True)))
        for schema in ('unknown',gate['OFFICIAL']):
            m['runtimeLatest'][self.platform]['schema']=schema
            with self.assertRaises(ValueError):
                self.parse(envelope,m)


    def test_v3_offline_only(self):
        # Ephemeral pins verify code paths only. No Windows EXE is shipped here.
        path=self.root/'client.exe'
        path.write_bytes(b'fixture')
        source=self.root/'win/v3/runtime_latest.py'
        extracted=self.root/'inspected/v3/runtime_latest.py'
        for module in (source,extracted):
            module.parent.mkdir(parents=True)
            module.write_bytes(b'fixture module')
        self.m['artifacts'][path.name]=gate['sha'](path)
        self.m['sizes'][path.name]=path.stat().st_size
        audit=gate['audit_v3_files']
        with self.assertRaises(ValueError):
            audit(path,self.m,self.root,source,extracted)
        pins=dict(V3_INDEX=digest(self.raw),V3_RUNTIME=digest(self.body),V3_LATEST=gate['sha'](source))
        pins['V3_EXE']=gate['sha'](path)
        with patch.dict(audit.__globals__,pins):
            gate['check_wave'](path,self.m)
            self.assertEqual(gate['urls'](self.m)[path.name],'https://example.invalid/clients/client.exe')
            result=audit(path,self.m,self.root,source,extracted)
            self.assertEqual(result,dict(integrityVerified=True,signatureVerified=False,
                                         installedState='NOT_RUN',networkFetch='NOT_RUN'))
            self.assertFalse(gate['verified'](self.m,self.platform,result))
            del result['signatureVerified']
            self.assertFalse(gate['verified'](self.m,self.platform,result))
            with self.assertRaises(ValueError):
                audit(path,self.m,self.root,source,source)
            for key in (gate['channel_name']('Windows'),self.asset.name):
                bad=copy.deepcopy(self.m)
                bad['artifacts'][key]=digest(b'other')
                with self.assertRaises(ValueError):
                    gate['check_wave'](path,bad)
            for file in (source,extracted,path):
                raw=file.read_bytes()
                file.write_bytes(b'x'*len(raw))
                with self.assertRaises(ValueError):
                    audit(path,self.m,self.root,source,extracted)
                file.write_bytes(raw)

    def test_v3_no_downgrade(self):
        name=gate['wave_name']
        pin=gate['V3_EXE']
        for names in (['../test.exe'],['client.zip'],['one.exe','two.exe'],
                      ['client.exe','OmniWave-Windows.zip']):
            with self.assertRaises(ValueError):
                name(dict(self.m,artifacts=dict.fromkeys(names,pin)),self.platform)
        self.m['artifacts']['client.exe']=pin
        self.assertEqual(name(self.m,self.platform),'client.exe')
        self.assertEqual(name(self.m,'Mac'),'OmniWave-Mac.zip')
        for schema in (gate['SIGNED'],'unknown'):
            self.doc['schema']=schema
            with self.assertRaises(ValueError):
                name(self.m,self.platform)
        self.doc['schema']=gate['SIGNED']
        del self.m['artifacts']['client.exe']
        self.assertEqual(name(self.m,self.platform),'OmniWave-Windows.zip')


if __name__=='__main__':
    unittest.main()
