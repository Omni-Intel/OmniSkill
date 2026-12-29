"""Only accepts approved immutable archives. Install on explicit confirmation only."""
import time,stat,os,sys,hashlib,json,platform,tempfile,zipfile,shutil
from pathlib import Path
from functools import lru_cache
HERE=Path(__file__).resolve().parent
_path=HERE/'runtime-lock.json'
_raw=_path.read_bytes()
if (_path.is_symlink() or getattr(_path.lstat(),'st_file_attributes',0)&0x400 or
        hashlib.sha256(_raw).hexdigest()!='8428a7ba9587dc9c11ecdb92bc29de8c88d416c6059056eb0cb3dacd15476040'):
    raise ValueError('设备组件版本锁不符，停止准备。请重新获取同一版本的 Skill。')
LOCK=json.loads(_raw)
VERSION=LOCK['version']
def target():
    if sys.platform=='darwin' and platform.machine()=='arm64':
        return Path.home()/'Library/Application Support/OmniRuntime',LOCK['platforms']['Mac']
    if os.name=='nt' and platform.machine().lower() in ('amd64','x86_64'):
        return Path(os.environ['LOCALAPPDATA'])/'OmniRuntime',LOCK['platforms']['Windows']
    raise RuntimeError('当前预览仅适配 Apple Silicon 和 Windows x64')
def sha(data):return hashlib.sha256(data).hexdigest()
def safe(p):
    if p.is_symlink() or (p.is_file() and p.lstat().st_nlink!=1) or (p.exists() and getattr(p.lstat(),'st_file_attributes',0)&0x400):
        raise ValueError('设备组件路径含链接，请检查后重试')
    if os.name=='posix' and p.exists() and (p.stat().st_uid!=os.getuid() or p.stat().st_mode & 0o022):
        raise ValueError('组件目录不属于当前用户或允许他人写入')
def check(path,pin):
    safe(path)
    safe(path/'runtime.json')
    if path.is_symlink():raise ValueError('拒绝链接目录')
    manifest=path/'runtime.json'
    if manifest.is_symlink() or not manifest.is_file():raise ValueError('安装不完整')
    raw=manifest.read_bytes()
    if sha(raw)!=pin['manifest'] and not (os.name=='nt' and sha(raw)==pin.get('manifest313')=='f13d1c6a83f5d5dff078883f70e5c441f086cdf0793d34ca74856b1f0e194172'):raise ValueError('版本清单不符，保留原有安装')
    doc=json.loads(raw)
    if (doc['version'],doc['protocol'])!=(VERSION,LOCK['protocol']):raise ValueError('接口不兼容')
    files=doc['files'].copy()
    for p in path.rglob('*'):
        safe(p)
        if p.is_symlink():raise ValueError('拒绝链接')
        if p==manifest or p.is_dir():continue
        if not p.is_file() or files.pop(p.relative_to(path).as_posix(),None)!=sha(p.read_bytes()):raise ValueError('运行库文件不符')
    if files:raise ValueError('缺少文件')
    return path

import subprocess as sp
def system(cmd):
    try:p=sp.run(cmd,timeout=50,capture_output=True)
    except (OSError,sp.TimeoutExpired):raise RuntimeError('系统签名检查失败，请稍后重试')
    if p.returncode:raise RuntimeError('安装文件未通过系统签名或公证验证，已停止。')
    return p.stdout+p.stderr

def mac_signature(obj,issuer,identity):
    system(['/usr/bin/codesign','--verify','--strict','--all-architectures','-R=anchor apple generic and certificate leaf[subject.OU] = "'+issuer+'" and identifier "'+identity+'" and notarized',obj])

def framework_hash(root):
    def walk(base):
        for f in base.iterdir():
            n=f.relative_to(root).as_posix()
            if f.is_symlink():
                if n=='share/doc/python3.12/html' and os.readlink(f)=='../../../Resources/English.lproj/Documentation':continue
                yield n,'link:'+os.readlink(f)
            elif f.is_dir():
                if n=='Resources/English.lproj/Documentation' or n=='lib/python3.12/site-packages' or f.name=='__pycache__':continue
                yield from walk(f)
            elif f.is_file():
                if n in ('bin/pip3','bin/pip3.12'):continue
                yield n,hashlib.sha256(f.read_bytes()).hexdigest()
            else:raise ValueError('不支持的 Python 文件类型')
    return hashlib.sha256(b''.join((n+'\0'+h+'\0').encode() for n,h in sorted(walk(root)))).hexdigest()


MAC_PATHS=('/usr/local/bin/python3','/opt/homebrew/bin/python3','/usr/bin/python3','/usr/local/bin/python3.12','/opt/homebrew/bin/python3.12','/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12')
def mac_host(paths=MAC_PATHS):
    seen=set()
    problem=None
    for path in paths:
        exe=Path(path).resolve()
        if exe in seen or exe.name!='python3.12' or exe.parent.name!='bin' or not exe.is_file():continue
        seen.add(exe)
        framework=exe.parent.parent
        try:
            if framework_hash(framework)!='1e463683d9e3fb168ec15a1d33a4643462bcb9942097fd5b779dec391ffd49e1':
                mac_signature(framework/'Python','BMM5U3QVKW','org.python.python')
            app=framework/'Resources/Python.app'
            for f,identifier in [(exe,'python3'),(app,'org.python.python')]:
                if f.resolve()!=f:raise ValueError('系统环境路径异常')
                mac_signature(f,'BMM5U3QVKW',identifier)
            report=system(['/usr/sbin/spctl','--assess','--type','execute','-vv',app])
            if b'source=Notarized Developer ID' not in report or b'Python Software Foundation (BMM5U3QVKW)' not in report:raise RuntimeError('Python 签名或公证未验证')
            if system([exe,'-ISB','-X','pycache_prefix=/dev/null','-c','import sys, platform;print(sys.implementation.name,sys.version_info[:2]==(3,12),platform.machine())']).strip()!=b'cpython True arm64':raise RuntimeError('需要 Apple 芯片版 Python 3.12')
            return exe
        except (OSError,ValueError,RuntimeError) as e:problem=e
    if problem is not None:raise RuntimeError('系统 Python 来源或完整性未通过检查，请核实现有环境。') from problem
    raise RuntimeError('当前设备组件需要 Apple 芯片版 Python 3.12。请升级现有 Python 后重新检查，不会自动下载安装。')

def verify_host(path=None):
    if os.name=='nt':
        from python_host import discover_python
        return discover_python()
    if sys.platform=='darwin':return mac_host()
    raise RuntimeError('需要 Apple 芯片 Mac 或 Windows x64')
def host_args(exe,cache):
    if os.name=='nt':
        from python_host import isolated_args
        return isolated_args(exe,cache)
    return [exe,'-ISB','-X','pycache_prefix=/dev/null']

def _prepare(root,pin,approved,exe):
    # All platform checks and installation happen inside this exact executable.
    if (not sys.flags.isolated or not sys.flags.no_site or not sys.dont_write_bytecode
            or Path(sys.executable).resolve()!=exe.resolve()):
        raise ValueError('请从已核验的隔离解释器准备组件。')
    import runtime_fetch
    return runtime_fetch.provision(root,pin,approved)

def ensure(install=False):
    root,pin=target()
    path=root/VERSION
    safe(root);safe(path)
    exe=verify_host()
    if (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
            and Path(sys.executable).resolve()==exe.resolve()):
        state=_prepare(root,pin,install,exe)
    else:
        from runtime_probe import link_env
        env=link_env()
        if os.name=='nt':
            from python_host import _system_directory,windows_environment
            env=windows_environment(_system_directory(),exe)
        with tempfile.TemporaryDirectory() as tmp:
            proc=sp.run([*host_args(exe,Path(tmp).resolve()),'-X','utf8',HERE/'runtime_loader.py',
                         'prepare' if install else 'check'],env=env,stdout=sp.PIPE,
                        stdin=sp.DEVNULL,timeout=1500,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
        if proc.returncode or proc.stdout.strip() not in (b'reused',b'installed'):
            raise ValueError('设备组件未就绪，请按上方提示处理后重试。')
        state=proc.stdout.strip().decode('ascii')
    check(path,pin)
    return path,state

if __name__=='__main__':
    sys.path.insert(0,str(HERE))
    if sys.argv[1:] not in (['prepare'],['check']):raise SystemExit(2)
    try:print(_prepare(*target(),sys.argv[1]=='prepare',verify_host()))
    except KeyboardInterrupt:raise SystemExit('已取消，设备授权未改变。')
    except (RuntimeError,ValueError,OSError,sp.SubprocessError) as exc:raise SystemExit(str(exc))

def cli(argv):
    import argparse
    a=argparse.ArgumentParser(prog='brain runtime setup',allow_abbrev=False)
    a.add_argument('--confirm',action='store_true')
    args=a.parse_args(argv)
    try:
        path,state=ensure(args.confirm)
        from runtime_probe import probe
        service=probe(path)
        print('设备组件已就绪，尚未选择或授权设备。',file=sys.stderr,flush=True)
    except KeyboardInterrupt:raise SystemExit('已取消，设备授权未改变')
    except (ValueError,RuntimeError,OSError,sp.SubprocessError) as exc:a.error(str(exc))
    print(json.dumps(dict(version=VERSION,protocol=LOCK['protocol'],state=state,health='ready',scope='device-adapters',service=service)))

def expected_abi(root):
    if os.name=='nt' and sha((root/'runtime.json').read_bytes())=='f13d1c6a83f5d5dff078883f70e5c441f086cdf0793d34ca74856b1f0e194172':return (3,13)
    return (3,12)

def activate():
    try:root,_=ensure()
    except (ValueError,OSError,RuntimeError) as e:raise SystemExit(str(e))
    if sys.version_info[:2]!=expected_abi(root):raise SystemExit('请使用与当前设备组件匹配的 Python 运行此接口')
    sys.dont_write_bytecode=True
    if str(root) not in sys.path:sys.path.append(str(root))
    return root
def forward(ns):
    from importlib.machinery import SourcelessFileLoader
    root=activate()
    name=Path(ns['__file__']).stem
    target=root/(name+'.pyc')
    if not target.is_file():raise ImportError(name)
    os.environ['UV_PYTHON_DOWNLOADS']='never'
    ns['__file__']=str(target)
    exec(SourcelessFileLoader(name,str(target)).get_code(name),ns)
def run_tool(args):
    os.environ["UV_PYTHON_DOWNLOADS"]="never"
    try:root,_=ensure()
    except (ValueError,OSError,RuntimeError) as e:raise SystemExit(str(e))
    exe=verify_host()
    if args[:1]==['app']:
        return create_app(root,exe,args[1:])
    if args[:1]==['view']:
        import linked_view
        linked_view.main(args[1:])
        raise SystemExit(0)
    if args in ([],['--help'],['-h']):
        print('runtime setup | status | state | devices | view | quality | app | preview')
        raise SystemExit(0)
    if args in (['status'],['state']):
        from runtime_probe import probe
        print(json.dumps(probe(root)))
        raise SystemExit(0)
    raise SystemExit('此命令需要专用的分析或本地采集工具。本版仅通过共享接口读取，不会另开采集。')
def create_app(root,exe,argv):
    import argparse
    a=argparse.ArgumentParser()
    a.add_argument('--out',type=Path,required=True)
    a.add_argument('--name');a.add_argument('--id');a.add_argument('--idea',default='')
    a.add_argument('--control',choices=['trigger','continuous','scan4'])
    a.add_argument('--input-spec',type=Path)
    args=a.parse_args(argv)
    if sys.version_info[:2]!=expected_abi(root):
        raise SystemExit(sp.call([exe,'-IB',HERE/'brain','runtime','app',*argv]))
    sys.path.insert(0,str(root))
    import app_profile,eeg_input,runtime_control
    spec=eeg_input.load(args.input_spec) if args.input_spec else (runtime_control.POSTERIOR if args.control else eeg_input.DEFAULT)
    if args.control and (spec['mode']!='sites' or spec['min_hz']<100):a.error('请指定点位和采样率')
    out=args.out;out.mkdir(parents=True,exist_ok=False)
    (out/'eeg-input.json').write_text(json.dumps(spec),encoding='utf8')
    name,ident=app_profile.profile(out,args.name,args.idea,args.id)
    for n in ('runtime_loader.py','runtime-lock.json','python_host.py','runtime_fetch.py'):shutil.copyfile(HERE/n,out/n)
    if args.control:
        # Standalone projects copy a verified relay, never a capture server.
        from preview_host import ASSETS, ENTRY
        for asset in ASSETS:shutil.copyfile(HERE/asset,out/asset)
        shutil.copyfile(HERE/'control_template.html',out/'runtime_app.html')
        (out/'control.json').write_text(json.dumps(dict(default=runtime_control.declaration(args.control))))
        (out/'runtime_app.py').write_text(ENTRY,encoding='utf-8')
        print(json.dumps(dict(name=name,app_id=ident,entry=str(out/'runtime_app.py'),source='runtime')))
        raise SystemExit(0)
    for asset in ('runtime_app.py','runtime_app.html','runtime_home.py','linked_view.py',
                  'runtime_probe.py','runtime_link.pyc','runtime_link313.pyc','shared_device.py','eeg_input.py'):
        shutil.copyfile(HERE/asset,out/asset)
    print(json.dumps(dict(name=name,app_id=ident,entry=str(out/'runtime_app.py'),source='runtime',scope='quality')))
    raise SystemExit(0)
