"""Exercise only synthetic EEG. Never touches a user's Runtime, approvals or hardware."""
import os, sys, tempfile, subprocess, json, time, math, statistics, threading
from pathlib import Path
from unittest.mock import patch


def measure():
    from runtime_sources import window
    def score(scene,seed):
        b=window('omni-8ch',scene,seed)
        values=[]
        for ch in b['data']:
            if len(ch)!=500 or max(ch)==min(ch) or not all(map(math.isfinite,ch)):
                return None
            mean=statistics.mean(ch)
            x=[v-mean for v in ch]
            def power(hz):
                phase=[2*math.pi*i*hz/b['hz'] for i in range(len(x))]
                return sum(sum(v*f(t) for v,t in zip(x,phase))**2 for f in (math.cos,math.sin))
            a,beta=power(10),power(20)
            values.append(a/(a+beta))
        return statistics.mean(values)
    levels=[score(scene,i) for scene in ('beta','alpha') for i in range(4)]
    threshold=statistics.mean(levels)
    checks=[(score(scene,i)>threshold)==(scene=='alpha') for scene in ('beta','alpha') for i in range(40,44)]
    rejected=score('poor',99) is None
    if not all(checks) or not rejected:
        raise RuntimeError('模拟对照失败')
    return dict(source='virtual',channels=8,hz=250,seconds_per_window=2,preprocess='remove channel mean',
                metric='10Hz / (10Hz + 20Hz) power',calibration_windows=8,threshold=round(threshold,4),
                holdout_windows=len(checks),correct=sum(checks),flat_rejected=rejected,human=False,model=False)


def simulated_device(spec):
    # The isolated fixture is the device. No write access to an existing Runtime.
    sites=[site for group in spec['regions'] for site in group['sites']]
    import runtime_sources
    default=runtime_sources.virtual_layout
    def declare(names):
        layout=default(names)
        if not spec['reference'] and all(site in layout['sites'] for site in sites):
            return layout
        return dict(sites=dict(zip(sites,names)),reference=spec['reference'],evidence='synthetic')
    return declare


def check_control(project):
    # Isolated synthetic fixture only, not the project server or a real grant.
    import runtime_loader
    from types import ModuleType
    runtime_app=ModuleType('runtime_play')
    runtime_app.__file__=str(Path(__file__).with_name('runtime_play.py'))
    runtime_loader.forward(vars(runtime_app))
    import eeg_input
    from types import SimpleNamespace
    from runtime_view import Sources
    src=Sources()
    src.embedded=True
    spec=eeg_input.load(project/'eeg-input.json')
    game=runtime_app.Session(SimpleNamespace(sources=src),spec)
    events=set()
    triggers=0
    try:
        with patch('runtime_sources.virtual_layout',simulated_device(spec)):
            game.switch('virtual')
        rt=src.active()
        limit=time.monotonic()+18
        while not rt.monitor.names and time.monotonic()<limit:
            time.sleep(.05)
        sites=[s for group in spec['regions'] for s in group['sites']]
        if len(sites)>len(rt.monitor.names) or spec['min_hz']>rt.monitor.hz:
            raise ValueError('内置模拟设备不符合输入要求')
        while time.monotonic()<limit:
            e=game.snapshot()
            if e.get('source')!='virtual' or 'rows' in e:
                raise RuntimeError('控制事件来源异常')
            if e.get('value') is not None and e['event_id'] not in events:
                events.add(e['event_id'])
                if e['state']=='trigger':triggers+=1
            if len(events)>=3 and triggers:break
            time.sleep(.075)
        game.switch('stop')
        if game.snapshot()['state']!='unavailable' or not triggers:
            raise RuntimeError('未看到控制触发或停止失败')
        return dict(schema='omni.assessment.v1',level='L0',source='virtual',events=len(events),
                    triggers=triggers,stop=True,human=False,model=False,scope='control-pipeline-only',
                    controls=list(json.loads((project/'control.json').read_text(encoding='utf8'))),
                    app_id=(project/'app-id.txt').read_text(encoding='utf8').strip())
    finally:
        src.close()


def check(project):
    if (project/'control.json').exists():
        return check_control(project)
    import runtime_view
    from runtime_home import Home, reopen_settings
    from runtime_app import Analysis
    def wait(fn):
        end=time.monotonic()+15
        while time.monotonic()<end:
            # Simulate the console decision only for this in-process synthetic fixture.
            if src.runtime and src.runtime.stream.source=='virtual':
                for row in src.access.listing(src):
                    if row['name'].split(' · ')[0]=='isolated QA' and row['scope']=='raw' and row['status']=='pending':
                        src.access.decide(src,dict(id=row['id'],allow=True))
            if fn():return
            time.sleep(.08)
        raise RuntimeError('未通过 '+fn.__code__.co_names.__repr__())
    ready=threading.Event()
    http=runtime_view.ThreadingHTTPServer
    servers=[]
    def server(*args):
        servers.append(http(*args))
        return servers[-1]
    with patch.object(runtime_view,'ThreadingHTTPServer',server),patch.object(runtime_view.webbrowser,'open',side_effect=lambda url:ready.set() or True):
        th=threading.Thread(target=runtime_view.open_view,daemon=True)
        th.start()
        if not ready.wait(5):raise RuntimeError('模拟服务未启动')
        srv=servers[0]
        src=srv.sources
        apps=[]
        def launch():
            app=Home('isolated QA',Analysis)
            apps.append(app)
            return app
        def start_virtual():
            path=project/'eeg-input.json'
            import eeg_input
            spec=eeg_input.load(path) if path.exists() else eeg_input.DEFAULT
            with patch('runtime_sources.virtual_layout',simulated_device(spec)):
                src.change({'mode':'virtual'})
            sites=[s for g in spec['regions'] for s in g['sites']]
            if not sites and not spec['reference']:return
            wait(lambda:bool(src.runtime.monitor.names))
            rt=src.runtime
            if len(sites)>len(rt.monitor.names) or spec['min_hz']>rt.monitor.hz:
                raise ValueError('内置模拟设备无法满足此输入声明')
        try:
            if not reopen_settings('virtual') or src.runtime:raise RuntimeError('复用失败')
            app=launch()
            start_virtual()
            def live():
                wait(lambda:app.snapshot()['mode']=='live')
                t=app.updated
                wait(lambda:app.updated>t)
            live()
            src.change({'mode':'stop'})
            wait(lambda:app.snapshot()['mode']!='live')
            app.change(False)
            app=launch()
            start_virtual()
            live()
            second=launch()
            wait(lambda:second.snapshot()['mode']=='live' and app.snapshot()['mode']=='live')
            src.change({'mode':'stop'})
            wait(lambda:all(a.snapshot()['mode']!='live' for a in apps))
            return dict(source='virtual',isolated=True,reused=True,live_batches_min=2,stop=True,restart=True,simulated_grant=True,concurrent_readers=True)
        finally:
            for app in apps:app.change(False)
            srv.shutdown()
            th.join(5)


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--inside' and os.environ.get('OMNI_QA_HOME')==str(Path.home()):
        code=Path(__file__).resolve().parent
        project=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None
        sys.path.insert(0,str(code))
        import runtime_loader as loader
        candidate=Path(os.environ['OMNI_QA_RUNTIME'])
        root=loader.check(candidate,loader.discover(candidate.parent))
        loader.activate=lambda:root
        sys.path.insert(0,str(root))
        if project and not (project/'control.json').exists():sys.path.insert(0,str(project))
        print(json.dumps(check(project) if project else measure()))
    else:
        with tempfile.TemporaryDirectory() as tmp:
            sys.path.insert(0,str(Path(__file__).resolve().parent))
            import runtime_loader
            env=dict(os.environ,OMNI_QA_RUNTIME=str(runtime_loader.activate()),HOME=tmp,USERPROFILE=tmp,OMNI_QA_HOME=tmp)
            subprocess.run([sys.executable,'-IB','-X','utf8',str(Path(__file__).resolve()),'--inside',*[str(Path(a).resolve()) for a in sys.argv[1:]]],env=env,check=True,timeout=90)
