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

from runtime_client import follow, desktop_service

HERE=Path(__file__).resolve().parent
MESSAGES={
    'offline':'点击「设置」打开 Runtime，选择设备并开始采集。',
    'pending':'请在 Runtime 设备页确认当前应用的脑电读取请求。',
    'denied':'未获授权，请检查设备页或更新 Runtime。',
    'waiting':'等待 Runtime 开始采集或恢复信号。',
    'disabled':'已暂停应用读取。Runtime 仍可独立运行。',
    'connecting':'正在查找本机 Runtime…',
    'live':'已连接',
}


def device_page(source=None):
    """Verify a loopback selector using metadata only. Never read EEG or credentials."""
    if os.environ.get('OMNI_CLIENT_FILE'):
        raise ValueError('只读客户端不能控制设备')
    try:
        info=desktop_service()
        if info.get('protocol')!='omni.local.v3':
            return None
        port=int(info['port'])
        if not 0<port<=65535:
            return None
        conn=http.client.HTTPConnection('127.0.0.1',port,timeout=2)
        try:
            conn.request('GET','/v1/info',headers={'X-Discovery':info['discovery']})
            res=conn.getresponse()
            if res.status!=200:
                return None
            state=json.loads(res.read(1024))
            if state.get('protocol')!='omni.local.v3':
                return None
            if state.get('playback'):
                raise RuntimeError('当前为专用回放页，请先结束回放并退出，再打开设备选择页。')
            if source not in (None,'real','virtual'):
                raise ValueError('无效来源')
            url=f'http://127.0.0.1:{port}/'+('?source='+source if source else '')
            return dict(url=url,port=port,selected=state.get('selected'),active=state.get('active'),
                        progress=state.get('progress'))
        finally:
            conn.close()
    except (OSError,ValueError,KeyError,http.client.HTTPException):
        return None


def reopen_settings(source=None,embedded=False,link_only=False):
    page=device_page(source)
    if not page:
        return False
    if link_only:
        return True
    if embedded:
        print('OMNI_SETTINGS '+str(page['port']),flush=True)
        return True
    conn=http.client.HTTPConnection('127.0.0.1',page['port'],timeout=3)
    try:
        conn.request('POST','/v1/settings',json.dumps(dict(source=source)),{'X-Discovery':desktop_service()['discovery']})
        response=conn.getresponse()
        if response.status!=200:
            raise RuntimeError('浏览器未能打开，请用 runtime view --link 获取本机入口。')
        return True
    finally:
        conn.close()


def open_settings(source=None,embedded=False,link_only=False):
    if reopen_settings(source,embedded,link_only):
        return 'reused'
    candidates=[HERE/'runtime'/'runtime_direct.py',HERE/'runtime_direct.py',
                Path.home()/'.workbuddy/skills/omni-eeg/scripts/runtime_direct.py',
                Path.home()/'.agents/skills/omni-eeg/scripts/runtime_direct.py']
    script=next((p for p in candidates if p.is_file()),None)
    if not script:
        raise ValueError('缺少 Runtime，请使用包含运行组件的完整应用包。')
    # Preserve application-local dependencies (including BrainFlow).
    root=script.parent.parent if script.parent.name=='runtime' else script.parent
    py=root/'.eeg-env'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    # Redirect all inherited handles so an OpenCode run can finish on Windows.
    options=({'creationflags':subprocess.CREATE_NEW_PROCESS_GROUP | 0x00000008}
             if os.name=='nt' else {'start_new_session':True})
    cmd=[str(py) if py.is_file() else sys.executable,'-IB','-X','utf8',str(script),'--no-open']
    if source:
        cmd.extend(['--source',source])
    proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL,close_fds=True,**options)
    for _ in range(100):
        if reopen_settings(source,embedded,link_only):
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
                open_settings(embedded=self.server.embedded)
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
