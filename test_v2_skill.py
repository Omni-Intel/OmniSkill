"""Focused, offline checks for the shipped CLI. No external account, browser or Runtime."""
from pathlib import Path
import base64, contextlib, hashlib, io, json, os, runpy, subprocess, sys, tempfile, zipfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent


def main():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        home = Path(tmp)
        bundle = home / 'skill'
        with zipfile.ZipFile(ROOT/'omni-eeg.zip') as z:
            assert all('..' not in Path(n).parts and not Path(n).is_absolute() and '__pycache__' not in n
                       for n in z.namelist())
            files = {p.relative_to(ROOT/'skills/omni-eeg').as_posix(): p
                     for p in (ROOT/'skills/omni-eeg').rglob('*') if p.is_file()}
            assert len(files) == len(z.namelist()) and all(z.read(n) == p.read_bytes() for n,p in files.items())
            z.extractall(bundle)
        scripts = bundle / 'scripts'
        sys.path.insert(0, str(scripts))
        import runtime_loader, portable_v2, transport
        for abi,name in [('312','runtime_link.pyc'),('313','runtime_link313.pyc')]:
            assert hashlib.sha256((scripts/name).read_bytes()).hexdigest() == runtime_loader.LOCK['links'][abi]
        print('PASS archive', len(files), 'files, lock and ABI digest pair', runtime_loader.VERSION)

        def cli(*args, ok=True):
            result = subprocess.run([sys.executable,'-ISB',scripts/'brain','platform',*args],
                cwd=home, env=dict(os.environ, HOME=tmp, LOCALAPPDATA=tmp), capture_output=True, timeout=10)
            assert (result.returncode == 0) == ok, result.stderr
            return result.stdout.decode()

        def create(name,title,*args):
            cli('create',name,'--id','lab.demo.'+name,'--name',title,'--author','Example',*args)
            cli('check',name)
            path = home / (name+'.omniapp')
            cli('pack',name,'--out',path)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            assert digest in cli('check',path)
            print('PASS create/check/pack/check',name,digest)
            return path

        create('legacy','旧场景','--kind','trigger')
        a = create('tidelight','潮光','--format','v2','--sites','O1,O2','--min-hz','250','--model','relativeAlpha')
        b = create('pulseorbit','星轨','--format','v2','--sites','C3,C4','--min-hz','200','--model','rms')
        cli('publish',a)
        assert 'lab.demo.tidelight' in cli('list')
        bad = home/'bad.omniapp'
        bad.write_bytes(a.read_bytes()+b'!')
        cli('check',bad,ok=False)
        cli('publish',bad,ok=False)
        scene = home/'tidelight/scene.json'
        doc = json.loads(scene.read_bytes())
        snippet = (bundle/'references/omni-app.md').read_text(encoding='utf-8').split('\x60\x60\x60json')[1].split('\x60\x60\x60')[0]
        doc.update(json.loads(snippet))
        scene.write_text(json.dumps(doc))
        cli('check','tidelight')
        doc['states'][0]['hit']=len(doc['states'])
        scene.write_text(json.dumps(doc))
        cli('check','tidelight',ok=False)
        del doc['states']
        scene.write_text(json.dumps(doc))
        print('PASS documented state graph and out-of-bounds rejection')
        model = home/'tidelight/model.json'
        value = json.loads(model.read_bytes())
        value['features'][0]['site']='C3'
        model.write_text(json.dumps(value))
        cli('check','tidelight',ok=False)
        print('PASS local publish/list, tampered package and undeclared channel denied')

        # Exercise the real submit entry with only its I/O endpoints replaced.
        uploads = []
        user = dict(csrf='local')
        def exchange(sid, body, csrf=''):
            op = body['op']
            if op=='pair': result = dict(pin='local',requestId='offline-only')
            elif op=='exchange': return dict(status=200,session='local')
            elif op=='identity': result = dict(user=user)
            elif op=='view': result = dict(user=user,openBeta=True,builds=uploads)
            elif op=='upload':
                raw = base64.b64decode(body['package'],validate=True)
                assert raw in [a.read_bytes(),b.read_bytes()]
                info = portable_v2.check(raw)
                assert body == dict(op=op,app=info['id'],digest=info['digest'],package=body['package'],
                                    confirm=True,confirmPublic=True,**portable_v2.metadata(info,'beta'))
                uploads.append(dict(app=info['id'],version=info['version'],digest=info['digest'],
                                    channels=[],state='pending',report='fixture'))
                result = {}
            else:
                assert op=='logout'
                result = {}
            return dict(status=200,data=result)

        def submit(expected,*args):
            with patch.object(sys,'argv',[str(scripts/'brain'),'platform','submit',*map(str,args)]), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                try: runpy.run_path(str(scripts/'brain'),run_name='__main__')
                except SystemExit as exc: assert exc.code == expected, exc.code
                else: raise AssertionError('CLI did not exit')

        with patch.object(transport,'call',side_effect=exchange) as io_call, patch('time.sleep'), \
                patch('webbrowser.open',return_value=False), patch('socket.socket',side_effect=AssertionError):
            submit(2,a,'--channel','public')
            submit(2,a,'--channel','beta','--confirm-rights')
            submit(2,bad,'--channel','public','--confirm-rights')
            io_call.assert_not_called()
            submit(0,a,b,'--channel','beta','--confirm-rights','--confirm-open-beta')
            assert len(uploads)==2 and io_call.call_args.args[1]['op']=='logout'
        print('PASS submit via fake transport only, consent gates, original package and metadata, logout')


if __name__ == '__main__':
    main()
