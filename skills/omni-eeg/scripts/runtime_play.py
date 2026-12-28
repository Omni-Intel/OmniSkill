"""Event-only game host with its own Runtime and optional shared control feed."""
import http.client
import json
import os
from pathlib import Path
import secrets
import sys
import threading
import time
from urllib.parse import urlsplit
import webbrowser

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'runtime'),str(HERE)]
from runtime_view import Sources,Page,ThreadingHTTPServer
from runtime_home import Page as HomePage,device_page
from runtime_control import POSTERIOR,Stream,declaration
import eeg_input


def get_eeg_requirements():
    return eeg_input.load(HERE/'eeg-input.json')


class Settings(Page):
    def owner(self):return self.local_request()
    def local_request(self):
        return super().local_request() and self.headers.get('X-Settings')==self.server.key

    def do_GET(self):
        if urlsplit(self.path).path=='/':
            if self.path!='/?access='+self.server.key or self.headers.get('Host')!=self.server.host:
                return self.reply({},403)
            html=Path(sys.modules['runtime_view'].__file__).with_name('runtime_view.html').read_text(encoding='utf8')
            html=html.replace('<script>',"""<style>.api,footer,#quit{display:none}</style><script>
const localFetch=window.fetch.bind(window)
window.fetch=(url,options={})=>localFetch(url,{...options,headers:{...options.headers,'X-Settings':'"""+self.server.key+"""'}})
""",1)
            html=html.replace('应用必须单独申请读取。停止采集后授权失效。','应用内设备页读取波形，游戏仅接收控制事件。退出应用即停止。')
            return self.reply(html.encode())
        if urlsplit(self.path).path not in ('/scope','/v1/info'):
            return self.reply({},403)
        super().do_GET()

    def do_POST(self):
        if self.path in ('/quit','/v1/settings'):
            return self.reply({},403)
        super().do_POST()


def readiness(event):
    # Readiness is advisory. Consumers must still check quality, epoch and TTL.
    reason=event.get('reason','')
    state=event.get('state')
    if state in ('idle','trigger','release') and event.get('signal_quality')=='usable' and event.get('remaining_ms',0)>0:
        return 'ready'
    if '位置确认' in reason or '等待设备上报' in reason:
        return 'needs_layout'
    if any(x in reason for x in ('缺少采集位置','采样率不足','参考方式','输入单位','通道名','通道表')):
        return 'incompatible'
    if state=='calibrating':
        return 'preparing'
    if state=='reject' or any(x in reason for x in ('平线','饱和','波动','干扰')):
        return 'adjust'
    return 'waiting' if event.get('source') else 'offline'


class PageLease:
    # A late pagehide from the previous document must not close its replacement.
    def __init__(self):
        self.lock=threading.Lock()
        self.token=None
        self.deadline=None

    def open(self):
        with self.lock:
            self.token=secrets.token_hex(16)
            self.deadline=None
            return self.token

    def leave(self,token):
        with self.lock:
            if token and token==self.token:
                self.deadline=time.monotonic()+3

    def alive(self):
        with self.lock:
            return self.deadline is None or time.monotonic()<self.deadline


class Session:
    def __init__(self,settings,spec):
        self.settings=settings
        self.sources=settings.sources
        self.lock=threading.Lock()
        self.spec=spec
        self.remote=None
        self.enabled=True
        self.stream=Stream(spec)
        self.seen=time.monotonic()

    def switch(self,action):
        with self.lock:
            if action=='shared':
                if self.sources.runtime and self.sources.runtime.valid():
                    return dict(error='请先停止本应用采集')
                if self.spec!=POSTERIOR:
                    return dict(error='共享控制接口当前仅支持默认枕区配置')
                page=device_page()
                if not page:
                    return dict(error='未发现共享 Runtime，请使用应用内设备设置')
                self.settings.key=secrets.token_urlsafe(32)
                self.remote=page['port']
                self.access_token=secrets.token_urlsafe(32)
                self.linked=False
            elif action=='virtual':
                if self.sources.runtime and self.sources.runtime.valid():
                    return dict(error='当前已采集，请在设备设置中确认切换')
                self.remote=None
                self.settings.key=secrets.token_urlsafe(32)
                self.sources.change(dict(mode='virtual',profile='game'))
            elif action=='stop':
                self.settings.key=secrets.token_urlsafe(32)
                self.sources.change(dict(mode='stop'))
                self.remote=None
                self.enabled=False
                self.stream=Stream(self.spec)
                return {}
            elif action=='settings':
                if self.remote:
                    page=device_page()
                    if not page or page['port']!=self.remote:
                        return dict(error='共享 Runtime 已关闭，请先断开')
                    port,key=self.remote,''
                else:
                    self.settings.key=secrets.token_urlsafe(32)
                    port,key=self.settings.server_port,self.settings.key
                if os.environ.get('OMNI_MAC_WEBVIEW')=='1':
                    print('OMNI_SETTINGS '+str(port)+(' '+key if key else ''),flush=True)
                else:
                    webbrowser.open('http://127.0.0.1:%s/'%port+('?access='+key if key else ''))
            elif action=='recalibrate':
                if self.remote:
                    return dict(error='请在共享 Runtime 重新确认接线以重建基线')
            else:
                raise ValueError('未知操作')
            self.enabled=True
            if action!='settings':
                self.stream=Stream(self.spec)
            return {}

    def snapshot(self):
        with self.lock:
            self.seen=time.monotonic()
            if not self.enabled:
                return dict(state='unavailable',reason='已断开')
            if self.remote:
                conn=http.client.HTTPConnection('127.0.0.1',self.remote,timeout=.4)
                try:
                    start=time.monotonic()
                    if not self.linked:
                        from runtime_client import desktop_service,request_access
                        service=desktop_service()
                        name=(HERE/'app-name.txt').read_text(encoding='utf8').strip() if (HERE/'app-name.txt').exists() else '本地应用'
                        if service['port']!=self.remote or request_access(service,name,'control',self.access_token)!='allowed':
                            return dict(shared=True,state='unavailable',reason='请在 Runtime 设备页授权控制事件')
                        self.linked=True
                    conn.request('GET','/v1/control',headers={'Authorization':'Bearer '+self.access_token})
                    r=conn.getresponse()
                    if r.status!=200:
                        return dict(shared=True,state='unavailable',reason='请在新版共享 Runtime 中开始采集')
                    data=json.loads(r.read(8192))
                    if data.get('schema')!='omni.control.v1':
                        raise ValueError('控制协议不匹配')
                    data={k:v for k,v in data.items() if k in (
                        'schema','source','session','epoch','generation','event_id','state','reason','signal_quality',
                        'value','confidence','model','armed','holding','progress','window_end','emitted_at','expires_at','clock',
                        'positions','hz','remaining_ms')}
                    data['remaining_ms']-=(time.monotonic()-start)*1000
                    return dict(data,shared=True)
                finally:
                    conn.close()
            try:
                return self.stream.read(self.sources)
            except PermissionError:
                return dict(state='unavailable',reason=self.sources.message)


class Games(HomePage):
    def reply(self,body):
        if isinstance(body,bytes):
            self.send_response(200)
            self.send_header('Content-Type','text/html;charset=UTF-8')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-src 'self' about:; frame-ancestors 'none'; form-action 'none'")
            self.send_header('Cache-Control','no-store')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            return self.wfile.write(body)
        super().reply(body)

    def do_GET(self):
        if self.path=='/?access='+self.server.nonce and self.headers.get('Host')==self.server.host:
            token=self.server.lease.open()
            return self.reply(self.server.html.replace(b'__APP_KEY__',self.server.nonce.encode()).replace(b'__PAGE_ID__',token.encode()))
        if getattr(self.server,'catalog',None) and self.allowed() and self.path.startswith(('/catalog/','/app/')):
            return self.reply(self.server.catalog.get(self.path))
        if self.path!='/state' or not self.allowed():
            return self.send_error(403)
        try:
            state=self.server.app.snapshot()
        except (OSError,ValueError,http.client.HTTPException,KeyError,TypeError):
            state=dict(state='unavailable',reason='暂时没有有效控制数据')
        state['readiness']=readiness(state)
        self.reply(state)

    def do_POST(self):
        if not self.allowed() or self.headers.get('Origin')!='http://'+self.server.host:
            return self.send_error(403)
        try:
            if self.path=='/install' and getattr(self.server,'catalog',None):
                from runtime_apps import LIMIT
                size=int(self.headers.get('Content-Length',0))
                if not 0<size<=LIMIT:
                    raise ValueError('包大小应在 2 MiB 以内')
                self.connection.settimeout(8)
                return self.reply(dict(message=self.server.catalog.publish(self.rfile.read(size))))
            if self.path.startswith('/leave/'):
                self.server.lease.leave(self.path[7:])
                return self.reply({})
            self.reply(self.server.app.switch(self.path[1:]))
        except (ValueError,RuntimeError,OSError) as exc:
            self.reply(dict(error=str(exc)))


def launch():
    spec=get_eeg_requirements()
    config=json.loads((HERE/'control.json').read_text(encoding='utf8'))
    if spec['mode']!='sites' or spec['min_hz']<100 or not config or any(declaration(v['kind'])!=v for v in config.values()):
        raise ValueError('控制声明无效')
    parent=os.getppid()
    embedded=os.environ.get('OMNI_MAC_WEBVIEW')=='1'
    with ThreadingHTTPServer(('127.0.0.1',0),Settings) as settings, ThreadingHTTPServer(('127.0.0.1',0),Games) as srv:
        settings.sources=Sources()
        settings.sources.embedded=True
        settings.ws=''
        settings.host='127.0.0.1:'+str(settings.server_port)
        settings.key=secrets.token_urlsafe(32)
        srv.host='127.0.0.1:'+str(srv.server_port)
        srv.nonce=secrets.token_urlsafe(32)
        srv.lease=PageLease()
        if (HERE/'builtin').is_dir():
            # The HTML host is local only. Cloud scenes run in OmniWave.
            from runtime_apps import Catalog
            srv.catalog=Catalog(HERE/'builtin')
        srv.app=Session(settings,spec)
        import html
        title=html.escape((HERE/'app-name.txt').read_text(encoding='utf8').strip())
        srv.html=(HERE/'runtime_app.html').read_bytes().replace(b'__APP_TITLE__',title.encode()).replace(b'__CONTROL_SPEC__',json.dumps(config).replace('<',r'\u003c').encode())
        threading.Thread(target=settings.serve_forever,daemon=True).start()
        url='http://'+srv.host+'/?access='+srv.nonce
        if embedded or '--no-browser' in sys.argv:
            print(url,flush=True)
        else:
            webbrowser.open(url)
        srv.timeout=.4
        try:
            while os.getppid()==parent and (embedded or (srv.lease.alive() and time.monotonic()-srv.app.seen<90)):
                srv.handle_request()
        finally:
            settings.shutdown()
            settings.sources.close()


if __name__=='__main__':
    launch()
