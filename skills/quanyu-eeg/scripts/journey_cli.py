"""Novice entry point for the virtual experiment. Device grants are never restored."""
import argparse,json,re,subprocess,sys,time,queue
from pathlib import Path
import brain_agent as agent
import brain_journey as j
import brain_lab as lab
import brain_insights as ins
import journey_goal,tempfile
import brain_journal as journal

def call(s,name,**args):
    return j.expect(s.call(name,args))

def choose(s,key):
    rows=call(s,j.RESUME,**({'id':key} if key else {}))['projects']
    lab.require(rows,'还没有虚拟项目。运行 brain journey guide，先选一个想比较的问题。')
    if len(rows)>1:
        raise ValueError('有多个项目，请选择一个编号，加 --id 编号 继续。\n'+'\n'.join(
            r['id']+' '+r['objective']+' · '+str(r['completed'])+' 轮' for r in rows))
    return rows[0]

def collect(s,key):
    call(s,lab.START,id=key)
    s.watch.thread.join(30)
    state=choose(s,key)
    lab.require(state['pending'],'本轮未保存，请检查信号后重做。')
    return state

def parse_score(text):
    text=text.translate(str.maketrans('零一二三四五六七八九两','01234567892'))
    m=re.fullmatch(r'\s*(?:我给|评分)?([1-5])(?:分[，,、 ]*|[，,、 ]+)(?:完成了?|做了)?([0-9]{1,4})个?[。！]?\s*',text)
    lab.require(m,'没听清两项，请说“四分，完成五个”，也可以输入 4 5。')
    return tuple(map(int,m.groups()))

def say(text):
    try:
        with tempfile.TemporaryDirectory() as td:
            audio=Path(td)/'voice.aiff'
            args=[] if sys.stdin.isatty() else ['-o',str(audio)]
            subprocess.run(['/usr/bin/say','-v','Tingting',*args,text],check=True,timeout=35)
            if args and audio.stat().st_size<500:raise OSError()
    except (OSError,subprocess.SubprocessError):print('语音播报不可用，请看屏幕提示。')

def guide(s,voice=False):
    def tell(text):
        print(text,flush=True)
        if voice:say(text)
    def ask(text):
        print(text,flush=True)
        if voice:say(text)
        if voice and sys.stdin.isatty():
            script='on run argv\nreturn text returned of (display dialog (item 1 of argv) default answer "" buttons {"暂停","确定"} default button "确定" cancel button "暂停")\nend run'
            r=subprocess.run(['/usr/bin/osascript','-e',script,text],capture_output=True,text=True)
            if r.returncode==0:answer=r.stdout.strip()
            elif '-128' in r.stderr:raise EOFError()
            else:answer=input('请打字回答：').strip()
        else:answer=input('> ').strip()
        answer=answer.rstrip('。！.!').strip()
        if answer in ('暂停','退出','停止','q'):raise EOFError()
        return answer
    print('虚拟实验 · 想问题 → 选条件 → 采集评分 → 验证模型 → 模拟部署。随时说“暂停”。')
    if voice:print('在输入框启动系统听写，或直接键入。听写由系统提供，可能联网。只在每轮结束后说话。')
    rows=call(s,j.RESUME)['projects']
    if rows:
        for i,r in enumerate(rows,1):
            tell(f"{i}，{r['objective']}，{r['date']}，已评分 {r['completed']} 轮。{r['next']}")
        sel=ask('想继续第几个项目？输入序号，或说“新建”。').translate(str.maketrans('一二三四五六七八九','123456789'))
    else:sel='新建'
    if sel=='新建':
        if ask('示例是比较听音乐和安静时画图是否顺手。共八轮，信号加速模拟，不播放音乐。可以用示例分数练习。说“开始”创建，或说“暂停”。')!='开始':return
        key=call(s,lab.CREATE,a='听音乐',b='安静',seconds=6,unit='个图形')['id']
        call(s,j.GOAL,id=key,objective='比较听音乐和安静画图，训练个人评分模型')
    else:
        lab.require(sel.isdigit() and 1<=int(sel)<=len(rows),'未选中项目，未修改记录。')
        key=rows[int(sel)-1]['id']
    while True:
        r=choose(s,key)
        print('虚拟实验',key,r['objective'],'· 已完成',r['completed'],'轮')
        step=r['step']
        if step=='wait':tell(r['next']);return
        if step=='collect':
            if ask('下一轮是'+r['next_condition']+'。说“准备好了”开始模拟，或说“暂停”。') not in ('准备好了','开始'):return
            r=collect(s,key)
        if r['pending']:
            answer=ask('第'+str(r['completed']+1)+'轮已采完。条件是'+r['next_condition']+'。顺手程度一到五分，越顺手分越高。完成量单位是'+r['unit']+'。例如说四分，完成五个。想不起来可以说“重做”。')
            if answer=='重做':
                if ask('只撤回这一轮，确认吗？')=='确认':call(s,lab.UNDO,id=key,round=r['completed']+1)
                continue
            try:score,count=parse_score(answer)
            except ValueError as e:tell(str(e));continue
            if ask(f'{score} 分，完成 {count} 个。说“确认”保存，或说“重说”。')=='确认':
                call(s,lab.RATE,id=key,round=r['completed']+1,rating=score,count=count)
        elif step=='train':
            if r['task']:tell(r['task']['message'])
            if ask('已完成至少八轮。用模拟数据免费在本地训练评分模型吗？说“训练”或“暂停”。')!='训练':return
            print(call(s,j.TRAIN,id=key)['message'])
        elif step=='status':
            task=r['task']
            tell(str(task['progress'])+'%，'+task['message'])
            if task['status']=='input_required':
                answer=ask('请说“继续训练”“取消训练”或“暂停”。')
                if answer not in ('继续训练','取消训练'):return
                call(s,j.TRAIN,id=key,task_id=task['task_id'],decision='continue' if answer=='继续训练' else 'cancel')
                if answer=='取消训练':return
                continue
            command=ask('可以说“查看”“取消训练”或“暂停”。暂停仅退出向导。')
            if command=='取消训练':
                print(call(s,j.CANCEL,task_id=task['task_id'])['message'])
                return
            if command!='查看':return
        else:
            m=r['model']
            print('模型平均误差',m['mae'],'分，历史均分误差',m['mean_baseline_mae'],'分。越低越好。模拟不能说明本人表现。')
            tell('模型没有超过历史均分，建议先增加几轮再用。' if m['mae']>=m['mean_baseline_mae'] else '这次误差更小，还需要新数据验证。')
            if step=='review' and ask('要在本机演练部署吗？不上传。说“模拟部署”或“暂停”。')=='模拟部署':
                call(s,ins.DEPLOY,id=key,target='local_mock')
                continue
            if step=='complete':
                result=call(s,ins.INVOKE,id=key,deployment_id=r['deployment']['deployment_id'],round=1)
                tell('本机模拟部署已验证。首轮预测'+str(result['predicted_rating'])+'分。训练内回放只验证能调用。')
            return

def main(argv):
    p=argparse.ArgumentParser()
    p.add_argument('action',choices='new list resume collect score train decide status cancel deploy replay goal skills guide voice worker'.split())
    p.add_argument('value',nargs='?')
    p.add_argument('--id')
    p.add_argument('--review',action='store_true')
    p.add_argument('--codex',action='store_true',help='为本项目创建一个暂停的 Codex 目标')
    p.add_argument('--recorded-round',type=int)
    p.add_argument('--a',default='听音乐')
    p.add_argument('--b',default='安静')
    p.add_argument('--unit',default='个图形')
    a=p.parse_args(argv)
    s=agent.Session()
    try:
        cmd=a.action
        if cmd=='worker':return j.worker(a.value or '')
        if cmd in ('guide','voice'):return guide(s,cmd=='voice')
        if cmd=='list':out=call(s,j.RESUME)
        elif cmd=='skills':out=call(s,j.GUIDES,**({'name':a.value} if a.value else {}))
        elif cmd=='new':
            title=a.value or '比较听音乐和安静画图'
            lab.require(journal.valid(j.GOAL,dict(id='0'*12,objective=title)) and title.strip(),'目标请输入 1–32 字。')
            key=call(s,lab.CREATE,a=a.a,b=a.b,unit=a.unit,seconds=6)['id']
            call(s,j.GOAL,id=key,objective=title)
            out=choose(s,key)
        else:
            r=choose(s,a.id)
            key=r['id']
            if cmd=='resume':out=r
            elif cmd=='collect':out=collect(s,key)
            elif cmd=='score':
                rating,count=parse_score(a.value or '')
                lab.require(a.recorded_round is not None,'用 --recorded-round 指明待评分轮次。')
                out=call(s,lab.RATE,id=key,round=a.recorded_round,rating=rating,count=count)
            elif cmd=='train':out=call(s,j.TRAIN,id=key,review=a.review)
            elif cmd=='decide':
                lab.require(r['task'] and a.value in ('continue','cancel'),'先查任务，再选 continue 或 cancel。')
                out=call(s,j.TRAIN,id=key,task_id=r['task']['task_id'],decision=a.value)
            elif cmd in ('status','cancel'):
                lab.require(r['task'],'尚未启动训练。')
                out=call(s,j.CANCEL if cmd=='cancel' else j.STATUS,task_id=r['task']['task_id'])
            elif cmd=='deploy':out=call(s,ins.DEPLOY,id=key,target='local_mock')
            elif cmd=='replay':
                lab.require(r['deployment'],'还没有模拟部署。')
                out=call(s,ins.INVOKE,id=key,deployment_id=r['deployment']['deployment_id'],round=1)
            elif cmd=='goal':
                if not a.codex:
                    print('/goal '+journey_goal.prompt(key));return
                with lab.edit(s,key) as plan:existing=plan.get('codex_thread')
                thread,status=journey_goal.create(key,existing)
                with lab.edit(s,key,True) as plan:
                    plan.setdefault('codex_thread',thread)
                    out=dict(status=status,thread=plan['codex_thread'],command='codex resume '+plan['codex_thread'])
        print(json.dumps(out,ensure_ascii=False))
    except (EOFError,KeyboardInterrupt):print('已退出。重新打开向导即可从已保存的步骤继续。')
    except (ValueError,OSError,queue.Empty,subprocess.SubprocessError) as e:sys.exit(str(e) or '连接超时，请稍后重试。')
    finally:s.reset()
