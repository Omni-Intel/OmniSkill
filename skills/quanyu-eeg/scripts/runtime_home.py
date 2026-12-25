"""Home page and connection lifecycle for a local Skill app."""
import argparse
import http.client
import http.server
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time
import webbrowser

from runtime_client import follow, app_identity

HERE=Path(__file__).resolve().parent
MESSAGES={
    'offline':'点击「设置」打开 Runtime，选择设备并开始采集。',
    'pending':'打开「设置」即可开始模拟，首次连接真机时一并确认读取。',
    'denied':'真机读取已撤销，可在「设置」中重新允许。虚拟设备仍可使用。',
    'waiting':'等待 Runtime 开始采集或恢复信号。',
    'disabled':'已暂停应用读取。Runtime 仍可独立运行。',
    'connecting':'正在查找本机 Runtime…',
    'live':'已连接',
}


def reopen_settings(source=None,app=None,embedded=False):
    # Runtime opens its own privileged URL. The app never receives that URL.
    try:
        info=json.loads((Path.home()/'.quanyu-eeg/links/service.json').read_text())
        conn=http.client.HTTPConnection('127.0.0.1',int(info['port']),timeout=3)
        try:
            import hmac
            nonce=secrets.token_hex(16)
            prefix='webview:' if embedded else 'open:'
            proof=hmac.digest(info['boot'].encode(),(prefix+nonce).encode(),'sha256').hex()
            conn.request('POST','/v1/native-settings' if embedded else '/v1/settings',json.dumps(dict(nonce=nonce,proof=proof,source=source,app=app)))
            response=conn.getresponse()
            status=response.status
            if embedded and status==429:
                raise RuntimeError('设置页打开过于频繁，请稍等 15 秒后重试。')
            if embedded and status!=200:
                raise RuntimeError('当前 Runtime 不支持应用内设置。请在原设置页完成采集并退出旧版 Runtime，再点「设置」。')
            if status==200:
                if embedded:
                    ticket=json.loads(response.read(512))['ticket']
                    # Only the launcher's private pipe receives this single-use ticket.
                    print('OMNI_SETTINGS '+str(int(info['port']))+' '+ticket+' '+(app or ''),flush=True)
                return True
            if status==503:
                raise RuntimeError('浏览器未能打开，请检查默认浏览器后重试。')
        finally:
            conn.close()
    except (OSError,ValueError,KeyError,http.client.HTTPException):
        pass
    return False


def open_settings(source=None,app=None,embedded=False):
    if os.environ.get('OMNI_CLIENT_FILE'):
        raise ValueError('只读客户端不能控制设备')
    if reopen_settings(source,app,embedded):
        return 'reused'
    candidates=[HERE/'runtime'/'runtime_direct.py',HERE/'runtime_direct.py',
                Path.home()/'.workbuddy/skills/quanyu-eeg/scripts/runtime_direct.py',
                Path.home()/'.agents/skills/quanyu-eeg/scripts/runtime_direct.py']
    script=next((p for p in candidates if p.is_file()),None)
    if not script:
        raise ValueError('缺少 Runtime，请使用包含运行组件的完整应用包。')
    py=script.parent.parent/'.eeg-env'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    # Redirect all inherited handles so an OpenCode run can finish on Windows.
    options=({'creationflags':subprocess.CREATE_NEW_PROCESS_GROUP | 0x00000008}
             if os.name=='nt' else {'start_new_session':True})
    cmd=[str(py) if py.is_file() else sys.executable,'-IB','-X','utf8',str(script),'--no-open']
    if source:
        cmd.extend(['--source',source])
    proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL,close_fds=True,**options)
    for _ in range(100):
        if reopen_settings(source,app,embedded):
            return 'started' if proc.poll() is None else 'reused'
        if proc.poll() is not None:
            break
        time.sleep(.1)
    raise ValueError('Runtime 未能打开设置页，请检查启动环境后重试，不要关闭其他应用。')


class Home:
    def __init__(self,name,analyzer):
        self.name,self.analyzer=name,analyzer
        self.lock=threading.Lock()
        self.generation=0
        self.stop=threading.Event()
        self.fingerprint=''
        self.updated=0
        self.state={'mode':'connecting','note':MESSAGES['connecting']}
        self.seen=time.monotonic()
        self.change(True)

    def change(self,enabled):
        with self.lock:
            self.stop.set()
            self.stop=threading.Event()
            self.generation+=1
            mode='connecting' if enabled else 'disabled'
            self.state=dict(mode=mode,note=MESSAGES[mode])
            if enabled:
                threading.Thread(target=self.read,args=(self.stop,),daemon=True).start()

    def read(self,stop):
        analyzer=self.analyzer()
        def notify(mode,ident):
            with self.lock:
                if not stop.is_set():
                    self.fingerprint=ident
                    self.state=dict(mode=mode,note=MESSAGES[mode])
        def consume(frame):
            nonlocal analyzer
            if frame is None:
                analyzer=self.analyzer()
                with self.lock:
                    if not stop.is_set():
                        self.generation+=1
                        self.state=dict(mode='waiting',note=MESSAGES['waiting'])
                return
            state=analyzer.add(frame)
            with self.lock:
                if not stop.is_set():
                    self.updated=time.monotonic()
                    self.state=state
        try:
            follow(self.name,HERE,consume,notify,stop)
        except Exception:
            with self.lock:
                if not stop.is_set():
                    self.state=dict(mode='error',note='应用读取失败，请检查本机权限并重试。')

    def snapshot(self):
        with self.lock:
            self.seen=time.monotonic()
            state=self.state.copy()
            if state['mode']=='live':
                age=self.seen-self.updated
                if age>1.8:
                    state=dict(mode='waiting',note='等待新样本，旧读数已清空。')
                else:
                    state['age_sec']=round(age,1)
            return dict(state,generation=self.generation,fingerprint=self.fingerprint,name=self.name)


class Page(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def reply(self,body):
        html=isinstance(body,bytes)
        if not html:
            body=json.dumps(body,allow_nan=False).encode()
        self.send_response(200)
        self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; form-action 'none'")
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        return self.headers.get('Host')==self.server.host and self.headers.get('X-Night')==self.server.nonce

    def do_GET(self):
        if self.headers.get('Host')!=self.server.host:
            return self.send_error(403)
        if self.path=='/':
            return self.reply(self.server.html.read_bytes().replace(b'__APP_KEY__',self.server.nonce.encode()))
        if self.path=='/state' and self.allowed():
            return self.reply(self.server.app.snapshot())
        self.send_error(403)

    def do_POST(self):
        if not self.allowed() or self.headers.get('Origin')!='http://'+self.server.host:
            return self.send_error(403)
        if self.path=='/settings':
            try:
                open_settings(app=app_identity(self.server.app.name,HERE)[1],embedded=self.server.embedded)
            except (ValueError,OSError,RuntimeError) as exc:
                return self.reply(dict(error=str(exc)))
        elif self.path in ('/disconnect','/connect'):
            self.server.app.change(self.path=='/connect')
        else:
            return self.send_error(404)
        self.reply({})


def launch(name,analyzer,html,port=0):
    if (HERE/'app-id.txt').is_file() and (HERE/'app-name.txt').is_file():
        name=(HERE/'app-name.txt').read_text(encoding='utf8').strip()
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=port)
    parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args()
    try:
        server=http.server.ThreadingHTTPServer(('127.0.0.1',args.port),Page)
    except OSError:
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Page)
    with server:
        server.embedded=args.no_browser and os.environ.get('OMNI_MAC_WEBVIEW')=='1'
        parent=os.getppid()
        server.app=Home(name,analyzer)
        server.html=HERE/html
        server.host='127.0.0.1:'+str(server.server_port)
        server.nonce=secrets.token_urlsafe(24)
        url='http://'+server.host+'/'
        print(url,flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.timeout=.5
            while (os.getppid()==parent if server.embedded else time.monotonic()-server.app.seen < 120):
                server.handle_request()
        except KeyboardInterrupt:
            pass
        finally:
            server.app.change(False)
