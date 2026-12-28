"""Read EEG from an existing local Omni Runtime. No device or file fallback."""
import http.client
import json
import math
import re
import time
from urllib.parse import urlencode


def batches(address, token=None, stop=None, *, mode='raw', mains=50):
    """Yield validated batches. None means discard all buffered data and pause."""
    match = re.fullmatch(r'http://127\.0\.0\.1:([0-9]{1,5})/v1/eeg', address)
    if not match or not 1 <= int(match[1]) <= 65535:
        raise ValueError('请复制 Runtime 页面中的本机 HTTP GET 地址')
    if token is not None and not re.fullmatch(r'[a-zA-Z0-9_-]{32,128}',token):
        raise ValueError('旧版服务凭据格式错误')
    previous = None
    if mode not in ('raw','filtered','cleaned') or mains not in (50,60):
        raise ValueError('不支持的处理选项')
    options = {} if mode=='raw' else dict(mode=mode,mains=mains)
    params = options
    while stop is None or not stop.is_set():
        conn = http.client.HTTPConnection('127.0.0.1',int(match[1]),timeout=2)
        try:
            conn.request('GET','/v1/eeg?'+urlencode(params),headers={'Authorization':'Bearer '+token} if token else {})
            response = conn.getresponse()
            if response.status in (403,409):
                raise PermissionError('请检查采集状态和服务版本')
            if response.status != 200:
                raise ConnectionError('Runtime 暂不可用')
            data = json.loads(response.read(8388608))
        finally:
            conn.close()
        if data.get('schema')!='omni.eeg.v1' or data.get('unit')!='uV' or data.get('source') not in ('sdk','virtual','brainflow','replay'):
            raise ValueError('不支持的 Runtime 数据格式')
        if data.get('mode','raw')!=mode or (options and data['rows'] and
                (data.get('processing') or {}).get('mains_hz')!=mains):
            raise ValueError('Runtime 未提供所请求的处理模式')
        identity = (data['session_id'],data['source'],data['epoch'],data['hz'],data['names'])
        reset = data['gap'] or (previous is not None and
                (identity != previous or data['start'] != params['after']))
        params = {**options,'epoch':data['epoch'],'after':data['cursor']}
        previous = identity
        if reset or data['stale']:
            yield None
        rows = data['rows']
        if rows and not data['stale']:
            if (not data['names'] or data['hz']<=0 or data['start']+len(rows)!=data['cursor']
                    or any(len(row)!=len(data['names']) or not all((options and x is None) or math.isfinite(x) for x in row) for row in rows)):
                raise ValueError('样本数或通道数据异常')
            if not data.get('segments'):
                yield data
            else:
                for seg in data['segments']:
                    lo=max(data['start'],seg['start'])
                    hi=min(data['cursor'],seg['start']+seg['seconds']*data['hz'])
                    if lo==seg['start'] and lo:
                        yield None  # do not combine independent trials
                    extra = {}
                    if mode=='cleaned':
                        # Keep the conservative whole-response quality summary.
                        extra['flags']=data['flags'][lo-data['start']:hi-data['start']]
                    yield dict(data,**extra,start=lo,cursor=hi,segment=seg,segments=[seg],
                               rows=rows[lo-data['start']:hi-data['start']])
        time.sleep(.1)


def project_id(installation):
    from pathlib import Path
    path=Path(installation)/'app-id.txt'
    if path.is_symlink():
        raise ValueError('App ID 文件不可为链接')
    if not path.exists():
        return None
    value=path.read_text(encoding='ascii').strip()
    if len(value)>150 or not re.fullmatch(r'[a-z][a-z0-9]*(?:\.[a-z][a-z0-9]*){2,}',value):
        raise ValueError('无效的 App ID')
    return value


def _identity(name,installation):
    import hashlib
    import os
    import secrets
    from pathlib import Path
    root=Path.home()/'.quanyu-eeg'/'app-keys'
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    if root.is_symlink() or (os.name!='nt' and root.stat().st_uid!=os.getuid()):
        raise PermissionError('应用密钥目录不可用')
    if os.name!='nt':
        root.chmod(0o700)
    app_id=project_id(installation)
    # The public ID selects a local account key. Never ship this key with the app.
    binding='app-id:'+app_id if app_id else name+'\0'+str(Path(installation).resolve())
    key_id=hashlib.sha256(binding.encode()).hexdigest()
    path=root/(key_id+'.key')
    if not path.exists():
        try:
            fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd,'w') as f:
                f.write(secrets.token_urlsafe(32))
    if path.is_symlink():
        raise PermissionError('应用密钥不可为链接')
    token=path.read_text()
    if not re.fullmatch(r'[A-Za-z0-9_-]{43}',token):
        raise ValueError('应用密钥不可用')
    return hashlib.sha256(token.encode()).hexdigest()


def desktop_service():
    """Prefer a current desktop instance alongside a still-running legacy app."""
    from pathlib import Path
    base=Path.home()/'.quanyu-eeg'
    for folder in ('links-v2','links'):
        try:
            return json.loads((base/folder/'service.json').read_text())
        except FileNotFoundError:
            if folder=='links':
                raise


def _discover(name,ident,app_id=None,installation=None):
    import hmac
    import secrets
    from pathlib import Path
    service=desktop_service()
    port=int(service['port'])
    if not 0<port<=65535:
        raise ValueError('无效端口')
    address='http://127.0.0.1:%d/v1/eeg'%port
    if service.get('protocol')!='omni.local.v3':return address,'denied',None
    token=ident or secrets.token_urlsafe(32)
    state=request_access(service,name+((' · '+app_id) if app_id else ''),'raw',token)
    return address,state,token


def request_access(service,name,scope,token):
    conn=http.client.HTTPConnection('127.0.0.1',int(service['port']),timeout=2)
    try:
        conn.request('POST','/v1/link',json.dumps(dict(name=name,scope=scope)),
                     {'X-Discovery':service['discovery'],'Authorization':'Bearer '+token})
        response=conn.getresponse()
        if response.status!=200:raise PermissionError()
        return json.loads(response.read(2048))['status']
    finally:conn.close()


def app_identity(name,installation):
    name=re.sub(r'[^\w .()（）·-]', '_', name)[:60] or '本机应用'
    return name,_identity(name,installation)


def follow(name,installation,consume,notify,stop,*,mode='raw',mains=50):
    import secrets
    token=secrets.token_urlsafe(32)
    app_id=project_id(installation)
    last=None
    def report(status):
        nonlocal last
        if status!=last:
            if last=='live' and status!='live':
                consume(None)
            last=status
            notify(status,'')
    try:
        while not stop.is_set():
            try:
                address,status,credential=_discover(name,token,app_id,installation)
                if status!='allowed':
                    report(status)
                else:
                    try:
                        for frame in batches(address,credential,stop,mode=mode,mains=mains):
                            if stop.is_set():
                                break
                            report('live' if frame else 'waiting')
                            if frame is not None:
                                consume(frame)
                    except PermissionError:
                        report('waiting')
            except (OSError,http.client.HTTPException,ValueError,KeyError):
                report('offline')
            if last=='live':
                report('offline')
            stop.wait(.6)
    finally:
        consume(None)
