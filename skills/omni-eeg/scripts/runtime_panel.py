"""Optional local client of the Runtime state API. No device access."""
import contextlib
import json
from pathlib import Path
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from runtime_transport import HOST


@contextlib.contextmanager
def panel(runtime):
    grant = runtime.grants.issue('Live panel',['state'],runtime.duration)

    class Page(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.headers.get('Host') != f'{HOST}:{self.server.server_port}':
                return self.send_error(403)
            if self.path == '/':
                data = Path(__file__).with_name('runtime_live.html').read_bytes()
                mime = 'text/html'
            elif self.path == '/state':
                try:
                    state = runtime.action('state',{},self.headers.get('Authorization','').removeprefix('Bearer '))
                except PermissionError:
                    return self.send_error(403)
                keys = ('device','sequence','source','abstain','reason','expires_at','baseline_windows',
                        'bands','alpha_delta_pp','layout','measured_at')
                data = json.dumps({k: state.get(k) for k in keys},allow_nan=False).encode()
                mime = 'application/json'
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header('Content-Type',mime+'; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer((HOST,0),Page) as server:
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            url = f'http://{HOST}:{server.server_port}/#'+grant['token']
            print('本机只读页面，请勿分享链接',url,flush=True)
            webbrowser.open(url)
            yield
        finally:
            server.shutdown()
            thread.join()


