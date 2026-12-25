"""Local loopback controls and live scope. Never attach raw EEG to state grants."""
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
from runtime_transport import HOST, serve, ws_serve, ConnectionClosed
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
    def __init__(self,recording=None):
        self.recording=recording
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
            result=dict(hz=self.hz,names=self.names,epoch=self.epoch,cursor=self.cursor,
                        rows=rows,stale=stale)
            if self.recording:
                p=self.recording.plan
                result.update(level=p['level'],dataset=p['dataset'],meaning=p['meaning'],
                              segments=[seg for seg in p['segments'] if seg['start']<self.cursor and
                                        seg['start']+seg['seconds']*p['hz']>min(start,self.cursor-1)])
            return result

    def simulate(self,rt):
        if self.recording:
            return self.recording.feed(self,rt)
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
    def __init__(self,initial=None,recording=None):
        self.recording=recording
        self.initial=initial
        self.choice=None
        self.runtime_root=None
        self.preparing=threading.Lock()
        self.prepared=None
        self.lock=threading.Lock()
        self.scanning=threading.Lock()
        self.candidates={}
        self.runtime=self.worker=None
        self.message='请选择数据来源'
        self.label=''
        self.closed=False
        self.imp=self.imp_worker=None

    def prepare(self,data,upload=None):
        import tempfile
        from emotion_studio import generate,Recording
        from emotion_plan import parse
        if self.recording or not self.preparing.acquire(False):
            raise ValueError('请在普通虚拟设备页一次准备一份记录')
        tmp=None
        try:
            tmp=tempfile.TemporaryDirectory()
            folder=Path(tmp.name)/'clip'
            if upload:
                folder.mkdir()
                upload(folder)
            else:
                source=data.get('source')
                text=data.get('text')
                if source not in ('L1','L2','GamER','MUSMET') or not isinstance(text,str) or len(text)>500:
                    raise ValueError('请检查数据源与文字长度')
                level=source if source.startswith('L') else 'L3'
                dataset=source if level=='L3' else None
                plan=parse(text,level,dataset,loop=data.get('loop') is True)
                generate(plan,folder,data.get('download') is True)
            rec=Recording(folder)
            rec.storage=tmp
            key=secrets.token_urlsafe(16)
            with self.lock:
                if self.closed:raise ValueError('服务已退出')
                if self.prepared and (not self.runtime or self.runtime.monitor.recording is not self.prepared[1]):
                    self.prepared[1].storage.cleanup()
                self.prepared=key,rec
                tmp=None
            return dict(key=key,title=rec.title,hz=rec.plan['hz'],channels=rec.plan['channels'],
                        segments=rec.plan['segments'],dataset=rec.plan['dataset'])
        finally:
            self.preparing.release()
            if tmp is not None:
                tmp.cleanup()

    def scan(self,kind):
        if self.recording:raise ValueError('回放页不扫描设备')
        if kind not in ('ble','serial',*runtime_sources.BOARDS) or not self.scanning.acquire(False):
            raise ValueError('已有扫描任务或连接方式错误')
        try:
            with self.lock:
                self.imp=None
                self.candidates={}
            if kind in runtime_sources.BOARDS:
                pairs=runtime_sources.serial_candidates(kind)
                self.candidates={secrets.token_urlsafe(12):(ep,'BrainFlow · '+kind+' · '+label,time.monotonic(),kind)
                                 for ep,label in pairs.items()}
                return dict(devices=[dict(id=k,label=v[1]) for k,v in self.candidates.items()])
            from omni_device import board_api
            try:
                board=board_api()
            except Exception as exc:
                raise ValueError('当前 Runtime 未能加载全域 SDK（omnibci）。请用装有 SDK 的 Python 启动，或在项目中运行 brain env setup --only sdk，完成后退出此 Runtime 并重新打开。虚拟设备仍可使用。') from exc
            try:
                devices=board.discover(transport=kind,timeout=10)
            except PermissionError as exc:
                raise ValueError('没有蓝牙访问权限，请检查系统蓝牙权限后重新扫描。' if kind=='ble'
                                 else '没有串口访问权限，请检查系统权限。') from exc
            except Exception as exc:
                raise ValueError('已加载全域 SDK，蓝牙扫描失败。请检查蓝牙开关、权限和适配器后重试。' if kind=='ble'
                                 else '已加载全域 SDK，串口扫描失败。请检查 USB 连接、驱动和权限。') from exc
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

    def impedance(self,data):
        """Reserve this device until the SDK has finished restoring the frontend."""
        if self.recording or data.get('confirm') is not True:
            raise ValueError('请确认对全域八导设备进行阻抗检测')
        from omni_device import board_api
        try:
            board=board_api()
            if not callable(getattr(board,'scan_impedance_esp32',None)):
                raise ImportError()
        except Exception as exc:
            raise ValueError('请使用支持 scan_impedance_esp32 的全域 SDK（例如 0.3.6）') from exc
        with self.lock:
            if self.closed or not self.scanning.acquire(False):
                raise ValueError('设备正忙，请稍后再试')
            try:
                rt=self.runtime
                if rt and rt.valid():
                    if (rt.stream.source!='sdk' or not rt.port or
                            data.get('session')!=rt.stream.session):
                        raise ValueError('当前采集源已变更，请重新核对设备')
                    port,label=rt.port,self.label
                else:
                    key=data.get('id')
                    item=self.candidates.get(key) if isinstance(key,str) else None
                    if data.get('session') or not item or len(item)!=3 or time.monotonic()-item[2]>120:
                        raise ValueError('请重新扫描并选择全域八导设备')
                    port,label,_=item
                job=dict(state='running',label=label,progress=0,started=time.time())
                thread=threading.Thread(target=self._measure,args=(board,port,job),daemon=False)
                thread.start()
                self.imp=job
                self.imp_worker=thread
                return dict(job)
            except Exception:
                self.scanning.release()
                raise

    def _measure(self,board,port,job):
        from runtime_transport import exclusive,ROOT
        from omni_device import impedance_report
        def tick(*args):
            with self.lock:
                job['progress']+=1
        try:
            with self.lock:
                self._stop()
                self.message='正在检测阻抗，采集已停止'
            uri='serial://'+port if port.startswith('/dev/') or port.upper().startswith('COM') else port
            with exclusive(self.runtime_root or ROOT):
                with board.connect(uri,timeout=20) as device:
                    report=impedance_report(device.scan_impedance_esp32(on_channel=tick))
            with self.lock:
                key=secrets.token_urlsafe(12)
                self.candidates={key:(port,job['label'],time.monotonic())}
                job.update(state='done',id=key,finished=time.time(),**report)
                self.message='阻抗检测完成。请核对设备后点击「连接并采集」。'
        except Exception as exc:
            if isinstance(exc,BlockingIOError):
                reason='设备被其他 Runtime 占用，请释放后重试。'
            elif type(exc).__name__ in ('ConfigurationError','InvalidStateError'):
                reason='当前设备或前端配置不支持扫描，请核对固件和已启用通道。'
            elif isinstance(exc,TimeoutError) or type(exc).__name__=='DeviceTimeoutError':
                reason='检测超时，请确认设备已退出阻抗模式，再重新扫描。'
            else:
                reason='检测未完成，请检查连接、固件和 SDK，确认设备已退出阻抗模式后重新扫描。'
            with self.lock:
                self.candidates={}
                job.update(state='error',error=reason)
                self.message=reason
        finally:
            self.scanning.release()

    def _serve(self,rt):
        try:
            if self.runtime_root:
                serve(rt,root=self.runtime_root)
            else:
                serve(rt)
            rec=rt.monitor.recording
            self.message='本次采集已结束'
            if rec:
                self.message='已播放完毕' if rt.monitor.cursor==rec.plan['samples'] else '回放中止'
        except BlockingIOError:
            self.message='另一个 Runtime 正在运行，请先结束原会话'
        except Exception:
            if rt.monitor.recording:
                self.message='回放失败，请检查文件和本机共享状态'
                return
            self.message=('BrainFlow 连接失败或断流，请核对板型、接收器、驱动和串口占用后重新扫描' if rt.board else '连接失败，请检查设备、电量、权限或 Runtime 共享状态')
        finally:
            rt.done.set()
            rt.monitor.clear()

    def _stop(self):
        replay=self.runtime and self.runtime.monitor.recording
        if self.runtime:
            self.runtime.done.set()
            self.worker.join()
            self.runtime=None
        if replay and replay is not self.recording and (not self.prepared or replay is not self.prepared[1]):
            replay.storage.cleanup()
        self.message='回放已停止' if replay else '已停止，设备已释放'

    def change(self,data):
        if not self.lock.acquire(False):
            raise ValueError('正在释放原设备，请稍候')
        try:
            if self.closed:
                raise ValueError('页面已关闭')
            if self.imp and self.imp['state']=='running':
                raise ValueError('正在检测阻抗，请等设备恢复后再操作')
            mode=data.get('mode')
            if mode=='stop':
                self._stop()
                return {}
            recording=self.recording
            if 'prepared' in data:
                if not self.prepared or data['prepared']!=self.prepared[0]:
                    raise ValueError('记录已更换，请重新准备')
                recording=self.prepared[1]
            if recording and mode!='virtual':
                raise ValueError('回放页不连接真机')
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
            self.imp=None
            self._stop()
            rt=Runtime(port=port,seconds=None,board=board)
            rt.started=time.monotonic()
            rt.monitor=Scope(recording)
            if recording:
                label=recording.title
                rt.stream.source=recording.source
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
            if self.imp:
                return dict(message=self.message,initial='real',impedance=dict(self.imp))
            rt=self.runtime
            if not rt or not rt.valid():
                return dict(message=self.message,initial=self.choice or self.initial)
            return dict(label=self.label,session=rt.stream.session,wave=rt.monitor.read(epoch,after),
                        source=rt.stream.source,elapsed=int(time.monotonic()-rt.started),
                        reason=rt.stream.latest['reason'])
        finally:
            self.lock.release()

    def active(self):
        rt=self.runtime
        if not rt or not rt.valid():
            raise PermissionError('当前未采集')
        return rt

    def samples(self,epoch,after):
        rt=self.active()
        wave=rt.monitor.read(epoch,after)
        start=wave['cursor']-len(wave['rows'])
        return dict(schema='omni.eeg.v1',source=rt.stream.source,session_id=rt.stream.session,
                    unit='uV',start=start,gap=bool(epoch and (epoch!=wave['epoch'] or after!=start)),**wave)

    def close(self):
        with self.lock:
            self.closed=True
            worker=self.imp_worker
        if worker and worker.is_alive():
            worker.join()
        with self.lock:
            self._stop()
            if self.prepared:
                self.prepared[1].storage.cleanup()
                self.prepared=None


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

    def local_request(self):
        # Loopback native clients omit Origin. Browsers must use this exact origin.
        host=self.server.host
        return (self.headers.get_all('Host')==[host] and
                self.headers.get_all('Origin') in (None,['http://'+host]) and
                self.headers.get('Sec-Fetch-Site') in (None,'none','same-origin'))

    def do_GET(self):
        # A link may navigate to the static page. All data and controls stay local.
        if self.headers.get_all('Host')!=[self.server.host]:
            return self.reply({},403)
        if urlsplit(self.path).path=='/':
            return self.reply(Path(__file__).with_name('runtime_view.html').read_bytes())
        if not self.local_request():
            return self.reply({},403)
        url=urlsplit(self.path)
        args=parse_qs(url.query)
        epoch=args.get('epoch',[''])[0]
        try:
            after=int(args.get('after',['0'])[0])
            if url.path=='/v1/info':
                src=self.server.sources
                rt=src.runtime
                return self.reply(dict(protocol='omni.local.v2',playback=bool(src.recording),
                                       selected=src.choice,active=rt.stream.source if rt and rt.valid() else None))
            if url.path=='/v1/eeg':
                return self.reply(self.server.sources.samples(epoch,after))
            if url.path!='/scope':
                return self.reply({},404)
            body=self.server.sources.snapshot(epoch,after)
            if self.server.sources.recording:
                body['playback']=self.server.sources.recording.title
            body['ws']=self.server.ws
            body['impedanceSupported']=not self.server.sources.recording
            self.reply(body)
        except PermissionError:
            self.reply(dict(error="当前未采集"),409)
        except ValueError:
            self.reply({},400)

    def upload_recording(self,size):
        header=int(self.headers.get('X-Manifest-Size','0'))
        if not 0<header<=100000 or not header<size<=512*1024*1024:
            raise ValueError('请选择配套的清单及 CSV，合计不超过 512 MB')
        self.connection.settimeout(30)
        def store(folder):
            (folder/'manifest.json').write_bytes(self.rfile.read(header))
            remaining=size-header
            with (folder/'eeg.csv').open('wb') as out:
                while remaining:
                    part=self.rfile.read(min(remaining,1024*1024))
                    if not part:raise ValueError('文件传输中断')
                    out.write(part)
                    remaining-=len(part)
        return self.server.sources.prepare({},store)

    def do_POST(self):
        if not self.local_request():
            return self.reply({},403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if self.path=='/import-recording':
                return self.reply(self.upload_recording(size))
            if not 0<size<=(4096 if self.path=='/prepare' else 1024):
                return self.reply({},400)
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict):
                return self.reply({},400)
            if self.path=='/v1/selection':
                src=self.server.sources
                if src.recording or data.get('source') not in ('real','virtual'):
                    raise ValueError('请选择虚拟设备或真实设备')
                src.choice=data['source']
                return self.reply(dict(selected=src.choice))
            if self.path=='/v1/settings':
                source=data.get('source')
                if source not in (None,'virtual','real'):
                    return self.reply({},400)
                url=self.server.settings_url+('?source='+source if source else '')
                if webbrowser.open(url) is False:
                    return self.reply({},503)
                return self.reply({})
            if self.path=='/quit':
                with self.server.sources.lock:
                    if self.server.sources.imp and self.server.sources.imp['state']=='running':
                        raise ValueError('正在检测阻抗，请等设备恢复再退出')
                    self.server.sources.closed=True
                threading.Thread(target=self.server.shutdown,daemon=True).start()
                return self.reply({})
            if self.path=='/prepare':
                result=self.server.sources.prepare(data)
            elif self.path=='/impedance':
                result=self.server.sources.impedance(data)
            elif self.path=='/scan':
                result=self.server.sources.scan(data.get('kind'))
            elif self.path=='/source':
                result=self.server.sources.change(data)
            else:
                return self.reply({},404)
        except ValueError as exc:
            return self.reply(dict(error=str(exc)),400)
        except Exception:
            if self.path in ('/prepare','/import-recording'):
                return self.reply(dict(error='记录准备失败，请核对文件配对、磁盘空间和 Zenodo 网络连接'),400)
            return self.reply(dict(error='设备操作失败，请检查本机 SDK、蓝牙权限和连接状态'),400)
        self.reply(result)


@contextlib.contextmanager
def raw_socket(sources):
    def authorize(ws,request):
        try:
            if (request.path!='/v1/eeg' or request.headers.get_all('Origin') or
                    request.headers.get_all('Host')!=[f'{HOST}:{ws.local_address[1]}']):
                raise PermissionError()
            sources.active()
        except PermissionError:
            return ws.respond(HTTPStatus.FORBIDDEN,'Denied')

    def send(ws):
        current=None
        epoch,after='',0
        try:
            while True:
                frame=sources.samples(epoch,after)
                if current is not None and current!=frame['session_id']:
                    break
                current=frame['session_id']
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

    with ws_serve(send,HOST,0,compression=None,open_timeout=3,
                  close_timeout=.5,max_size=1024,process_request=authorize) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            yield f'ws://{HOST}:{server.socket.getsockname()[1]}/v1/eeg'
        finally:
            server.shutdown()
            thread.join(2)


def open_view(initial=None,*,auto_open=True,recording=None):
    if os.environ.get('OMNI_CLIENT_FILE'):
        raise ValueError('只读客户端不能控制设备')
    sources=Sources(initial,recording)
    with ThreadingHTTPServer((HOST,0),Page) as server, raw_socket(sources) as ws, publish(server.server_port,ws) as root:
        sources.runtime_root=root
        server.ws=ws
        server.sources=sources
        server.host=f'{HOST}:{server.server_port}'
        url=f'http://{server.host}/'
        server.settings_url=url
        print('本机设备控制页已就绪。本机程序可读取采集数据并控制设备。',flush=True)
        try:
            if auto_open:
                webbrowser.open(url)
            server.serve_forever(.2)
        finally:
            sources.close()
