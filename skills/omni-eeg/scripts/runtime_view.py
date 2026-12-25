"""Owner-only loopback controls and live scope. Never attach raw EEG to state grants."""
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import contextlib
import re
import subprocess
import sys
import uuid
import json
import os
from pathlib import Path
import secrets
import threading
import time
import webbrowser
from urllib.parse import urlsplit, parse_qs

import runtime_sources
from runtime_links import publish
from runtime_core import Runtime
from runtime_transport import HOST, serve, ws_serve, ConnectionClosed, bearer
from http import HTTPStatus


def mac_address(value):
    value=str(value).strip().replace('-',':').upper()
    if re.fullmatch(r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}',value) and value not in ('00:00:00:00:00:00','FF:FF:FF:FF:FF:FF'):
        return value


def ble_label(device):
    ident=device.endpoint[6:].removeprefix('PeripheralId(').removesuffix(')')
    mac=mac_address(getattr(device,'address','')) or mac_address(ident)
    if not mac and sys.platform=='darwin':
        try:
            helper=Path(__file__).with_name('omni-ble-address')
            result=subprocess.run([str(helper),uuid.UUID(ident).hex],capture_output=True,
                                  text=True,timeout=4,check=True)
            mac=mac_address(result.stdout)
        except (ValueError,OSError,subprocess.SubprocessError):
            pass
    display='MAC '+mac if mac else 'MAC 未获取 · 设备 ID '+ident
    return display+' · '+device.name


class Scope:
    """Latest five seconds of samples in acquisition order, in microvolts."""
    def __init__(self):
        self.lock = threading.Lock()
        self.cursor = 0
        self.clear()

    def clear(self):
        with self.lock:
            self.samples = deque()
            self.hz = 0
            self.names = []
            self.epoch = secrets.token_hex(8)
            self.at = None

    def push(self,hz,names,values):
        with self.lock:
            if not self.hz:
                self.samples = deque(maxlen=5*hz)
                self.hz,self.names = hz,names
            self.samples.append(values)
            self.cursor += 1
            self.at = time.monotonic()

    def read(self,epoch,after):
        with self.lock:
            stale = self.at is None or time.monotonic()-self.at > 1.5
            start = max(self.cursor-len(self.samples),after if epoch==self.epoch else 0)
            if start>self.cursor:
                start=self.cursor-len(self.samples)
            rows = []
            if not stale and start<self.cursor:
                rows=list(self.samples)[start-self.cursor:]
            return dict(hz=self.hz,names=self.names,epoch=self.epoch,cursor=self.cursor,
                        rows=rows,stale=stale)

    def simulate(self,rt):
        while rt.valid():
            scene,epoch=rt.scene,self.epoch
            if scene=='disconnect':
                rt.done.wait(.1)
                continue
            block=runtime_sources.window(rt.preset,scene,rt.stream.seq)
            start=time.monotonic()
            for i,values in enumerate(zip(*block['data'])):
                if i%10==0:
                    rt.done.wait(max(0,start+i/block['hz']-time.monotonic()))
                    if not rt.valid() or self.epoch!=epoch:
                        break
                self.push(block['hz'],block['channels'],values)
            else:
                rt.done.wait(max(0,start+2-time.monotonic()))
                with rt.lock:
                    if rt.valid() and self.epoch==epoch:
                        rt.stream.seq+=1


class Sources:
    def __init__(self,initial=None):
        self.initial=initial
        self.lock=threading.Lock()
        self.scanning=threading.Lock()
        self.candidates={}
        self.runtime=self.worker=None
        self.message='请选择数据来源'
        self.label=''
        self.closed=False
        self.links=None

    def scan(self,kind):
        if kind not in ('ble','serial',*runtime_sources.BOARDS) or not self.scanning.acquire(False):
            raise ValueError('已有扫描任务或连接方式错误')
        try:
            self.candidates={}
            if kind in runtime_sources.BOARDS:
                pairs=runtime_sources.serial_candidates(kind)
                self.candidates={secrets.token_urlsafe(12):(ep,'BrainFlow · '+kind+' · '+label,time.monotonic(),kind)
                                 for ep,label in pairs.items()}
                return dict(devices=[dict(id=k,label=v[1]) for k,v in self.candidates.items()])
            from omni_device import board_api
            devices=board_api().discover(transport=kind,timeout=10)
            pairs={}
            for d in devices:
                ep=d.endpoint
                if kind=='ble' and (d.name!='OmniBCI-8CH' or not ep.startswith('ble://')):
                    continue
                if kind=='serial' and not (ep.startswith(('/dev/','serial://')) or ep.upper().startswith('COM')):
                    continue
                pairs[ep]=ble_label(d) if kind=='ble' else 'USB 串口 · '+ep
            self.candidates={secrets.token_urlsafe(12):(ep,label,time.monotonic()) for ep,label in pairs.items()}
            return dict(devices=[dict(id=k,label=v[1]) for k,v in self.candidates.items()])
        finally:
            self.scanning.release()

    def _serve(self,rt):
        try:
            serve(rt)
            self.message='本次采集已结束'
        except BlockingIOError:
            self.message='另一个 Runtime 正在运行，请先结束原会话'
        except Exception:
            self.message=('BrainFlow 连接失败或断流，请核对板型、接收器、驱动和串口占用后重新扫描' if rt.board else '连接失败，请检查设备、电量、权限或 Runtime 共享状态')
        finally:
            rt.done.set()
            rt.monitor.clear()

    def _stop(self):
        if self.runtime:
            self.runtime.done.set()
            self.worker.join()
            self.runtime=None
        self.message='已停止，设备已释放'

    def change(self,data):
        if not self.lock.acquire(False):
            raise ValueError('正在释放原设备，请稍候')
        try:
            if self.closed:
                raise ValueError('页面已关闭')
            mode=data.get('mode')
            if mode=='stop':
                self._stop()
                return {}
            board=None
            port,label=None,'内置虚拟八导'
            if mode=='real':
                item=self.candidates.get(data.get('id'))
                if not item or time.monotonic()-item[2]>120 or data.get('confirm') is not True:
                    raise ValueError('请重新扫描并确认要采集的设备')
                port,label,_=item[:3]
                if len(item)>3:
                    board=item[3]
                    if port not in runtime_sources.serial_candidates(board):
                        raise ValueError('串口已移除，请重新扫描')
            elif mode!='virtual':
                raise ValueError('需要选择来源')
            self._stop()
            rt=Runtime(port=port,seconds=None,board=board)
            rt.read_key=secrets.token_urlsafe(32)
            rt.started=time.monotonic()
            rt.monitor=Scope()
            self.runtime,self.label=rt,label
            self.message='正在接入'
            self.worker=threading.Thread(target=self._serve,args=(rt,))
            self.worker.start()
            return {}
        finally:
            self.lock.release()

    def snapshot(self,epoch,after):
        if not self.lock.acquire(False):
            return dict(message='正在释放原设备…')
        try:
            rt=self.runtime
            if not rt or not rt.valid():
                return dict(message=self.message,initial=self.initial)
            return dict(label=self.label,wave=rt.monitor.read(epoch,after),
                        source=rt.stream.source,elapsed=int(time.monotonic()-rt.started),
                        reason=rt.stream.latest['reason'])
        finally:
            self.lock.release()

    def access(self,rotate=False):
        with self.lock:
            rt=self.runtime
            if not rt or not rt.valid():
                raise ValueError('请先开始采集')
            if rotate:
                rt.read_key=secrets.token_urlsafe(32)
            return dict(token=rt.read_key)

    def authorized(self,token):
        rt=self.runtime
        if not rt or not token.isascii() or (not secrets.compare_digest(rt.read_key,token) and not (self.links and self.links.allows(token))) or not rt.valid():
            raise PermissionError()
        return rt

    def samples(self,token,epoch,after):
        rt=self.authorized(token)
        wave=rt.monitor.read(epoch,after)
        start=wave['cursor']-len(wave['rows'])
        return dict(schema='omni.eeg.v1',source=rt.stream.source,session_id=rt.stream.session,
                    unit='uV',start=start,gap=bool(epoch and (epoch!=wave['epoch'] or after!=start)),**wave)

    def close(self):
        with self.lock:
            self.closed=True
            self._stop()


class Page(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def reply(self,body,status=200):
        html=isinstance(body,bytes)
        if not html:
            body=json.dumps(body,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        return (self.headers.get('Host')==self.server.host and
                secrets.compare_digest(self.headers.get('Authorization','').encode(),self.server.auth))

    def do_GET(self):
        if self.headers.get('Host')!=self.server.host:
            return self.reply({},403)
        if urlsplit(self.path).path=='/':
            page=Path(__file__).with_name('runtime_view.html').read_bytes()
            ticket=self.headers.get('X-Omni-Ticket')
            if ticket:
                with self.server.ticket_lock:
                    entry=self.server.tickets.pop(ticket,None)
                caller=parse_qs(urlsplit(self.path).query).get('app',[None])[0]
                if not entry or entry[0]<time.monotonic() or entry[1]!=caller:
                    return self.reply({},403)
                # Keep the owner credential inside the dedicated settings view, never in its URL.
                page=page.replace(b'const token=location.hash.slice(1)',
                                  b'const token='+json.dumps(self.server.settings_url.split('#')[1]).encode(),1)
            return self.reply(page)
        url=urlsplit(self.path)
        args=parse_qs(url.query)
        epoch=args.get('epoch',[''])[0]
        try:
            after=int(args.get('after',['0'])[0])
            if url.path=='/v1/eeg':
                if self.headers.get('Origin') is not None:
                    return self.reply({},403)
                return self.reply(self.server.sources.samples(bearer(self.headers),epoch,after))
            if not self.allowed():
                return self.reply({},403)
            if url.path!='/scope':
                return self.reply({},404)
            body=self.server.sources.snapshot(epoch,after)
            body['ws']=self.server.ws
            self.reply(body)
        except PermissionError:
            self.reply({},403)
        except ValueError:
            self.reply({},400)

    def do_POST(self):
        if self.path in ('/v1/settings','/v1/native-settings'):
            embedded=self.path=='/v1/native-settings'
            import hmac
            if self.headers.get('Host')!=self.server.host or self.headers.get('Origin') is not None:
                return self.reply({},403)
            try:
                self.connection.settimeout(2)
                size=int(self.headers.get('Content-Length',0))
                if not 0<size<=512:
                    raise ValueError()
                request=json.loads(self.rfile.read(size))
                proof=hmac.digest(self.server.sources.links.boot.encode(),(('webview:' if embedded else 'open:')+request['nonce']).encode(),'sha256').hex()
                if not hmac.compare_digest(proof,request['proof']):
                    return self.reply({},403)
                source=request.get('source')
                if source not in (None,'virtual','real'):
                    return self.reply({},400)
                url=self.server.settings_url
                if source:
                    url=url.replace('/#','/?source='+source+'#')
                caller=request.get('app')
                if caller:
                    if not re.fullmatch('[0-9a-f]{64}',caller):
                        return self.reply({},400)
                    url=url.replace('#',('&' if '?' in url else '?')+'app='+caller+'#')
                if embedded:
                    ticket=secrets.token_urlsafe(32)
                    now=time.monotonic()
                    with self.server.ticket_lock:
                        active={k:v for k,v in self.server.tickets.items() if v[0]>now}
                        if len(active)>=32:
                            return self.reply({},429)
                        active[ticket]=(now+15,caller)
                        self.server.tickets=active
                    return self.reply(dict(ticket=ticket))
                if webbrowser.open(url) is False:
                    return self.reply({},503)
                return self.reply({})
            except (ValueError,TypeError,KeyError,OSError):
                return self.reply({},400)
        if self.path=='/v1/link':
            if self.headers.get('Host')!=self.server.host or self.headers.get('Origin') is not None:
                return self.reply({},403)
            try:
                self.connection.settimeout(2)
                size=int(self.headers.get('Content-Length',0))
                if not 0<size<=1024:
                    raise ValueError()
                src=self.server.sources
                rt=src.runtime
                virtual=bool(rt and rt.valid() and rt.stream.source=='virtual')
                return self.reply(src.links.request(json.loads(self.rfile.read(size)),virtual))
            except (ValueError,TypeError,KeyError,OSError):
                return self.reply({},400)
        if not self.allowed() or self.headers.get('Origin')!='http://'+self.server.host:
            return self.reply({},403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=1024:
                return self.reply({},400)
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict):
                return self.reply({},400)
            if self.path=='/quit':
                threading.Thread(target=self.server.shutdown,daemon=True).start()
                return self.reply({})
            if self.path=='/access':
                result=self.server.sources.access(data.get('rotate') is True)
            elif self.path=='/scan':
                result=self.server.sources.scan(data.get('kind'))
            elif self.path=='/source':
                result=self.server.sources.change(data)
            else:
                return self.reply({},404)
        except ValueError as exc:
            return self.reply(dict(error=str(exc)),400)
        except Exception:
            return self.reply(dict(error='设备操作失败，请检查本机 SDK、蓝牙权限和连接状态'),400)
        self.reply(result)


@contextlib.contextmanager
def raw_socket(sources):
    def authorize(ws,request):
        try:
            if (request.path!='/v1/eeg' or request.headers.get('Origin') is not None or
                    request.headers.get('Host')!=f'{HOST}:{ws.local_address[1]}'):
                raise PermissionError()
            sources.authorized(bearer(request.headers))
        except PermissionError:
            return ws.respond(HTTPStatus.FORBIDDEN,'Denied')

    def send(ws):
        key=bearer(ws.request.headers)
        epoch,after='',0
        try:
            while True:
                frame=sources.samples(key,epoch,after)
                if frame['rows'] or epoch!=frame['epoch'] or frame['stale']:
                    ws.send(json.dumps(frame,allow_nan=False,separators=(',',':')))
                epoch,after=frame['epoch'],frame['cursor']
                if ws.close_code is not None:
                    return
                time.sleep(.25 if frame['stale'] else .05)
        except PermissionError:
            ws.close(1008,'Session ended')
        except ConnectionClosed:
            pass

    with ws_serve(send,HOST,0,origins=[None],compression=None,open_timeout=3,
                  close_timeout=.5,max_size=1024,process_request=authorize) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            yield f'ws://{HOST}:{server.socket.getsockname()[1]}/v1/eeg'
        finally:
            server.shutdown()
            thread.join(2)


def open_view(initial=None,*,auto_open=True):
    if os.environ.get('OMNI_CLIENT_FILE'):
        raise ValueError('只读客户端不能控制设备')
    sources=Sources(initial)
    with ThreadingHTTPServer((HOST,0),Page) as server, raw_socket(sources) as ws, publish(server.server_port) as links:
        sources.links=links
        server.ws=ws
        server.sources=sources
        server.host=f'{HOST}:{server.server_port}'
        token=secrets.token_urlsafe(32)
        server.auth=('Bearer '+token).encode()
        url=f'http://{server.host}/#{token}'
        server.settings_url=url
        server.ticket_lock=threading.Lock()
        server.tickets={}
        print('本机设备控制页已就绪，请勿分享。',flush=True)
        try:
            if auto_open:
                webbrowser.open(url)
            server.serve_forever(.2)
        finally:
            sources.close()
