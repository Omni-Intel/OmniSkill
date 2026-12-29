"""Scoped consumer of the shared installation. No raw, socket, or persistent grant."""
import argparse,json,os,subprocess,sys,threading,queue,hashlib,time,math
from pathlib import Path
from runtime_loader import ensure,verify_host
from runtime_probe import ApiError,health,link_env,link_args,request,response
class ControlError(ValueError):
    """Only a fixed category may cross the preview boundary."""
    def __init__(self,code,message):
        self.code=code
        super().__init__(message)

def require(ok,msg,code=None):
    if not ok:
        if code:raise ControlError(code,msg)
        raise ValueError(msg)
def identity(path):
    import runtime_apps,recipe
    data=runtime_apps.read(path)
    recipe.verify(data)
    app=runtime_apps.check(data)
    digest=hashlib.sha256(data).hexdigest()
    require(app['digest']==digest and app['permissions']==['events'],'只支持已核验的控制事件')
    return '/'.join([app['id'],app['version'],digest])
class ControlStream:
    """Validate a single subscription before forwarding a minimal control event."""
    def __init__(self):
        self.binding=None
        self.last=-1

    def read(self,pipe,key):
        before=time.monotonic()
        event=pipe.send('event',key)
        if pipe.last_error:raise pipe.last_error
        require(isinstance(event,dict) and event.get('source')=='virtual' and
                event.get('schema')=='omni.control.v1' and event.get('positions')==['O1','O2']
                and type(event.get('hz')) is int and 250<=event['hz']<=2000
                and event.get('metric')=='relative-alpha-v1' and event.get('metric_version')=='1.0'
                and event.get('state') in ('idle','release','trigger','calibrating'),
                '信号格式或点位不匹配','CONTROL_INVALID')
        require(event.get('signal_quality')=='usable','信号质量不足','QUALITY_INSUFFICIENT')
        binding=tuple(event.get(k) for k in ('source','session','epoch','generation','hz','subscription'))
        require(all(isinstance(binding[i],str) and 0<len(binding[i])<=128 for i in (1,5))
                and (type(binding[2]) is int or isinstance(binding[2],str) and 0<len(binding[2])<=128)
                and type(binding[3]) is int
                and (self.binding is None or binding==self.binding),'设备已变化，请重新授权','BINDING_CHANGED')
        seq=event.get('event_id')
        ttl=event.get('remaining_ms')
        require(type(seq) is int and max(0,self.last)<=seq<2**53 and type(event.get('sequence')) is int
                and seq==event['sequence'],'事件乱序','SEQUENCE_INVALID')
        require(type(ttl) in (int,float) and 0<=ttl<=450,'事件时效无效','CONTROL_INVALID')
        require(1000*(time.monotonic()-before)<ttl,'事件过期','EVENT_STALE')
        v=event.get('value')
        calibrating=event['state']=='calibrating'
        require(event.get('abstain') is calibrating and
                (calibrating and v is None or not calibrating and
                 type(v) in (float,int) and math.isfinite(v) and 0<=v<=1),'控制值无效或已拒识','VALUE_REJECTED')
        self.binding,self.last=binding,seq
        # No subscription handles, arbitrary metadata, samples or device IDs.
        return {k:event[k] for k in ('schema','source','session','epoch','generation',
            'event_id','state','signal_quality','value','remaining_ms','positions','hz')}


class Pipe:
    def __init__(self,p):
        self.p=p;self.messages=queue.Queue(maxsize=2)
        self.serial=0
        self.last_error=None
        self.lock=threading.Lock()
        def reader():
            try:
                for line in iter(lambda:p.stdout.readline(65537),b''):
                    if len(line)>65536:break
                    self.messages.put_nowait(line)
            finally:
                try:self.messages.put_nowait(None)
                except queue.Full:pass
        threading.Thread(target=reader,daemon=True).start()
    def send(self,op,key='',*,confirmed=False):
        with self.lock:
            require(self.serial or op=='health','请先核验共享服务')
            number=self.serial+1
            wire=request(number,'hello' if number==1 else op,key,confirmed=confirmed)
            self.last_error=None
            self.serial=number
            try:
                self.p.stdin.write(wire)
                self.p.stdin.flush()
                line=self.messages.get(timeout=60 if op=='scan.start' else 15)
                value=response(line,number)
                if op=='health':
                    health(value,self.p.pid,getattr(self,'identity',None))
                    self.identity=value
                return value
            except ApiError as error:
                self.last_error=error
                if op=='event':return None
                raise
            except Exception as error:
                self.p.stdin.close()
                raise RuntimeError('共享服务连接中断，已停止本次读取。') from error

    def denied(self,app,codes):
        return (self.send('event',app) is None and self.last_error is not None
                and self.last_error.code in codes)


def session(p,source=None,app=None,confirmed=False,seconds=None):
    pipe=Pipe(p);call=pipe.send
    h=health(call('health'),p.pid)
    entry_ns=time.monotonic_ns()
    require(h['devices']==0,'当前会话已有设备，已停止本次操作')
    require(seconds is None or app and type(seconds) is int and 1<=seconds<=60,'预览时间须为 1 至 60 秒')
    def evidence():
        current=health(call('health'),p.pid,h)
        return dict(current,initial_sources=h['active_sources'],peak_sources=max(h['active_sources'],current['active_sources']))
    choices=call('list')
    require(choices==['virtual','virtual2','musmet'],'设备类型不符')
    if source is None:return dict(evidence(),sources=choices,connected=False,mode='device-adapters')
    require(source in choices,'请选择可用来源')
    status=call('connect',source)
    try:
        if source=='musmet':
            require(not app,'公开回放未确认后脑左右点位，不能用于这款游戏')
            return dict(evidence(),source=source,provenance=status.get('provenance'),channels=status.get('channels'),overall=status.get('overall'),ready=status.get('ready'))
        require(status and status['connected'] and status['virtual'] and status['ready'] and status['overall'] not in ('未知','较差','断开','检查中'),'信号未就绪，请重新选择设备')
        require(status['hz']>=250 and {'O1','O2'}<=set(status['sites']),'缺少后脑左右信号或采样不足')
        quality=call('quality')
        require(quality['connected'] and quality['provenance']=='virtual','设备已变化，请重新检查')
        report={k:status[k] for k in ('sites','hz','overall','channels','virtual')}
        report['source']=source
        if app:
            require(confirmed,'尚未允许本局控制事件')
            require(call('app',app) is True,'应用会话异常')
            try:
                require(pipe.denied(app,{'NOT_AUTHORIZED'}),'预览前已有意外授权')
                require(call('allow',app,confirmed=confirmed) is True,'本局授权未生效')
                start=time.monotonic()
                end=start+(seconds or 0)
                stream=ControlStream()
                accepted=0
                observations=[]
                count=0
                peak=h['active_sources']
                next_check=start
                while True:
                    event=stream.read(pipe,app)
                    accepted+=int(event['state']!='calibrating')
                    count+=1
                    now=time.monotonic()
                    if now>=next_check or now>=end:
                        info=evidence()
                        observations.append(dict(ns=time.monotonic_ns(),events=count,health=info))
                        peak=max(peak,info['active_sources'])
                        next_check=now+.5
                    if now>=end:break
                    time.sleep(min(.2,end-now))
                report.update(info)
                report.update(entry=h,entry_ns=entry_ns,observations=observations,app=app,event=True,events=count,accepted=accepted,last_state=event['state'],seconds=seconds or 0,
                              duration_ms=int((now-start)*1000),peak_sources=peak,
                              before_authorized=False,authorized=True)
            finally:
                try:require(call('revoke') is True and pipe.denied(app,{'REVOKED','NOT_AUTHORIZED'}),'当前授权未正常结束')
                finally:require(call('library') is True,'组件未返回设备管理')
            report.update(revoked=True,after_authorized=False)
        else:report.update(evidence())
        return report
    finally:call('disconnect')
def main(args):
    parser=argparse.ArgumentParser(prog='brain runtime',description='随机或公开回放，硬件由受信前台设备页授权。检查设备质量或验证一次控制事件，结束即撤权。')
    parser.add_argument('action',choices=['devices','quality','preview'])
    parser.add_argument('--source',choices=['virtual','virtual2','musmet'])
    parser.add_argument('--package',type=Path)
    parser.add_argument('--allow-once',action='store_true')
    parser.add_argument('--seconds',type=int,metavar='1..60',help='本次预览持续秒数，省略时只取一次事件')
    a=parser.parse_args(args)
    try:
        require((a.action=='devices')==(a.source is None),'请明确选择设备来源')
        if a.action=='preview':require(a.package and a.allow_once,'请先确认作品和本次控制权限')
        else:require(not a.package and not a.allow_once,'设备查询不申请应用权限')
        if a.seconds is not None:require(a.action=='preview' and 1<=a.seconds<=60,'仅预览可指定时长，须为 1 至 60 秒')
        app=identity(a.package) if a.package else None
        root,state=ensure()
        exe=verify_host()
        with subprocess.Popen(link_args(exe,root),cwd=root,env=link_env(),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,close_fds=True,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0) as p:
            try:report=session(p,a.source,app,a.allow_once,a.seconds)
            finally:
                try:p.stdin.close()
                except OSError:pass
                try:p.wait(timeout=5)
                except subprocess.TimeoutExpired:p.kill();p.wait()
            require(p.returncode==0,'设备组件异常退出')
        print(json.dumps(report,ensure_ascii=False))
    except (ValueError,RuntimeError,OSError,KeyError,subprocess.SubprocessError) as exc:parser.error(str(exc))
