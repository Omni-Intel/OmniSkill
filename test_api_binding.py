"""Offline checks. Pass a disposable *copy* of a verified installation as fixture.
No service, network, real home, device, permission grant, or installation."""
from pathlib import Path
from unittest.mock import patch
import os, tempfile, sys, shutil, subprocess, re
sys.path.insert(0,str(Path(__file__).resolve().parent/'skills/omni-eeg/scripts'))
import runtime_loader as loader, runtime_probe as probe, runtime_fetch as fetch, shared_device as devices


def reject(f,*args):
    try:f(*args)
    except (ValueError,RuntimeError,OSError):return
    raise AssertionError('unexpected acceptance')


def methods():
    minimal=['runtime.negotiate','runtime.health','runtime.capabilities','devices.list']
    info=dict(api_version='1.0',methods=minimal,raw_eeg=False,profiles=[])
    def listing(op):return ['virtual'] if op=='list' else info
    reject(devices.sources,listing)
    info['methods']=list(set(probe.METHODS.values()))
    assert devices.sources(listing,control=True)
    info['methods'].remove('permissions.revoke')
    reject(lambda:devices.sources(listing,control=True))
    assert devices.sources(listing)
    for bad in (dict(api_version='2.0'),dict(raw_eeg=True),dict(methods=[])):
        reject(probe.synthetic_capabilities,dict(info,**bad),'list')
    print('PASS per-operation capability checks, missing revoke, wrong API and unsafe raw transport denied')


def entry_points():
    repo=Path(__file__).resolve().parent
    skill=repo/'skills/omni-eeg'
    guide=(repo/'新手指南.md').read_text()
    assert re.findall(r'^### ([0-9]{2})',guide,re.M)==[f'{i:02}' for i in range(1,6)]
    assert '导入本地应用' in guide and '选择设备' in guide
    instructions=(skill/'SKILL.md').read_text()
    assert 'manager --status --requirements' in (skill/'references/devices.md').read_text()
    for text in (instructions,guide,(skill/'references/creator-workflow.md').read_text()):
        assert 'manager --open' not in text and '十一步' not in text
    assert '不打开设备页' in instructions
    assert not hasattr(devices,'main') and not hasattr(devices,'session')
    with tempfile.TemporaryDirectory() as tmp:
        def invoke(*args):
            return subprocess.run([sys.executable,'-ISB',skill/'scripts/brain','runtime',*args],
                cwd=tmp,env=dict(os.environ,HOME=tmp,LOCALAPPDATA=tmp,TMPDIR=tmp),
                text=True,capture_output=True,timeout=10)
        help_result=invoke('--help')
        assert help_result.returncode==0 and 'manager' in help_result.stdout
        for args in [('devices',),('quality','--source','virtual')]:
            assert args[0] not in help_result.stdout
            assert 'runtime '+args[0] not in instructions+guide
            result=invoke(*args)
            assert result.returncode and not result.stdout and 'manager --open --requirements' in result.stderr
            assert '--status' in result.stderr and 'Traceback' not in result.stderr
        assert not list(Path(tmp).iterdir())
    print('PASS manager only for device selection and status, no implicit capture, 5 guide steps')


def installed(fixture):
    proof=loader.discover(fixture)
    assert proof
    with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,HOME=temp):
        base=Path(temp)/'Library/Application Support/OmniRuntime'
        assert loader.target()[0]==base and loader.discover(base) is None
        engine=base/proof['version']
        link=Path('clients')/proof['relay']/'runtime_link.pyc'
        shutil.copytree(fixture/proof['version'],engine,symlinks=True)
        (base/link).parent.mkdir(parents=True)
        for name in ['api-1.json',link]:
            shutil.copy2(fixture/name,base/name)
        assert loader.discover(base)==proof
        assert fetch.reuse_signed(base,proof)=='reused'
        assert probe.relay_identity(engine)==(base/link,dict(version=proof['version'],link_sha256=proof['relay']))
        reject(probe.relay_identity,base/'0.0.0.0')
        with patch.object(loader,'verify_host',return_value=Path(sys.executable)), \
             patch.object(loader,'acquire',side_effect=AssertionError('untrusted fallback')):
            assert loader.ensure()==(engine,'reused')
            for path in [base/'api-1.json',base/link,engine/'omni.pyc',engine/'runtime.json',engine/'broker.pyc']:
                blob=path.read_bytes()
                path.write_bytes(blob[:-1]+bytes([blob[-1]^1]))
                reject(loader.ensure,True)
                path.write_bytes(blob)
            record=base/'api-1.json'
            record.unlink()
            reject(loader.ensure)
            record.symlink_to(fixture/'api-1.json')
            reject(loader.ensure,True)
        print('PASS protected binding',proof['version'],proof['inventory'],'entries, relay, SDK, manifest and engine tampering, missing or symlink record rejected without fallback')


if __name__=='__main__':
    methods()
    entry_points()
    if len(sys.argv)>1:installed(Path(sys.argv[1]).resolve(strict=True))
