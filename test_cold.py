"""Cold installation and real-time virtual lifecycle, isolated per execution."""
import argparse,json,os,platform,subprocess,sys,time
from pathlib import Path

def require(ok,msg):
    if not ok:
        raise RuntimeError(msg)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    home=out/'clean'
    home.mkdir()
    win=os.name=='nt'
    root=home/'.quanyu-eeg/runtime'
    owner=root/'session.json'
    skill=home/('.config/opencode' if win else '.workbuddy')/'skills/quanyu-eeg'
    brain=skill/'scripts/brain'
    env=dict(os.environ,HOME=str(home),USERPROFILE=str(home),CODEX_HOME=str(home/'.codex'))
    env.pop('OMNI_CLIENT_FILE',None)
    evidence=dict(platform=platform.platform(),python=platform.python_version(),source='virtual',
                  human=False,agent_ui=False,hardware=False,cases={})
    def record(name,**fields):
        evidence['cases'][name]=dict(passed=True,**fields)
        (out/'cold.json').write_text(json.dumps(evidence,indent=2),encoding='utf8')
        print(name,'PASS',flush=True)
    def run(*args,deny=False):
        r=subprocess.run([sys.executable,'-IB','-X','utf8',*map(str,args)],cwd=home,env=env,
                         capture_output=True,encoding='utf8',timeout=50)
        require((r.returncode==2 if deny else r.returncode==0),r.stderr[-400:] or 'unexpected exit '+str(r.returncode))
        return r.stdout
    def call(*args,deny=False):
        data=json.loads(run(brain,'runtime',*args,deny=deny))
        if deny:
            require(data['abstain'] and 'bands' not in data,'not denied')
        return data
    def until(fn,timeout=35):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            x=fn()
            if x:return x
            time.sleep(.45)
        raise RuntimeError('timed out')
    def ready():
        x=call('state')
        return x if x['reason']=='ready' and not x['abstain'] and 'bands' in x else None
    def ensure(seconds):
        return call('ensure','--virtual','--confirm','--seconds',seconds)
    require(not any(home.iterdir()),'not empty')
    run(Path(__file__).resolve().with_name('install_global.py'),'--opencode' if win else '--workbuddy')
    require(brain.is_file() and 'omni-8ch' in call('capabilities')['virtual'] and not owner.exists()
            and not (home/'.quanyu-eeg/models').exists(),'install')
    record('R1',empty_home=True,bundled=True)
    call('ensure','--virtual',deny=True)
    call('ensure','--confirm',deny=True)
    call('state',deny=True)
    require(not owner.exists(),'unexpected start')
    record('R2',refused=True)
    try:
        t=time.monotonic()
        first=ensure(120)
        require(first['lifecycle']=='started' and first['source']=='virtual' and first['abstain'],'startup')
        current=until(ready)
        sid=first['session_id']
        require(current['session_id']==sid and current['baseline_windows']==10,'calibration')
        record('R3',session=sid,ready_seconds=round(time.monotonic()-t,2))
        again=ensure(300)
        require(again['lifecycle']=='reused' and again['session_id']==sid and
                again['session_expires_at']==first['session_expires_at'],'renewed')
        def advanced():
            x=ready()
            return x if x and x['sequence']>current['sequence'] and x['measured_at']>current['measured_at'] else None
        nxt=until(advanced,10)
        require(nxt['session_id']==sid,'session changed')
        record('R4',sequence=[current['sequence'],nxt['sequence']],extended=False)
        a,b=[call('grant',n,'--scopes','state','--seconds',60) for n in ('agent-a','tool-b')]
        def read(c,deny=False):return call('--client-file',c['client_file'],'state',deny=deny)
        require(read(a)['session_id']==read(b)['session_id']==sid,'sharing')
        call('--client-file',a['client_file'],'ensure','--virtual','--confirm',deny=True)
        require(call('revoke',a['client_id'])['revoked'],'revocation')
        read(a,True)
        require(read(b)['session_id']==sid,'other client lost')
        for tag in ('happy','sad','drifting','tired'):
            call('simulate',tag)
            frame=read(b)
            require(frame['simulated_input']['code']==tag and frame['simulated_input']['origin']=='scripted'
                    and frame['model_abstain'] and frame['probability'] is None,'simulated tag')
        record('R5',independent_clients=2,revoked=1,scripted_tags=4)
        for scene in ('poor','disconnect','reconnect'):
            x=call('simulate',scene)
            require(x['abstain'] and 'bands' not in x and 'simulated_input' not in x,scene)
        for _ in range(10):call('simulate','normal')
        require(until(ready,8)['session_id']==sid,'recovery')
        record('R6',recalibrated=True,recovery='injected windows')
        call('stop')
        until(lambda:not owner.exists() and not Path(b['client_file']).exists(),6)
        call('state',deny=True)
        record('R7',stopped=True)
        short=ensure(4)
        require(short['session_id']!=sid,'reused old session')
        read(b,True)
        until(lambda:not owner.exists(),9)
        call('state',deny=True)
        record('R8',expired=True,new_session=short['session_id'])
    finally:
        if owner.exists():call('stop')

if __name__=='__main__':main()
