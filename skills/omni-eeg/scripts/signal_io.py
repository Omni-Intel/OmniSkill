"""EEG sessions. Samples are channel-major in memory, microvolts on disk."""
import cmath, csv, importlib, math, random, statistics, time
from pathlib import Path

DEVICES={'ganglion':(4,200),'cyton':(8,250),'daisy':(16,125),'omni-demo':(2,256)}
PRESETS={'raw':'保留原始信号','basic':'1–40 Hz + 50 Hz 陷波','clean':'1–35 Hz + 50 Hz 陷波 + 平均参考','us':'1–40 Hz + 60 Hz 陷波'}
def check(ok,msg):
    if not ok: raise ValueError(msg)

def sim(name,seconds,seed):
    n,hz=DEVICES[name]
    rng=random.Random(seed)
    phases=[rng.uniform(0,6.28) for _ in range(n)]
    rows=[]
    for i in range(seconds*hz):
        t=i/hz
        state=(int(t)//2+seed)%2
        contrast=(4,1,2)[int(t)//2%3]
        a,b=(10+contrast,10-contrast) if state else (10-contrast,10+contrast)
        vals=[]
        for k,p in enumerate(phases):
            wave=lambda f: math.sin(2*math.pi*t*f+p)
            vals.append((a+3*wave(.5))*wave(10)+b*wave(20)+7*wave(.2)+4*wave(50)+rng.gauss(0,3+n/5))
        rows.append([t,*vals,'alpha' if state else 'beta','切换' if i%(2*hz)==0 else ''])
    return session(name,'模拟',hz,['CH%d'%(i+1) for i in range(n)],rows)

def session(name,source,hz,channels,rows,extra=None):
    check(100<=hz<=4096 and 1<=len(channels)<=64,'需要 1–64 通道、100–4096 Hz')
    check(len(rows)>=2*hz,'至少需要连续 2 秒数据')
    check(len(set(channels))==len(channels),'通道名重复')
    for r in rows:
        check(len(r)==len(channels)+3 and all(math.isfinite(x) for x in r[:-2]),'数据列数错误或含非有限值')
    ts=[r[0]-rows[0][0] for r in rows]
    dt=[(b-a)*hz for a,b in zip(ts,ts[1:])]
    check(min(dt)>0,'时间戳必须递增')
    gaps=sum(max(0,round(t)-1) for t in dt)
    return dict(name=name,source=source,hz=hz,channels=channels,t=ts,gaps=gaps,
                data=[list(col) for col in list(zip(*rows))[1:-2]],labels=[r[-2] for r in rows],
                marks=[r[-1] for r in rows],extra=extra or {})

def read(path,rate=None):
    if Path(path).suffix.lower()=='.bdf':
        from workstation import read_bdf
        s=read_bdf(path)
        check(rate is None or rate==s['hz'],'不能覆盖工作站采样率')
        return s
    with open(path,encoding='utf-8-sig') as f:
        lines=[s for s in f if s.strip()]
    check(lines,'文件为空')
    for s in lines:
        if s.startswith('%Sample Rate'): rate=int(float(s.split('=')[1].split()[0]))
    reader=csv.reader(s for s in lines if not s.startswith('%'))
    head=[k.strip() for k in next(reader,[])]
    check(head,'找不到 CSV 表头')
    obci=[i for i,c in enumerate(head) if c.startswith('EXG Channel')]
    idx=obci or [i for i,c in enumerate(head) if c not in ('time','label','marker')]
    check(rate or 'time' in head,'请传入 --rate 采样率')
    rows=[]
    for j,row in enumerate(reader):
        check(len(row)==len(head),'第 %d 行长度不符'%(j+2))
        d=dict(zip(head,map(str.strip,row)))
        t=float(d['time']) if 'time' in d else j/rate
        mark=d.get('marker',d.get('Marker Channel',''))
        if obci and mark and float(mark)==0: mark=''
        rows.append([t,*[float(row[i]) for i in idx],d.get('label',''),mark])
    check(len(rows)>1,'数据不足')
    if not rate: rate=round(1/statistics.median(b[0]-a[0] for a,b in zip(rows,rows[1:])))
    return session(Path(path).name,'回放',rate,[head[i] for i in idx],rows)

def save(s,path):
    with open(path,'w',newline='') as f:
        out=csv.writer(f)
        out.writerow(['time',*s['channels'],'label','marker'])
        out.writerows(zip(s['t'],*s['data'],s['labels'],s['marks']))

def capture(name,seconds,port):
    print('○ 正在连接',name,flush=True)
    if name=='sdk':
        from omni_device import source
        with source(port,seconds) as (hz,channels,stream):
            return session('OmniBCI ESP32','SDK',hz,channels,[[t,*x,'',''] for t,x in stream])
    from brainflow.board_shim import BoardShim, BrainFlowInputParams
    board_id={'cyton':0,'daisy':2,'ganglion':1,'synthetic':-1}[name]
    params=BrainFlowInputParams()
    params.serial_port=port
    board=BoardShim(board_id,params)
    board.prepare_session()
    try:
        board.start_stream()
        try:
            for i in range(seconds):
                time.sleep(1)
                print(f'● 设备连接中  {i+1}/{seconds} s  ·  已缓存 {board.get_board_data_count()} 点',flush=True)
            time.sleep(.25)
        finally: board.stop_stream()
        data=board.get_board_data()
        hz=BoardShim.get_sampling_rate(board_id)
        idx=BoardShim.get_eeg_channels(board_id)
        return session(name,'BrainFlow 模拟' if board_id==-1 else 'BrainFlow',hz,
            ['CH%d'%(i+1) for i in range(len(idx))],
            [[j/hz,*map(float,data[idx,j]),'',''] for j in range(min(seconds*hz,data.shape[1]))])
    finally:
        board.release_session()
        print('○ 会话已关闭')

def biquad(xs,hz,f,kind,q=.707):
    w=2*math.pi*f/hz
    c=math.cos(w); a=math.sin(w)/(2*q)
    b={'low':((1-c)/2,1-c,(1-c)/2),'high':((1+c)/2,-1-c,(1+c)/2),'stop':(1,-2*c,1)}[kind]
    x1=x2=y1=y2=0
    ys=[]
    for x in xs:
        y=(b[0]*x+b[1]*x1+b[2]*x2+2*c*y1-(1-a)*y2)/(1+a)
        ys.append(y)
        x2,x1,y2,y1=x1,x,y1,y
    return ys

def process(s,p):
    if p=='raw': return dict(s,preset=p)
    hz=s['hz']; result=[]
    for xs in s['data']:
        notch=60 if p=='us' else 50
        y=biquad(xs,hz,1,'high')
        if notch<hz/2: y=biquad(y,hz,notch,'stop',25)
        result.append(biquad(y,hz,35 if p=='clean' else 40,'low'))
    if p=='clean':
        check(len(result)>1,'平均参考需要多个通道')
        avg=list(map(statistics.mean,zip(*result)))
        result=[[x-a for x,a in zip(xs,avg)] for xs in result]
    return dict(s,data=result,preset=p)

def fft(x):
    if len(x)==1: return x
    even,odd=fft(x[::2]),fft(x[1::2])
    z=[v*cmath.exp(-2j*math.pi*k/len(x)) for k,v in enumerate(odd)]
    return [a+b for a,b in zip(even,z)]+[a-b for a,b in zip(even,z)]

def features(s):
    hz=s['hz']; size=2*hz
    n=1<<(size-1).bit_length()
    win=[.5-.5*math.cos(2*math.pi*i/(size-1)) for i in range(size)]
    blocks=[]
    for i in range(0,len(s['t'])-size+1,size):
        spec=[0.]*46
        for ch in s['data']:
            z=fft([x*w for x,w in zip(ch[i:i+size],win)]+[0]*(n-size))
            for k,v in enumerate(z[:n//2]):
                f=round(k*hz/n)
                if 1<=f<=45: spec[f]+=abs(v)**2/(n*size*len(s['data']))
        total=sum(spec) or 1
        bands=[sum(spec[l:h])/total for l,h in [(1,4),(4,8),(8,13),(13,30),(30,46)]]
        labels=set(s['labels'][i:i+size])
        blocks.append(dict(t=s['t'][i],bands=bands,spectrum=spec,label=labels.pop() if len(labels)==1 else ''))
    return blocks
