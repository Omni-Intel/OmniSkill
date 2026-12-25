"""Opt-in Codex context. No prompt text is read, logged or copied."""
import argparse,json,os,shlex,sys,tempfile,time
from pathlib import Path
import brain_reference as ref
import brain_hooks as hooks_api

FILE=ref.root()/'context.json'
HINT={'focus':'专注演练，减少无关打扰。','tired':'休息演练，简短回答，避免反复提醒。','sleep':'暂停演练，可建议稍后继续。','unknown':'正常回答。'}

def register(home,brain):
    path=home/'hooks.json'
    if path.is_symlink():
        raise ValueError('已有 Hook 配置是链接，请手动合并。')
    old=path.read_bytes() if path.exists() else None
    data=json.loads(old) if old else {}
    if not isinstance(data,dict) or not isinstance(data.setdefault('hooks',{}),dict):
        raise ValueError('请检查 hooks.json 格式。')
    changed=False
    for event in hooks_api.EVENTS:
        groups=data['hooks'].setdefault(event,[])
        if not isinstance(groups,list):raise ValueError('请检查 '+event+' 配置。')
        args=[sys.executable,'-I','-B',str(brain),'agent','context','hook']
        if event!='UserPromptSubmit':args.append(event)
        cmd=shlex.join(args)
        group={'hooks':[dict(type='command',command=cmd,timeout=10)]}
        if event in ('PreToolUse','PostToolUse'):group['matcher']=hooks_api.MATCH
        existing=next((g for g in groups if isinstance(g,dict) and isinstance(g.get('hooks'),list)
                       if any(isinstance(h,dict) and h.get('command')==cmd for h in g['hooks'])),None)
        if existing is not None:
            previous=dict(group,hooks=[dict(type='command',command=cmd,timeout=4)])
            if existing==previous:
                existing.update(group)
                changed=True
            continue
        groups.append(group)
        changed=True
    if not changed:return
    with tempfile.NamedTemporaryFile('w',dir=home,delete=False) as f:
        json.dump(data,f,ensure_ascii=False,indent=2)
    if old is not None:
        if path.read_bytes()!=old:
            Path(f.name).unlink()
            raise ValueError('配置有变化，已跳过。')
        with tempfile.NamedTemporaryFile(dir=home,prefix='hooks-before-omni-eeg-',delete=False) as b:b.write(old)
    os.replace(f.name,path)

def live_hint(grant,now):
    if not 0<=now-grant['sample_at']<5:return
    vals=grant['bands']+grant['baseline']
    if len(vals)!=4 or not all(type(x) in (int,float) and 0<=x<=1 for x in vals):return
    a,b,u,v=vals
    return (f'全域八导真机，最近两秒信号通过基础检查。α 占比 {a:.1%}，β 占比 {b:.1%}，'
            f'相对本次最初 20 秒有效参考分别变化 {(a-u)*100:+.1f}、{(b-v)*100:+.1f} 个百分点。'
            '本轮回答请参考此摘要。优先直接给结论，复杂步骤分段。无关问题不必复述数据。'
            '频段变化不能判断意愿、情绪或疲劳，不得以此替用户决策。')

def live(port,minutes,mode='auto'):
    import secrets,neural_state
    import brain_lab
    from types import SimpleNamespace
    if not port or not port.startswith(('ble://','serial://')):sys.exit('请指定已核实的真机 --port 端点。')
    from brain_agent import approve
    gen=ref.generation()
    if gen.startswith('pause:'):sys.exit('全域已暂停。')
    if not approve(f'连接八导并在本机采集 {minutes} 分钟？每次发消息，将最近两秒的 α、β 占比及相对本次参考的变化附加到此账号所有已启用全域 Hook 的 Codex 对话，可能发给云模型。仅临时保留最新摘要，不保存原始波形。可随时按 Control+C 停止。'):
        sys.exit('已取消，未采集。')
    start=time.time()
    run=secrets.token_hex(16)
    grant=dict(scenario='live',mode=mode,start=start,until=start+minutes*60,generation=gen,run=run,lifecycle=False)
    with hooks_api.lock():
        if ref.generation()!=gen:sys.exit('授权发生变化。')
        if FILE.exists() and json.loads(FILE.read_text()).get('until',0)>start:sys.exit('已有共享，请先关闭再重试。')
        ref.write(FILE,json.dumps(grant))
    def owner():
        return FILE.is_file() and json.loads(FILE.read_text()).get('run')==run
    estimator=neural_state.Baseline()
    print('请保持静止。先采集 20 秒有效参考。关闭窗口或按 Control+C 停止。',flush=True)
    import contextlib
    try:
        with contextlib.closing(brain_lab.windows(SimpleNamespace(port=port),minutes*60,0)) as stream:
            last=None
            for block in stream:
                now=time.time()
                item=dict(grant)
                if len(block['data'])!=8 or (last is not None and not 1<=now-last<=3.5):
                    estimator=neural_state.Baseline()
                    frame={'quality':'poor'}
                else:
                    frame=estimator.push(block)
                last=now
                valid=frame['quality']=='pass'
                if frame.get('reason')=='ready':
                    item.update(sample_at=now,bands=frame['bands'],baseline=frame['baseline'])
                with hooks_api.lock():
                    if not owner() or gen!=ref.generation() or not start<=time.time()<grant['until']:break
                    item['mode']=json.loads(FILE.read_text()).get('mode','auto')
                    ref.write(FILE,json.dumps(item))
                print('可发送新消息，摘要已更新。' if 'bands' in item else
                      f'建立参考 {len(estimator.pairs)}/10' if valid else '信号不稳，暂停附加。',flush=True)
    finally:
        with hooks_api.lock():
            if owner():FILE.unlink()
        print('本次真机共享已停止。')

def current():
    if not FILE.is_file():return
    grant=json.loads(FILE.read_text())
    now=time.time()
    gen=ref.generation()
    if gen.startswith('pause:') or gen!=grant['generation'] or not grant['start']<=now<grant['until']:return
    scenario=grant['scenario']
    if scenario=='live':
        if 'sample_at' not in grant:return
        return live_hint(grant,now)
    if scenario=='monitor':
        import background_monitor as bg
        state=bg.status()
        if (not state.get('running') or state.get('screen')!='ready' or state.get('quality')!='pass'
            or state.get('run_id')!=grant['run'] or state.get('snooze_until',0)>now):return
        if 'last_check' in state and not 0<=now-state['last_check']<5:return
        if not state.get('demo'):return '真机信号通过基础筛查。不能据此推测心理状态。'
        scenario=state.get('scenario')
    elif scenario in HINT:
        # Refresh the virtual quality gate each turn. The scenario itself is selected by the user.
        import signal_io
        block=signal_io.sim('omni-demo',2,int(now//2))
        if ref.suspect(block) or block['gaps']:return
    if scenario not in HINT:return
    return '虚拟设备 · '+scenario+' · '+HINT[scenario]+' 仅为模拟，不代表本人状态。'

def active(g):
    return (not g['generation'].startswith('pause:') and g['generation']==ref.generation()
            and g['start']<=time.time()<g['until'])

def turn_context():
    with hooks_api.lock():
        if not FILE.exists():return
        grant=json.loads(FILE.read_text())
        if not active(grant):return
        msg=current()
        if current()!=msg or not active(grant):return
        strict=grant.get('mode')=='force'
        if not msg and not strict:return
        text='全域脑电上下文（仅当前轮有效，后续未提供时禁止沿用）：'
        if msg:text+=msg
        if strict:
            if not msg:
                label='【脑电不可用】'
                text+='本轮没有有效摘要，按普通问题回答，禁止沿用历史或推断状态。'
            elif msg.startswith('虚拟设备'):
                label='【虚拟脑电 · '+msg.split(' · ')[1]+'】'
            elif grant['scenario']=='live':label='【真机脑电 · 已获取】'
            else:label='【真机 · 仅信号检查】'
            text+=' 本轮强制参考模式。请仅依据本轮新增信息，在普通聊天最终答复第一行单独原样写 '+label+'，再回答用户。不要把标记写入代码、文件或代拟消息。严格输出格式优先。'
        return text

def mode_status():
    with hooks_api.lock():
        if not FILE.exists():return '已关闭。'
        g=json.loads(FILE.read_text())
        if not active(g):return '共享已过期、暂停或撤销。当前不附加脑电信息。'
        label='强制参考' if g.get('mode')=='force' else '自动参考'
        return label+'，本机有效至 '+time.strftime('%H:%M:%S',time.localtime(g['until']))+'。'+(current() or '当前无有效信号。')+' 尚不能据此确认对话已收到。'

def main(argv):
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['auto','force','live','demo','monitor','status','off','hook','history'])
    p.add_argument('event',nargs='?',choices=hooks_api.EVENTS,default='UserPromptSubmit')
    p.add_argument('--record',action='store_true',help='仅本次虚拟演示记录最近 30 个实验步骤')
    p.add_argument('--scenario',choices=[*HINT,'poor'],default='tired')
    p.add_argument('--minutes',type=int,choices=[1,5,15],default=5)
    p.add_argument('--mode',choices=['auto','force'],default='auto')
    p.add_argument('--port')
    a=p.parse_args(argv)
    if a.action=='live':return live(a.port,a.minutes,a.mode)
    if a.action in ('force','auto'):
        with hooks_api.lock():
            g=json.loads(FILE.read_text()) if FILE.is_file() else None
            if not g or not active(g):sys.exit('没有有效共享。请先选择设备并开启限时共享。')
            g['mode']=a.action
            ref.write(FILE,json.dumps(g,ensure_ascii=False))
        print(mode_status())
        return
    if a.action=='history':
        with hooks_api.lock():
            rows=json.loads(FILE.read_text()).get('nodes',[]) if current() else []
        if not rows:print('本次没有可查看的模拟步骤。')
        for stamp,step,status in rows:print(time.strftime('%H:%M:%S',time.localtime(stamp)),step,status)
        return
    if a.action=='hook':
        if a.event!='UserPromptSubmit':
            print(json.dumps(hooks_api.run(a.event,sys.modules[__name__]),ensure_ascii=False))
            return
        try:
            msg=turn_context()
            if msg:
                print(json.dumps(dict(hookSpecificOutput=dict(hookEventName='UserPromptSubmit',
                    additionalContext=msg)),ensure_ascii=False))
        except (OSError,ValueError,KeyError,TypeError,AttributeError):pass
        return
    if a.action=='off':
        with hooks_api.lock():FILE.unlink(missing_ok=True)
        print('已停止给新消息附加状态。旧对话中已有的内容仍会保留。')
    elif a.action=='status':
        print(mode_status())
    else:
        gen=ref.generation()
        if gen.startswith('pause:'):sys.exit('已全局暂停。恢复后请重新开启。')
        run=None
        scenario=a.scenario
        if a.action=='monitor':
            import background_monitor as bg
            state=bg.status()
            if not state.get('running'):sys.exit('请先开启菜单栏监测。')
            run=state['run_id']
            scenario='monitor'
            if not state.get('demo'):
                from brain_agent import approve
                if not approve('将本次监测的信号筛查通过状态附加到本账号所有启用 Hook 的 Codex 对话？可能传给云模型。最长 %s 分钟。'%a.minutes):
                    sys.exit('未授权。')
        else:
            from brain_agent import Session,STATE
            result=Session(event=scenario).call(STATE)
            if result.get('quality')!='pass':scenario='poor'
        now=time.time()
        with hooks_api.lock():
            ref.write(FILE,json.dumps(dict(mode=a.mode,start=now,until=now+60*a.minutes,generation=gen,scenario=scenario,run=run,
                                           lifecycle=True,record=a.record and a.action=='demo')))
        if a.record and a.action=='demo':print('本机临时记录最近 30 个模拟步骤，关闭共享时清除。')
        print('已设置共享 %s 分钟。发送消息时追加摘要，可能进入云模型。'%a.minutes)
        print(mode_status())
        print('请在 Codex CLI 的 /hooks 检查并信任全域命令。未信任时不会生效。')
