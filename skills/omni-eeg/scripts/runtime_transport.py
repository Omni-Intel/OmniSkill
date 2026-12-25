"""Authenticated loopback transport. Commands via HTTP, latest events via WS."""
import contextlib
import sqlite3
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http import HTTPStatus
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

from runtime_policy import Memory

WHEEL = Path(__file__).resolve().parent/'vendor'/'websockets-15.0.1-py3-none-any.whl'
sys.path.insert(0,str(WHEEL))
from websockets.sync.server import serve as ws_serve
from websockets.sync.client import connect
from websockets.exceptions import ConnectionClosed, WebSocketException
sys.path.pop(0)

ROOT = Path.home()/'.quanyu-eeg'/'runtime'
HOST = '127.0.0.1'


def bearer(headers):
    value = headers.get('Authorization','')
    return value[7:] if value.startswith('Bearer ') and value.isascii() else ''


@contextlib.contextmanager
def event_server(runtime):
    def authorize(connection, request):
        with runtime.lock:
            allowed = runtime.valid() and runtime.grants.allows(bearer(request.headers),'events')
        if (request.path!='/v1/events' or request.headers.get('Origin') is not None
                or request.headers.get('Host')!='%s:%d'%connection.local_address[:2]
                or not allowed):
            return connection.respond(HTTPStatus.FORBIDDEN,'Denied')

    def push(ws):
        token = bearer(ws.request.headers)
        previous = None
        try:
            while runtime.valid():
                with runtime.changed:
                    state = runtime.action('events',{},token)
                    if state==previous:
                        runtime.changed.wait(.25)
                        if ws.close_code is not None:
                            return
                        continue
                ws.send(json.dumps(state,allow_nan=False))
                previous = state
        except PermissionError:
            ws.close(1008,'Authorization ended')
        except ConnectionClosed:
            pass

    with ws_serve(push,HOST,0,origins=[None],compression=None,open_timeout=3,
                  close_timeout=.5,max_size=1024,process_request=authorize) as server:
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            yield server.socket.getsockname()[1]
        finally:
            server.shutdown()
            thread.join(2)


def credentials(root=ROOT, path=None):
    return json.loads((Path(path) if path else root/'session.json').read_text(encoding='utf8'))


def subscribe(settings):
    return connect('ws://%s:%d/v1/events'%(HOST,settings['ws_port']),proxy=None,
                   additional_headers={'Authorization':'Bearer '+settings['token']},
                   compression=None,open_timeout=5,close_timeout=.5)


def fresh(state):
    if state.get('schema')!='omni.state.v1':
        raise ValueError('Incompatible runtime')
    if not state['abstain'] and time.time() >= min(state['expires_at'],state['session_expires_at']):
        raise ValueError('Expired snapshot')
    return state


def watch(seconds,settings):
    end = time.monotonic()+seconds
    with subscribe(settings) as ws:
        while time.monotonic()<end:
            try:
                frame = ws.recv(timeout=max(0,end-time.monotonic()))
            except TimeoutError:
                return
            print(json.dumps(fresh(json.loads(frame))),flush=True)


def private_file(path,record):
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as tmp:
        json.dump(record,tmp)
    os.replace(tmp.name,path)


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_POST(self):
        if self.headers.get('Origin') is not None or self.headers.get('Host')!='%s:%d'%self.server.server_address:
            return self.send_error(403)
        if not self.path.startswith('/v1/'):
            return self.send_error(404)
        try:
            self.connection.settimeout(3)
            size = int(self.headers.get('Content-Length',0))
            if not 0<=size<=4096:
                return self.send_error(413)
            body = json.loads(self.rfile.read(size)) if size else {}
            if not isinstance(body,dict):
                raise ValueError()
            result = self.server.runtime.action(self.path[4:],body,bearer(self.headers))
            data = json.dumps(result,allow_nan=False).encode()
        except PermissionError:
            return self.send_error(403)
        except sqlite3.Error:
            return self.send_error(503)
        except (ValueError,KeyError,TypeError,AttributeError):
            return self.send_error(400)
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def request(cmd='state',root=ROOT,body=None,settings=None):
    cfg = settings if settings is not None else credentials(root)
    client = http.client.HTTPConnection(HOST,int(cfg['port']),timeout=5)
    try:
        client.request('POST','/v1/'+cmd,body=json.dumps(body or {}),
                       headers={'Authorization':'Bearer '+cfg['token']})
        res = client.getresponse()
        if res.status!=200:
            raise ValueError('Runtime rejected request (%s)'%res.status)
        result = json.loads(res.read())
        return fresh(result) if cmd not in ('grant','clients','revoke','remember','forget','recall','bookmarks') else result
    finally:
        client.close()


@contextlib.contextmanager
def exclusive(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink() or (os.name != 'nt' and root.stat().st_uid != os.getuid()):
        raise ValueError('Unsafe runtime directory')
    if os.name != 'nt':
        root.chmod(0o700)
    with (root/'owner.lock').open('a+b') as lock:
        lock.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def serve(runtime, root=ROOT, ready=None):
    with exclusive(root), ThreadingHTTPServer((HOST, 0), Handler) as http, event_server(runtime) as ws_port:
        if not runtime.valid():
            raise ValueError('Sharing paused or expired')
        http.runtime = runtime
        runtime.memory = Memory(root)
        http.timeout = .15
        path = root/'session.json'
        private_file(path,dict(port=http.server_port,ws_port=ws_port,token=runtime.grants.owner,
                               pid=os.getpid(), source=runtime.stream.source))
        producer = None
        try:
            if not runtime.manual:
                producer = threading.Thread(target=runtime.produce, daemon=True)
                producer.start()
            if ready:
                ready.set()
            while runtime.valid():
                http.handle_request()
        finally:
            runtime.done.set()
            path.unlink(missing_ok=True)
            for cid in list(runtime.grants.clients):
                (root/(cid+'.json')).unlink(missing_ok=True)
            if producer:
                producer.join(timeout=None if runtime.monitor else 26)
        if runtime.failure:
            raise RuntimeError('Acquisition ended: '+type(runtime.failure).__name__)
