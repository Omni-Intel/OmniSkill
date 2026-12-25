"""Constrained Chinese planning, paired comparisons and held-out simulation checks."""
import re,statistics as st
from signal_io import check as require
from signal_io import sim,features
import brain_reference as ref

TEMPLATES={
 'work':('我的最佳工作状态','把工作安排和休息提醒做成自己的工具','写作','段'),
 'read':('我的阅读节奏','比较两种环境里读书是否顺手','阅读','页'),
 'draw':('我的创作花园','用信号控制花朵，记录创作体验','绘画','个图形')}
FACTORS={'am':('上午','下午'),'music':('轻音乐','安静'),'short':('短段','长段')}
BREAKS=['起来走走','安静休息']
SCENES={'normal':'正常','poor':'信号不稳','lost':'断开','meeting':'开会','mute':'勿扰','critical':'关键操作','stale':'信号过期'}

def ideas(text):
    require(isinstance(text,str) and len(text)<=160,'用一两句话说想做什么就好。')
    blocked=bool(re.search('读心|想到什么|看穿|诊断|判断.*撒谎|百分百|准确识别情绪',text))
    unsure=bool(re.search('焦虑|专注|情绪|心情|疲劳|开心|效率|最佳|累了',text))
    key='draw' if re.search('画|美术|花朵|设计师',text) else 'read' if re.search('读书|阅读|学习|看书',text) else 'work'
    grade='D' if blocked else 'C' if unsure else 'B' if re.search('个人|训练|预测|校准',text) else 'A'
    notes={'D':'当前不能可靠做到。可以改用本人打分，信号只控制画面。','C':'需验证。先比较自评和完成量，不能直接读出心理状态。',
           'B':'需要你的参考和评分，留出不同日期检验。','A':'可以用虚拟信号直接体验映射。'}
    return dict(grade=grade,reason=notes[grade],recommended=key,
        options=[dict(key=k,title=TEMPLATES[k][0],hint=TEMPLATES[k][1]) for k in dict.fromkeys([key,*TEMPLATES])],
        device='先用虚拟两通道。真机试验可用全域八导，核对实际电极位置和信号质量，再单独校准。')
def design(text,key):
    require(key in TEMPLATES,'请选择一个模板。')
    require(isinstance(text,str) and len(text)<=160,'问题请控制在 160 字内。')
    require(not re.search('咖啡|药物|用药|睡眠|读心|诊断|心率|天气|运动量',text),'当前能比较时段、音乐和工作时长。请换个问题，原记录不会变。')
    factors=[k for k,pattern in [('am','上午|下午|早上|早晚|几点|时段|什么时候'),('music','音乐|安静|听歌|声音'),('short','多久|分钟|时长|长短|休息')] if re.search(pattern,text)]
    if not factors:
        require(not text.strip() or re.search('效率|顺手|状态|最佳|工作|读书|阅读|画画|学习|不知道|没想法',text),'还没听懂要比较什么。可以试试“上午和下午写作，听音乐有帮助吗？”')
        factors=list(FACTORS)
    nums=[int(n) for n in re.findall(r'(\d+)\s*分钟',text)]
    if len(nums)>2:raise ValueError('只比较两个时长就好。')
    lengths=sorted(nums) if len(nums)==2 else [nums[0],nums[0]*2] if nums else [25,50]
    require(5<=lengths[0]<lengths[1]<=120,'请给两个不同的时长，范围是 5 到 120 分钟。')
    title,_,task,unit=TEMPLATES[key]
    if re.search('代码|编程',text):task,unit='编程','个小任务'
    elif re.search('写方案|写作|写文章',text):task,unit='写作','段'
    names=['和'.join(FACTORS[k]) for k in factors]
    desc='比较'+'、'.join(names)+'。每天上午和下午各一轮'+task+'，题材和难度尽量相同。'
    desc+=('音乐与安静交替。' if 'music' in factors else '固定安静环境。')
    desc+='每轮模拟'+('或'.join(map(str,lengths)) if 'short' in factors else str(lengths[0]))+'分钟，记录顺手程度和完成量。'
    return dict(template=key,title=title,task=task,unit=unit,factors=factors,lengths=lengths,description=desc)
def slot(plan,index,second):
    # A four-day rotation balances the two context variables across time slots.
    music=int(bool(index%2)^bool(second)) if 'music' in plan['factors'] else 0
    short=int(bool((index//2)%2)^bool(second)) if 'short' in plan['factors'] else 1
    minutes=plan['lengths'][1-short]
    return dict(am=1-int(second),music=music,short=short,minutes=minutes,
                label=('下午' if second else '上午')+' · '+('轻音乐' if music else '安静')+f' · {minutes} 分钟')
def window(seed,scene='normal'):
    require(scene in SCENES,'请选择演练场景。')
    if scene=='lost':raise ValueError('虚拟设备断开。切回正常后重试，已有记录不会丢。')
    if scene=='stale':raise ValueError('读数已过期。请重新采一轮。')
    b=sim('omni-demo',2,seed)
    if scene=='poor':b['data'][0]=[0]*len(b['t'])
    require(not ref.suspect(b) and not b['gaps'],'信号不稳，已暂停。切回正常后再试，这次不记分。')
    bands=features(b)[0]['bands']
    return [round(v*100,3) for v in bands[2:4]]
def baseline(seed):
    samples=[window(seed+i) for i in range(10)]
    return dict(device='omni-demo',hz=256,windows=10,seconds=20,
                center=[round(st.mean(col),3) for col in zip(*samples)],
                spread=[round(st.pstdev(col),3) for col in zip(*samples)])
def mapping(band,threshold,hold,effect):
    require(band in ('alpha','beta') and effect in ('花开','亮灯','波纹'),'请选择信号和效果。')
    require(type(threshold)==int and 1<=threshold<=90 and type(hold)==int and 1<=hold<=5,'阈值选 1 到 90，持续选 1 到 5 个窗口。')
    return dict(band=band,threshold=threshold,hold=hold,effect=effect)
def trace(base,m,seed,scene):
    col=int(m['band']=='beta')
    deltas=[];streak=0;trigger=False;points=[]
    for i in range(5):
        pair=window(seed+2*i,scene)
        points.append(pair)
        diff=round(pair[col]-base['center'][col],2)
        deltas.append(diff)
        streak=streak+1 if diff>=m['threshold'] else 0
        trigger=trigger or streak>=m['hold']
    return dict(changes=deltas,trigger=trigger,effect=m['effect'] if trigger else '保持原状',
                alpha=st.mean(p[0] for p in points),beta=st.mean(p[1] for p in points))
def rule(text):
    require(isinstance(text,str) and 0<len(text)<=150,'请说希望什么时候提醒休息。')
    require(not re.search('付款|转账|发消息|上传|签约|删除|发邮件|自动发送|改日程|永远不|每隔|小时|点钟',text),'这里只能设本地休息提醒。停止可点停用。请用分钟描述等待时间。')
    require(not re.search('不要再|别再|停用|停止|关闭|取消',text),'要停止提醒请直接停用。')
    require(not re.search('不要提醒|别提醒我|不提醒我',text) or re.search('开会|会议|勿扰',text),'要停止提醒请直接停用。')
    require(re.search('休息|提醒|歇|打扰',text),'请说“工作45分钟后提醒我休息，开会别打扰”。')
    def minutes(m):
        words=m.group(1).replace('两','二')
        digits='零一二三四五六七八九'
        if len(words)==1 and words in digits:return str(digits.index(words))+'分钟'
        if re.fullmatch('[一二三四五六七八九]?十[一二三四五六七八九]?',words):
            left,right=words.split('十')
            return str((digits.index(left) if left else 1)*10+(digits.index(right) if right else 0))+'分钟'
        return m.group()
    text=re.sub(r'([一二三四五六七八九十百零两]+)分钟',minutes,text)
    nums=re.findall(r'(\d+)\s*分钟',text)
    require(len(nums)<=2 and not re.search('[一二三四五六七八九十百零两]+分钟|[一二三四五六七八九十百零两]+\d+分钟|[-.]+\d+分钟',text),'请用数字写分钟，例如 45 分钟。')
    interval_only=len(nums)==1 and re.search(r'(间隔|至少隔)\s*\d+',text)
    after=int(nums[0]) if nums and not interval_only else 45
    cooldown=int(nums[1]) if len(nums)>1 else (60 if re.search('少打扰|经常|频繁',text) else 20)
    if interval_only:cooldown=int(nums[0])
    require(5<=after<=180 and 5<=cooldown<=240,'首次提醒选 5–180 分钟，间隔选 5–240 分钟。')
    return dict(after=after,cooldown=cooldown,enabled=False,
                description=f'工作满 {after} 分钟且信号达到映射条件时询问休息。间隔至少 {cooldown} 分钟。开会、勿扰、关键操作或信号异常时保持安静。')
def evaluate(policy,scene,elapsed,trigger,since,enabled):
    require(scene in SCENES and type(elapsed)==int and 0<=elapsed<=1440,'请检查场景和分钟数。')
    if not enabled:return '规则已停用'
    if scene!='normal':return SCENES[scene]+'，保持安静'
    if elapsed<policy['after']:return '工作时间还短'
    if not trigger:return '没有持续达到信号条件'
    if since<policy['cooldown']*60:return '离上次提醒太近'
    return ''

def fit(train,fields):
    # Ridge regression with scaling fitted on training dates only. No outcome as input.
    means=[st.mean(r[k] for r in train) for k in fields]
    scale=[st.pstdev(r[k] for r in train) or 1 for k in fields]
    def x(r):return [1]+[(r[k]-m)/s for k,m,s in zip(fields,means,scale)]
    X=list(map(x,train));dim=len(fields)+1
    a=[[sum(v[i]*v[j] for v in X)+(1 if i==j and i else 0) for j in range(dim)]
       +[sum(v[i]*r['rating'] for v,r in zip(X,train))] for i in range(dim)]
    for i in range(dim):
        lead=a[i][i];a[i]=[z/lead for z in a[i]]
        for j in range(dim):
            if j!=i:a[j]=[v-a[j][i]*u for v,u in zip(a[j],a[i])]
    return dict(fields=fields,means=means,scale=scale,weights=[row[-1] for row in a])
def predict(model,r):
    v=model['weights'][0]+sum(w*(r[k]-m)/s for k,m,s,w in zip(model['fields'],model['means'],model['scale'],model['weights'][1:]))
    return min(5,max(1,v))
def analysis(pairs,plan):
    if len(pairs)<14:return dict(ready=False,note=f'已完成 {len(pairs)} 个对比日。还差 {14-len(pairs)} 天，暂不推荐工作安排。')
    train=sum(pairs[:10],[]);test=sum(pairs[10:14],[])
    env=['am']+[k for k in ('music','short') if k in plan['factors']]
    eeg=['alpha','beta']
    models={k:fit(train,cols) for k,cols in [('历史均分',[]),('时间和环境',env),('仅脑电',eeg),('环境加脑电',env+eeg)]}
    errors={k:round(st.mean(abs(predict(m,r)-r['rating']) for r in test),3) for k,m in models.items()}
    findings=[]
    for k in plan['factors']:
        def diff(rows,field):return st.mean(r[field] for r in rows if r[k])-st.mean(r[field] for r in rows if not r[k])
        d=diff(train,'rating');check=diff(test,'rating')
        good=d*check>0 and min(abs(d),abs(check))>=.5
        name=FACTORS[k][int(d<0)] if good else '暂不确定'
        findings.append(dict(factor=k,name='与'.join(FACTORS[k]),initial=round(d,2),later=round(check,2),
                          rate_delta=round(diff(test,'rate'),2),choice=name))
    advantage=round(errors['时间和环境']-errors['环境加脑电'],3)
    def daily_loss(name,pair):
        return sum(abs(predict(models[name],r)-r['rating']) for r in pair)
    improved=sum(daily_loss('环境加脑电',pair)<daily_loss('时间和环境',pair) for pair in pairs[10:14])
    picks=[f['choice'] for f in findings if f['choice']!='暂不确定']
    return dict(ready=True,train_days=10,test_days=4,errors=errors,findings=findings,advantage=advantage,improved_days=improved,
        note=('可试试'+'、'.join(picks)+'，再用新任务验证。' if picks else '还看不出稳定差异，建议再做对比。')+
        ('加入脑电后平均误差没有降低。' if advantage<=0 else '加入脑电后本次平均误差较小，尚不能说明真实效果。')+
        '只有四天留出验证，可信度有限。比较的是自评，不代表效率或因果。')
