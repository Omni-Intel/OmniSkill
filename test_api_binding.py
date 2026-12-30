"""Offline checks. Pass a disposable *copy* of a signed installation as fixture.
No service, network, real home, device, permission grant, or installation."""
from pathlib import Path
from unittest.mock import patch
import os, tempfile, sys, shutil
sys.path.insert(0,str(Path(__file__).resolve().parent/'skills/omni-eeg/scripts'))
import runtime_loader as loader, runtime_probe as probe, runtime_fetch as fetch, shared_device as devices


def reject(f,*args):
    try:f(*args)
    except (ValueError,RuntimeError,OSError):return
    raise AssertionError('unexpected acceptance')


def methods():
    minimal=['runtime.negotiate','runtime.health','runtime.capabilities','devices.list']
    info=dict(api_version='1.0',methods=minimal,raw_eeg=False,requires_physical_consent=True,profiles=[])
    def listing(op):return ['virtual'] if op=='list' else info
    assert list(devices.sources(listing,listing=True))==['virtual']
    reject(devices.sources,listing)
    info['methods']=list(set(probe.METHODS.values()))
    assert devices.sources(listing,control=True)
    info['methods'].remove('permissions.revoke')
    reject(lambda:devices.sources(listing,control=True))
    assert devices.sources(listing)
    for bad in (dict(api_version='2.0'),dict(raw_eeg=True),dict(requires_physical_consent=False),dict(methods=[])):
        reject(probe.capabilities,dict(info,**bad),'list')
    print('PASS per-operation capability checks, missing revoke, wrong API, raw EEG and unsafe consent denied')


def signed(fixture):
    proof=loader.discover(fixture)
    assert proof
    with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,HOME=temp):
        base=Path(temp)/'Library/Application Support/OmniRuntime'
        assert loader.target()[0]==base and loader.discover(base) is None
        engine=base/proof['version']
        link=Path('clients')/proof['relay']/'runtime_link.pyc'
        shutil.copytree(fixture/proof['version'],engine,symlinks=True)
        (base/link).parent.mkdir(parents=True)
        for name in ['api-1.json','api-1.sig',link]:
            shutil.copy2(fixture/name,base/name)
        assert loader.discover(base)==proof
        assert fetch.reuse_signed(base,proof)=='reused'
        assert probe.relay_identity(engine)==(base/link,dict(version=proof['version'],link_sha256=proof['relay']))
        reject(probe.relay_identity,base/'0.0.0.0')
        with patch.object(loader,'verify_host',return_value=Path(sys.executable)), \
             patch.object(loader,'acquire',side_effect=AssertionError('untrusted fallback')):
            assert loader.ensure()==(engine,'reused')
            for path in [base/'api-1.json',base/'api-1.sig',base/link,engine/'runtime.json',engine/'broker.pyc']:
                blob=path.read_bytes()
                path.write_bytes(blob[:-1]+bytes([blob[-1]^1]))
                reject(loader.ensure,True)
                path.write_bytes(blob)
            signature=base/'api-1.sig'
            signature.unlink()
            reject(loader.ensure,True)
            signature.symlink_to(fixture/'api-1.sig')
            reject(loader.ensure,True)
            signature.unlink()
            shutil.copy2(fixture/'api-1.sig',signature)
            (base/'api-1.json').unlink()
            reject(loader.ensure,True)
        print('PASS signed',proof['version'],proof['inventory'],'entries, binding, signature, relay, manifest, engine tampering and partial or symlink record rejected without fallback')


if __name__=='__main__':
    methods()
    if len(sys.argv)>1:signed(Path(sys.argv[1]).resolve(strict=True))
