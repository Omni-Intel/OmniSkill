"""Session-local EEG to events. No hardware, network, model, identity or disk I/O."""
import math
import statistics
import time
from collections import deque
import eeg_input

POSTERIOR = dict(eeg_input.DEFAULT,mode='sites',regions=[dict(region='枕区',sites=['O1','O2'])],min_hz=250)
KINDS=('trigger','continuous','scan4')
TTL=450


def declaration(kind):
    if kind not in KINDS:
        raise ValueError('不支持的控制类型')
    return dict(schema='omni.control.v1',kind=kind,decoder='relative-alpha-v1',
                high=.72,low=.58,ttl_ms=TTL,permissions=['events'],calibration='session',
                evidence='untested',model=None,window_ms=1000,baseline_windows=20,
                metric='8–12 Hz / broadband AC',pause_on=['reject','unavailable','calibrating'],
                resume='fresh-window-and-release',score='source-separated-no-assist',
                output={'scan4':'selected-direction','trigger':'rising-edge','continuous':'value'}[kind])


class Gate:
    def __init__(self):
        self.armed=False
        self.holding=False

    def step(self,x):
        if x<.58:
            state='idle' if self.armed else 'release'
            self.armed=True
            self.holding=False
            return state
        if x>=.72 and self.armed:
            self.armed=False
            self.holding=True
            return 'trigger'
        return 'idle'


def measure(rows,hz):
    """One second of raw samples. Simple rejection heuristics, not impedance or intent."""
    if len(rows)!=hz:
        return None,'窗口不完整'
    ratios=[]
    for col in zip(*rows):
        if any(x is None or not math.isfinite(x) for x in col):
            return None,'缺失样本'
        if max(map(abs,col))>=180000:
            return None,'量程饱和，请检查参考和电极'
        mean=statistics.mean(col)
        xs=[x-mean for x in col]
        energy=sum(x*x for x in xs)
        if energy<hz*.01:
            return None,'平线，请检查电极'
        if energy>hz*500**2 or max(abs(a-b) for a,b in zip(xs,xs[1:]))>1000:
            return None,'波动过大，请检查佩戴'
        def power(freq):
            coeff=2*math.cos(2*math.pi*freq/hz)
            a=b=0.
            for x in xs:
                a,b=coeff*a-b+x,a
            return max(0.,2*(a*a+b*b-coeff*a*b)/(hz*energy))
        if max(power(50),power(60))>.45:
            return None,'工频干扰过强'
        if power(1)+power(2)>.65 or sum(power(k) for k in range(31,46))>.55:
            return None,'疑似动作或肌电干扰'
        ratios.append(sum(power(k) for k in range(8,13)))
    return statistics.mean(ratios),''


class Control:
    def __init__(self,spec=POSTERIOR):
        self.spec=eeg_input.validate(spec)
        self.key=None
        self.seq=0
        self.version=0
        self.last={}
        self.reset()

    def reset(self):
        self.gate=Gate()
        self.baseline=[]
        self.buffer=deque()
        self.tick=0
        self.version+=1

    def emit(self,frame,state,reason='',value=None):
        self.seq+=1
        now=time.monotonic()*1000
        end=frame.get('window_end_ms',now)
        self.last=dict(schema='omni.control.v1',source=frame['source'],session=frame['session_id'],
            epoch=frame['epoch'],generation=self.version,event_id=self.seq,state=state,reason=reason,
            signal_quality='unusable' if state=='unavailable' else 'uncertain' if state=='reject' else 'usable',
            value=value,confidence=None,model=None,armed=self.gate.armed,holding=self.gate.holding,progress=min(100,len(self.baseline)*5),
            window_end=end,emitted_at=now,expires_at=end+TTL,clock='host_monotonic_ms',
            positions=frame.get('positions',[]),hz=frame['hz'])
        return self.last

    def feed(self,frame):
        now=time.monotonic()*1000
        if frame.get('stale') or now-frame.get('window_end_ms',now)>TTL:
            if self.last.get('reason')!='数据已过期':
                self.reset()
            return self.emit(frame,'unavailable','数据已过期')
        if frame.get('unit','uV')!='uV' or frame.get('mode','raw')!='raw':
            self.reset()
            return self.emit(frame,'unavailable','输入单位或处理层不匹配')
        if not frame['rows']:
            if self.last.get('epoch')!=frame['epoch'] or self.last.get('session')!=frame['session_id']:
                self.reset()
                return self.emit(frame,'calibrating','等待新窗口')
            return self.last
        try:
            f=eeg_input.bind(self.spec,frame)
        except (KeyError,TypeError,ValueError) as exc:
            self.reset()
            return self.emit(frame,'unavailable',str(exc))
        key=(f['session_id'],f['epoch'],f['source'],f['hz'],tuple(f['names']),str(f.get('montage')))
        changed=key!=self.key or f.get('gap') or f['start']!=getattr(self,'cursor',0)
        self.key,self.cursor=key,f['cursor']
        if changed:
            self.reset()
            self.emit(f,'calibrating','等待新窗口')
        hz=f['hz']
        if not 100<=hz<=2000 or len(f['rows'])>hz:
            self.reset()
            return self.emit(f,'unavailable','采样率过高或积压，请等待新窗口')
        self.buffer.extend(f['rows'])
        self.tick+=len(f['rows'])
        while len(self.buffer)>hz:
            self.buffer.popleft()
        if any(abs(v)>=180000 for row in f['rows'] for v in row):
            self.reset()
            return self.emit(f,'unavailable','量程饱和，请检查参考和电极')
        if len(self.buffer)<hz or self.tick<hz//5:
            return self.last
        self.tick=0
        ratio,why=measure(self.buffer,hz)
        if why:
            self.reset()
            return self.emit(f,'reject' if '疑似' in why else 'unavailable',why)
        if len(self.baseline)<20:
            self.baseline.append(ratio)
            return self.emit(f,'calibrating','保持稳定，建立本次基线')
        x=.45+.34*(ratio-statistics.mean(self.baseline))/max(.025,statistics.pstdev(self.baseline))
        x=round(max(0.,min(1.,x)),4)
        return self.emit(f,self.gate.step(x),value=x)


class Stream:
    """Poll the newest window. Never replay a backlog of actions."""
    def __init__(self,spec=POSTERIOR):
        self.control=Control(spec)
        self.after=0
        self.epoch=''

    def read(self,sources):
        rt=sources.active()
        scope=rt.monitor
        with scope.lock:
            f=sources.samples(self.epoch,self.after)
            if f['session_id']!=rt.stream.session:
                raise PermissionError('采集已变化')
            if self.epoch!=f['epoch']:
                self.epoch=f['epoch']
                f.update(rows=f['rows'][-max(1,f['hz']//5):])
                f['start']=f['cursor']-len(f['rows'])
            self.after=f['cursor']
            if scope.at is not None:
                f['window_end_ms']=scope.at*1000
            if f.get('segments'):
                start=f['segments'][-1]['start']
                if start>=f['start']:
                    f['rows']=f['rows'][start-f['start']:]
                    f.update(start=start,gap=True)
        event=self.control.feed(f)
        return dict(event,remaining_ms=max(0,event.get('expires_at',0)-time.monotonic()*1000))
