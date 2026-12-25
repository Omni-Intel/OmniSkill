"""Native macOS viewer. No device operations performed by this helper."""
import hashlib,json,platform,plistlib,subprocess,sys,tempfile
from pathlib import Path

APP='OmniBCI.app'
USER=Path.home()/'Applications'/APP
SYSTEM=Path('/Applications')/APP
BUNDLE_ID='local.quanyu.omnibci-gui'

def check(path):
    if not path.is_dir() or path.is_symlink():
        raise ValueError('没有找到全域 OmniBCI 工作站')
    info=plistlib.loads((path/'Contents/Info.plist').read_bytes())
    if info.get('CFBundleIdentifier')!=BUNDLE_ID or info.get('CFBundleExecutable')!='omnibci-gui':
        raise ValueError('已有同名应用，未自动替换或启动，请核实来源')
    exe=path/'Contents/MacOS/omnibci-gui'
    if not exe.is_file() or not info.get('NSBluetoothAlwaysUsageDescription'):
        raise ValueError('工作站文件或蓝牙说明缺失')
    if sys.platform!='darwin' or platform.machine()!='arm64':
        raise ValueError('此版本仅用于 Apple 芯片 Mac')
    if subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',str(path)],capture_output=True).returncode:
        raise ValueError('工作站签名校验失败，未启动')
    return {'path':str(path),'version':info['CFBundleShortVersionString'],'hardware_verified':False}

def probe():
    return check(USER if USER.exists() else SYSTEM)

def install(folder):
    if sys.platform!='darwin' or platform.machine()!='arm64':
        return '全域工作站仅支持 Apple 芯片 Mac，已跳过'
    if USER.exists() or USER.is_symlink() or SYSTEM.exists():
        return '保留已安装的工作站 '+probe()['path']
    name='OmniBCI-macOS-arm64.zip'
    archive=folder/name
    sha=(folder/(name+'.sha256')).read_text().strip()
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=sha:
        raise ValueError('全域工作站下载包校验失败')
    USER.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=USER.parent) as tmp:
        subprocess.run(['/usr/bin/ditto','-x','-k',str(archive),tmp],check=True)
        app=Path(tmp)/APP
        check(app)
        if USER.exists() or USER.is_symlink():raise ValueError('已有同名应用，已保留')
        app.rename(USER)
    return '已安装全域工作站 '+str(USER)

def run(action):
    status=probe()
    if action=='open':
        subprocess.run(['/usr/bin/open',status['path']],check=True)
        status['launch_requested']=True
    print(json.dumps(status,ensure_ascii=False))

def link(minutes=30):
    """Browser bridge for a single, fixed local app. Never takes a path or shell command."""
    import secrets,time
    from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
    probe()
    token=secrets.token_hex(24)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def reply(self,code,body=b'',mime='text/plain'):
            self.send_response(code)
            self.send_header('Content-Type',mime+'; charset=utf-8')
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy',"default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            if self.headers.get('Host')!=host or self.path!='/':return self.reply(404)
            self.reply(200,Path(__file__).with_name('omni_launch.html').read_bytes(),'text/html')
        def do_POST(self):
            if (self.path!='/open' or self.headers.get('Host')!=host
                or self.headers.get('Origin')!=origin
                or not secrets.compare_digest(self.headers.get('X-Omni','').encode(),token.encode())):
                return self.reply(403)
            try:
                subprocess.run(['/usr/bin/open',probe()['path']],check=True,timeout=10)
            except Exception:
                return self.reply(503)
            self.reply(204)
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as http:
        host='127.0.0.1:'+str(http.server_port)
        origin='http://'+host
        print(origin+'/#'+token,flush=True)
        http.timeout=1
        end=time.monotonic()+60*minutes
        while time.monotonic()<end:http.handle_request()
