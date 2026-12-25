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
            command(p,'-c','import sys,venv; assert sys.version_info >= (3,11) and sys.implementation.name=="cpython"')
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

def match_wheel(assets,tags):
    rank={tag:i for i,tag in enumerate(tags)}
    choices=[]
    for a in assets:
        name=a['name']
        if not name.startswith('omnibci-') or not name.endswith('.whl'):continue
        tag=name[:-4].rsplit('-',3)[1:]
        if len(tag)!=3:continue
        for plat in tag[2].split('.'):
            key='-'.join([*tag[:2],plat])
            if key in rank:choices.append((rank[key],a))
    if not choices:raise ValueError('未找到匹配 Python 和 CPU 的 OmniBCI wheel。可从官方 Releases 取包后加 --wheel')
    return min(choices,key=lambda v:v[0])[1]

def install_dep(a,key):
    opts=['--disable-pip-version-check','--retries','1','--timeout','15','--only-binary=:all:']
    if a.wheelhouse:opts+=['--no-index','--find-links',str(a.wheelhouse.resolve())]
    with tempfile.TemporaryDirectory() as d:
        if key=='sdk':
            tags=command(PY,'-m','pip','debug','--verbose').splitlines()
            tags=[s.strip() for s in tags if s.strip().startswith('cp')]
            if a.wheel:
                path=a.wheel.resolve()
                if not path.is_file():raise ValueError('指定 wheel 不存在')
                match_wheel([{'name':path.name}],tags)
            elif a.wheelhouse:
                path=a.wheelhouse/match_wheel([{'name':p.name} for p in a.wheelhouse.glob('omnibci-*.whl')],tags)['name']
            else:path=download(match_wheel(api_assets(REPO),tags),REPO,d)
            packages=[str(path)]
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

def probe(k):
    if k=='gui':return gui_probe(find_app())
    if not PY.is_file():raise ValueError('尚未创建项目环境')
    scripts={
      'python':'import platform,sys;assert sys.version_info>=(3,11);print(platform.python_version(),platform.machine())',
      'sdk':'from omnibci import Board;import importlib.metadata as m;assert callable(Board.discover) and callable(Board.connect);print(m.version("omnibci"))',
      'brainflow':'from serial.tools.list_ports import comports;from brainflow.board_shim import BoardShim;import importlib.metadata as m;assert BoardShim.get_sampling_rate(0)==250;print(m.version("brainflow"))'}
    return command(PY,'-c',scripts[k],timeout=20)

def execute(a,selected=None):
    if a.wheelhouse and not a.wheelhouse.is_dir():raise ValueError('离线包目录不存在')
    items={}
    for k in ('python','sdk','brainflow','gui'):
        if selected is not None and k not in selected:continue
        if a.only!='all' and k!=a.only and not(k=='python' and a.only!='gui'):continue
        try:
            try:
                if k=='sdk' and a.wheel and a.action=='setup':raise ValueError('指定 SDK 版本')
                detail=probe(k)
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
                detail=probe(k)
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
    report=dict(ready=all(x['ok'] for x in items.values()),scope=a.only,checks=items,hardware_verified=False,gui_stream_verified=False)
    if a.json:print(json.dumps(report,ensure_ascii=False))
    if not report['ready']:raise SystemExit(2)
