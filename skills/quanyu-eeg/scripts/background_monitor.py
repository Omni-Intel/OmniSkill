"""Independent, per-login macOS monitor. No network, no persistent samples."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import queue
import subprocess
import sys
import threading
import time

import brain_journal as journal
import brain_reference as ref
import signal_io

START='start_brain_monitor'
STOP='stop_brain_monitor'
STATUS='get_monitor_status'
SET='set_reminder_policy'
SNOOZE='snooze_reminder'
TOOLS={
    START:'本人明确要求后启动独立 Mac 菜单栏提醒。与对话分离，不保留波形。模拟 tired 为预设场景；真机需本机确认。',
    STOP:'停止本机账号的全域后台提醒，关闭菜单栏和提示。不会停止其他独立实验。',
    STATUS:'查询本机后台提醒、信号初筛、延后截止时间及桌面显示回执，不返回脑电值。',
    SET:'调整本机常驻提醒的持续阈值、冷却和延后时长（秒）。保留至下次，真机和模拟分开。',
    SNOOZE:'延后当前后台提醒，信号恢复且条件仍成立才会再次提醒。'
}
def integer(lo,hi):
    return dict(type='integer',minimum=lo,maximum=hi)
RULES=dict(trigger_seconds=integer(6,3600),cooldown_seconds=integer(10,86400),
           snooze_seconds=integer(5,7200))
journal.OPTIONAL.update({SET:RULES,SNOOZE:dict(seconds=integer(5,7200)),
    START:dict(duration_seconds=integer(10,86400),scenario=dict(type='string',enum=['tired','focus','unknown','poor'],description='仅虚拟设备，tired 用于模拟提醒'))})
ROOT=Path(__file__).resolve().parent


def directory():
    return ref.root()/'monitor'


def name():
    return 'cn.quanyu.eeg.monitor.'+hashlib.sha256(str(directory()).encode()).hexdigest()[:12]


def domain():
    return 'gui/'+str(os.getuid())


def read(key):
    try:
        return json.loads((directory()/key).read_text())
    except FileNotFoundError:
        return {}


def save(key,value):
    ref.write(directory()/key,json.dumps(value,ensure_ascii=False))


@contextmanager
def lock(key='control'):
    ref.prepare()
    directory().mkdir(mode=0o700,exist_ok=True)
    if directory().is_symlink():
        raise ValueError('监测目录不可用。')
    with (directory()/key).open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        yield


def defaults(mode):
    return dict(trigger_seconds=6 if mode=='demo' else 180,cooldown_seconds=1800,snooze_seconds=600)


def policy(mode):
    return {**defaults(mode),**read(mode+'-policy')}


def ctl(*args):
    return subprocess.run(['/bin/launchctl',*args],capture_output=True,text=True,timeout=10)


def status():
    state=read('status')
    cfg=read('run')
    alive=(cfg.get('enabled') and state.get('run_id')==cfg.get('run_id')
           and state.get('running') and 0<=time.time()-state.get('heartbeat',0)<6
           and cfg.get('generation')==ref.generation())
    if not alive:
        return dict(running=False,status='stopped' if not cfg.get('enabled') else 'unavailable',
                    last_result=state.get('last_result'),reason=state.get('reason'))
    return {**state,'policy':policy(cfg['mode']),'snooze_until':cfg.get('snooze_until',0)}


def unload():
    target=domain()+'/'+name()
    if ctl('print',target).returncode==0:
        ctl('bootout',target)
        for _ in range(60):
            if ctl('print',target).returncode:
                return
            time.sleep(.05)
        raise ValueError('服务还在退出，请稍后重试。')


def start(session,args):
    mode=session.mode
    duration=args.get('duration_seconds',0 if mode=='demo' else 1800)
    if mode=='sdk':
        if 'scenario' in args:
            raise ValueError('真机不能混入虚拟情景。')
        if duration>3600:
            raise ValueError('真机单次最多一小时，到期需重新确认。')
        if not session.consent(f'在后台连接全域八导 {duration} 秒？即使切换助手也会继续。信号变化仅作休息询问。菜单栏「全域」可随时停止。不保存波形。'):
            raise ValueError('未授权，未启动。')
        import omni_device
        omni_device.board_api()
    with lock():
        if session.generation!=ref.generation() or ref.generation().startswith('pause:'):
            raise ValueError('已暂停，未启动。')
        existing=status()
        if existing['running']:
            return dict(existing,already_running=True,message='已有服务，未重复启动或更改来源。')
        unload()
        token=os.urandom(8).hex()
        cfg=dict(run_id=token,enabled=True,mode=mode,event=args.get('scenario',session.event) if mode=='demo' else None,
                 generation=session.generation,until=time.time()+duration if duration else 0)
        save('run',cfg)
        # A real device endpoint is scoped to this run. It is never included in status.
        if session.port:
            save('device',dict(port=session.port))
        plist=directory()/'service.plist'
        spec=dict(Label=name(),ProgramArguments=[sys.executable,'-I','-B',str(ROOT/'brain'),'agent','monitor','worker',token],
                  RunAtLoad=True,ProcessType='Interactive',EnvironmentVariables={'HOME':str(Path.home())},
                  ThrottleInterval=5,KeepAlive={'SuccessfulExit':False} if mode=='demo' else False)
        ref.write(plist,plistlib.dumps(spec).decode())
        try:
            result=ctl('bootstrap',domain(),str(plist))
            if result.returncode:
                raise ValueError('无法注册本次登录的后台服务。请在已登录的 Mac 桌面运行。')
            for _ in range(100):
                result=status()
                if result['running']:
                    return result
                if not read('run').get('enabled'):
                    break
                time.sleep(.1)
            raise ValueError('后台未就绪，请检查菜单栏组件和安装路径。')
        except BaseException:
            save('run',dict(enabled=False))
            (directory()/'device').unlink(missing_ok=True)
            unload()
            raise


def control(s,name_,args):
    if name_==STATUS:
        return status()
    if name_==START:
        return start(s,args)
    with lock():
        cfg=read('run')
        if name_==STOP:
            with lock('snooze-lock'):
                save('run',dict(enabled=False))
            (directory()/'device').unlink(missing_ok=True)
            unload()
            return dict(running=False,status='stopped',decision='stop')
        if name_==SET:
            if not args:
                raise ValueError('请至少指定一个时长。')
            if s.port and (args.get('trigger_seconds',60)<60 or args.get('cooldown_seconds',300)<300):
                raise ValueError('真机持续阈值至少 60 秒，冷却至少 300 秒。')
            updated={**policy(s.mode),**args}
            save(s.mode+'-policy',updated)
            return dict(source=s.mode,policy=updated,applied_to_running=bool(status()['running'] and cfg['mode']==s.mode))
        if not status()['running']:
            raise ValueError('当前没有运行中的后台服务。')
        delay=args.get('seconds',policy(cfg['mode'])['snooze_seconds'])
        with lock('snooze-lock'):
            cfg=read('run')
            if not cfg.get('enabled'):
                raise ValueError('后台服务已结束。')
            cfg['snooze_until']=time.time()+delay
            save('run',cfg)
        return dict(snooze_until=cfg['snooze_until'],seconds=delay)


def run(s,name_,args):
    if not journal.valid(name_,args):
        return dict(error='参数无效，请核对秒数范围。')
    try:
        return control(s,name_,args)
    except (OSError,ValueError,RuntimeError,subprocess.TimeoutExpired) as e:
        return dict(error=str(e) if isinstance(e,ValueError) else '无法启动或控制服务，请检查本机安装与权限。')


class Gate:
    """Trigger only on consecutive eligible windows. Skip missed time after sleep."""
    def __init__(self):
        self.reset()
        self.last=None

    def reset(self):
        self.streak=0
        from neural_state import Baseline
        self.estimator=Baseline()
        self.direction=0

    def update(self,block,event):
        state=self.estimator.push(block)
        if state['quality']!='pass':
            self.reset()
            return 'poor_signal'
        if event is not None:
            direction=int(event=='tired')
        elif state['reason']!='ready':
            return 'calibrating'
        else:
            diff=state['alpha_delta_pp']
            direction=1 if diff>=10 else -1 if diff<=-10 else 0
        self.streak=(self.streak+2 if self.direction==direction else 2) if direction else 0
        self.direction=direction
        return 'pass'

    def due(self,now,rules,until):
        if self.streak<rules['trigger_seconds']:
            return False
        if until:
            return now>=until
        return self.last is None or now-self.last>=rules['cooldown_seconds']


def sdk_stream(cfg,port,messages,halt):
    try:
        from brain_lab import windows
        from types import SimpleNamespace
        stream=windows(SimpleNamespace(port=port),max(2,int(cfg['until']-time.time())//2*2),0)
        for block in stream:
            if halt.is_set():
                break
            messages.put(('block',block,time.time()))
    except Exception:
        pass
    finally:
        messages.put(('disconnected',None,time.time()))


def worker(token):
    cfg=read('run')
    if not cfg.get('enabled') or cfg['run_id']!=token or cfg['generation']!=ref.generation():
        return
    mode=cfg['mode']
    demo=mode=='demo'
    panel=subprocess.Popen([str(ROOT/'MonitorPanel')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
    messages=queue.Queue()
    halt=threading.Event()
    def listen():
        for line in panel.stdout:
            messages.put((line.strip(),None,time.time()))
        messages.put(('exit',None,time.time()))
    threading.Thread(target=listen,daemon=True).start()
    def send(line):
        print(line,file=panel.stdin,flush=True)
    state=dict(run_id=token,pid=os.getpid(),source=mode,demo=demo,scenario=cfg.get('event'),
               started=time.time(),expires=cfg['until'],windows=0,running=False,quality='waiting',
               triggered=0,displayed=0,screen='starting',last_result=None)
    port=read('device').get('port') if not demo else None
    if not demo:
        (directory()/'device').unlink(missing_ok=True)
        if not port:
            panel.terminate()
            return
        threading.Thread(target=sdk_stream,args=(cfg,port,messages,halt),daemon=True).start()
    gate=Gate()
    next_tick=time.monotonic()+2
    last_sample=time.time()
    hide_at=0
    last_status=0
    previous_delay=None
    previous_until=0
    reason='stopped'
    title='模拟' if demo else '八导'
    try:
        while True:
            cfg=read('run')
            now=time.time()
            if cfg.get('run_id')!=token or not cfg.get('enabled') or cfg['generation']!=ref.generation():
                break
            if cfg['until'] and now>=cfg['until']:
                reason='expired'
                break
            rules=policy(mode)
            until=cfg.get('snooze_until',0)
            delay=rules['snooze_seconds']
            if previous_delay!=delay:
                send('delay '+(str(delay//60)+' 分钟' if delay%60==0 else str(delay)+' 秒')+'后提醒')
                previous_delay=delay
            if (hide_at and now>=hide_at) or until!=previous_until:
                send('hide')
                hide_at=0
                previous_until=until
                if until>now:
                    state['last_result']='snoozed'
            if now-last_sample>=5:
                gate.reset()
                state['quality']='waiting'
                if hide_at:
                    send('hide')
                    hide_at=0
            if demo and time.monotonic()>=next_tick:
                next_tick=max(next_tick+2,time.monotonic()+.5)
                block=signal_io.sim('omni-demo',2,state['windows']+9)
                if cfg['event']=='poor':
                    block['data'][0]=[0]*len(block['t'])
                messages.put(('block',block,now))
            try:
                event,data,stamp=messages.get(timeout=.15)
            except queue.Empty:
                event=None
            if event in ('exit','stop','disconnected'):
                reason=event
                break
            if event in ('ready','locked'):
                state.update(screen=event,running=True)
                if event=='ready':
                    state['last_result']='monitoring'
                    next_tick=time.monotonic()+2
                gate.reset()
                hide_at=0
                last_status=0
            elif event=='later':
                with lock('snooze-lock'):
                    current=read('run')
                    if current.get('run_id')==token:
                        current['snooze_until']=time.time()+delay
                        save('run',current)
                state['last_result']='snoozed'
                hide_at=0
            elif event in ('visible','hidden','dismiss'):
                state['last_result']=event
                if event=='hidden':
                    state['reason']='系统未确认窗口可见'
                if event=='visible':
                    state['displayed']+=1
                    state['shown_at']=stamp
                last_status=0
            elif event=='block' and now-stamp<3:
                last_sample=stamp
                state['windows']+=1
                state['quality']=gate.update(data,cfg['event'])
                state['last_check']=stamp
                if state['quality']=='poor_signal':
                    state['last_result']='suppressed_poor_signal'
                if state['quality']!='pass' and hide_at:
                    send('hide')
                    hide_at=0
                if gate.due(now,rules,until) and (not hide_at or until):
                    if state['screen']=='locked':
                        state['last_result']='suppressed_locked'
                    elif state['screen']=='ready' and cfg==read('run') and cfg['generation']==ref.generation():
                        send('show '+('虚拟测试 · 要不要放下手头的事，休息一会儿？' if demo else '信号出现持续变化。你感觉累了吗？要不要歇一会儿？'))
                        state['triggered']+=1
                        state['triggered_at']=time.time()
                        state['last_result']='requested'
                        gate.last=now
                        hide_at=now+10
                        if until:
                            with lock('snooze-lock'):
                                if cfg==read('run'):
                                    cfg.pop('snooze_until',None)
                                    save('run',cfg)
                last_status=0
            if now-last_status>=1:
                state['heartbeat']=time.time()
                state['eligible_seconds']=gate.streak
                save('status',state)
                last_status=now
                label='已延后' if until>now else '信号异常' if state['quality']=='poor_signal' else '监测中'
                send('state 全域 · '+title+' · '+label)
    finally:
        halt.set()
        if panel.poll() is None:
            panel.terminate()
        state.update(running=False,reason=reason)
        if read('run').get('run_id')==token:
            save('status',state)
            save('run',dict(enabled=False))
            (directory()/'device').unlink(missing_ok=True)


def main(argv):
    from brain_agent import Session
    if len(argv)==2 and argv[0]=='worker':
        worker(argv[1])
        return
    parser=argparse.ArgumentParser(prog='brain agent monitor')
    parser.add_argument('action',choices=['start','stop','status','policy','snooze'])
    parser.add_argument('--demo',choices=['tired','focus','poor','unknown'],default='tired')
    for key in [*RULES,'duration_seconds','seconds']:
        parser.add_argument('--'+key.replace('_','-'),type=int)
    args=vars(parser.parse_args(argv))
    session=Session(event=args.pop('demo'))
    tool=dict(start=START,stop=STOP,status=STATUS,policy=SET,snooze=SNOOZE)[args.pop('action')]
    result=session.call(tool,{k:v for k,v in args.items() if v is not None})
    if result.get('running'):
        print('全域 · 后台监测已运行。'+('虚拟设备演示，没有读取本人脑电。' if result.get('demo') else '真机信号变化不能确认疲劳。'))
        print('可关闭本窗口。菜单栏「全域」可延后提醒或停止。')
        rule=result['policy']
        print('每 2 秒检查一次，已检查',result['windows'],'次，桌面确认显示',result['displayed'],'次。')
        if result.get('screen')=='locked':
            print('当前已锁屏，解锁后重新检查，期间不弹出。')
        if result.get('scenario')=='tired':
            print(f"虚拟提醒阈值 {rule['trigger_seconds']} 秒，冷却 {rule['cooldown_seconds']} 秒。")
    if result.get('status')=='stopped':
        print('后台监测已停止。')
    if not sys.stdout.isatty() or 'status' not in result and not result.get('running'):
        print(json.dumps(result,ensure_ascii=False))
    if 'error' in result:
        raise SystemExit(1)
