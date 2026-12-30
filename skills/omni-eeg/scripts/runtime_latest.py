"""Fetch only a fresh, signed API 1 installation after an explicit user decision."""
import base64, hashlib, http.client, json, os, re, stat, subprocess, tempfile, time, urllib.parse, zipfile
from pathlib import Path

_latest_base='https://github.com/Omni-Intel/OmniRuntime/releases/'
_latest_errors={
    'NETWORK':'暂时无法从官方渠道下载，请检查网络后重试。',
    'INVALID':'最新组件的签名、文件或安装登记校验失败，已停止。',
    'EXPIRED':'发布信息已过期或系统时间异常，请校准时间后重试。',
    'INSTALL':'安装未完成，请检查系统许可、存储空间或正在使用的组件。',
    'CANCELLED':'已取消准备，未授权设备。',
    'UNSUPPORTED':'当前系统没有可用的受信组件。',
}

class LatestError(RuntimeError):
    def __init__(self,code):
        self.code=code
        super().__init__(code+' · '+_latest_errors[code])


def _latest_require(ok,code='INVALID'):
    if not ok:raise LatestError(code)


def _latest_tick(cancel):
    _latest_require(cancel is None or not cancel.is_set(),'CANCELLED')


def _latest_object(items):
    _latest_require(len(items)==len(dict(items)))
    return dict(items)


def _latest_parse(raw,platform,verify):
    try:
        envelope=json.loads(raw.decode('utf-8'),object_pairs_hook=_latest_object)
        _latest_require(type(envelope) is dict and set(envelope)=={'payload','signature'})
        data=base64.b64decode(envelope['payload'],validate=True)
        sig=base64.b64decode(envelope['signature'],validate=True)
        _latest_require(len(sig)==384 and verify(data,sig) is not False)
        doc=json.loads(data.decode('utf-8'),object_pairs_hook=_latest_object)
        _latest_require(type(doc) is dict and set(doc)==set(
            'schema api platform version issued expires size sha256 relay manifest'.split()))
        _latest_require(doc['api']=='1.0' and doc['schema']=='omni.runtime.latest/1'
            and doc['platform']==platform and re.fullmatch(r'[0-9]{1,8}(?:\.[0-9]{1,8}){3}',doc['version'])
            and all(type(doc[k]) is int for k in ('issued','expires','size'))
            and 1<=doc['size']<=268435456
            and all(re.fullmatch('[0-9a-f]{64}',doc[k]) for k in ('sha256','manifest','relay')))
        now=time.time()
        _latest_require(0<doc['expires']-doc['issued']<=604800 and
                        doc['issued']<=now+300 and doc['expires']>now,'EXPIRED')
        return doc
    except (ValueError,TypeError,RecursionError,subprocess.SubprocessError):
        raise LatestError('INVALID') from None


def _latest_target(url):
    _latest_require(url.isascii() and all(32<ord(c)<127 for c in url) and '\\' not in url and '#' not in url)
    try:p=urllib.parse.urlsplit(url)
    except ValueError:raise LatestError('INVALID') from None
    _latest_require(p.scheme=='https' and re.fullmatch(r'/[a-zA-Z0-9._/-]+',p.path)
                    and not any(x in ('','.','..') for x in p.path.split('/')[1:]))
    if p.netloc=='github.com':
        _latest_require(not p.query and p.path.startswith('/Omni-Intel/OmniRuntime/releases/'))
    else:
        _latest_require(p.netloc in ('release-assets.githubusercontent.com','objects.githubusercontent.com')
                        and p.path.startswith('/github-production-release-asset/'))
    return p.netloc,p.path+('?'+p.query if p.query else '')


def _latest_download(url,limit,cancel,notify,output=None):
    end=time.monotonic()+600
    filename=url.rsplit('/',1)[-1]
    for _ in range(4):
        _latest_tick(cancel)
        host,path=_latest_target(url)
        conn=http.client.HTTPSConnection(host,timeout=15)
        try:
            conn.request('GET',path,headers={'Accept-Encoding':'identity'})
            with conn.getresponse() as resp:
                if resp.status in (301,302,303,307,308):
                    url=resp.getheader('Location','')
                    _latest_require(url)
                    next_host,next_path=_latest_target(url)
                    if next_host=='github.com':
                        _latest_require(re.fullmatch('/Omni-Intel/OmniRuntime/releases/download/'
                            r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}/'+re.escape(filename),next_path))
                    continue
                _latest_require(resp.status==200,'NETWORK')
                length=resp.getheader('Content-Length')
                if length is not None:
                    _latest_require(re.fullmatch('[0-9]{1,10}',length) and int(length)<=limit
                                    and (output is None or int(length)==limit))
                total=0; progress=-1; digest=hashlib.sha256(); body=bytearray()
                while True:
                    _latest_tick(cancel)
                    _latest_require(time.monotonic()<end,'NETWORK')
                    chunk=resp.read(min(262144,limit-total+1))
                    if not chunk:break
                    total+=len(chunk)
                    _latest_require(total<=limit)
                    if output is None:body.extend(chunk)
                    else:
                        output.write(chunk)
                        digest.update(chunk)
                        if total*100//limit!=progress:
                            progress=total*100//limit
                            notify('正在下载设备组件 '+str(progress)+'%')
                if output is None:return bytes(body)
                _latest_require(total==limit)
                return digest.hexdigest()
        except (OSError,http.client.HTTPException):
            raise LatestError('NETWORK') from None
        finally:conn.close()
    raise LatestError('INVALID')


def _latest_run(package,platform,temp,cancel):
    folder=temp/'stage'
    folder.mkdir(mode=0o700)
    exe=package
    if platform=='mac-arm64':
        with zipfile.ZipFile(package) as z:
            entries=z.infolist()
            _latest_require(len(entries)==1 and entries[0].orig_filename=='runtime-install'
                and 0<entries[0].file_size<=536870912 and stat.S_ISREG(entries[0].external_attr>>16))
        env={'PATH':'/usr/bin:/bin','HOME':str(Path.home()),'CFFIXED_USER_HOME':str(Path.home())}
        subprocess.run(['/usr/bin/ditto','-x','-k',package,folder],check=True,timeout=120,
                       env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        exe=folder/'runtime-install'
        _latest_require(list(folder.iterdir())==[exe] and os.access(exe,os.X_OK))
    else:
        env={k:os.environ[k] for k in ('SystemRoot','WINDIR','LOCALAPPDATA','APPDATA','USERPROFILE','TEMP','TMP') if k in os.environ}
        env['PATH']=str(Path(env['SystemRoot'])/'System32')
    st=exe.lstat()
    _latest_require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and not getattr(st,'st_file_attributes',0)&1024)
    _latest_tick(cancel)
    with subprocess.Popen([str(exe)],cwd=temp,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
        try:
            end=time.monotonic()+600
            while proc.poll() is None:
                _latest_tick(cancel)
                _latest_require(time.monotonic()<end,'INSTALL')
                time.sleep(.1)
            _latest_require(proc.returncode==0,'INSTALL')
        except BaseException:
            if proc.poll() is None:proc.kill()
            raise


def install_latest(root,platform,verify,discover,guard,cancel=None,notify=None):
    """Call only after confirmation. guard() must reject active or conflicting owners."""
    _latest_require(platform in ('windows-x64','mac-arm64'),'UNSUPPORTED')
    notify=notify or (lambda message:None)
    _latest_tick(cancel)
    before=discover(root)
    guard()
    notify('正在核验最新兼容版本…')
    raw=_latest_download(_latest_base+'latest/download/omni-runtime-api1-'+platform+'.json',32768,cancel,notify)
    doc=_latest_parse(raw,platform,verify)
    version=doc['version']
    if before:
        _latest_require(tuple(map(int,version.split('.')))>=tuple(map(int,before['version'].split('.'))))
    name='OmniRuntime-'+version+'-'+platform+('.zip' if platform=='mac-arm64' else '.exe')
    try:
        with tempfile.TemporaryDirectory(prefix='omni-latest-') as tmp:
            temp=Path(tmp).resolve(strict=True)
            package=temp/name
            with package.open('xb') as out:
                actual=_latest_download(_latest_base+'download/v'+version+'/'+name,doc['size'],cancel,notify,out)
            _latest_require(actual==doc['sha256'] and package.stat().st_size==doc['size'])
            _latest_tick(cancel)
            _latest_require(discover(root)==before)
            guard()
            _latest_require(time.time()<doc['expires'],'EXPIRED')
            notify('正在安装并核验设备组件…')
            _latest_run(package,platform,temp,cancel)
            _latest_tick(cancel)
            record=discover(root)
            _latest_require(record and record['api']=='1.0' and all(record[k]==doc[k] for k in ('version','manifest','relay')))
            return record
    except (OSError,subprocess.SubprocessError,zipfile.BadZipFile):
        raise LatestError('INSTALL') from None
