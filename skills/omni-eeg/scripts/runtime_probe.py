"""Verify the pinned connector and the shared service, without a device grant."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

_LOCK = json.loads(Path(__file__).with_name("runtime-lock.json").read_bytes())
LINK_SHA256 = 'a010970be3908a852f5e46520878b40e9af890fb7cf8b4bc2bc7cddd6f43efdb'
API = '1.0'
METHODS = {
    'hello':'runtime.negotiate', 'health':'runtime.health',
    'list':'devices.list', 'connect':'devices.connect', 'status':'devices.status',
    'quality':'devices.quality', 'disconnect':'devices.release',
    'app':'sessions.open', 'library':'sessions.close', 'allow':'permissions.request',
    'event':'streams.next', 'revoke':'permissions.revoke', 'stop':'permissions.revoke',
    'confirm.mapping':'devices.confirmMapping', 'capabilities':'runtime.capabilities',
    'forget':'devices.forget',
    **{'scan.'+part:'devices.scan.'+part for part in ('start','status','results','cancel')}
}

class ApiError(RuntimeError):
    def __init__(self, error):
        self.code = error['code']
        self.retryable = error['retryable']
        # Never forward a remote message or its diagnostic details into a CLI log.
        super().__init__('共享服务拒绝了此次操作（'+self.code+'），请检查设备、版本和授权。')


def request(number,op,key='',*,confirmed=False):
    params = {'versions':[API]} if op=='hello' else {'key':key}
    if op=='allow':
        if confirmed is not True:
            raise ValueError('尚未确认本局控制权限')
        params.update(purpose='play',scopes=['control.read'],consent=True)
    return (json.dumps(dict(api=API,id=number,method=METHODS[op],params=params),
                       separators=(',',':'),allow_nan=False)+'\n').encode()


def _unique(items):
    if len(dict(items))!=len(items):
        raise ValueError('重复响应字段')
    return dict(items)


def _nonfinite(value):
    raise ValueError('接口数值无效')


def response(line,number):
    if not line or len(line)>65536:
        raise RuntimeError('设备服务已断开或响应过大')
    packet=json.loads(line,object_pairs_hook=_unique,parse_constant=_nonfinite)
    if (not isinstance(packet,dict) or packet.get('api')!=API or
            type(packet.get('id')) is not int or packet['id']!=number or
            set(packet) not in ({'api','id','result'},{'api','id','error'})):
        raise RuntimeError('设备服务接口版本或应答序号不符')
    if 'error' in packet:
        e=packet['error']
        if (not isinstance(e,dict) or not isinstance(e.get('code'),str)
                or not re.fullmatch('[A-Z][A-Z0-9_]{0,63}',e['code'])
                or type(e.get('retryable')) is not bool or not isinstance(e.get('message'),str)):
            raise RuntimeError('设备服务返回了不完整的错误信息')
        raise ApiError(e)
    result=packet['result']
    if number==1 and (type(result) is not dict or result.get('api_version')!=API):
        raise RuntimeError('请更新至支持共享接口的兼容组件')
    return result


_REQUEST=b''.join(request(i,op) for i,op in enumerate(('hello','status','event','health'),1))


def _on313():
    if os.name!='nt':return False
    index=Path(os.environ['LOCALAPPDATA'])/'OmniRuntime'/_LOCK['version']/'runtime.json'
    return index.is_file() and not index.is_symlink() and hashlib.sha256(index.read_bytes()).hexdigest()=='f13d1c6a83f5d5dff078883f70e5c441f086cdf0793d34ca74856b1f0e194172'

def _expected_link():
    return 'ba78b206247a912725b4c7f592e384338ded516496dc001d75b78dc5eaa58546' if _on313() else LINK_SHA256

def link_args(exe,root):
    """Execute only the sibling connector using a host verified by runtime_loader."""
    link=Path(__file__).resolve().with_name('runtime_link313.pyc' if _on313() else 'runtime_link.pyc')
    if (not re.fullmatch('[0-9a-f]{64}',_expected_link()) or link.is_symlink() or
            not link.is_file() or getattr(link.lstat(),'st_file_attributes',0)&0x400 or
            hashlib.sha256(link.read_bytes()).hexdigest()!=_expected_link()):
        raise RuntimeError("共享连接器缺失或校验未通过，请重新获取同一版本的 Skill。")
    return [str(exe),'-ISB','-X','pycache_prefix=/dev/null',str(link),str(root),'skill']


def link_env():
    if os.name=='nt':
        from python_host import _system_directory,windows_environment
        return windows_environment(_system_directory())
    env={k:v for k,v in os.environ.items() if k.upper() in (
        'HOME','USERPROFILE','LOCALAPPDATA','APPDATA','TEMP','TMP','TMPDIR','SYSTEMROOT')}
    env['PATH']='/usr/bin:/bin'
    return env


def health(value,pid,previous=None):
    if (not isinstance(value,dict) or value.get('protocol')!=_LOCK['protocol'] or
            value.get('version')!=_LOCK['version'] or value.get('link_sha256')!=_expected_link() or
            not re.fullmatch('[0-9a-f]{64}',_expected_link()) or
            not isinstance(value.get('session'),str) or not re.fullmatch('[0-9a-f]{32}',value['session']) or
            type(value.get('client_pid')) is not int or value['client_pid']!=pid or
            type(value.get('pid')) is not int or value['pid']<=0 or value['pid']==pid or
            not isinstance(value.get('instance'),str) or not re.fullmatch('[0-9a-f]{32}',value['instance']) or
            any(type(value.get(k)) is not int or value[k]<0 for k in ('devices','active_sources','consumers')) or
            previous is not None and any(previous[k]!=value[k] for k in ('pid','instance','client_pid','session'))):
        raise RuntimeError('共享服务身份或版本不匹配，已停止本次连接。')
    return {k:value[k] for k in ('version','protocol','pid','instance','client_pid','link_sha256','devices','active_sources','consumers','session')}


def _validate(output,pid):
    try:
        a,b,c,d=output.splitlines()
        first,status,last=response(a,1),response(b,2),response(d,4)
        try:response(c,3)
        except ApiError as exc:
            if exc.code!='NOT_AUTHORIZED':raise
        else:raise RuntimeError('探测会话意外获得控制权限')
        first=health(first,pid)
        last=health(last,pid,first)
        # Other consumers may connect or disconnect during this probe.
        if (first['devices']!=0 or last['devices']!=0 or
                status['connected'] is not False or status['ready'] is not False or
                status['device_id']!='' or not isinstance(status['history'],list) or
                status['channels']!=[]):
            raise RuntimeError('设备状态或权限异常，已停止检查。')
    except (ValueError,KeyError,TypeError,RecursionError):
        raise RuntimeError('设备组件返回的状态不完整，请重新检查安装。') from None
    return dict(last,permission='no-control',api_version=API)


def probe(path):
    root=Path(path).absolute()
    windows=sys.platform=='win32' and platform.machine().lower() in ('amd64','x86_64')
    if not windows and not (sys.platform=='darwin' and platform.machine()=='arm64'):
        raise RuntimeError('当前仅支持 Apple 芯片 Mac 和 Windows x64。')
    from runtime_loader import verify_host
    exe=verify_host()
    broker=root/'broker.pyc'
    if (root.is_symlink() or exe.parent.is_symlink() or exe.is_symlink() or
            broker.is_symlink() or not exe.is_file() or not broker.is_file()):
        raise RuntimeError('设备组件缺失或路径异常，请重新核验安装。')
    if not windows and not os.access(exe,os.X_OK):
        raise RuntimeError('设备组件无法执行，请检查系统许可。')
    try:
        with subprocess.Popen(link_args(exe,root),stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,cwd=root,env=link_env(),close_fds=True,
                              creationflags=subprocess.CREATE_NO_WINDOW if windows else 0) as child:
            try:
                output,_=child.communicate(_REQUEST,timeout=20)
            except BaseException:
                child.kill()
                child.wait()
                raise
            if child.returncode:
                raise RuntimeError('共享设备服务未就绪，请检查安装版本与系统许可，已有连接不会被抢占。')
            return _validate(output,child.pid)
    except subprocess.TimeoutExpired:
        raise RuntimeError('设备组件启动超时，请稍后重试。') from None
    except (OSError,KeyError):
        raise RuntimeError('无法检查设备组件，请检查系统许可与安装环境。') from None
