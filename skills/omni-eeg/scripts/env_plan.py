"""Resolve capabilities chosen by the agent. No user utterances are parsed here."""
import hashlib,json,shutil,sys
from pathlib import Path
import environment as env

NEEDS={'demo':(), 'replay':(), 'mock-cloud':(), 'omni':('python','sdk'),
       'board':('python','brainflow'), 'viewer':('gui',),
       'stream':('python','brainflow','gui')}
EXPLAIN={'python':'在项目 .eeg-env 建立独立 Python 环境',
         'sdk':'OmniBCI SDK 及所需原生驱动',
         'brainflow':'BrainFlow 和配套依赖，用于板卡采集或实时转发',
         'gui':'OpenBCI GUI，用于查看脑电信号，安装在项目 tools 目录'}

def configure(p):
    p.add_argument('--need',action='append',choices=list(NEEDS))
    p.add_argument('--approved-plan',help='仅在用户同意本次计划后，由编程助手传回计划编号')

def plan(a):
    if not a.need:raise ValueError('请指定 --need 对应的任务能力')
    if a.only!='all':raise ValueError('按需计划不使用 --only')
    if a.wheelhouse and not a.wheelhouse.is_dir():raise ValueError('离线包目录不存在')
    needs=sorted(set(a.need))
    required=set(k for n in needs for k in NEEDS[n])
    checks={'core':dict(ok=sys.version_info>=(3,9),detail=sys.version.split()[0])}
    missing=[];blocked=[]
    if not checks['core']['ok']:blocked.append('基础 CLI 需要 Python 3.9+')
    for k in EXPLAIN:
        if k not in required:continue
        try:checks[k]=dict(ok=True,detail=env.check_component(a,k))
        except Exception as e:
            checks[k]=dict(ok=False,detail=(str(e).splitlines() or ['未就绪'])[-1])
            missing.append(k)
    backends=env.targets(a) if 'sdk' in required else []
    sources={'sdk':'本机安装包' if a.wheel or a.wheelhouse else '官方 GitHub Releases',
             'brainflow':'离线包目录' if a.wheelhouse else 'Python 软件源',
             'gui':'本机应用包' if a.gui_app else '官方 GitHub Releases','python':'已有解释器'}
    interpreter=None
    if 'python' in missing:
        if env.PY.exists():blocked.append('已有项目解释器异常，需排查，不自动替换')
        else:
            try:interpreter=str(env.python_path(a.python,offline=True))
            except ValueError:
                if not a.wheelhouse and not a.python and shutil.which('uv'):
                    sources['python']='通过 uv 下载 Python 3.12 到用户环境，再创建项目环境'
                else:blocked.append('缺少可用的 CPython 3.11+，无法创建硬件环境')
    if 'gui' in missing and sys.platform!='darwin':blocked.append('当前只支持在 macOS 自动部署 GUI')
    if 'gui' in missing and a.wheelhouse and not a.gui_app:blocked.append('离线 GUI 需要本地应用包')
    if 'sdk' in missing and a.wheel and not a.wheel.is_file():blocked.append('SDK 安装包路径不存在')
    if 'gui' in missing and a.gui_app and not a.gui_app.is_dir():blocked.append('GUI 应用包路径不存在')
    actions=[{'component':k,'purpose':EXPLAIN[k]+(' '+','.join(backends) if k=='sdk' else ''),'source':sources[k]} for k in missing]
    net=any(sources[k] in ('官方 GitHub Releases','Python 软件源') or k=='python' and interpreter is None or k=='sdk' and not a.wheelhouse for k in missing)
    paths={key:str(getattr(a,key).resolve()) for key in ('python','wheel','wheelhouse','gui_app') if getattr(a,key)}
    payload=[str(env.ROOT),needs,backends,actions,paths,interpreter,net]
    token=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()[:24]
    return dict(workspace=str(env.ROOT),needs=needs,backends=backends,checks=checks,actions=actions,blocked=blocked,network=net,
                status='blocked' if blocked else 'awaiting_consent' if actions else 'ready',
                plan_id=token if actions and not blocked else None,hardware_verified=False)

def run(a):
    result=plan(a)
    if a.action=='plan' or result['status']=='ready':
        print(json.dumps(result,ensure_ascii=False));return
    if result['blocked'] or not a.approved_plan or result['plan_id']!=a.approved_plan:
        print(json.dumps(dict(result,executed=False,error='未获当前计划确认或依赖已变化，未安装'),ensure_ascii=False))
        raise SystemExit(3)
    keys=[x['component'] for x in result['actions']]
    execution=env.execute(a,keys)
    verified=plan(a)
    print(json.dumps(dict(verified,execution=execution,executed=True),ensure_ascii=False))
    if verified['status']!='ready':raise SystemExit(2)
