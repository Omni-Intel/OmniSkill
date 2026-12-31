"""Narrow offline checks for the packaged v3 CLI and the two bundled author models."""
from pathlib import Path
import hashlib, os, subprocess, sys, tempfile, zipfile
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
        import app_v3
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

        flags=['--channel','beta','--confirm-rights','--confirm-v3-beta']
        for entry in [('submit',),('pilot','publish')]:
            for rejected in (flags,flags[:-1],['--channel','public'],['--confirm-open-beta'],[custom]):
                cli(*entry,path,*rejected,ok=False)
            cli(*entry,invalid,ok=False)
            for original in (path,custom,empty):
                output=cli(*entry,original)
                assert all(x in output for x in (app_v3.sha256(original),'未投稿','发布到云端','所有游客'))
        print('PASS local guidance for both aliases, legacy flags and corrupted package rejected')


if __name__=='__main__':
    main(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'omni-eeg.zip')
