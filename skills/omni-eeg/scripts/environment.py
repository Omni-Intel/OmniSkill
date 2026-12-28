"""Project-local CPython and macOS EEG tools. Never install into system Python."""
import hashlib,json,os,platform,re,shutil,subprocess,sys,tempfile,urllib.request
from pathlib import Path
from openbci_bridge import find_app
ROOT=Path.cwd() if Path(__file__).with_name(".bundled").exists() else Path(__file__).resolve().parent
ENV=ROOT/'.eeg-env'
PY=ENV/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
REPO='Omni-Intel/omnibci-python'
GUI='OpenBCI/OpenBCI_GUI'

def configure(sub):
    p=sub.add_parser('env',help='检查或安装开发环境')
    p.add_argument('action',choices=['doctor','setup','plan','apply'],nargs='?',default='doctor')
    p.add_argument('--python',type=Path)
    p.add_argument('--wheel',type=Path,help='可信的 OmniBCI wheel')
    p.add_argument('--wheelhouse',type=Path,help='离线模式，所有依赖均从指定目录读取')
    p.add_argument('--gui-app',type=Path,help='从已有的 OpenBCI GUI .app 安装项目副本')
    p.add_argument('--only',choices=['all','sdk','brainflow','gui'],default='all')
    p.add_argument('--json',action='store_true')
    p.add_argument('--backend',action='append',choices=sorted(FAMILIES),
                   help='SDK 目标，默认 eeg8。EEG32 请明确选择 eeg32，独立触发器另加 --backend trigger，可重复')
    import env_plan
    env_plan.configure(p)

def command(*args,timeout=120):
    p=subprocess.run(list(map(str,args)),capture_output=True,text=True,timeout=timeout)
    if p.returncode:raise RuntimeError((p.stderr or p.stdout or '进程退出 '+str(p.returncode))[-480:].strip())
    return p.stdout.strip()

def python_path(explicit,offline=False):
    paths=[explicit] if explicit else [sys.executable,*[shutil.which('python3.'+str(i)) for i in (12,11,13,14)],shutil.which('python3'),Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3']
    for p in paths:
        if not p or not Path(p).is_file():continue
        try:
            command(p,'-I','-c','import sys,venv; sys.exit(0 if sys.version_info >= (3,11) and sys.implementation.name=="cpython" else 1)')
            return p
        except (OSError,RuntimeError):pass
    if not offline and not explicit and shutil.which('uv'):
        command('uv','python','install','3.12',timeout=240)
        return command('uv','python','find','3.12')
    raise ValueError('需要 CPython 3.11+。安装后指定 --python 路径')

def api_assets(repo):
    req=urllib.request.Request('https://api.github.com/repos/'+repo+'/releases/latest',headers={'User-Agent':'omni-eeg'})
    with urllib.request.urlopen(req,timeout=15) as r:return json.load(r)['assets']

def download(asset,repo,directory):
    name=asset['name']
    url=asset['browser_download_url']
    if Path(name).name!=name or not url.startswith('https://github.com/'+repo+'/releases/download/'):
        raise ValueError('发布来源不匹配')
    dest=Path(directory)/name
    sha=hashlib.sha256()
    with urllib.request.urlopen(url,timeout=90) as r,dest.open('xb') as f:
        for chunk in iter(lambda:r.read(1024*512),b''):
            sha.update(chunk);f.write(chunk)
    if asset.get('size')!=dest.stat().st_size or (asset.get('digest') and asset['digest']!='sha256:'+sha.hexdigest()):
        raise ValueError('发布文件校验失败')
    return dest

FAMILIES={'esp32':'eeg8','stm32':'eeg32','eeg8':'eeg8','eeg32':'eeg32','trigger':'trigger'}

def targets(a):
    return sorted({FAMILIES[x] for x in (a.backend or ['eeg8'])})

# Official v0.4.0 release assets, pinned so offline and online checks agree.
RELEASE={
    'omnibci-0.4.0-py3-none-any.whl': (51779, 'sha256:d2054e062e20a4fdf338727647da693acba2d17a05d15f16a91952360c96d600'),
    'omnibci_eeg32-0.4.0-cp311-abi3-macosx_10_12_x86_64.whl': (2011457, 'sha256:489ef374722bf1cf23b6c2638c3fff41d5572aea6c40acd000836712a705e274'),
    'omnibci_eeg32-0.4.0-cp311-abi3-macosx_11_0_arm64.whl': (1931396, 'sha256:544a9d48e67247b61216d1abd95bc7d254e6b130897bf9c459d556bd50457adb'),
    'omnibci_eeg32-0.4.0-cp311-abi3-manylinux_2_28_aarch64.whl': (4765469, 'sha256:a3d7d4fe074726fd4196d545001e326d6dc96eb575b8eb1ace733d74904b31d9'),
    'omnibci_eeg32-0.4.0-cp311-abi3-manylinux_2_28_x86_64.whl': (4994344, 'sha256:f0d3a49c094590923c77e01b7e765aefab077dc4ad15d1c6a10a2cd2189db41c'),
    'omnibci_eeg32-0.4.0-cp311-abi3-win_amd64.whl': (1813750, 'sha256:6023280c1739fe2bd8df06a6c206da5e49459ede7708debf9e3498966cdb1b40'),
    'omnibci_eeg32-0.4.0-cp311-abi3-win_arm64.whl': (1721490, 'sha256:613683dd0c7cae8a24679313f3ad597988e3ac05f82e54f96b41f31b5302fd43'),
    'omnibci_eeg8-0.4.0-cp311-abi3-macosx_10_12_x86_64.whl': (1472172, 'sha256:2d6a685fb83cd09f1b6cd583f609a9d7bded318c1437265a0b7fa299907b5b74'),
    'omnibci_eeg8-0.4.0-cp311-abi3-macosx_11_0_arm64.whl': (1433650, 'sha256:37a4eb0cf2221599a7f79da57c772703e0ca9fe20aabdcf991dffbbd8e6eb21f'),
    'omnibci_eeg8-0.4.0-cp311-abi3-manylinux_2_28_aarch64.whl': (4243525, 'sha256:becefc4ff9039132a3f6cca1444f2ab63ac6498def60cc326e91f38585048f52'),
    'omnibci_eeg8-0.4.0-cp311-abi3-manylinux_2_28_x86_64.whl': (4445353, 'sha256:e585dd72ece1c39f40b705ca72f5222431e2c2dd2a424eb5207e12b75321421e'),
    'omnibci_eeg8-0.4.0-cp311-abi3-win_amd64.whl': (1282564, 'sha256:cf3bb0fe18bdc7941643644869e571205d0734d57d937748213828ef13966ae8'),
    'omnibci_eeg8-0.4.0-cp311-abi3-win_arm64.whl': (1219205, 'sha256:c0ff25b403b1b0ea29109938047c6526712c636ecfad1e1b3f8fc2c8c7da0f47'),
    'omnibci_trigger-0.4.0-cp311-abi3-macosx_10_12_x86_64.whl': (277394, 'sha256:6ab3f0965b213a42df82dd7524667b555a9621b2ec69f34baec5b54c80f0ad72'),
    'omnibci_trigger-0.4.0-cp311-abi3-macosx_11_0_arm64.whl': (279489, 'sha256:fc77fa9ee508d50a32f9baa7215eac67dc4efe024867cef54237bbd6392d07d2'),
    'omnibci_trigger-0.4.0-cp311-abi3-manylinux_2_28_aarch64.whl': (1261542, 'sha256:8da929e47614c2c4ecea1c43a4fa096d0ee625bf57388debcb144b6e1e03743b'),
    'omnibci_trigger-0.4.0-cp311-abi3-manylinux_2_28_x86_64.whl': (1334709, 'sha256:e48673b41042354b7286ae26d52b645ceeacf16dadbbee501cfaec1bd37ceb5f'),
    'omnibci_trigger-0.4.0-cp311-abi3-win_amd64.whl': (175454, 'sha256:28563974b412ca3341801d8cf9f037ed28980581b4c4a12a6427c0132cfd66af'),
    'omnibci_trigger-0.4.0-cp311-abi3-win_arm64.whl': (173118, 'sha256:3ab5ddeaea66d9a21e0b099af61fad5ac6c56e0a17771ae470cb2fbb09a109f2'),
}

def match_wheel(names,tags,package,version):
    prefix=f'{package}-{version}-'
    candidates={}
    for name in sorted(names):
        if not name.startswith(prefix) or not name.endswith('.whl'):continue
        parts=name[len(prefix):-4].split('-')
        if len(parts)!=3:continue
        for py in parts[0].split('.'):
            for abi in parts[1].split('.'):
                for plat in parts[2].split('.'):
                    candidates.setdefault(f'{py}-{abi}-{plat}',name)
    for tag in tags:
        if tag in candidates:return candidates[tag]
    raise ValueError(f'缺少匹配的 {package}=={version} wheel，请核对 Python、系统及进程架构 ({tags[0] if tags else "无兼容标签"})')

def sdk_packages(a,directory):
    tags=[s.strip() for s in command(PY,'-m','pip','debug','--verbose').splitlines()
          if re.fullmatch(r'\s*(?:cp|py)\d+\w*-\w+-[\w.]+\s*',s)]
    local=a.wheelhouse or (a.wheel.parent if a.wheel else None)
    names=[p.name for p in local.glob('*.whl')] if local else list(RELEASE)
    if a.wheel:
        if not a.wheel.is_file():raise ValueError('指定 wheel 不存在')
        cores=[a.wheel.name]
    else:cores=names
    versions={m[1] for n in cores if (m:=re.fullmatch(r'omnibci-(0\.[34]\.\d+)-.+\.whl',n))}
    if len(versions)!=1:raise ValueError('请选择唯一的 OmniBCI 核心版本，用 --wheel 指定 0.3.x 或 0.4.0 核心包')
    version=versions.pop()
    core=match_wheel(cores,tags,'omnibci',version)
    if version.startswith('0.3.'):
        if '-cp' not in core:raise ValueError('0.3.x 需要原生单包')
        if command(PY,'-I','-c',"import importlib.metadata as m;print(any((d.name or '').replace('_','-').lower() in ('omnibci-eeg8','omnibci-eeg32','omnibci-trigger') for d in m.distributions()))")=='True':
            raise ValueError('已有拆分驱动，为避免混装，请在独立项目环境安装 0.3.x')
        return [str((a.wheel or local/core).resolve())]
    if version!='0.4.0':raise ValueError('当前拆包安装仅支持官方 0.4.0')
    selected=[core]+[match_wheel(names,tags,'omnibci_'+k,version) for k in targets(a)]
    paths=[]
    for name in selected:
        if name not in RELEASE:raise ValueError('非官方发布文件 '+name)
        size,digest=RELEASE[name]
        if local:
            path=a.wheel if name==core and a.wheel else local/name
            if path.stat().st_size!=size or 'sha256:'+hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
                raise ValueError('官方 SHA256 校验失败 '+name)
        else:
            url=f'https://github.com/{REPO}/releases/download/v{version}/{name}'
            try:path=download(dict(name=name,size=size,digest=digest,browser_download_url=url),REPO,directory)
            except OSError as e:raise ValueError(f'下载 {name} 失败，请检查网络或使用 --wheelhouse 离线安装 ({e})') from e
        paths.append(str(path.resolve()))
    return paths

def install_dep(a,key):
    opts=['--disable-pip-version-check','--retries','1','--timeout','15','--only-binary=:all:']
    if a.wheelhouse:opts+=['--no-index','--find-links',str(a.wheelhouse.resolve())]
    with tempfile.TemporaryDirectory() as d:
        if key=='sdk':
            packages=sdk_packages(a,d)
        else:packages=['brainflow>=5.12,<6','pyserial>=3.5,<4','setuptools<81']
        command(PY,'-m','pip','install',*opts,*packages,timeout=360)
        command(PY,'-m','pip','check')

def gui_candidate(assets):
    arm=platform.machine()=='arm64'
    def valid(item):
        name=item['name'].lower()
        if not name.endswith('.zip') or not re.search('mac|osx|darwin',name):return False
        if 'universal' in name:return True
        return bool(re.search('arm64|aarch64|silicon',name)) if arm else not re.search('arm64|aarch64|silicon',name)
    for a in assets:
        if valid(a):return a
    raise ValueError('无兼容的 macOS ZIP。请从 https://openbci.com/downloads/ 获取 .app 后指定 --gui-app')

def gui_probe(path):
    if not path:raise ValueError('未发现 OpenBCI GUI')
    import plistlib
    with (path/'Contents/Info.plist').open('rb') as f:info=plistlib.load(f)
    binary=path/'Contents/MacOS'/info['CFBundleExecutable']
    if not binary.is_file() or not os.access(binary,os.X_OK):raise ValueError('GUI 可执行文件不可用')
    return str(path)+' '+str(info.get('CFBundleShortVersionString',''))

def install_gui(a):
    if sys.platform!='darwin':raise ValueError('GUI 自动安装当前仅支持 macOS')
    base=ROOT/'tools';base.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as d:
        if a.gui_app:src=a.gui_app.resolve()
        else:
            if a.wheelhouse:raise ValueError('离线安装 GUI 需要 --gui-app')
            path=download(gui_candidate(api_assets(GUI)),GUI,d)
            command('/usr/bin/ditto','-x','-k',path,d)
            apps=list(Path(d).rglob('*OpenBCI*.app'))
            if not apps:raise ValueError('未发现 OpenBCI 应用包，请使用 --gui-app')
            src=apps[0]
        if not src.name.endswith('.app') or 'openbci' not in src.name.lower():raise ValueError('请选择 OpenBCI GUI .app')
        gui_probe(src)
        dest=base/'OpenBCI_GUI.app'
        if dest.exists():raise ValueError('现有应用不自动覆盖')
        temp=Path(d)/'verified.app'
        command('/usr/bin/ditto',src,temp)
        command('/usr/sbin/spctl','--assess','--type','execute',temp)
        temp.rename(dest)

# Run inside the target interpreter. Discovery alone does not load native code.
SDK_CHECK = """
import importlib, importlib.metadata as meta, sys
def require(ok, reason):
    if not ok: raise RuntimeError(reason)

wanted=sys.argv[1:]
versions={}
for dist in meta.distributions():
    name=(dist.name or '').lower().replace('_','-')
    if name in ('omnibci','omnibci-eeg8','omnibci-eeg32','omnibci-trigger'):
        require(name not in versions,'重复安装 '+name+'，请使用干净的项目环境')
        versions[name]=dist.version
v=versions.get('omnibci')
require(v,'缺少 omnibci 核心包，目标 '+','.join(wanted))
legacy=v.startswith('0.3.')
for name,version in versions.items():
    if name!='omnibci':
        require(not legacy and version==v,f'SDK 混装 {name} {version}，核心 {v}，请使用同版本包')
import omnibci as sdk
require(sdk.__version__==v,'omnibci 导入版本与安装记录不一致')
require(callable(sdk.Board.discover) and callable(sdk.Board.connect),'Board API 不完整')
if legacy:
    require(not hasattr(sdk,'available_backends'),'旧版与拆包 SDK 混装')
    importlib.import_module('omnibci._native')
    if 'trigger' in wanted:require(hasattr(sdk,'TriggerController'),'旧版无独立触发器接口')
    if 'eeg32' in wanted:require(hasattr(sdk,'Stm32Config'),'旧版无 EEG32 接口')
else:
    require(v=='0.4.0','尚未验证 SDK '+v)
    import numpy
    require(numpy.lib.NumpyVersion(numpy.__version__)>='1.26.0','需要 NumPy >=1.26')
    available=sdk.available_backends()
    for k in ('eeg8','eeg32','trigger'):
        present='omnibci-'+k in versions
        require((k in available)==present and sdk.has_backend(k)==present,f'{k} 驱动与安装记录不符，请检查系统架构和安装完整性')
    for k in wanted:
        require(k in available,f'缺少 omnibci-{k}=={v}，请按需安装 --backend {k}')
        try: native=importlib.import_module('_omnibci_'+k)
        except Exception as e: raise RuntimeError(f'{k} 原生驱动加载失败，请检查系统架构及依赖 {e}') from e
        for field in ('__version__','SDK_VERSION','SDK_REVISION'):
            require(getattr(native,field,None)==getattr(sdk,field),f'{k} 与核心 {field} 不匹配，请重装同版驱动')
print(v,','.join(wanted),'原生驱动已加载，未验证硬件')
"""

def probe(k,backends=('eeg8',)):
    if k=='sdk' and PY.is_file():
        return command(PY,'-I','-c',SDK_CHECK,*backends,timeout=30)
    if k=='gui':return gui_probe(find_app())
    if not PY.is_file():raise ValueError('尚未创建项目环境')
    scripts={
      'python':'import platform,sys;sys.version_info>=(3,11) and sys.implementation.name=="cpython" or sys.exit("需要 CPython 3.11+");print(platform.python_version(),platform.machine())',
      'brainflow':'from serial.tools.list_ports import comports;from brainflow.board_shim import BoardShim;import importlib.metadata as m;assert BoardShim.get_sampling_rate(0)==250;print(m.version("brainflow"))'}
    return command(PY,'-c',scripts[k],timeout=20)

def check_component(a,k):
    detail=probe(k,targets(a))
    if k=='sdk' and a.wheel and not a.wheel.name.startswith('omnibci-'+detail.split()[0]+'-'):
        raise ValueError('已安装 SDK 与指定核心包版本不符')
    return detail

def execute(a,selected=None):
    if a.wheelhouse and not a.wheelhouse.is_dir():raise ValueError('离线包目录不存在')
    items={}
    for k in ('python','sdk','brainflow','gui'):
        if selected is not None and k not in selected:continue
        if a.only!='all' and k!=a.only and not(k=='python' and a.only!='gui'):continue
        try:
            try:
                if k=='sdk' and a.wheel and a.action=='setup':raise ValueError('指定 SDK 版本')
                detail=check_component(a,k)
            except Exception:
                if a.action not in ('setup','apply'):raise
                if k=='python':
                    if PY.exists():raise ValueError('项目 Python 版本不符，请检查 .eeg-env')
                    command(python_path(a.python,offline=bool(a.wheelhouse)),'-m','venv',ENV)
                elif k=='gui':install_gui(a)
                else:
                    if 'python' not in items:probe('python')
                    elif not items['python']['ok']:raise ValueError('需先修复项目 Python')
                    install_dep(a,k)
                detail=check_component(a,k)
            items[k]=dict(ok=True,detail=detail)
        except Exception as e:items[k]=dict(ok=False,detail=str(e).strip().splitlines()[-1] if str(e).strip() else type(e).__name__)
        if not a.json and selected is None:print('✓' if items[k]['ok'] else '×',k,items[k]['detail'],flush=True)
    return items

def run(a):
    if a.action in ('plan','apply'):
        import env_plan
        return env_plan.run(a)
    if a.need or a.approved_plan:raise ValueError('按需安装仅使用 plan 和 apply')
    items=execute(a)
    report=dict(ready=all(x['ok'] for x in items.values()),scope=a.only,backends=targets(a) if 'sdk' in items else [],checks=items,hardware_verified=False,gui_stream_verified=False)
    if a.json:print(json.dumps(report,ensure_ascii=False))
    if not report['ready']:raise SystemExit(2)
