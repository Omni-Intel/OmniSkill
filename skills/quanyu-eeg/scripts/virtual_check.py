"""Exercise only synthetic EEG. Never touches a user's Runtime, approvals or hardware."""
import os, sys, tempfile, subprocess, json, time, math, statistics, threading
from pathlib import Path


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


def check(project):
    from unittest.mock import patch
    import runtime_view
    from runtime_home import Home, reopen_settings
    from runtime_app import Analysis
    def wait(fn):
        end=time.monotonic()+15
        while time.monotonic()<end:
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
        try:
            if not reopen_settings('virtual') or src.runtime:raise RuntimeError('复用失败')
            app=launch()
            wait(lambda:app.snapshot()['mode']=='pending')
            ident=src.links.listing()[0]['id']
            src.change({'mode':'virtual'})
            def live():
                wait(lambda:app.snapshot()['mode']=='live')
                t=app.updated
                wait(lambda:app.updated>t)
            live()
            src.change({'mode':'stop'})
            wait(lambda:app.snapshot()['mode']!='live')
            app.change(False)
            app=launch()
            src.change({'mode':'virtual'})
            live()
            if src.links.records:raise RuntimeError('模拟写入了真机权限')
            src.links.decide(ident,'denied')
            live()
            src.change({'mode':'stop'})
            wait(lambda:app.snapshot()['mode']=='denied')
            return dict(source='virtual',isolated=True,reused=True,live_batches_min=2,stop=True,restart=True,virtual_without_grant=True,real_denial_preserved=True)
        finally:
            for app in apps:app.change(False)
            srv.shutdown()
            th.join(5)


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--inside' and os.environ.get('OMNI_QA_HOME')==str(Path.home()):
        code=Path(__file__).resolve().parent
        project=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None
        if project:
            sys.path[:0]=[str(project),str(project/'runtime')]
        else:sys.path.insert(0,str(code))
        print(json.dumps(check(project) if project else measure()))
    else:
        with tempfile.TemporaryDirectory() as tmp:
            env=dict(os.environ,HOME=tmp,USERPROFILE=tmp,OMNI_QA_HOME=tmp)
            subprocess.run([sys.executable,'-IB','-X','utf8',str(Path(__file__).resolve()),'--inside',*[str(Path(a).resolve()) for a in sys.argv[1:]]],env=env,check=True,timeout=90)
