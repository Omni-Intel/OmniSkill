"""Verify the pinned connector and the shared service, without starting a source."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

from runtime_loader import PROTOCOL

class Incompatible(RuntimeError):pass

API = '1.0'
METHODS = {
    'hello':'runtime.negotiate', 'health':'runtime.health',
    'list':'devices.list', 'shared.list':'devices.shared.list', 'connect':'devices.connect', 'status':'devices.status',
    'quality':'devices.quality', 'disconnect':'devices.release',
    'app':'sessions.open', 'library':'sessions.close', 'allow':'permissions.request',
    'event':'streams.next', 'revoke':'permissions.revoke', 'stop':'permissions.revoke',
    'confirm.mapping':'devices.confirmMapping', 'capabilities':'runtime.capabilities',
    'catalog':'metrics.list',
    **{'scan.'+part:'devices.scan.'+part for part in ('start','status','results','cancel')}
}

class ApiError(RuntimeError):
    def __init__(self, error):
        self.code = error['code']
        self.retryable = error['retryable']
        self.operation = ''
        self.message = error.get('message', '')
        super().__init__(self.code)

    def detail(self, operation=''):
        # Only the authenticated device bridge should display the service text.
        message = ' '.join(self.message.split())[:512]
        return ' · '.join(filter(None, (operation or self.operation, self.code, message)))


def request(number,op,key='',*,confirmed=False):
    params = {'versions':[API]} if op=='hello' else {} if op in ('shared.list','disconnect') and not key else {'key':key}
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
        if number<=2 and e['code']=='INCOMPATIBLE':raise Incompatible('INCOMPATIBLE · 共享接口需要更新。')
        raise ApiError(e)
    result=packet['result']
    if number==1 and (type(result) is not dict or result.get('api_version')!=API):
        raise RuntimeError('本机服务没有返回所需的 API 1.0，请检查当前组件。')
    return result


_REQUEST=b''.join((json.dumps(dict(api=API,id=i,method=method,
                   params={'versions':[API]} if i==1 else {}))+'\n').encode()
                   for i,method in enumerate(('runtime.negotiate','runtime.capabilities','runtime.health'),1))


def supports_picker(caps):
    policy = caps.get('source_sharing')
    control = caps.get('device_control')
    channels = caps.get('channels')
    return (caps.get('raw_eeg') is True
            and isinstance(policy,dict) and policy.get('policy')=='local-open/1'
            and policy.get('source_selection')=='user' and policy.get('attach_only') is True
            and policy.get('consumer_extends_capture') is False
            and policy.get('metrics_default') is True and policy.get('raw_default') is True
            and isinstance(channels,dict) and channels.get('permission')=='local'
            and channels.get('raw_by_default') is True and channels.get('requires_confirmed_mapping') is True
            and isinstance(control,dict) and control.get('user_action_required') is True
            and control.get('policy')=='runtime-owner/1'
            and control.get('owner_lifetime')=='runtime'
            and control.get('browser_action')=='loopback-navigation/1')


def picker_capabilities(caps):
    if (not isinstance(caps,dict) or caps.get('api_version')!=API
            or not isinstance(caps.get('methods'),list)
            or not all(isinstance(v,str) for v in caps['methods'])):
        raise RuntimeError('runtime.capabilities · INVALID_RESPONSE · 本机设备能力响应不完整。')
    if not supports_picker(caps):
        raise Incompatible('INCOMPATIBLE · 缺少本机直读或网页设备控制能力，请确认更新运行组件。')
    required = {'runtime.negotiate','runtime.health','runtime.capabilities',
                'devices.managed.list','devices.managed.select','devices.connect','devices.release',
                'devices.status','devices.quality','devices.confirmMapping','devices.disconnect',
                'devices.scan.start','devices.scan.cancel','devices.scan.results',
                'streams.subscribe','streams.next','streams.unsubscribe',
                'channels.subscribe','channels.next','channels.revoke'}
    missing = required.difference(caps['methods'])
    if missing:
        raise Incompatible('INCOMPATIBLE · 本机服务缺少接口 '+', '.join(sorted(missing))+'，请确认更新。')


def relay_identity(root):
    """Use only the authenticated installation relay."""
    from runtime_loader import discover, target
    base=target()[0]
    signed=discover(base)
    if not signed:raise RuntimeError('共享服务缺少受保护的安装记录')
    digest=signed['relay']
    link=base/'clients'/digest/'runtime_link.pyc'
    version=signed['version']
    if (Path(root)!=base/version or not re.fullmatch('[0-9a-f]{64}',digest)
            or link.is_symlink() or not link.is_file() or getattr(link.lstat(),'st_file_attributes',0)&0x400
            or hashlib.sha256(link.read_bytes()).hexdigest()!=digest):
        raise RuntimeError("共享连接器缺失或校验未通过，请重新核验设备组件。")
    return link,dict(version=version,link_sha256=digest)


def link_args(exe,root,*,role='skill'):
    if role not in ('skill','local-app'):
        raise ValueError('无效的本机连接角色')
    link,_=relay_identity(root)
    return [str(exe),'-ISB','-X','pycache_prefix=/dev/null',str(link),str(root),role]


def synthetic_capabilities(value,*operations):
    # Only the standalone synthetic adapter uses this restricted transport.
    required={METHODS[k] for k in ('hello','health','capabilities',*operations)}
    if (type(value) is not dict or value.get('api_version')!=API
            or type(value.get('methods')) is not list or not all(type(v) is str for v in value['methods'])
            or value.get('raw_eeg') is not False):
        raise RuntimeError('专项工具的共享接口响应无效，已停止本次连接。')
    if not required.issubset(value['methods']):
        raise Incompatible('INCOMPATIBLE · 专项工具缺少必要方法。')
    return value


def link_env():
    if os.name=='nt':
        from python_host import _system_directory,windows_environment
        return windows_environment(_system_directory())
    env={k:v for k,v in os.environ.items() if k.upper() in (
        'HOME','USERPROFILE','LOCALAPPDATA','APPDATA','TEMP','TMP','TMPDIR','SYSTEMROOT')}
    env['PATH']='/usr/bin:/bin'
    return env


def health(value,pid,previous=None,*,expected=None):
    trust=expected or previous
    if (not isinstance(value,dict) or value.get('protocol')!=PROTOCOL or
            not trust or value.get('version')!=trust['version'] or value.get('link_sha256')!=trust['link_sha256'] or
            not re.fullmatch('[0-9a-f]{64}',trust['link_sha256']) or
            not isinstance(value.get('session'),str) or not re.fullmatch('[0-9a-f]{32}',value['session']) or
            type(value.get('client_pid')) is not int or value['client_pid']!=pid or
            type(value.get('pid')) is not int or value['pid']<=0 or value['pid']==pid or
            not isinstance(value.get('instance'),str) or not re.fullmatch('[0-9a-f]{32}',value['instance']) or
            any(type(value.get(k)) is not int or value[k]<0 for k in ('devices','active_sources','consumers')) or
            previous is not None and any(previous[k]!=value[k] for k in ('pid','instance','client_pid','session'))):
        raise RuntimeError('共享服务身份或版本不匹配，已停止本次连接。')
    return {k:value[k] for k in ('version','protocol','pid','instance','client_pid','link_sha256','devices','active_sources','consumers','session')}


def _validate(output,pid,expected):
    try:
        a,caps,b=output.splitlines()
        first=health(response(a,1),pid,expected=expected)
        picker_capabilities(response(caps,2))
        last=health(response(b,3),pid,first)
        if first['devices']!=0 or last['devices']!=0:
            raise RuntimeError('检查连接意外绑定了设备，已停止。')
    except ApiError as exc:
        raise RuntimeError(exc.detail('检查本机运行组件')) from exc
    except (ValueError,KeyError,TypeError,RecursionError):
        raise RuntimeError('设备组件返回的状态不完整，请重新检查安装。') from None
    # The bootstrap receipt describes this check. It sent no device commands.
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
        args=link_args(exe,root,role='local-app')
        link,expected=relay_identity(root)
        if link!=Path(args[-3]):raise RuntimeError('共享连接器已变化，请重新核验')
        if not (root/'omni.pyc').is_file():
            raise Incompatible('INCOMPATIBLE · 当前运行组件未提供本机直读 SDK，请确认更新。')
        with subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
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
            return _validate(output,child.pid,expected)
    except subprocess.TimeoutExpired:
        raise RuntimeError('设备组件启动超时，请稍后重试。') from None
    except (OSError,KeyError):
        raise RuntimeError('无法检查设备组件，请检查系统许可与安装环境。') from None
