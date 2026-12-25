"""Personal crossover experiments. No network, no raw signal persistence."""
import argparse,datetime as dt
import fcntl
import tempfile
from pathlib import Path
import json
import os
import secrets
import statistics
import sys
import threading
import time
from contextlib import contextmanager

import brain_reference as ref
import brain_journal as journal
import signal_io

CREATE='create_personal_experiment'
START='start_experiment_round'
RATE='record_experiment_feedback'
REPORT='compare_conditions'
LEARN='train_personal_model'
UNDO='undo_experiment_round'
DELETE='delete_personal_experiment'
SUB='subscribe_brain_event'
READ='read_brain_events'
STOP='unsubscribe_brain_event'
TOOLS={
    CREATE:'创建本机等时交叉实验。先约定相同难度和完成量单位。学习默认关闭。',
    START:'本人准备好后开始下一轮，自动监听信号异常与结束。用 read_brain_events 检查进度。',
    RATE:'仅记录本人对指定轮次的顺手评分 1–5 和达标完成量。开启学习后逐轮更新。',
    REPORT:'查看计划、配对差异及模型验证情况。不是因果或健康判断。',
    LEARN:'获本人许可后启用个人评分模型，用已有轮次拟合并持续更新。关闭即清除模型。',
    UNDO:'撤回指定的最后一轮并按剩余记录重建模型。',
    DELETE:'删除指定的本机实验及其模型，无法还原。',
    SUB:'订阅有时限的本机脑电事件。rest_check=true 时最多发一次休息询问，不能诊断疲劳。支持 Events 的宿主订阅 brain.rest.check，兼容宿主轮询 read_brain_events。',
    READ:'领取本进程的事件，读完移出队列。无需重新采集。',
    STOP:'停止本进程的订阅或未完成的采集，不删除已完成的记录。'
}
TEXT=dict(type='string',minLength=1,maxLength=32,pattern=r'^[^\x00-\x1f\x7f]+$')
ID=dict(type='string',pattern='^[a-f0-9]{12}$')
DURATION=dict(type='integer',enum=[6,20,60])
ROUND=dict(type='integer',minimum=1,maximum=40)
FIELDS={CREATE:dict(a=TEXT,b=TEXT,unit=TEXT,seconds=DURATION),
        START:dict(id=ID), REPORT:dict(id=ID), DELETE:dict(id=ID),
        RATE:dict(id=ID,round=ROUND,rating=dict(type='integer',minimum=1,maximum=5),
                  count=dict(type='integer',minimum=0,maximum=10000)),
        UNDO:dict(id=ID,round=ROUND), LEARN:dict(id=ID,enabled=dict(type='boolean')),
        SUB:dict(seconds=DURATION)}
journal.FIELDS.update(FIELDS)
journal.OPTIONAL[SUB]=dict(rest_check=dict(type='boolean',description='本人希望被提醒时启用。模拟 tired 用真实时钟，真机只根据持续频段变化询问。'))

def require(ok,message):
    if not ok:
        raise ValueError(message)


def fresh(s):
    return not s.revoked and s.generation==ref.generation() and not s.generation.startswith('pause:')


def confirm(s,text):
    require(not s.port or s.consent(text+' 仅本次。结果可能由助手发往云端。'),'未授权，已停止。')
    require(fresh(s),'已暂停或授权变更，请重新确认。')


@contextmanager
def storage(s,key):
    name='lab-'+s.mode+'-'+key+'.json'
    if not getattr(s,'project',False):
        with journal.locked(s.mode):
            yield ref.root()/name
        return
    require(not s.port,'项目内保存仅限模拟。')
    folder=Path.cwd()/'.quanyu-lab-demo'
    folder.mkdir(exist_ok=True,mode=0o700)
    require(not folder.is_symlink() and not (folder/name).is_symlink(),'请使用自己的项目文件夹。')
    fd=os.open(folder/'lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        yield folder/name


def store(path,p):
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as f:
        json.dump(p,f,ensure_ascii=False)
    os.replace(f.name,path)


@contextmanager
def edit(s,key,write=False):
    with storage(s,key) as path:
        require(fresh(s),'已停止访问。')
        require(path.is_file(),'找不到这个实验。确认来源和实验编号，不要自动新建。')
        plan=json.loads(path.read_text())
        require(plan['endpoint']==ref.signature(s.port),'设备端点已变化，请用同一设备继续。')
        yield plan
        if write:
            require(fresh(s),'已停止保存。')
            store(path,plan)


def study_days(p):
    days={}
    for row in p['rows']:
        date=dt.date.fromtimestamp(row['measured'])
        days.setdefault(date,[]).append(row)
    valid=[pair for pair in days.values() if len(pair)==2 and {r['side'] for r in pair}=={'A','B'}]
    return valid,len(days.get(dt.date.today(),[]))

def condition(p):
    if p.get('study'):
        valid,today=study_days(p)
        if today==1:return 'B' if p['rows'][-1]['side']=='A' else 'A'
        return p['order'][(2*len(valid))%4]
    i=len(p['rows'])
    return p['order'][i%4]


def inputs(row):
    return [1,1 if row['side']=='A' else -1,row.get('alpha',0),row.get('beta',0)]


def forecast(model,row):
    return round(max(1,min(5,3+sum(a*b for a,b in zip(model['weights'],inputs(row))))),3)


def learn(rows):
    # Online recursive least squares with an identity prior. Predict BEFORE observing y.
    w=[0.0]*4
    cov=[[float(i==j) for i in range(4)] for j in range(4)]
    errors=[]
    baseline=[]
    for i,row in enumerate(rows):
        x=inputs(row)
        y=row['rating']-3
        pred=sum(a*b for a,b in zip(w,x))
        if i>=4:
            errors.append(abs(y-max(-2,min(2,pred))))
            baseline.append(abs(row['rating']-statistics.mean(r['rating'] for r in rows[:i])))
        z=[sum(a*b for a,b in zip(line,x)) for line in cov]
        denom=1+sum(a*b for a,b in zip(x,z))
        w=[a+b*(y-pred)/denom for a,b in zip(w,z)]
        cov=[[v-z[j]*z[k]/denom for k,v in enumerate(line)] for j,line in enumerate(cov)]
    return dict(version=len(rows),weights=w,tests=len(errors),
                mae=round(statistics.mean(errors),3) if errors else None,
                mean_baseline_mae=round(statistics.mean(baseline),3) if errors else None)


def report(p):
    rows=p['rows']
    pairs=[dict((r['side'],r) for r in rows[i:i+2]) for i in range(0,len(rows)-1,2)]
    if p.get('study'):pairs=[{r['side']:r for r in pair} for pair in study_days(p)[0]]
    info=dict(id=p['id'],A=p['A'],B=p['B'],unit=p['unit'],seconds=p['seconds'],
              completed=len(rows),pairs=len(pairs),pending=bool(p['pending']),
              next_round=len(rows)+1 if len(rows)<40 else None,
              next_condition=p[condition(p)] if len(rows)<40 else None,
              model={k:v for k,v in p['model'].items() if k!='weights'} if p['model'] else None,
              note='只比较等时、同难度、完成的配对。样本有限，不能推断因果或效率。')
    if pairs:
        for field in ('rating','count'):
            diff=[pair['A'][field]-pair['B'][field] for pair in pairs]
            info[field]=dict(A=round(statistics.mean(i['A'][field] for i in pairs),2),
                             B=round(statistics.mean(i['B'][field] for i in pairs),2),
                             A_minus_B=round(statistics.mean(diff),2),
                             A_wins=sum(x>0 for x in diff),ties=diff.count(0))
    return info


def windows(s,seconds,index):
    if not s.port:
        for n in range(seconds//2):
            block=signal_io.sim('omni-demo',2,9+index*7+n)
            if s.event=='poor':
                block['data'][0]=[0]*len(block['t'])
            yield block
        return
    from omni_device import source
    with source(s.port,seconds) as (hz,channels,stream):
        rows=[]
        for t,x in stream:
            rows.append([t,*x,'',''])
            if len(rows)==hz*2:
                yield signal_io.session('lab','sdk',hz,channels,rows)
                rows=[]


class Watch:
    def __init__(self,s,seconds,key=None,index=0,rest_check=False):
        self.rest_check=rest_check
        self.alerted=False
        self.deadline=0
        self.s,self.seconds,self.key,self.index=s,seconds,key,index
        self.generation=s.generation
        self.cancel=threading.Event()
        self.lock=threading.Lock()
        self.events=[]
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def active(self):
        return not self.cancel.is_set() and self.generation==ref.generation() and fresh(self.s)

    def emit(self,kind,**data):
        with self.lock:
            if kind in ('poor_signal','disconnected','discarded'):
                self.events=[e for e in self.events if e['event']!='rest_check']
            self.events.append(dict(event=kind,at=int(time.time()),**data))

        if getattr(self.s,"publish",None) and self.active():
            self.s.publish(kind)

    def read(self):
        with self.lock:
            events,self.events=self.events,[]
            if time.monotonic()>=self.deadline:
                events=[e for e in events if e['event']!='rest_check']
            return dict(running=self.thread.is_alive(),events=events)

    def remind(self,elapsed):
        if not self.rest_check or self.alerted or not self.active():
            return
        self.alerted=True
        self.deadline=time.monotonic()+5
        demo=not self.s.port
        self.emit('rest_check',elapsed_seconds=elapsed,expires_at_unix=int(time.time()+5),
                  reason='demo_tired' if demo else 'sustained_alpha_change',
                  hint=('模拟测试 · 要不要停一下，歇一会儿？这不是你的实测结果。' if demo else
                        '这几秒的信号有变化。你感觉累了吗？要不要歇一会儿？'))

    def run(self):
        try:
            self.collect()
        except Exception:
            if self.active():
                self.emit('disconnected',hint='未取得连续数据。检查设备占用、供电和 SDK，重新做本轮。')

    def collect(self):
        if self.s.mode=='manual':
            self.emit('timer',hint='开始画。计时结束会提示停笔。')
            end=time.monotonic()+self.seconds
            while time.monotonic()<end:
                if not self.active() or self.cancel.wait(max(0,min(.2,end-time.monotonic()))):
                    return
            with edit(self.s,self.key,True) as p:
                if not self.active() or len(p['rows'])!=self.index or p['pending']:
                    self.emit('discarded',hint='实验已变化，本轮未保存。')
                    return
                p['pending']=dict(side=condition(p),measured=int(time.time()))
            self.emit('round_ready',round=self.index+1,hint='停笔。请给顺手程度打分，再数一下达标数量。')
            return
        values=[]
        streak=0
        if not self.active():
            return
        started=time.monotonic()
        stream=windows(self.s,self.seconds,self.index)
        try:
            for block in stream:
                if self.rest_check and not self.s.port:
                    due=started+2*(len(values)+1)
                    if self.cancel.wait(max(0,due-time.monotonic())):
                        return
                if not self.active():
                    return
                if ref.suspect(block) or block['gaps']:
                    self.emit('poor_signal',hint='本轮不计入。检查接触和佩戴后重试同一条件。')
                    return
                bands=signal_io.features(block)[0]['bands']
                values.append(bands[2:4])
                if len(values)==1:
                    self.emit('signal_ready')
                else:
                    delta=bands[2]-values[0][0]
                    streak=(max(streak,0)+1 if delta>=.1 else
                            min(streak,0)-1 if delta<=-.1 else 0)
                    if abs(streak)==2:
                        self.emit('alpha_change',direction='up' if streak>0 else 'down',
                                  hint='连续两窗与首窗相差至少 10 个百分点，仅描述信号。')
                        if self.s.port:
                            self.remind(len(values)*2)
                if not self.s.port and self.s.event=='tired' and len(values)==3:
                    self.remind(6)
        finally:
            stream.close()
        if not self.active():
            return
        require(len(values)==self.seconds//2,'数据不完整')
        if self.key:
            with edit(self.s,self.key,True) as p:
                if not self.active() or len(p['rows'])!=self.index or p['pending']:
                    self.emit('discarded',hint='实验已变化，本轮未保存。')
                    return
                if p['hz'] and p['hz']!=block['hz']:
                    self.emit('discarded',hint='采样率变化，本轮未保存。')
                    return
                p['hz']=block['hz']
                a,b=map(statistics.mean,zip(*values))
                p['revision']=p.get('revision',0)+1
                p['pending']=dict(side=condition(p),alpha=a,beta=b,measured=int(time.time()))
            self.emit('round_ready',round=self.index+1,hint='请报顺手程度 1–5 分，以及达到相同标准的完成量。')
        else:
            self.emit('finished')


def stop(s):
    job=getattr(s,'watch',None)
    if job:
        job.cancel.set()
        job.thread.join(timeout=.2)
        if not job.thread.is_alive():
            s.watch=None


def run(s,name,args):
    out=dict(source=s.mode,demo=s.mode=='demo',simulation_only=s.mode=='demo')
    job=getattr(s,'watch',None)
    busy=job and job.thread.is_alive()
    if name==STOP:
        stop(s)
        return dict(out,stopping=bool(getattr(s,'watch',None)))
    if name==READ:
        return dict(out,**(job.read() if job and not job.cancel.is_set() else dict(running=False,events=[])))
    if name==CREATE:
        require(args['a'].strip()!=args['b'].strip() and all(args[k].strip() for k in ['a','b','unit']),
                '请给出两个不同条件和完成量单位。')
        confirm(s,'在本机新建个人实验，保存条件与单位，默认不训练。')
        key=secrets.token_hex(6)
        p=dict(id=key,A=args['a'],B=args['b'],unit=args['unit'],seconds=args['seconds'],
               order=secrets.choice(['ABBA','BAAB']),rows=[],pending=None,model=None,
               endpoint=ref.signature(s.port),hz=None)
        with storage(s,key) as path:
            store(path,p)
        return dict(out,**report(p))
    key=args.get('id')
    if name in (START,SUB):
        require(s.mode!='manual' or name!=SUB,'手动模式没有脑电事件，请直接开始实验。')
        require(not busy,'已有订阅进行中，请先结束。')
        if key:
            with edit(s,key) as p:
                require(not p['pending'],'上一轮尚未评分，请先打分或撤回。')
                if p.get('study'):
                    valid,today=study_days(p)
                    require(today<2 and len(valid)<7,'今天已完成，先看进度。')
                n=len(p['rows'])
                require(n<40,'已满 40 轮，请查看报告或新建实验。')
                seconds=p['seconds']
                label='本轮「'+p[condition(p)]+'」，保存频段摘要到本机，不保存波形。'
        else:
            seconds=args['seconds']
            n=0
            label='只保留本次事件队列，不保存波形。'
        rest=args.get('rest_check',False)
        if rest:
            label+='连续频段变化时最多询问一次是否休息，不代表识别出疲劳。'
        confirm(s,f'允许连接全域八导 {seconds} 秒并订阅质量和频段变化？'+label)
        s.watch=Watch(s,seconds,key,n,rest_check=rest)
        if rest:
            return dict(out,seconds=seconds,rest_check=True,message="休息询问已启用。已订阅 Events 时等待推送，否则每 0.5 秒读取一次事件。")
        if s.mode=='manual':
            return dict(out,seconds=seconds,message=f'手动实验 · 计时 {seconds} 秒。')
        return dict(out,seconds=seconds,message='已启动。模拟会加速完成。' if not s.port else '请保持本轮条件直到结束。')
    require(not busy or name==REPORT,'请先等待本轮结束或取消。')
    if name==REPORT:
        confirm(s,'读取本次实验的条件、完成量、自评对比和模型误差？')
    if name==LEARN:
        confirm(s,'在此实验内用已有及之后每轮摘要和自评持续训练本地评分模型？' if args['enabled'] else '停止学习并清除本次实验的模型，保留记录？')
    if name==DELETE:
        confirm(s,'删除实验 '+key+' 的所有本地记录及模型？无法撤销。')
        with storage(s,key) as path:
            require(path.is_file() and json.loads(path.read_text())['endpoint']==ref.signature(s.port),'未找到这个实验或设备不匹配。')
            path.unlink()
        return dict(out,deleted=True)
    if name==RATE:
        confirm(s,f"本机记录第 {args['round']} 轮的 {args['rating']} 分、完成量 {args['count']}。若已开启学习则更新模型。")
    if name==UNDO:
        confirm(s,f"撤回第 {args['round']} 轮并回退已启用的模型？")
    with edit(s,key,name!=REPORT) as p:
        rows=p['rows']
        prediction=None
        if name in (LEARN,RATE,UNDO):p['revision']=p.get('revision',0)+1
        if name==LEARN:
            if p.get('study') and args['enabled']:require(len(study_days(p)[0])>=7,'先完成七个对比日。')
            if not args['enabled']:
                p.pop('deployment',None)
            p['model']=learn(rows) if args['enabled'] else None
        if name==UNDO:
            require(args['round']==len(rows)+int(bool(p['pending'])) and (rows or p['pending']),'请核对最后轮次。')
            if p['pending']:
                p['pending']=None
            else:
                rows.pop()
                p.pop("deployment",None)
        if name==RATE:
            require(p['pending'] and args['round']==len(rows)+1,'没有对应待评分轮次，请先核对进度。')
            if p['model'] and len(rows)>=4:
                prediction=forecast(p['model'],p['pending'])
            rows.append(dict(p['pending'],rating=args['rating'],count=args['count']))
            p['pending']=None
        if p['model'] and name in (RATE,UNDO):
            p['model']=learn(rows)
        result=dict(out,**report(p))
        if prediction is not None:
            result.update(predicted_before_update=prediction,actual_rating=args['rating'])
        return result


def show(data):
    if data.get('error'):
        raise ValueError(data['error'])
    if 'completed' not in data:
        print(json.dumps(data,ensure_ascii=False))
        return
    label={'demo':'模拟演练','manual':'手动实验（无脑电）','sdk':'真机实验'}[data['source']]
    print(f"{label} · 编号 {data['id']} · 已记录 {data['completed']} 轮，完整对照 {data['pairs']} 组")
    if data['pairs']:
        for side in ('A','B'):
            print(f"{data[side]}  平均顺手 {data['rating'][side]} / 5，平均完成 {data['count'][side]} {data['unit']}")
        print(data['note'])
    if 'predicted_before_update' in data:
        print('本轮评分已提交。更新前预测',data['predicted_before_update'],'分，实际',data['actual_rating'],'分。')
    m=data['model']
    if not m:
        print('学习已关闭，不保留模型权重。')
    if m:
        print('个人评分模型已开启，已学',m['version'],'轮。')
        if m['tests']:
            print(f"先预测再核对 {m['tests']} 次，平均相差 {m['mae']} 分。直接猜历史平均分相差 {m['mean_baseline_mae']} 分。误差越小越好。")
            print('这次模型没有比历史均分更准。' if m['mae']>=m['mean_baseline_mae'] else '这次模型误差较小，仍需新实验验证。')
        else:
            print('前 4 轮用于起步，第 5 轮开始核对预测。')
    if data['next_round']:
        if data['pending']:
            print('等你评分。请给顺手程度 1–5 分，报出达标完成量。')
        else:
            print(f"如继续，第 {data['next_round']} 轮请准备「{data['next_condition']}」，持续 {data['seconds']} 秒，保持相同难度。")


def wait(s,call):
    while True:
        data=call(READ,{})
        for e in data['events']:
            print('·',e.get('hint') or {'finished':'订阅结束。','signal_ready':'第一段信号通过初筛。'}.get(e['event'],e['event']),flush=True)
            if e['event'] in ('disconnected','poor_signal','discarded'):
                raise ValueError('未完成，请排查后重试。')
        if not data['running']:
            return
        time.sleep(.05 if not s.port else .3)


def guide_manual(a,call,s):
    def ask(prompt):
        ans=input(prompt+'  ').strip()
        if ans.lower()=='q':
            raise KeyboardInterrupt()
        return ans
    def number(prompt,lo,hi):
        while True:
            ans=ask(prompt)
            if ans.isascii() and ans.isdigit() and len(ans)<=5 and lo<=int(ans)<=hi:
                return int(ans)
            print(f'请填 {lo} 到 {hi} 之间的整数，输入 q 可先停下。')
    print('纸笔实验 · 只用计时和自评，不连接设备。随时输入 q 停止，计时中按 Ctrl+C。')
    if a.resume:
        key=a.resume
        state=call(REPORT,dict(id=key))
    else:
        print('准备纸、笔和一段音乐。每轮画同样大小的五角星，五个角都清楚且闭合才算一个。')
        if ask('在本机保存条件、时间、评分和达标数吗？输入 y 开始，其他键退出。').lower()!='y':
            return
        state=call(CREATE,dict(a='听音乐',b='安静',unit='个达标五角星',seconds=a.seconds))
        key=state['id']
        if ask('要用环境和你的评分在本地学习吗？输入 y 开启，回车跳过。').lower()=='y':
            state=call(LEARN,dict(id=key,enabled=True))
    print('下次可以告诉助手「继续纸笔实验 '+key+'」。')
    show(state)
    while state['next_round']:
        n=state['next_round']
        if not state['pending']:
            ask(f"请先准备好「{state['next_condition']}」。回车开始 {state['seconds']} 秒，输入 q 结束。")
            call(START,dict(id=key))
            wait(s,call)
        rating=number('顺手程度？1 很吃力、3 一般、5 很顺。',1,5)
        count=number('达标几个？',0,10000)
        state=call(RATE,dict(id=key,round=n,rating=rating,count=count))
        show(state)
        if n%4==0 and ask('已完成两种顺序。继续下一组吗？输入 y 继续，回车结束。').lower()!='y':
            return
        print('请先休息和上一轮一样长的时间。')


def main(argv):
    from brain_agent import Session
    parser=argparse.ArgumentParser(prog='brain lab',description='个人实验助手。先用 brain lab demo 演练。')
    parser.add_argument('--project',action='store_true',help='仅模拟用，保存在当前项目 .quanyu-lab-demo')
    src=parser.add_mutually_exclusive_group()
    src.add_argument('--port')
    src.add_argument('--demo',action='store_true')
    src.add_argument('--manual',action='store_true',help='不用设备，在本机计时并手动评分')
    commands=parser.add_subparsers(dest='cmd',required=True)
    commands.add_parser('demo',help='离线跑完八轮，使用示例评分和模拟信号')
    guide=commands.add_parser('guide',help='纸笔实测，逐轮带你做')
    guide.add_argument('--seconds',type=int,choices=[6,20,60],default=20)
    guide.add_argument('--resume')
    watch=commands.add_parser('watch',help='单独订阅事件')
    watch.add_argument('--seconds',type=int,choices=[6,20,60],default=6)
    new=commands.add_parser('new',help='创建实验，学习默认关闭')
    for k,v in [('a','听音乐'),('b','安静'),('unit','个达标图形')]:
        new.add_argument('--'+k,default=v)
    new.add_argument('--seconds',type=int,choices=[6,20,60],default=20)
    for op,helptext in [('start','采一轮并监听事件'),('score','记录评分和完成量'),('report','查看进度和结果'),
                        ('learn','开启或关闭学习'),('undo','撤回最后一轮'),('delete','删除实验及模型')]:
        cmd=commands.add_parser(op,help=helptext)
        cmd.add_argument('id')
        if op in ('score','undo'):
            cmd.add_argument('round',type=int)
        if op=='score':
            cmd.add_argument('rating',type=int)
            cmd.add_argument('count',type=int)
        if op=='learn':
            cmd.add_argument('setting',choices=['on','off'])
    a=parser.parse_args(argv)
    if a.cmd!='demo' and not (a.port or a.demo or a.manual):
        parser.error('请选择 lab --manual、lab --demo 或 lab --port 已核实端点，再指定操作。')
    if (a.port or a.manual) and a.cmd=='demo':
        parser.error('演练不连接真机。')
    if a.project and (a.port or a.manual):
        parser.error('项目模式仅用于模拟。')
    if a.cmd=='guide' and not a.manual:
        parser.error('纸笔实验请使用 lab --manual guide')
    s=Session(a.port)
    if a.manual:
        s.mode='manual'
    s.project=a.project
    def call(name,args):
        data=s.call(name,args)
        require(not data.get('error'),data.get('error','操作失败'))
        return data
    try:
        if a.cmd=='guide':
            guide_manual(a,call,s)
            return
        if a.cmd=='demo':
            print('模拟演练 · 不连接设备，不播放音乐。以下评分和完成量均为示例，不能代表你。')
            result=call(CREATE,dict(a='听音乐',b='安静',unit='个达标图形',seconds=6))
            key=result['id']
            show(call(LEARN,dict(id=key,enabled=True)))
            for n in range(1,9):
                print('第',n,'轮 ·',result['next_condition'])
                call(START,dict(id=key))
                wait(s,call)
                score,count=[(4,5),(3,5),(3,4),(4,5),(2,5),(4,6),(4,5),(3,4)][n-1]
                print('示例自评',score,'分，完成',count,'个。')
                result=call(RATE,dict(id=key,round=n,rating=score,count=count))
            show(result)
            print('模拟完成。只验证流程，不能判断你适合哪种环境。')
            return
        args={k:v for k,v in vars(a).items() if k not in ('cmd','demo','port','setting','project','manual')}
        if a.cmd=='learn':
            args['enabled']=a.setting=='on'
        name=dict(new=CREATE,start=START,watch=SUB,score=RATE,report=REPORT,learn=LEARN,undo=UNDO,delete=DELETE)[a.cmd]
        res=call(name,args)
        if name in (SUB,START):
            print(res['message'],flush=True)
            wait(s,call)
        else:
            show(res)
    except OSError:
        sys.exit('无法保存，请检查项目目录权限。模拟可在可写项目下用 lab --project demo，不要修改 HOME。')
    except (ValueError,KeyboardInterrupt,EOFError) as e:
        sys.exit(str(e) or '已停止。')
    finally:
        stop(s)
