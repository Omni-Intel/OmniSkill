"""Narrow offline checks for the packaged v3 CLI and the two bundled author models."""
from pathlib import Path
import base64, contextlib, hashlib, io, json, os, runpy, subprocess, sys, tempfile, zipfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent


def main(package):
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp, patch.dict(os.environ, HOME=tmp, LOCALAPPDATA=tmp, TMPDIR=tmp):
        home=Path(tmp)
        tempfile.tempdir=tmp
        bundle=home/'skill'
        sources=ROOT/'skills/omni-eeg'
        with zipfile.ZipFile(package) as z:
            files={p.relative_to(sources).as_posix():p for p in sources.rglob('*') if p.is_file()}
            assert len(files)==len(z.infolist()) and all(z.read(name)==f.read_bytes() for name,f in files.items())
            z.extractall(bundle)
        print('PASS Skill ZIP source parity',len(files),hashlib.sha256(package.read_bytes()).hexdigest())
        scripts=bundle/'scripts'
        sys.path.insert(0,str(scripts))
        import app_v3, transport
        def cli(*args,ok=True):
            proc=subprocess.run([sys.executable,'-ISB',scripts/'brain','platform',*args],cwd=home,
                                capture_output=True,timeout=15)
            assert (proc.returncode==0)==ok, (args,proc.stderr)
            return proc.stdout.decode()
        def build(name,title,*flags):
            cli('create',name,'--id','lab.demo.'+name,'--name',title,'--author','Example',*flags)
            cli('check',name)
            path=home/(name+'.omniapp')
            cli('pack',name,'--out',path)
            digest=app_v3.sha256(path)
            assert digest in cli('check',path)
            print('PASS create/check/pack/check',name,path.stat().st_size,digest)
            return path
        for old in ('v1','v2'):
            cli('create','legacy','--id','lab.demo.legacy','--name','历史','--author','Example',
                '--format',old,'--kind','trigger',ok=False)
            assert not (home/'legacy').exists()
        assert app_v3.verify(build('general','光涟','--kind','trigger','--sites','C3,C4'))['schema']=='omni.app.v3'
        for kind,name,count,hz in [('reef','深海拾光',2,250),('weather','山间气候',16,1250)]:
            path=build(kind,name,'--format','v3','--example',kind)
            doc=app_v3.verify(path)
            assert len(doc['input']['names'])==count and doc['input']['minHz']==hz
            assert path.stat().st_size>98304 and doc['models'][0]['path']=='model/weights.js'
            twin=home/'copy.omniapp'
            cli('pack',kind,'--out',twin)
            assert app_v3.sha256(twin)==app_v3.sha256(path)
            twin.unlink()
            cli('publish',path)
            assert doc['id'] in cli('list')
            cli('preview',path,'--no-browser',ok=False)
            for js in (home/kind).rglob('*.js'):
                subprocess.run(['node','--check',js],check=True,cwd=home)
            subprocess.run(['node',ROOT/'test_v3_models.cjs',home/kind],check=True,cwd=home)
        own=home/'mine'
        (own/'目录').mkdir(parents=True)
        (own/'目录/start.htm').write_text('<script src="a.js"></script>',encoding='utf8')
        (own/'目录/a.js').write_text('throw Error("must not execute")')
        (own/'sample.bin').write_bytes(bytes(range(256))*1024)
        custom=build('mine','自编','--format','v3','--channels','A1,A2','--entry','目录/start.htm','--min-hz','5000')
        assert app_v3.verify(custom)['input']['kind']=='channels'
        empty=build('blank','空白','--format','v3','--no-input')
        assert app_v3.verify(empty)['permissions']==[]
        cli('pack',own,'--out',own/'invalid.omniapp',ok=False)
        (own/'link').symlink_to(custom)
        cli('check',own,ok=False)
        for budget in [dict(max_bytes=100),dict(max_entries=2),dict(max_manifest_bytes=12)]:
            try:app_v3.verify(custom,**budget)
            except ValueError:pass
            else:raise AssertionError('expected budget rejection')
        invalid=home/'bad.omniapp'
        raw=bytearray(path.read_bytes())
        raw[len(raw)//2]^=1
        invalid.write_bytes(raw)
        cli('check',invalid,ok=False)
        cli('publish',invalid,ok=False)
        print('PASS custom tree, Unicode, binary, no-input, deterministic pack, local save/list, preview denied, budgets, symlink and tamper denied')

        # CLI wiring with a local stand-in for session and per-chunk confirmations.
        user={'csrf':'mock'}
        token='1'*32
        payload=path.read_bytes()
        uploaded=bytearray(payload[:98304])
        retried=False
        finished={}
        def exchange(sid,body,csrf=''):
            nonlocal retried
            op=body['op']
            if op=='pair':data=dict(pin='local',requestId='offline-only')
            elif op=='exchange':return dict(status=200,session='local')
            elif op=='identity':data=dict(user=user)
            elif op=='view':data=dict(user=user)
            elif op=='logout':data={}
            else:
                assert sid=='local' and csrf=='mock'
                if op=='uploadV3Start':
                    assert body==dict(op=op,app=doc['id'],version=doc['version'],bytes=len(payload),
                                      digest=hashlib.sha256(payload).hexdigest(),confirm=True,confirmPublic=True,audience='beta')
                else:assert body['upload']==token
                if op=='uploadV3Append':
                    if not retried:
                        retried=True
                        return dict(status=429,retryAfter='2',data=dict(error='slow down'))
                    chunk=base64.b64decode(body['chunk'],validate=True)
                    assert len(uploaded)==body['offset'] and 0<len(chunk)<=98304
                    assert hashlib.sha256(chunk).hexdigest()==body['sha256']
                    uploaded.extend(chunk)
                elif op=='uploadV3Finish':
                    assert uploaded==payload
                    finished.update(app=doc['id'],version=doc['version'],digest=hashlib.sha256(payload).hexdigest(),
                                    build=token,state='manual',channels=[])
                else:assert op in ['uploadV3Start','uploadV3Status']
                data=finished or dict(upload=token,offset=len(uploaded),chunkBytes=98304,expires=2000000000)
            return dict(status=200,data=data)
        def command(expected,*args):
            with patch.object(sys,'argv',[str(scripts/'brain'),'platform',*map(str,args)]), \
                    contextlib.redirect_stdout(io.StringIO()) as capture,contextlib.redirect_stderr(io.StringIO()) as errors:
                try:runpy.run_path(str(scripts/'brain'),run_name='__main__')
                except SystemExit as exc:assert exc.code==expected,(exc.code,errors.getvalue())
                else:raise AssertionError('did not exit')
                return capture.getvalue()
        flags=['--channel','beta','--confirm-rights','--confirm-v3-beta']
        with patch.object(transport,'call',side_effect=exchange) as calls,patch('webbrowser.open',return_value=False), \
                patch('socket.socket',side_effect=AssertionError),patch('time.sleep') as sleeper:
            command(2,'submit',path,*flags[:-1])
            command(2,'submit',path,*flags[:-1],'--confirm-open-beta')
            command(2,'submit',path,'--channel','public','--confirm-rights')
            command(2,'submit',invalid,*flags)
            command(2,'submit',path,custom,*flags)
            calls.assert_not_called()
            assert 'manual' in command(0,'submit',path,*flags)
            assert retried and uploaded==payload and calls.call_args.args[1]['op']=='logout'
            sleeper.assert_any_call(2)
            assert 'manual' in command(0,'pilot','status','--v3-upload',token)
        print('PASS mocked submit, scope and consent, token-specific status, 429 retry, exact-offset resume, manual receipt, logout')


if __name__=='__main__':
    main(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'omni-eeg.zip')
