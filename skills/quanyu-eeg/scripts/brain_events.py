"""Local stdio negotiation and privacy-limited Events adapter."""
import datetime, json, os, shutil, subprocess, sys, tempfile, threading, time, uuid
from pathlib import Path


def preface():
    # No read-ahead: the SDK inherits the remaining frames on stdin.
    with os.fdopen(os.dup(0),'rb',buffering=0) as stream:
        first=stream.readline(1048576)
    try:
        request=json.loads(first)
        version=request.get('params',{}).get('_meta',{}).get('io.modelcontextprotocol/protocolVersion')
        if request.get('method')!='server/discover' and version!='2026-07-28':
            return first
    except (ValueError,RecursionError,AttributeError):
        return first
    root=Path(__file__).resolve().parent
    for node in (shutil.which('node'),'/Applications/ChatGPT.app/Contents/Resources/node','/opt/homebrew/bin/node'):
        if not node or not Path(node).is_file() or not (root/'mcp_events.cjs').is_file():
            continue
        try:
            major=subprocess.check_output([node,'-p','process.versions.node.split(".")[0]'],timeout=3)
            if int(major)<20:
                continue
            with tempfile.TemporaryFile() as f:
                f.write(first)
                f.seek(0)
                os.set_inheritable(f.fileno(),True)
                os.execv(node,[node,str(root/'mcp_events.cjs'),str(f.fileno()),sys.executable,
                               '-I','-B',str(root/'brain'),'agent','serve','--events-worker',*sys.argv[3:]])
        except (OSError,ValueError,subprocess.SubprocessError):
            continue
    return first


EVENTS={
    'rest_check':('brain.rest.check','要不要停一下，休息一会儿？'),
    'signal_ready':('brain.signal.ready','信号通过基础检查。'),
    'poor_signal':('brain.signal.degraded','信号不稳，暂停判断。'),
    'alpha_change':('brain.alpha.changed','α 占比持续变化。'),
    'disconnected':('brain.device.disconnected','采集中断，请检查连接。')
}


def bind(session,send):
    import background_monitor as bg
    import brain_lab as lab
    stop=threading.Event()
    def publish(kind,origin='watch',at=None):
        if kind not in EVENTS or not lab.fresh(session):
            return
        name,hint=EVENTS[kind]
        now=time.time() if at is None else at
        stamp=datetime.datetime.fromtimestamp(now,datetime.timezone.utc).isoformat(timespec='milliseconds')
        if session.mode=='demo':
            hint='虚拟测试 · '+hint
        send(dict(kind='local-event',generation=session.generation,name=name,eventId=uuid.uuid4().hex,timestamp=stamp.replace('+00:00','Z'),
                  data=dict(source=session.mode,origin=origin,expires_at_unix=int(now+5),hint=hint)))
    session.publish=publish
    def monitor():
        last=time.time()
        while not stop.wait(.5) and lab.fresh(session):
            state=bg.status()
            at=state.get('triggered_at',0)
            if not state.get('running') or not state.get('demo') or at<=last:
                continue
            last=at
            if (state.get('screen')=='ready' and state.get('quality')=='pass'
                    and state.get('snooze_until',0)<=time.time() and 0<=time.time()-at<5):
                publish('rest_check','monitor',at)
    def listen():
        if session.mode=='demo' and not getattr(session,'monitor_listener',None):
            session.monitor_listener=threading.Thread(target=monitor,daemon=True)
            session.monitor_listener.start()
    session.listen_monitor=listen
    return stop
