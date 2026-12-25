"""Loopback-only, opt-in picture ratings. No device access until the user arms a trial."""
import argparse,csv,json,os,secrets,shutil,tempfile,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

LABELS={'positive','negative','neutral','unsure'}
def connect(key):
    from omnibci import Board
    found=[d for d in Board.discover(transport='ble',timeout=5)
           if d.name=='OmniBCI-8CH' and d.endpoint==key]
    if len(found)!=1:raise ValueError('找不到已确认的 8 导设备。请检查电源、距离和蓝牙占用。')
    return Board.connect(found[0],timeout=18)

def record(board):
    import numpy as np
    board.start()
    try:
        first=board.read(1,timeout=4)
        hz=int(first.sample_rate_hz)
        if hz not in (250,500,1000):raise ValueError('采样率不支持，此次不保存。')
        batches=[first]+[board.read(hz,timeout=3) for _ in range(6)]
        a=np.concatenate([b.eeg_uv for b in batches])
        idx=np.concatenate([b.sample_indices for b in batches])
        if (a.shape!=(6*hz+1,8) or not np.isfinite(a).all() or
            not np.all(np.diff(idx)==1) or any(not b.valid.all() or b.sample_rate_hz!=hz for b in batches)):
            raise ValueError('数据缺失或无效，请检查设备后重试。')
        return dict(hz=hz,first=int(idx[hz]),samples=a[hz:5*hz].tolist())
    finally:board.stop()

class Session:
    def __init__(self,root,key,connector=connect):
        self.root=root
        self.key=key
        self.connector=connector
        self.board=self.payload=self.trial=None
        self.lock=threading.Lock()
        self.until=0
    def clear(self):
        b=self.board
        self.board=self.payload=self.trial=None
        if b is not None:b.close()
    def expire(self):
        if self.trial and time.monotonic()>self.until:self.clear()
    def request(self,op,d):
        with self.lock:
            self.expire()
            if op.startswith('mock/'):
                from mock_review import review
                return review(self.root,op[5:],d,LABELS)
            if op in ('notes','note'):
                folder=self.root/'补记'
                if op=='notes':
                    rows=[json.loads(p.read_text()) for p in sorted(folder.glob('*.json')) if not p.is_symlink()]
                    rows.sort(key=lambda r:str(r.get('recorded_at','')))
                    return dict(rows=rows,root=str(self.root))
                entry=d.get('note') or secrets.token_hex(12)
                image=d.get('image','')
                if (not isinstance(entry,str) or not entry.isascii() or not entry.isalnum() or len(entry)>32
                    or d.get('label') not in LABELS or not isinstance(image,str) or not 0<len(image)<=255):
                    raise ValueError('请检查图片编号和感受。')
                folder.mkdir(mode=0o700,parents=True,exist_ok=True)
                dest=folder/(entry+'.json')
                if folder.is_symlink() or dest.is_symlink():raise ValueError('请使用普通目录保存标注。')
                row=dict(note=entry,trial=None,image=image,label=d['label'],source='retrospective',
                         training_eligible=False,recorded_at=time.time())
                if dest.exists():
                    old=json.loads(dest.read_text())
                    if 'revision' in d and d['revision']!=old.get('revision',0):
                        raise ValueError('这条标注已在其他窗口更新，请刷新后重试。')
                    row['revision']=old.get('revision',0)+1
                    if old.get('label')==row['label'] and 'self_report' in old:row['self_report']=old['self_report']
                if 'revision' not in row:row['revision']=1
                digest=d.get('image_sha256','')
                if digest:
                    if not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest):
                        raise ValueError('图片指纹格式错误。')
                    row.update(image_sha256=digest,source='local_image')
                with tempfile.NamedTemporaryFile(mode='w',dir=folder,delete=False) as f:
                    json.dump(row,f,ensure_ascii=False,indent=2)
                os.replace(f.name,dest)
                return row
            if op=='arm':
                if not self.key:raise ValueError('请先指定已确认的设备。')
                if self.trial:raise ValueError('有尚未结束的看图任务，请先取消或等待超时。')
                self.board=self.connector(self.key)
                self.trial=secrets.token_hex(12)
                self.until=time.monotonic()+30
                return dict(trial=self.trial)
            if not self.trial or d.get('trial')!=self.trial:raise ValueError('本次已过期或未连接，请重看。')
            if op=='cancel':
                self.clear()
                return {}
            if op=='capture' and self.board:
                try:
                    data=record(self.board)
                    self.board.close()
                    self.board=None
                except Exception:
                    self.clear()
                    raise
                self.payload=data
                self.until=time.monotonic()+300
                return dict(hz=data['hz'],count=len(data['samples']))
            if op!='save' or not self.payload:raise ValueError('没有可保存的同步片段。')
            label=d.get('label')
            image=d.get('image','')
            if label not in LABELS or not isinstance(image,str) or len(image)>256:raise ValueError('请检查图片名称和感受。')
            data=self.payload
            self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
            dest=self.root/self.trial
            temp=Path(tempfile.mkdtemp(dir=self.root))
            try:
                with (temp/'eeg.csv').open('x',newline='') as f:
                    w=csv.writer(f)
                    w.writerow(['time']+['CH%d'%i for i in range(1,9)]+['label','marker'])
                    for i,row in enumerate(data['samples']):
                        w.writerow([i/data['hz'],*row,label if label in ('positive','negative') else '',self.trial if i==0 else ''])
                meta=dict(trial=self.trial,image=image,label=label,source='OmniBCI-8CH',hz=data['hz'],
                          first_sample=data['first'],units='uV',window_seconds=[1,5],
                          alignment='software-gated, relative to first sample',rating_time=time.time())
                (temp/'rating.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2))
                temp.rename(dest)
            except Exception:
                shutil.rmtree(temp,ignore_errors=True)
                raise
            self.clear()
            return dict(path=str(dest))
def configure(ap):
    ap.add_argument('--port',type=int,default=0)
    ap.add_argument('--device',help='Confirmed BLE endpoint from Board.discover')
    ap.add_argument('--out',type=Path,default=Path('心花标记'))
    ap.add_argument('--open',action='store_true',help='自动打开本机浏览器')
    ap.add_argument('--mock',action='store_true',help='启用模拟复核页面')
    ap.add_argument('--idle-minutes',type=int,default=120,help='无请求后自动退出的分钟数，默认 120')

def main():
    ap=argparse.ArgumentParser()
    configure(ap)
    a=ap.parse_args()
    serve(a)

def serve(a):
    root=a.out.expanduser().resolve()
    installed=Path(__file__).resolve().parent
    if (installed/'.bundled').exists() and (root==installed.parent or installed.parent in root.parents):
        raise ValueError('标注数据应保存在项目或个人目录，请换一个输出目录。')
    session=Session(root,a.device)
    token=secrets.token_urlsafe(24)
    if a.idle_minutes<1:raise ValueError('空闲时间必须大于零')
    pages={'/':'label.html' if a.device or a.mock else 'labels_lite.html'}
    if a.mock:pages['/review']='review.html'
    last=time.monotonic()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def respond(self,status,obj,html=False):
            body=obj if html else json.dumps(obj,ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Content-Security-Policy',"default-src 'none'; img-src blob: data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'")
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            nonlocal last
            page=pages.get(self.path)
            if not page or self.headers.get('Host')!=host:return self.respond(404,{})
            last=time.monotonic()
            html=Path(__file__).with_name(page).read_bytes().replace(b'__LOCAL_KEY__',token.encode())
            self.respond(200,html.replace(b'__MOCK_ENABLED__',b'yes' if a.mock else b'no'),True)
        def do_POST(self):
            nonlocal last
            if self.headers.get('Host')!=host or self.headers.get('Origin')!='http://'+host or self.headers.get('X-Session')!=token:
                return self.respond(403,{})
            try:
                n=int(self.headers.get('Content-Length',0))
                if not 0<n<=4096:raise ValueError('请求无效。')
                data=json.loads(self.rfile.read(n))
                op=self.path.strip('/')
                if not isinstance(data,dict):raise ValueError('请求格式无效。')
                if op.startswith('mock/') and not a.mock:return self.respond(404,{})
                last=time.monotonic()
                result=session.request(op,data)
            except ValueError as e:return self.respond(400,dict(error=str(e)))
            except Exception as e:return self.respond(503,dict(error='操作未完成，请检查设备连接和保存目录。'+type(e).__name__))
            self.respond(200,result)
    server=ThreadingHTTPServer(('127.0.0.1',a.port),Handler)
    host='127.0.0.1:'+str(server.server_port)
    url='http://'+host+'/'
    print(url,flush=True)
    print('本机保存位置',root,flush=True)
    if a.open:
        import webbrowser
        try:webbrowser.open(url)
        except OSError:print('请从浏览器打开上方地址。',flush=True)
    server.timeout=1
    try:
        while time.monotonic()-last<60*a.idle_minutes or session.trial:
            server.handle_request()
            if session.lock.acquire(False):
                try:session.expire()
                finally:session.lock.release()
    except KeyboardInterrupt:pass
    finally:
        with session.lock:session.clear()
        server.server_close()
if __name__=='__main__':main()
