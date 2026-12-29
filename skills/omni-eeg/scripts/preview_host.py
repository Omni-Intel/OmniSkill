"""Loopback only. The UI owns no capture lock or driver, only its own API session."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
import webbrowser

from linked_view import HOST, Local, Page, SOURCES, snapshot
from runtime_loader import ensure, verify_host
from runtime_probe import ApiError, health, link_args, link_env
from shared_device import ControlError, ControlStream, Pipe, require

HERE = Path(__file__).resolve().parent
API_ERRORS = frozenset(('REVOKED','EXPIRED','STALE','DISCONNECTED','QUALITY_INSUFFICIENT',
    'MAPPING_REQUIRED','DEVICE_BUSY','NOT_AUTHORIZED','IDENTITY_MISMATCH','INCOMPATIBLE',
    'CALIBRATING','NO_NEW_EVENT','INVALID_REQUEST','UNSUPPORTED','INTERNAL'))
ASSETS = ('preview_host.py','preview.html','preview_scene.js','preview_session.js',
          'linked_view.py','shared_device.py','runtime_probe.py','runtime_link.pyc','runtime_link313.pyc',
          'runtime_control.py','eeg_input.py')
ENTRY = """import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from preview_host import run_project
if __name__=='__main__':
    run_project(Path(__file__).resolve().parent)
"""


def package(path):
    import runtime_apps, recipe
    raw = runtime_apps.read(path)
    plan = recipe.verify(raw)
    info = runtime_apps.check(raw)
    require(plan.get('schema') in ('omni.scene.v1','omni.constellation.v1'),
            '此包由 Wave 专用渲染器支持，请在对应的 Wave 中验证。')
    require(info['permissions']==['events'] and hashlib.sha256(raw).hexdigest()==info['digest'],
            '作品声明不匹配')
    key='/'.join([info['id'],info['version'],info['digest']])
    return key,dict(name=info['name'],author=info['author'],guide=info['guide'],
                    version=info['version'],plan=plan)


def project(folder):
    """Load a local control template without importing scripts from the project."""
    from runtime_control import declaration,POSTERIOR
    import eeg_input
    fields={}
    for name in ('app-id.txt','app-name.txt','control.json','eeg-input.json','runtime_app.html'):
        path=folder/name
        require(path.is_file() and not path.is_symlink() and path.stat().st_size<=1024*1024,
                '缺少有效的 '+name)
        fields[name]=path.read_text(encoding='utf-8')
    spec=eeg_input.validate(json.loads(fields['eeg-input.json']))
    controls=json.loads(fields['control.json'])
    require(spec['mode']=='sites' and [p for g in spec['regions'] for p in g['sites']]==['O1','O2']
            and spec['min_hz']<=POSTERIOR['min_hz'] and spec['reference'] is None,
            '共享控制需要后脑 O1、O2 和至少 250 Hz，不能替换该工程的点位或参考。')
    require('default' in controls and all(c==declaration(c['kind']) for c in controls.values()),
            '控制声明无效')
    ident=fields['app-id.txt'].strip()
    name=fields['app-name.txt'].strip()
    require(len(ident)<=75 and re.fullmatch(r'[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*){2,6}',ident)
            and re.fullmatch(r'[\w·-][\w ·-]{0,47}',name),'工程标识或名称异常')
    digest=hashlib.sha256(json.dumps(fields,sort_keys=True).encode()).hexdigest()
    # Only a developer's explicitly selected local template is rendered in the
    # sandbox. An .omniapp always takes the numeric interpreter path above.
    return ident+'/1.0.0/'+digest,dict(name=name,author='本机工程',version='1.0.0',
        guide='请根据作品提示操作。仅传递本局有效的控制事件。',kind=controls['default']['kind'],
        template=fields['runtime_app.html'])


class Preview:
    def __init__(self,root,exe,key,info):
        self.root,self.exe,self.key,self.info=root,exe,key,info
        self.child=None
        self.pipe=None
        self.playing=False
        self.app_open=False
        self.release_error=None
        self.timeout=None
        self.stream=None
        self.expiry=0
        self.sources=[]
        self.deadline=time.monotonic()+1800

    def attach(self):
        require(not self.release_error,'上次释放状态未确认，本页已停用')
        if self.child is not None:
            return
        self.child=subprocess.Popen(link_args(self.exe,self.root),cwd=self.root,env=link_env(),
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            close_fds=True,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        self.pipe=Pipe(self.child)
        self.call=self.pipe.send
        self.identity=health(self.call('health'),self.child.pid)
        require(self.identity['devices']==0,'此页不得继承其他会话的设备或授权。')
        self.sources=self.call('list')
        require(set(self.sources)<=set(SOURCES),'来源超出支持范围')

    def close(self):
        if self.child is None:return
        child=self.child
        # A missing relay is not evidence of release. Keep the first failed
        # check for this page's lifetime, even after closing its private relay.
        def checked(stage,operation):
            try:
                if operation() is True:return True
            except Exception:
                pass
            self.release_error=self.release_error or stage
            return False
        try:
            if self.app_open or self.playing:
                if checked('revoke',lambda:self.call('revoke')):
                    checked('denial',lambda:self.pipe.denied(self.key,{'REVOKED','NOT_AUTHORIZED'}))
                checked('library',lambda:self.call('library'))
            checked('disconnect',lambda:self.call('disconnect'))
            checked('health',lambda:health(self.call('health'),child.pid,self.identity)['devices']==0)
        finally:
            self.child=self.pipe=self.call=self.stream=None
            self.app_open=self.playing=False
            self.expiry=0
            # EOF only on this forwarding process. Never kill the service owner.
            checked('relay',lambda:child.stdin.close() is None)
            try:
                try:child.wait(timeout=4)
                except subprocess.TimeoutExpired:child.kill();child.wait()
            except Exception:
                self.release_error=self.release_error or 'relay'
            finally:checked('relay',lambda:child.stdout.close() is None)

    def expire(self):
        if self.expiry and time.monotonic()>=self.expiry:
            self.timeout='PREVIEW_TIMEOUT' if self.playing else 'DEVICE_TIMEOUT'
            self.close()

    def action(self,op):
        # Check again after handle_request() has waited for the request body.
        self.expire()
        if not self.release_error:
            try:
                result=self._action(op)
            except Exception as error:
                self.close()
                if isinstance(error,ControlError):code=error.code
                elif isinstance(error,ApiError):code=error.code if error.code in API_ERRORS else 'SERVICE_ERROR'
                elif isinstance(error,ValueError):code='VALIDATION_FAILED'
                else:code='SERVICE_ERROR'
                result={'error':code}
            if not self.release_error:return result
        return dict(error='RELEASE_UNCONFIRMED',released=False,stage=self.release_error)

    def _action(self,op):
        if op=='stop':
            self.close()
            return {'released':True}
        if self.timeout and op not in (*SOURCES,'scan'):
            return {'error':self.timeout}
        if op=='scan':
            require(not self.playing,'请先退出本局')
            self.close()
            self.attach()
            self.timeout=None
            try:
                result=self.call('scan.start')
                if result.get('job'):
                    self.call('scan.cancel',result['job'])
                # Hardware selection remains in the trusted foreground Wave host.
                return {'physical':result['state']}
            finally:self.close()
        if op in SOURCES:
            require(not self.playing,'请先退出本局')
            self.close()
            self.attach()
            self.timeout=None
            self.expiry=time.monotonic()+25
            return snapshot(self,op)
        require(self.child is not None,'请先选择设备')
        if op=='status':
            require(not self.playing,'本局已开始')
            self.expiry=time.monotonic()+25
            return snapshot(self,'status')
        if op=='allow':
            require(not self.playing and snapshot(self,'status')['ready'],'请确认来源和设备质量')
            require(self.call('app',self.key) is True,'应用会话打开失败')
            self.app_open=True
            require(self.pipe.denied(self.key,{'NOT_AUTHORIZED'}),'意外继承了控制权限')
            require(self.call('allow',self.key,confirmed=True) is True,'本次控制授权失败')
            self.stream=ControlStream()
            self.playing=True
            self.expiry=time.monotonic()+1.8
            return {'authorized':True}
        require(op=='event' and self.playing,'尚未允许本局控制事件')
        event=self.stream.read(self.pipe,self.key)
        self.expiry=time.monotonic()+1.8
        return event


class PreviewPage(Page):
    frame_policy="frame-src about:; "
    def do_GET(self):
        if not self.local() or self.path!='/':return self.reply(403)
        nonce=secrets.token_hex(16)
        self.reply(200,self.server.html.replace('@N',nonce).encode(),nonce)

    def do_POST(self):
        server=self.server
        if (not self.local() or self.path!='/play' or self.headers.get('Transfer-Encoding') is not None
                or self.headers.get_all('Origin')!=['http://'+server.authority]
                or self.headers.get('Sec-Fetch-Site','same-origin')!='same-origin'
                or self.headers.get_all('Content-Type')!=['text/plain']
                or self.headers.get_all('X-Omni-View')!=[server.ticket]):
            return self.reply(403)
        length=self.headers.get_all('Content-Length',[])
        if len(length)!=1 or not re.fullmatch('[1-9][0-9]?',length[0]):return self.reply(400)
        data=self.rfile.read(int(length[0]))
        if len(data)!=int(length[0]):return self.reply(400)
        if data==b'load' and not server.claimed:
            server.ticket=secrets.token_urlsafe(32)
            server.claimed=True
            result=dict(ticket=server.ticket,info=server.game.info)
        elif server.claimed and data in (b'stop',b'scan',b'virtual',b'virtual2',b'musmet',
                                           b'status',b'allow',b'event',b'quit'):
            op=data.decode()
            if op=='quit':
                server.game.deadline=0
                op='stop'
            result=server.game.action(op)
        else:return self.reply(403)
        self.reply(200,json.dumps(result,allow_nan=False).encode())


def serve(work,no_browser=False):
    root,_=ensure()
    exe=verify_host()
    link_args(exe,root)
    game=Preview(root,exe,*work)
    with Local((HOST,0),PreviewPage) as server:
        server.authority=HOST+':'+str(server.server_port)
        server.ticket=secrets.token_urlsafe(32)
        server.claimed=False
        server.game=game
        server.timeout=.25
        html=(HERE/'preview.html').read_text(encoding='utf-8')
        for section in ('scene','session'):
            html=html.replace('@'+section,(HERE/('preview_'+section+'.js')).read_text(encoding='utf-8'))
        server.html=html
        url='http://'+server.authority+'/#'+server.ticket
        embedded=os.environ.get('OMNI_MAC_WEBVIEW')=='1'
        parent=os.getppid()
        if no_browser or embedded:print(url,flush=True)
        else:webbrowser.open(url)
        try:
            while time.monotonic()<game.deadline and (not embedded or os.getppid()==parent):
                game.expire()
                server.handle_request()
        finally:game.close()
        if game.release_error:raise RuntimeError('无法确认本页已撤权和断开，请回到原对话核对设备状态。')


def run_project(path):
    serve(project(path),'--no-browser' in sys.argv)


def main(argv):
    parser=argparse.ArgumentParser(prog='brain platform preview',allow_abbrev=False)
    parser.add_argument('path',type=Path)
    parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args(argv)
    try:
        work=project(args.path) if args.path.is_dir() else package(args.path)
        serve(work,args.no_browser)
    except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:
        parser.error(str(exc) if isinstance(exc,(RuntimeError,ValueError)) else '无法打开作品，请先校验包和共享服务。')
