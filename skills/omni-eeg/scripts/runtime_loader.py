"""Only accepts approved immutable archives. Install on explicit confirmation only."""
import time,stat,os,sys,hashlib,json,platform,tempfile,zipfile,shutil
from pathlib import Path
# BEGIN runtime_binding.py (generated, also bundled in standalone projects)
"""Runtime-owned authenticated discovery. The caller verifies the tree before execution."""
import hashlib, json, os, platform, re, stat, subprocess, sys, tempfile
from pathlib import Path

_PUBLIC = b"""-----BEGIN PUBLIC KEY-----
MIIBojANBgkqhkiG9w0BAQEFAAOCAY8AMIIBigKCAYEA5gsn9cuz8o8n40THemcQ
ETlpKKykojy0OhC6v+NxvjIQHejNjx8hZ1NKp/WN2MWFq3dQ5GY//SErk7mytSOc
Sz/7al7Qm+0gPO1sYpAnfADJ+Gs01KZqp/i7i+sWXsbUt52ZxaKIWL+fkkLWTHsT
MfSJhDXcrVZOBb/miTFlGVLtLScIA619DlkZZ+WTsEeY77ZnCupqtk/ppwP2bWL2
+Cra3c5Z9C4/zUG1ykh/pnsDS+mQAkq6dk2NS9OagHPgr13aH3h/V6ZM85ruPAxp
s/FACoMjfw1XUxweORly7RID4Dz/UkhmmuXCJl2fQ53l32FFg8t2EPI7uWAJSUhB
sAlS6An+8vLiY5Xqqh+finyf9Wa7JaCKNj0mae3DbDYDPQrgO/OA88bd8paTB2n0
/5ETs6GNuRxNp84rsUEFMMqxgewf00uS3NVWrbjTtuHCLOmwQOQ9FIOaPwGlT2kS
hulXpNLngQjpd9HewpadF13frGNIee57KMiTkq0Kbm7/AgMBAAE=
-----END PUBLIC KEY-----
"""
_MODULUS = bytes.fromhex("E60B27F5CBB3F28F27E344C77A671011396928ACA4A23CB43A10BABFE371BE32101DE8CD8F1F2167534AA7F58DD8C585AB7750E4663FFD212B93B9B2B5239C4B3FFB6A5ED09BED203CED6C6290277C00C9F86B34D4A66AA7F8BB8BEB165EC6D4B79D99C5A28858BF9F9242D64C7B1331F4898435DCAD564E05BFE68931651952ED2D270803AD7D0E591967E593B04798EFB6670AEA6AB64FE9A703F66D62F6F82ADADDCE59F42E3FCD41B5CA487FA67B034BE990024ABA764D8D4BD39A8073E0AF5DDA1F787F57A64CF39AEE3C0C69B3F1400A83237F0D57531C1E391972ED1203E03CFF5248669AE5C2265D9F439DE5DF614583CB7610F23BB96009494841B00952E809FEF2F2E26395EAAA1F9F8A7C9FF566BB25A08A363D2669EDC36C36033D0AE03BF380F3C6DDF296930769F4FF9113B3A18DB91C4DA7CE2BB1410530CAB181EC1FD34B92DCD556ADB8D3B6E1C22CE9B040E43D14839A3F01A54F691286E957A4D2E78108E977D1DEC2969D175DDFAC634879EE7B28C89392AD0A6E6EFF")

def _binding_check(ok):
    if not ok:
        raise ValueError("Runtime binding invalid")

def _binding_bytes(path, limit):
    st=path.lstat()
    _binding_check(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and
                   not getattr(st,'st_file_attributes',0)&1024 and 0<st.st_size<=limit)
    if os.name!='nt':
        _binding_check(st.st_uid==os.getuid() and not st.st_mode&0o022)
    with path.open('rb') as f:
        _binding_check(os.path.samestat(st,os.fstat(f.fileno())))
        data=f.read(limit+1)
    _binding_check(len(data)==st.st_size)
    return data

def _binding_verify(data,sig):
    _binding_check(len(sig)==384)
    if sys.platform=='darwin':
        with tempfile.TemporaryDirectory() as tmp:
            key=Path(tmp)/'pub'; signature=Path(tmp)/'sig'
            key.write_bytes(_PUBLIC); signature.write_bytes(sig)
            result=subprocess.run(['/usr/bin/openssl','dgst','-sha256','-verify',str(key),'-signature',str(signature)],
                                  input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                  env={'PATH':'/usr/bin:/bin','OPENSSL_CONF':'/dev/null'},timeout=5)
            _binding_check(result.returncode==0)
    elif sys.platform=='win32':
        import ctypes as c, struct
        lib=c.WinDLL('bcrypt.dll',winmode=0x800)
        alg=c.c_void_p(); key=c.c_void_p()
        blob=struct.pack('<6I',0x31415352,3072,3,384,0,0)+b'\x01\x00\x01'+_MODULUS
        _binding_check(lib.BCryptOpenAlgorithmProvider(c.byref(alg),'RSA',None,0)==0)
        try:
            _binding_check(lib.BCryptImportKeyPair(alg,None,'RSAPUBLICBLOB',c.byref(key),blob,len(blob),0)==0)
            pad=c.c_wchar_p('SHA256')
            _binding_check(lib.BCryptVerifySignature(key,c.byref(pad),hashlib.sha256(data).digest(),32,sig,len(sig),2)==0)
        finally:
            if key.value:lib.BCryptDestroyKey(key)
            lib.BCryptCloseAlgorithmProvider(alg,0)
    else:
        raise ValueError('Unsupported Runtime platform')

def discover(root):
    root=Path(root)
    def folder(p):
        st=p.lstat()
        _binding_check(stat.S_ISDIR(st.st_mode) and not getattr(st,'st_file_attributes',0)&1024)
        if os.name!='nt':_binding_check(st.st_uid==os.getuid() and not st.st_mode&0o022)
    try:folder(root)
    except FileNotFoundError:return None
    try:data=_binding_bytes(root/'api-1.json',4096)
    except FileNotFoundError:
        try:(root/'api-1.sig').lstat()
        except FileNotFoundError:return None
        raise ValueError('Incomplete Runtime binding')
    _binding_verify(data,_binding_bytes(root/'api-1.sig',384))
    rec=json.loads(data)
    _binding_check(type(rec) is dict and set(rec)==set('schema api platform abi version manifest inventory relay'.split()))
    _binding_check(rec['schema']=='omni.runtime.binding/1' and rec['api']=='1.0' and
                   ((sys.platform=='darwin' and platform.machine()=='arm64' and rec['platform']=='Mac' and rec['abi']=='312')
                    or (sys.platform=='win32' and rec['platform']=='Windows' and rec['abi'] in ('312','313'))) and
                   re.fullmatch(r'[0-9]{1,8}(?:\.[0-9]{1,8}){3}',rec['version']) and
                   type(rec['inventory']) is int and 0<rec['inventory']<=100000 and
                   all(re.fullmatch('[0-9a-f]{64}',rec[k]) for k in ['manifest','relay']))
    engine=root/rec['version']; relay=root/'clients'/rec['relay']
    for p in (engine,relay.parent,relay):folder(p)
    for p,k in ((engine/'runtime.json','manifest'),(relay/'runtime_link.pyc','relay')):
        _binding_check(hashlib.sha256(_binding_bytes(p,8388608)).hexdigest()==rec[k])
    return rec
# END runtime_binding.py

HERE=Path(__file__).resolve().parent
PROTOCOL='omni.device-hub/2'
def target():
    if sys.platform=='darwin' and platform.machine()=='arm64':
        return Path.home()/'Library/Application Support/OmniRuntime','mac-arm64'
    if os.name=='nt' and platform.machine().lower() in ('amd64','x86_64'):
        return Path(os.environ['LOCALAPPDATA'])/'OmniRuntime','windows-x64'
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
    if not pin or sha(raw)!=pin['manifest']:raise ValueError('版本清单不符，保留原有安装')
    doc=json.loads(raw)
    if (doc['version'],doc['protocol'])!=(pin['version'],PROTOCOL):raise ValueError('接口不兼容')
    files=doc['files'].copy()
    if 'inventory' in pin and len(files)!=pin['inventory']:raise ValueError('清单数量不符')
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

def standalone(base):
    host=base/'host-cpython-3.12.16-macos-arm64-608715a98474'
    expected=host/'bin/python3.12'
    if not os.path.lexists(host):return None
    safe(host)
    records=[]
    for p in host.rglob('*'):
        name=p.relative_to(host).as_posix()
        if p.is_symlink():
            target=os.readlink(p)
            if '/' in target or target in ('.','..'):raise ValueError('invalid local link')
            item='link:'+target
        else:
            safe(p)
            if p.is_dir():item='dir'
            elif p.is_file() and p.stat().st_nlink==1:item=sha(p.read_bytes())
            else:raise ValueError('invalid host file')
        records.append((name+'\0'+item+'\0').encode())
    if len(records)!=1917 or sha(b''.join(sorted(records)))!='81975b910198f3522323da2e238bc9885028147d327d66f416528d01978378d5':
        raise ValueError('host inventory mismatch')
    system(['/usr/bin/codesign','--verify','--strict','--all-architectures',str(expected)])
    return expected

def verify_host(path=None):
    if os.name=='nt':
        from python_host import discover_python
        signed=discover(target()[0])
        return discover_python(signed and signed['abi'])
    if sys.platform=='darwin':
        base=target()[0]
        if discover(base):
            bundled=standalone(base)
            if bundled:return bundled
        return mac_host()
    raise RuntimeError('需要 Apple 芯片 Mac 或 Windows x64')
def host_args(exe,cache):
    if os.name=='nt':
        from python_host import isolated_args
        return isolated_args(exe,cache)
    return [exe,'-ISB','-X','pycache_prefix=/dev/null']

def _binding_id(signed):
    return sha(json.dumps(signed,sort_keys=True).encode()) if signed else 'bootstrap'

def _prepare(root,pin,approved,exe,expected):
    # All platform checks and installation happen inside this exact executable.
    if (not sys.flags.isolated or not sys.flags.no_site or not sys.dont_write_bytecode
            or Path(sys.executable).resolve()!=exe.resolve()):
        raise ValueError('请从已核验的隔离解释器准备组件。')
    import runtime_fetch
    signed=discover(root)
    if _binding_id(signed)!=expected:raise ValueError('设备组件发生变化，请重新核验')
    if not signed:raise ValueError('未找到可信设备组件')
    return runtime_fetch.reuse_signed(root,signed)

def _wait_for_probe(root,expected):
    """Only a confirmed incompatible probe can leave its matching broker idle."""
    import runtime_fetch
    deadline=time.monotonic()+8
    identity=None
    while True:
        try:
            runtime_fetch._upgrade_guard(root,None,None,False)
            return
        except runtime_fetch._GuardError as busy:
            if busy.code!='ACTIVE' or time.monotonic()>=deadline:raise
            # This check rejects foreign, legacy or unverifiable owners. It does
            # not authorize an install: both download guards still require idle.
            runtime_fetch._upgrade_guard(root,expected['version'],expected['abi'],True,
                                         relay=expected['relay'])
            try:
                record=json.loads(_binding_bytes(root/'service'/'shared-v1.json',1023))
            except FileNotFoundError:
                # The broker removes its record just before releasing the lock.
                runtime_fetch._upgrade_guard(root,None,None,False)
                return
            if (not isinstance(record,dict) or record.get('version')!=expected['version']
                    or record.get('digest')!=expected['relay'] or type(record.get('pid')) is not int
                    or record['pid']<=1 or not re.fullmatch('[a-f0-9]{32}',str(record.get('instance','')))):
                raise
            current=(record['pid'],record['instance'])
            if identity is None:
                identity=current
                print('正在等待上次接口检查自然结束…',file=sys.stderr,flush=True)
            if current!=identity or discover(root)!=expected:raise
            remaining=deadline-time.monotonic()
            if remaining<=0:raise
            time.sleep(min(.25,remaining))


def acquire(incompatible=None):
    from runtime_latest import install_latest
    import runtime_fetch
    root,platform=target()
    safe(root)
    if incompatible is not None:
        if discover(root)!=incompatible:raise ValueError('设备组件发生变化，请重新核验')
        _wait_for_probe(root,incompatible)
    def guard():
        if discover(root)!=incompatible:raise ValueError('设备组件发生变化，请重新核验')
        runtime_fetch._upgrade_guard(root,None,None,False)
        if incompatible is not None:check(root/incompatible['version'],incompatible)
    install_latest(root,platform,_binding_verify,discover,guard,
        notify=lambda text:print(text,file=sys.stderr,flush=True))

def ensure(install=False):
    root,pin=target()
    safe(root)
    signed=discover(root)
    if not signed:
        if not install:raise ValueError('MISSING · 未找到已签发的组件，请确认后自动获取最新兼容版。')
        acquire()
        return ensure(False)[0],'installed'
    path=root/signed['version']
    safe(path)
    exe=verify_host()
    if (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
            and Path(sys.executable).resolve()==exe.resolve()):
        state=_prepare(root,pin,install,exe,_binding_id(signed))
    else:
        from runtime_probe import link_env
        env=link_env()
        if os.name=='nt':
            from python_host import _system_directory,windows_environment
            env=windows_environment(_system_directory(),exe)
        with tempfile.TemporaryDirectory() as tmp:
            proc=sp.run([*host_args(exe,Path(tmp).resolve()),'-X','utf8',HERE/'runtime_loader.py',
                         'prepare' if install else 'check',_binding_id(signed)],env=env,stdout=sp.PIPE,
                        stdin=sp.DEVNULL,timeout=1500,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
        if proc.returncode or proc.stdout.strip() not in (b'reused',b'installed'):
            raise ValueError('设备组件未就绪，请按上方提示处理后重试。')
        state=proc.stdout.strip().decode('ascii')
    if discover(root)!=signed:raise ValueError('设备组件发生变化，请重新核验')
    check(path,signed)
    return path,state

if __name__=='__main__':
    sys.path.insert(0,str(HERE))
    if len(sys.argv)!=3 or sys.argv[1] not in ('prepare','check'):raise SystemExit(2)
    try:print(_prepare(*target(),sys.argv[1]=='prepare',verify_host(),sys.argv[2]))
    except KeyboardInterrupt:raise SystemExit('已取消，设备授权未改变。')
    except (RuntimeError,ValueError,OSError,sp.SubprocessError) as exc:raise SystemExit(str(exc))

def cli(argv):
    import argparse
    a=argparse.ArgumentParser(prog='brain runtime setup',allow_abbrev=False)
    a.add_argument('--confirm',action='store_true')
    args=a.parse_args(argv)
    try:
        path,state=ensure(args.confirm)
        from runtime_probe import probe,Incompatible
        prior=discover(path.parent) if args.confirm and state=='reused' else None
        if prior and prior['version']!=path.name:raise ValueError('设备组件发生变化，请重新核验')
        try:service=probe(path)
        except Incompatible:
            if not prior:raise
            acquire(incompatible=prior)
            path,_=ensure()
            state='installed'
            service=probe(path)
        print('设备组件已就绪，尚未选择或授权设备。',file=sys.stderr,flush=True)
    except KeyboardInterrupt:raise SystemExit('已取消，设备授权未改变')
    except (ValueError,RuntimeError,OSError,sp.SubprocessError) as exc:a.error(str(exc))
    print(json.dumps(dict(version=service['version'],protocol=service['protocol'],state=state,health='ready',scope='device-adapters',service=service)))

def expected_abi(root):
    signed=discover(root.parent)
    if signed:
        if root!=target()[0]/signed['version']:raise ValueError('设备组件路径不符')
        return (3,int(signed['abi'][1:]))
    raise ValueError('未找到可信设备组件')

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
    for n in ('runtime_loader.py','runtime_latest.py','python_host.py','runtime_fetch.py'):shutil.copyfile(HERE/n,out/n)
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
                  'runtime_probe.py','shared_device.py','eeg_input.py'):
        shutil.copyfile(HERE/asset,out/asset)
    print(json.dumps(dict(name=name,app_id=ident,entry=str(out/'runtime_app.py'),source='runtime',scope='quality')))
    raise SystemExit(0)
