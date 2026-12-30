"""Scoped consumer of the shared installation. No raw, socket, or persistent grant."""
import argparse,json,re,os,subprocess,sys,threading,queue,time,math
from pathlib import Path
from runtime_loader import ensure,verify_host
from runtime_probe import ApiError,health,link_env,link_args,request,response,relay_identity,capabilities
class ControlError(ValueError):
    """Only a fixed category may cross the preview boundary."""
    def __init__(self,code,message):
        self.code=code
        super().__init__(message)

def require(ok,msg,code=None):
    if not ok:
        if code:raise ControlError(code,msg)
        raise ValueError(msg)

def control_input():
    from runtime_control import POSTERIOR
    return dict(kind='sites',names=[s for group in POSTERIOR['regions'] for s in group['sites']],
                minHz=POSTERIOR['min_hz'],mode='control')


def package_input(path):
    """Read only verified immutable package declarations, never local project code."""
    if path is None:return None
    import app_v3, v3_project
    require(path.suffix=='.omniapp' and not path.is_symlink() and path.is_file(),'请提供已打包的作品')
    if v3_project.is_v3(path):
        require(path.stat().st_size<=app_v3.DEFAULTS['max_bytes'],'作品超出预算')
        digest=app_v3.sha256(path)
        doc=app_v3.verify(path)
        require(app_v3.sha256(path)==digest,'作品已变化，请重新核对')
        spec=doc['input']
        require(not spec or len(spec['names'])<=64,'作品输入超过本机可核对的 64 个通道，请在匹配宿主中检查')
        return dict(digest=digest,title=doc['name'],mode='v3',**(spec or dict(names=[],kind='none',minHz=0)))
    raise ValueError('请提供已核验的 v3 原包。')


def position(value):
    if type(value) is str and re.fullmatch('[A-Za-z][A-Za-z0-9]{0,11}',value):
        if value.upper() not in ('UNKNOWN','NA','NONE','GND','REF','REFERENCE','UNSPECIFIED','NULL'):return value
    return ''


def pairs(rows):
    return [(r['name'],r['site'].upper()) for r in rows]


def valid_layout(rows):
    return (0<len(rows)<=64 and all(r['name'] and r['site'] for r in rows)
            and len({r['name'].casefold() for r in rows})==len({r['site'].upper() for r in rows})==len(rows))


def sources(call,*,control=False,listing=False):
    """Only listed synthetic profiles or the separately verified public recording."""
    needs=['list']
    if not listing or control:needs.extend(('connect','status','quality','disconnect'))
    if control:needs.extend(('app','library','allow','revoke','event'))
    caps=capabilities(call('capabilities'),*needs)
    choices=call('list')
    require(type(choices) is list and choices and all(type(n) is str and
            re.fullmatch(r'virtual2?|sim-[a-z0-9][a-z0-9-]{0,23}|musmet',n) for n in choices)
            and len(set(choices))==len(choices),'设备类型不符')
    require(type(caps.get('profiles')) is list,
            '无法核对设备声明')
    out={}
    for source in choices:
        if source=='musmet':
            out[source]=dict(id=source,label='MUSMET 公开回放',hz=0,channels=[])
            continue
        profiles=[p for p in caps['profiles'] if type(p) is dict and p.get('category')=='synthetic' and p.get('device_id')==source]
        if not profiles and source in ('virtual','virtual2'):
            # Legacy registries do not associate a layout with either choice.
            out[source]=dict(id=source,label='随机模拟 '+('A' if source=='virtual' else 'B'),hz=0,channels=[])
            continue
        require(len(profiles)==1,'模拟来源没有唯一设备声明')
        p=profiles[0]
        count=p.get('channels');hz=p.get('hz');label=p.get('model');sites=p.get('sites')
        require(type(count) is int and 1<=count<=64 and type(hz) is int and hz>0 and type(sites) is dict
                and len(sites)==count and type(label) is str and 0<len(label.strip())<=80 and label.isprintable(),
                '设备通道、名称或速率无效')
        rows=[dict(name='CH'+str(i),site=position(sites.get('CH'+str(i)))) for i in range(1,count+1)]
        require(valid_layout(rows),'模拟设备映射无效')
        out[source]=dict(id=source,label='虚拟 · '+label,hz=hz,channels=rows,
                         reference='设备参考' if p.get('reference')=='device' else '待核实')
    return out


def match_rows(rows,hz,demand):
    requested=(demand or {}).get('names',[])
    by_channel=(demand or {}).get('kind')=='channels'
    keys=[r['name'] if by_channel else r['site'].upper() for r in rows]
    for row,key in zip(rows,keys):row['required']=key in requested
    missing=[s for s in requested if s not in keys]
    notes=[]
    if missing:notes.append('缺少'+('通道 ' if by_channel else '点位 ')+'、'.join(missing))
    if requested and hz:
        if hz<demand['minHz']:notes.append('采样率还差 '+str(demand['minHz']-hz)+' Hz')
        if demand['mode']=='v2' and hz>1000:notes.append('超过本版通道接口的 1000 Hz 上限')
        if demand['mode']=='v3' and hz*demand['batchMs']%1000:notes.append('每批样本数不是整数')
        if demand.get('reference','device')!='device':notes.append('无法核实作品要求的参考方式')
    return notes


def options(catalog,demand):
    result=[]
    for ident,p in catalog.items():
        rows=[dict(row,quality='待连接',valid=False) for row in p['channels']]
        notes=match_rows(rows,p['hz'],demand) if rows else ['点位和质量待连接核实']
        if ident=='musmet':notes=['公开回放仅供查看质量']
        result.append(dict(p,channels=rows,reason=' · '.join(notes) or '标称布局，连接后核对实际质量'))
    return result


def inspect_source(call,status,catalog,demand,expected=None):
    ident=status['device_id']
    require(ident in ('',*catalog) and (expected is None or expected==ident),'设备已变化，请重新选择')
    selected=catalog.get(ident,{})
    connected=status.get('connected') is True
    active=status.get('provenance') if connected else None
    raw=status.get('channels',[])
    hz=status.get('hz',0)
    require(type(raw) is list and len(raw)<=64 and all(type(r) is dict for r in raw) and type(hz) is int and hz>=0,'无效设备状态')
    if connected:
        require(ident and active==('replay' if ident=='musmet' else 'virtual') and
                (active=='replay' or status.get('virtual') is True),'来源不匹配')
        quality=call('quality')
        def order(entries):
            return [(r.get('name'),r.get('site')) for r in entries]
        require(type(quality) is dict and type(quality.get('channels')) is list
                and all(type(r) is dict for r in quality['channels']) and quality.get('connected') is True and quality['provenance']==active
                and type(quality.get('hz')) is int and quality['hz']==hz and quality.get('epoch')==status.get('epoch')
                and order(raw)==order(quality['channels']),'质量检查期间设备、采样率或点位已变化')
        raw=quality['channels']
    else:quality={}
    rows=[]
    for row in raw:
        name=row.get('name')
        require(type(name) is str and 0<len(name)<=64 and name.isprintable() and name.strip()==name,'无效通道名称')
        value=row.get('quality')
        if value not in ('良好','一般','较差','断开','检查中','未知'):value='未知'
        if not connected:value='断开'
        valid=value in ('良好','一般') and row.get('valid') is True
        if not valid and value in ('良好','一般'):value='无效'
        rows.append(dict(name=name,site=position(row.get('site')),quality=value,valid=valid))
    overall=quality.get('overall','未知')
    if overall not in ('良好','一般','较差','断开','检查中','未知'):overall='未知'
    declared=selected.get('channels')
    confirmed=(connected and active=='virtual' and status.get('mapping_confirmed') is True
               and (type(status.get('epoch')) is int or type(status.get('epoch')) is str and status.get('epoch'))
               and valid_layout(rows) and (not declared or (pairs(rows)==pairs(declared) and hz==selected['hz'])))
    confirmed=bool(confirmed)
    notes=match_rows(rows,hz,demand)
    if not connected:notes=['未连接或信号中断']
    elif active=='replay':notes=['回放点位未核实，仅查看质量']
    elif not confirmed:
        if not valid_layout(rows):notes.insert(0,'通道或点位未配置、重复，暂时无法使用')
        elif status.get('mapping_confirmed') is not True:notes.insert(0,'点位未确认，暂时无法使用')
        else:notes.insert(0,'实际布局或速率与设备声明不符，请重新选择')
    elif not hz or any(not r['valid'] for r in rows if r['required'] or not demand):
        notes.append('请检查信号质量或等待校准')
    elif demand and demand['mode']=='control' and (status.get('ready') is not True or
            hz>2000 or overall not in ('良好','一般')):notes.append('等待控制信号就绪')
    native=demand and demand['mode'] in ('v2','v3')
    if native:notes.append('仅核对输入，请到对应 Wave 宿主确认能否运行')
    ready=bool(confirmed and not notes)
    result=dict(selected=ident or None,active=active,ready=ready,connected=connected,overall=overall,
                reference=selected.get('reference','待核实'),
                hz=hz,label=selected.get('label',''),channels=rows,sites=[r['site'] for r in rows if r['site']],
                mapping_confirmed=confirmed,reason=' · '.join(notes))
    binding=(ident,hz,status.get('epoch'),tuple(pairs(rows))) if confirmed else None
    return result,binding


class ControlStream:
    """Validate a single subscription before forwarding a minimal control event."""
    def __init__(self,expected=None):
        self.expected=expected
        self.spec=control_input()
        self.binding=None
        self.last=-1

    def read(self,pipe,key):
        before=time.monotonic()
        event=pipe.send('event',key)
        if pipe.last_error:raise pipe.last_error
        require(isinstance(event,dict) and event.get('source')=='virtual' and
                event.get('schema')=='omni.control.v1' and event.get('positions')==self.spec['names']
                and type(event.get('hz')) is int and self.spec['minHz']<=event['hz']<=2000
                and event.get('metric')=='relative-alpha-v1' and event.get('metric_version')=='1.0'
                and event.get('state') in ('idle','release','trigger','calibrating'),
                '信号格式或点位不匹配','CONTROL_INVALID')
        require(self.expected is None or (event['hz'],event.get('epoch'))==self.expected[1:3],
                '设备已变化，请重新连接设备','BINDING_CHANGED')
        require(event.get('signal_quality')=='usable','信号质量不足','QUALITY_INSUFFICIENT')
        binding=tuple(event.get(k) for k in ('source','session','epoch','generation','hz','subscription'))
        require(all(isinstance(binding[i],str) and 0<len(binding[i])<=128 for i in (1,5))
                and (type(binding[2]) is int or isinstance(binding[2],str) and 0<len(binding[2])<=128)
                and type(binding[3]) is int
                and (self.binding is None or binding==self.binding),'设备已变化，请重新连接设备','BINDING_CHANGED')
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
        link,self.expected=relay_identity(Path(p.args[-2]))
        require(link==Path(p.args[-3]) and p.args[-1]=='skill','共享连接器已变化，请重新核验')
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
                    value=health(value,self.p.pid,getattr(self,'identity',None),expected=self.expected)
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
    h=call('health')
    entry_ns=time.monotonic_ns()
    require(h['devices']==0,'当前会话已有设备，已停止本次操作')
    require(seconds is None or app and type(seconds) is int and 1<=seconds<=60,'预览时间须为 1 至 60 秒')
    def evidence():
        current=call('health')
        return dict(current,initial_sources=h['active_sources'],peak_sources=max(h['active_sources'],current['active_sources']))
    catalog=sources(call,control=bool(app),listing=source is None)
    if source is None:
        return dict(evidence(),sources=list(catalog),profiles=options(catalog,None),connected=False,mode='device-adapters')
    require(source in catalog,'请选择可用来源')
    require(source!='musmet' or not app,'公开回放仅支持质量检查')
    demand=control_input() if app else None
    call('connect',source)
    try:
        report,binding=inspect_source(call,call('status'),catalog,demand,source)
        report.update(source=source,provenance=report['active'],virtual=report['active']=='virtual')
        if app:
            require(confirmed,'尚未允许本局控制事件')
            require(report['ready'] and binding,report['reason'] or '输入不符合要求')
            require(call('app',app) is True,'应用会话异常')
            try:
                require(pipe.denied(app,{'NOT_AUTHORIZED'}),'预览前已有意外授权')
                require(call('allow',app,confirmed=confirmed) is True,'本局授权未生效')
                start=time.monotonic()
                end=start+(seconds or 0)
                check,actual=inspect_source(call,call('status'),catalog,demand,source)
                require(check['ready'] and actual==binding,'授权期间来源发生变化')
                stream=ControlStream(binding)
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
    parser=argparse.ArgumentParser(prog='brain runtime',description='随机或公开回放，请在 Skill 的 HTML 设备页连接硬件。检查设备质量，结束即释放。')
    parser.add_argument('action',choices=['devices','quality'])
    parser.add_argument('--source',help='请使用本次 devices 返回的模拟或公开回放 ID')
    a=parser.parse_args(args)
    try:
        require((a.action=='devices')==(a.source is None),'请明确选择设备来源')
        root,state=ensure()
        exe=verify_host()
        with subprocess.Popen(link_args(exe,root),cwd=root,env=link_env(),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,close_fds=True,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0) as p:
            try:report=session(p,a.source)
            finally:
                try:p.stdin.close()
                except OSError:pass
                try:p.wait(timeout=5)
                except subprocess.TimeoutExpired:p.kill();p.wait()
            require(p.returncode==0,'设备组件异常退出')
        print(json.dumps(report,ensure_ascii=False))
    except (ValueError,RuntimeError,OSError,KeyError,subprocess.SubprocessError) as exc:parser.error(str(exc))
