"""Virtual workbench. Local SQLite per OS account, only band summaries."""
import argparse,contextlib,datetime as dt,json,os,secrets,sqlite3,sys,time
from pathlib import Path
import brain_reference as ref
import work_design as d
from signal_io import check as require

def now():return time.time()
def day():return dt.date.fromtimestamp(now()).isoformat()
def dump(x):return json.dumps(x,ensure_ascii=False,allow_nan=False)

@contextlib.contextmanager
def db():
    generation=ref.generation()
    require(not generation.startswith('pause:'),'已暂停读取。请先确认是否恢复全域助手。')
    ref.prepare()
    path=ref.root()/'work-demo.sqlite3'
    if path.is_symlink() or getattr(path,'is_junction',lambda:False)():
        raise ValueError('工作数据库不可为链接')
    fd=os.open(path,os.O_RDWR|os.O_CREAT|getattr(os,'O_NOFOLLOW',0),0o600)
    os.close(fd)
    with contextlib.closing(sqlite3.connect(path,timeout=8)) as c:
        c.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS apps(id TEXT PRIMARY KEY,data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS rounds(pid TEXT REFERENCES apps ON DELETE CASCADE, day TEXT,slot INTEGER,data TEXT,PRIMARY KEY(pid,day,slot));
        CREATE TABLE IF NOT EXISTS notices(pid TEXT REFERENCES apps ON DELETE CASCADE,token TEXT PRIMARY KEY,stamp REAL,method TEXT,feedback TEXT);
        """)
        with c:
            c.execute('BEGIN IMMEDIATE')
            yield c
            require(generation==ref.generation(),'授权已改变，请重新确认。')

def app(c,key):
    row=c.execute('SELECT data FROM apps WHERE id=?',(key,)).fetchone()
    require(row,'没有这个工作项目，请返回列表选择。')
    return json.loads(row[0])
def save(c,p):
    p['rev']+=1
    c.execute('UPDATE apps SET data=? WHERE id=?',(dump(p),p['id']))
def sequence(c,key):
    dates={}
    for date,x in c.execute('SELECT day,data FROM rounds WHERE pid=? ORDER BY day,slot',(key,)):
        dates.setdefault(date,[]).append(json.loads(x))
    return dates,[v for v in dates.values() if len(v)==2]
def memory(c,key):
    book={k:dict(total=0,good=0) for k in d.BREAKS}
    for method,answer in c.execute('SELECT method,feedback FROM notices WHERE pid=? AND feedback IS NOT NULL',(key,)):
        book[method]['total']+=1
        book[method]['good']+=int(answer=='helpful')
    top=None
    if min(v['total'] for v in book.values())>=3:
        rates=[v['good']/v['total'] for v in book.values()]
        if abs(rates[0]-rates[1])>=.25:top=d.BREAKS[int(rates[1]>rates[0])]
    return dict(stats=book,preferred=top)
def grant(p):
    return p.get('grant')==ref.generation() and 0<p.get('until',0)-now()<=1800
def suggest_schedule(plan,result,feedback):
    if not result['ready']:return '先完成两周对比，暂不调整工作安排。'
    chosen={i['factor']:i['choice'] for i in result['findings'] if i['choice']!='暂不确定'}
    if not chosen:return '没有一致方向，暂时保持原安排。'
    when=chosen.get('am','你方便的时段')
    where=chosen.get('music','原来的环境')
    length=plan['lengths'][int(chosen['short']=='长段')] if 'short' in chosen else None
    block=str(length)+' 分钟' if length else '一个常用工作段'
    pause='。到时先问你是否想'+feedback['preferred'] if feedback['preferred'] else '。结束时再问你想不想休息'
    return f"下次试验可选{when}，在{where}环境下安排 {block}{plan['task']}"+pause+'。不自动改日程。'

def status(c,p):
    key=p['id']
    dates,pairs=sequence(c,key)
    n=len(dates.get(day(),[]))
    plan=p['plan']
    if not p['base']:step='base'
    elif not p['map']:step='map'
    elif p['pending']:step='score'
    elif len(pairs)>=14:step='report'
    elif n>=2:step='wait'
    else:step='collect'
    schedule=d.slot(plan,len(pairs),n==1)
    report=d.analysis(pairs,plan)
    feedback=memory(c,key)
    report['suggestion']=suggest_schedule(plan,report,feedback)
    return dict(virtual=True,id=key,day=day(),rev=p['rev'],plan=plan,step=step,baseline=p['base'],mapping=p['map'],
      days=len(pairs),today=n,total=sum(map(len,dates.values())),pending=p['pending'],current=p['pending'] or schedule,
      skipped=sum(len(x)==1 and k!=day() for k,x in dates.items()),analysis=report,
      rule=p['rule'],memory=feedback,shared=grant(p),notice=p.get('notice'),last_decision=p.get('reason'))
def shared():
    path=ref.root()/'work-demo.sqlite3'
    require(path.exists(),'没有已共享的工作摘要。')
    with db() as c:
        ps=[p for (data,) in c.execute('SELECT data FROM apps') for p in [json.loads(data)] if grant(p)]
        require(len(ps)==1,'未共享或已过期。请本人在工作助手中选择分享。')
        r=status(c,ps[0])
        return dict(virtual=True,days=r['days'],next_step=r['step'],suggestion=r['analysis']['suggestion'],summary=r['analysis']['note'],
          preference=r['memory']['preferred'],enabled=bool(r['rule'] and r['rule']['enabled']),
          guidance='仅虚拟演练。先问本人，不改变日程或发送消息。')

def decide(c,p,a,preview):
    key=p['id']
    policy=p['rule']
    require(policy and p['map'],'先保存信号映射和提醒规则。')
    elapsed=a.get('minutes',0);scene=a.get('scene','normal')
    stamp=now()
    last=c.execute('SELECT max(stamp) FROM notices WHERE pid=?',(key,)).fetchone()[0]
    pref=memory(c,key)
    method=pref['preferred'] or min(d.BREAKS,key=lambda x:pref['stats'][x]['total'])
    since=stamp-last if last is not None else 1e10
    trigger=False
    if scene=='normal' and (preview or policy['enabled']):
        sample=d.trace(p['base'],p['map'],int(stamp//2)*2+int(a.get('high',bool(int(stamp//2)%2))==(p['map']['band']=='alpha')),scene)
        trigger=sample['trigger']
    reason=d.evaluate(policy,scene,elapsed,trigger,since,preview or policy['enabled'])
    if not reason and p.get('notice'):reason='上次提醒还没回应'
    msg=reason or ('要不要'+method+'？'+('你以往更常说这有帮助。' if pref['preferred'] else '这是试用建议。'))
    if not preview:
        p['reason']=msg
        if not reason:
            token=secrets.token_hex(8)
            c.execute('INSERT INTO notices VALUES(?,?,?,?,NULL)',(key,token,stamp,method))
            p['notice']=dict(token=token,method=method,message=msg)
    return dict(message=msg,would_remind=not bool(reason),preview=preview)

def act(a):
    op=a.get('op','list')
    text=a.get('text','')
    template=a.get('template','work')
    if op=='ideas':return d.ideas(text)
    if op=='design':return d.design(text,template)
    if op=='parse':return d.rule(text)
    with db() as c:
        if op=='list':
            return dict(projects=[dict(id=r['id'],title=r['plan']['title'],days=r['days'],step=r['step'],created=p['created'])
             for (raw,) in c.execute('SELECT data FROM apps ORDER BY rowid DESC') for p in [json.loads(raw)] for r in [status(c,p)]])
        if op=='new':
            key=secrets.token_hex(6)
            p=dict(id=key,plan=d.design(text,template),created=day(),rev=0,base=None,map=None,pending=None,rule=None)
            c.execute('INSERT INTO apps VALUES(?,?)',(key,dump(p)))
            return status(c,p)
        key=a.get('id')
        if not key:
            ids=list(c.execute('SELECT id FROM apps'))
            require(len(ids)==1,'请用 brain work list 查看项目，再用 --id 选择一个。')
            key=ids[0][0]
        p=app(c,key)
        r=status(c,p)
        if op=='read':return r
        if op=='history':
            dates,_=sequence(c,key)
            return dict(virtual=True,days=[dict(date=date,rows=[dict(condition=x['label'],rating=x['rating'],count=x['count']) for x in v]) for date,v in sorted(dates.items(),reverse=True)])
        if op=='report':return r['analysis']
        if op=='config':return dict(virtual=True,plan=p['plan'],mapping=p['map'],rule=dict(p['rule'],enabled=False) if p['rule'] else None)
        if op=='delete':
            require(a.get('confirm')==key,'请用 --confirm 和完整项目编号确认删除。')
            c.execute('DELETE FROM apps WHERE id=?',(key,))
            return dict(deleted=True)
        require(a.get('rev',p['rev'])==p['rev'],'其他窗口已更新，请重新载入进度。')
        scene=a.get('scene','normal')
        step=r['step']
        seed=secrets.randbelow(1000000)
        if op=='base':
            require(not r['total'] and not p['pending'],'已有实验数据，重新校准请新建项目，避免混用参考。')
            d.window(seed,scene)
            p['base']=dict(d.baseline(seed),date=day())
        elif op in ('test','map'):
            require(p['base'],'请先建立参考。')
            m=d.mapping(a.get('band','alpha'),a.get('threshold',10),a.get('hold',2),a.get('effect','亮灯'))
            if op=='test':
                seed=seed//2*2+int(a.get('high',True)==(m['band']=='alpha'))
                return d.trace(p['base'],m,seed,scene)
            p['map']=m
            if p['rule']:p['rule']['enabled']=False
            p['notice']=p['reason']=None
        elif op=='collect':
            require(step=='collect','请先检查待评分和今日轮次，不要重复采集。')
            require(a.get('day',day())==day(),'日期变化，请刷新今天的计划。')
            sample=d.trace(p['base'],p['map'],seed,scene)
            p['pending']=dict(r['current'],day=day(),slot=r['today'],token=secrets.token_hex(8),**sample)
        elif op in ('score','undo'):
            x=p['pending']
            require(x and a.get('token')==x['token'],'请核对待评分轮次，已保存的记录不会重复提交。')
            if op=='score':
                rating=a.get('rating');count=a.get('count')
                require(type(rating)==int and 1<=rating<=5 and type(count)==int and 0<=count<=10000,'请输入 1–5 分和 0 到 10000 的整数完成量。')
                row=dict(x,rating=rating,count=count,rate=round(25*count/x['minutes'],3))
                row.pop('token')
                c.execute('INSERT INTO rounds VALUES(?,?,?,?)',(key,x['day'],x['slot'],dump(row)))
            p['pending']=None
        elif op=='rule':
            require(p['map'],'请先配置与信号联动的效果。')
            p['rule']=d.rule(text)
            p['notice']=p['reason']=None
        elif op in ('enable','disable','remove'):
            require(p['rule'],'没有可用规则。')
            p['rule']['enabled']=op=='enable'
            if op=='remove':p['rule']=None
            if op!='enable':p['notice']=None
        elif op=='preview':return decide(c,p,a,True)
        elif op=='tick':decide(c,p,a,False)
        elif op=='feedback':
            notice=p.get('notice')
            require(notice and notice['token']==a.get('token'),'这条建议已经处理，请刷新。')
            answer=a.get('answer')
            require(answer in ('helpful','same','worse','never','skip'),'请选择本人感受。')
            if answer not in ('skip','never'):
                c.execute('UPDATE notices SET feedback=? WHERE pid=? AND token=?',(answer,key,notice['token']))
            if answer in ('never','worse'):p['rule']['enabled']=False
            p['notice']=None
            p['reason']='已停用，不再提醒。' if answer in ('never','worse') else ('已跳过。' if answer=='skip' else '已记下你的反馈。')
        elif op=='forget':
            c.execute('UPDATE notices SET feedback=NULL WHERE pid=?',(key,))
            p['notice']=p['reason']=None
        elif op in ('share','revoke'):
            if op=='share':
                for (data,) in list(c.execute('SELECT data FROM apps WHERE id!=?',(key,))):
                    other=json.loads(data)
                    if grant(other):other['until']=0;save(c,other)
                p.update(until=now()+1800,grant=ref.generation())
            else:p['until']=0
        else:raise ValueError('操作不存在。')
        save(c,p)
        return status(c,p)

def main(argv):
    q=argparse.ArgumentParser(description='我的最佳工作状态 · 本机虚拟设备')
    q.add_argument('op',choices='open list ideas design new read history base test map collect score undo report config parse rule enable disable remove preview tick feedback forget share revoke delete'.split())
    q.add_argument('text',nargs='?',default='')
    q.add_argument('--no-open',action='store_true')
    for name in ('id','confirm','token','answer','effect','band','template','scene'):q.add_argument('--'+name)
    for name in ('rating','count','minutes','threshold','hold','rev'):q.add_argument('--'+name,type=int)
    q.add_argument('--low',action='store_true')
    a={k:v for k,v in vars(q.parse_args(argv)).items() if v is not None}
    try:
        if a['op']=='open':
            import brain_study
            return brain_study.serve(None,not a['no_open'],'work.html',act)
        if a['op']=='preview':a['high']=not a['low']  # Match the UI's explicit high preview.
        elif a['low']:a['high']=False
        print(dump(act(a)))
    except (ValueError,sqlite3.Error,OSError) as e:sys.exit(str(e))
    except KeyboardInterrupt:pass
