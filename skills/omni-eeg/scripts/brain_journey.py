"""Durable experiment goals and local, cancellable demo training."""
import datetime,json,os,re,secrets,subprocess,sys,time
from pathlib import Path
import brain_reference as ref
import brain_journal as j
import brain_lab as lab
import brain_insights as insights

GOAL='set_brain_goal'
RESUME='resume_brain_project'
TRAIN='start_brain_training'
STATUS='get_brain_training'
CANCEL='cancel_brain_training'
GUIDES='list_brain_skills'
TOOLS={GOAL:'给已有个人实验设置本地目标。仅保存计划，不自动采集、训练或发起付费调用。',
       RESUME:'恢复本机项目。省略编号列出候选。读取待评分轮次、任务及下一步，不恢复授权。',
       TRAIN:'经本人同意后在后台训练本地模拟实验的评分模型。可取消。至少 8 轮。',
       STATUS:'查询本地训练的进度和结果，断开后可继续查询。',
       CANCEL:'取消指定训练。保留已采轮次及已有模型。',
       GUIDES:'发现内置的开发技能，指定名称读取指引。'}
ROOT=Path(__file__).resolve().parent
GUIDE_NAMES=('qy-experiment','qy-training','qy-voice')
TASKID=dict(type='string',pattern='^[a-f0-9]{36}$')
j.FIELDS.update({GOAL:dict(id=lab.ID,objective=lab.TEXT),TRAIN:dict(id=lab.ID),
                 STATUS:dict(task_id=TASKID),CANCEL:dict(task_id=TASKID)})
j.OPTIONAL[TRAIN]=dict(review=dict(type='boolean'),task_id=TASKID,decision=dict(type='string',enum=['continue','cancel']))
j.OPTIONAL.update({RESUME:dict(id=lab.ID),GUIDES:dict(name=dict(type='string',enum=list(GUIDE_NAMES)))})
RESOURCES={'profile':'个人反馈计数','history':'最近五条观察','projects':'实验进度与下一步','models':'本地模型与模拟部署'}
def catalog():
    return {name:(ROOT/'journey-skills'/name/'guide.md').read_text(encoding='utf-8') for name in GUIDE_NAMES}

def expect(d):
    if 'error' in d:raise ValueError(d['error'])
    return d

def utc(t):
    return datetime.datetime.fromtimestamp(t,datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')

def view(t):
    status=t['status']
    msg=t['message']
    if (status=='working' and time.time()-t['updated']>120) or (status in ('working','input_required') and t['generation']!=ref.generation()):
        status,msg='failed','训练已中断。可以重新开始，已评分的轮次保留。'
    return dict(task_id=t['id'],status=status,progress=t['progress'],message=msg,
                created=utc(t['created']),updated=utc(t['updated']),model=t.get('result'))

def summary(p,modified):
    n=len(p['rows'])
    job=view(p['jobs'][-1]) if p.get('jobs') else None
    model=p['model']
    if p['pending']:step='score'
    elif job and job['status'] in ('working','input_required'):step='status'
    elif p.get('study') and len(lab.study_days(p)[0])<7:
        step='wait' if lab.study_days(p)[1]>=2 else 'collect'
    elif n<8:step='collect'
    elif not model:step='train'
    elif (p.get('deployment') or {}).get('version')!=model['version']:step='review'
    else:step='complete'
    hints={'wait':'今天的两轮已完成，明天再继续。','score':'这轮已采完，请补评分和完成量。想不起来可以撤回这轮。',
           'status':'训练正在进行，可以查看进度或取消。','collect':'准备好后开始下一轮。',
           'train':'已有八轮以上记录。是否允许在本地训练评分模型？',
           'review':'请先查看预测误差，再决定是否演练部署。','complete':'已完成本机模拟部署。可以回放验证。'}
    return dict(study=p.get('study'),id=p['id'],objective=p.get('objective','比较'+p['A']+'和'+p['B']),
                date=datetime.date.fromtimestamp(modified).isoformat(),completed=n,unit=p['unit'],seconds=p['seconds'],pending=bool(p['pending']),
                next_condition=p[lab.condition(p)] if n<40 else None,step=step,next=job['message'] if step=='status' else hints[step],
                model=lab.report(p)['model'],deployment=insights.snapshot(p) if p.get('deployment') else None,task=job)

def projects(s,key=None):
    lab.confirm(s,'向当前助手提供本机实验目标、进度和模型摘要？可能进入云模型。')
    paths=sorted(ref.root().glob('lab-'+s.mode+'-*.json'),key=lambda x:x.stat().st_mtime,reverse=True)
    result=[]
    for path in paths:
        k=path.stem.split('-')[-1]
        if not re.fullmatch('[a-f0-9]{12}',k) or path.is_symlink() or (key and k!=key):continue
        with lab.storage(s,k) as f:
            if not f.exists():continue
            p=json.loads(f.read_text())
            if p['endpoint']==ref.signature(s.port) and p['id']==k:result.append(summary(p,f.stat().st_mtime))
    lab.require(not key or result,'没有找到对应项目，请核对编号与来源。未创建新项目。')
    lab.require(lab.fresh(s),'权限已改变。')
    return result

def resource(s,uri):
    kind=uri.removeprefix('brain://me/')
    if uri!='brain://me/'+kind or kind not in RESOURCES:raise ValueError('资源不存在')
    if kind in ('history','profile'):
        data=expect(s.call(j.HISTORY if kind=='history' else j.PROFILE))
    else:
        data=expect(s.call(RESUME))
        if kind=='models':
            data['models']=[{k:p[k] for k in ('id','model','deployment')} for p in data.pop('projects') if p['model']]
    return dict(uri=uri,mimeType='application/json',text=json.dumps(data,ensure_ascii=False))

def job_for(p,tid):
    for t in p.get('jobs',[]):
        if t['id']==tid:return t
    raise ValueError('找不到这个训练任务，请从项目进度查看最近的任务。')

def change(t,status,progress,message):
    t.update(status=status,progress=progress,message=message,updated=time.time())

def start(s,key,review=False):
    now=time.time()
    tid=key+secrets.token_hex(12)
    with lab.edit(s,key,True) as p:
        lab.require(len(p['rows'])>=8 and not p['pending'],'先完成至少 8 轮评分，不要遗漏待评分轮次。')
        if p.get('study'):lab.require(len(lab.study_days(p)[0])>=7,'请先完成七个完整对比日。')
        jobs=p.setdefault('jobs',[])
        if jobs and view(jobs[-1])['status'] in ('working','input_required'):
            if jobs[-1]['revision']==p.get('revision',0):return view(jobs[-1])
            change(jobs[-1],'failed',0,'数据已改变。')
        t=dict(id=tid,created=now,generation=s.generation,revision=p.get('revision',0))
        change(t,'working',0,'已排队，预留 3 秒供取消。')
        jobs.append(t)
        p['jobs']=jobs[-20:]
        uniform=len({r['rating'] for r in p['rows']})==1
        if review or uniform:
            reason='所有评分相同，无法检验评分差异。' if uniform else f"共 {len(p['rows'])} 轮，训练将替换当前模型并清除模拟部署。"
            change(t,'input_required',2,reason+'继续本机模拟训练，还是取消并保留记录？')
            return view(t)
    return launch(s,key,t)

def decide(s,key,tid,decision):
    lab.require(tid[:12]==key and decision in ('continue','cancel'),'请核对任务和选择。')
    with lab.edit(s,key,True) as p:
        t=job_for(p,tid)
        lab.require(t==p['jobs'][-1] and view(t)['status']=='input_required','任务已处理或失效。')
        if decision=='cancel':
            change(t,'cancelled',2,'已取消，记录仍保留。')
            return view(t)
        lab.require(t['revision']==p.get('revision',0),'数据已改变，请取消旧任务并重新训练。')
        change(t,'working',3,'已确认，正在启动训练。')
    return launch(s,key,t)

def launch(s,key,t):
    tid=t['id']
    try:
        subprocess.Popen([sys.executable,'-I','-B',str(ROOT/'brain'),'journey','worker',tid],
                         start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL,close_fds=True,cwd=str(ROOT))
    except OSError:
        with lab.edit(s,key,True) as p:change(job_for(p,tid),'failed',0,'无法启动本机训练进程。')
        raise ValueError('训练未启动，请检查本机权限。')
    return view(t)

def worker(tid):
    from brain_agent import Session
    lab.require(re.fullmatch(TASKID['pattern'],tid),'任务编号无效。')
    s=Session()
    key=tid[:12]
    def update(n,msg,model=None):
        with lab.edit(s,key,True) as p:
            t=job_for(p,tid)
            if t['status']!='working' or p['jobs'][-1]!=t:return
            if (t['generation']!=ref.generation() or p.get('revision',0)!=t['revision']
                or view(t)['status']!='working'):
                change(t,'failed',t['progress'],'权限或实验数据已改变，请重新确认训练。')
                return
            if model is not None:
                p['model']=model
                p.pop('deployment',None)
                t['result']=lab.report(p)['model']
            change(t,'completed' if model is not None else 'working',n,msg)
            return p['rows']
    rows=update(5,'已核对轮次，等待取消窗口结束。')
    if not rows:return
    time.sleep(3)
    if not update(25,'正在拟合评分模型。'):return
    model=lab.learn(rows)
    if not update(80,'正在检查逐轮预测误差。'):return
    lab.require(model['tests']==len(rows)-4,'验证未完成。')
    update(100,'本机模拟数据训练完成。仅验证流程，不推断本人状态。',model)

def run(s,name,args):
    out=dict(source=s.mode,demo=not s.port)
    if name==GUIDES:
        guides=catalog()
        return dict(out,skills=list(guides),instructions=guides.get(args.get('name')))
    if name==RESUME:return dict(out,projects=projects(s,args.get('id')))
    if name==GOAL:
        lab.confirm(s,'把这个目标保存在本机实验中？')
        lab.require(args['objective'].strip(),'请用一句话描述目标。')
        with lab.edit(s,args['id'],True) as p:p['objective']=args['objective'].strip()
        return dict(out,id=args['id'],saved=True)
    lab.require(s.mode=='demo','后台训练先支持虚拟实验。真机请使用逐次确认的本机训练入口。')
    if name==TRAIN:
        if 'task_id' in args or 'decision' in args:
            lab.require('task_id' in args and 'decision' in args,'恢复任务需要任务号与选择。')
            return dict(out,**decide(s,args['id'],args['task_id'],args['decision']))
        return dict(out,**start(s,args['id'],args.get('review',False)))
    tid=args['task_id']
    with lab.edit(s,tid[:12],name==CANCEL) as p:
        t=job_for(p,tid)
        if name==CANCEL and t['status'] in ('working','input_required'):
            change(t,'cancelled',t['progress'],'已取消，已评分轮次仍保留。')
        data=view(t)
        if data['status']=='working' and t['generation']!=s.generation:
            data.update(status='failed',message='授权已改变，训练已停止。')
        return dict(out,**data)
