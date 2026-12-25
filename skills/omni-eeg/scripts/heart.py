"""Local Heartflower training, versioned loopback inference and optional SDK windows."""
import argparse, hashlib, json, secrets, sys, threading, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from personal_svm import data,features

def pack(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,ensure_ascii=False).encode()

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def public(root):
    for name,sha in [('x','c3960f6ce19a96edb99511a8543961e3a3ae1d42dc8b68554dcc2bf1bc6d4865'),('y','3f7b82fb286c18cedbf5693badd54ddcb1f5f8154ac58d42c70abe80e4167063')]:
        if digest((root/(name+'.npy')).read_bytes())!=sha:raise ValueError('公开数据校验失败')
    x=np.load(root/'x.npy',allow_pickle=False).reshape(43,15,32)
    y=np.load(root/'y.npy',allow_pickle=False).reshape(43,15)*2-1
    return [(x[3:,:9].reshape(-1,32),y[3:,:9].ravel()),(x[2,:9],y[2,:9]),(x[2,9:],y[2,9:])]

def sessions(roots):
    from readiness import inventory
    seen=set()
    rates=set()
    groups=[]
    for root in roots:
        counts,_,hz=inventory(root)
        if counts['invalid']:raise ValueError('请先处理异常同步记录')
        rates.update(hz)
        x,y,images=data(root)
        if seen&images:raise ValueError('跨组图片重复')
        seen.update(images)
        groups.append((x,y))
    if len(rates)!=1:raise ValueError('采样率不匹配')
    return groups,rates.pop()

def fit(x,y,source,hz,parent=None):
    if set(y)!={-1,1} or not np.isfinite(x).all():raise ValueError('需要两类有效数据')
    if parent is None:
        mean=x.mean(0)
        scale=x.std(0).clip(1e-6)
        w=np.zeros(x.shape[1]+1)
    else:
        mean,scale,w=[np.array(parent[k]) for k in ('mean','scale','weights')]
    z=np.column_stack(((x-mean)/scale,np.ones(len(x))))
    start=w.copy()
    # Class-balanced logistic loss with penalty toward the starting checkpoint.
    weight=np.array([.5/(y==i).sum() for i in y])
    for _ in range(3 if parent else 180):
        gradient=z.T@(-weight*y/(1+np.exp(np.clip(y*(z@w),-50,50))))
        w-=.08*(gradient+.1*(w-start))
    return dict(source=source,hz=hz,mean=mean.tolist(),scale=scale.tolist(),weights=w.tolist(),
                parent=digest(pack(parent)) if parent else None,n=len(y))

def score(model,x):
    w=np.array(model['weights'])
    a=np.asarray(x,dtype=float)
    if a.ndim!=1 or len(a)!=len(w)-1 or not np.isfinite(a).all():raise ValueError('输入不匹配')
    return float(((a-model['mean'])/model['scale'])@w[:-1]+w[-1])

def evaluate(m,x,y):
    pred=np.array([1 if score(m,v)>=0 else -1 for v in x])
    waits=int(sum(abs(score(m,v))<.05 for v in x))
    return dict(wait=waits,correct=int((pred==y).sum()),positive=int((y==1).sum()),negative=int((y==-1).sum()),
                false_wind=int(((pred==-1)&(y==1)).sum()),false_water=int(((pred==1)&(y==-1)).sum()))

def train(a):
    if a.public:
        groups,hz,source=public(a.public),None,'INTERFACES'
    else:
        groups,hz=sessions(a.sessions)
        source='OmniBCI-8CH'
    (x,y),(u,v),(tx,ty)=groups
    out=a.out
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    base=fit(x,y,source,hz)
    (out/'base.json').write_bytes(pack(base))
    base=json.loads((out/'base.json').read_bytes())
    tuned=fit(u,v,source,hz,base)
    (out/'personal.json').write_bytes(pack(tuned))
    np.savez(out/'holdout.npz',x=tx,y=ty)
    report=dict(source=source,base_count=len(y),personal_count=len(v),test_count=len(ty),
                base=evaluate(base,tx,ty),personal=evaluate(tuned,tx,ty),
                parent=tuned['parent'],version=digest(pack(tuned)),
                delta=float(np.linalg.norm(np.subtract(tuned['weights'],base['weights']))))
    (out/'report.json').write_bytes(pack(report))
    print(pack(report).decode())

def serve(a):
    report=json.loads((a.out/'report.json').read_bytes())
    models={}
    for name,key in [('base','parent'),('personal','version')]:
        raw=(a.out/(name+'.json')).read_bytes()
        if digest(raw)!=report[key]:raise ValueError('模型版本校验失败')
        models[name]=json.loads(raw)
    if models['personal']['parent']!=report['parent']:raise ValueError('父版本不匹配')
    if a.device and report['source']!='OmniBCI-8CH':raise ValueError('禁止用公开特征模型接实时设备')
    test=np.load(a.out/'holdout.npz',allow_pickle=False)['x']
    lock=threading.Lock()
    state=dict(active='personal',generation=0)
    token=secrets.token_hex(24)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send(self,body,mime='application/json',status=200):
            self.send_response(status)
            self.send_header('Content-Type',mime+'; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Frame-Options','DENY')
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            if self.headers.get('Host')!=host or self.path!='/':return self.send_error(404)
            self.send((HERE/'heart.html').read_text().replace('__KEY__',token).encode(),'text/html')
        def do_POST(self):
            if self.headers.get('Host')!=host or self.headers.get('X-Heart')!=token or self.headers.get('Origin',url)!=url:return self.send_error(403)
            try:
                if self.path not in ('/infer','/status','/deploy/base','/deploy/personal','/stop'):raise ValueError()
                size=int(self.headers.get('Content-Length','0'))
                if not 0<=size<=128:raise ValueError()
                d=json.loads(self.rfile.read(size) or b'{}')
                with lock:
                    if self.path.startswith('/deploy/') or self.path=='/stop':
                        state.update(active=None if self.path=='/stop' else self.path.split('/')[-1],generation=state['generation']+1)
                    name,g=state['active'],state['generation']
                result=dict(active=name,generation=g,live=bool(a.device),report=report)
                if self.path=='/infer':
                    if not name or d['generation']!=g:raise ValueError()
                    i=int(d['index'])
                    if not 0<=i<len(test) and not a.device:raise ValueError()
                    if a.device:
                        from label_session import connect,record
                        if not capture.acquire(False):raise ValueError()
                        try:
                            board=connect(a.device)
                            try:s=record(board)
                            finally:board.close()
                            if s['hz']!=models[name]['hz']:raise ValueError()
                            vec=features(np.array(s['samples']),s['hz'])
                        finally:capture.release()
                    else:vec=test[i]
                    margin=score(models[name],vec)
                    with lock:
                        if state['generation']!=g:raise ValueError()
                    result.update(id=secrets.token_hex(6),version=digest(pack(models[name])),index=i,
                                  action='wait' if abs(margin)<.05 else 'water' if margin>0 else 'wind',margin=margin)
                    print(result['id'],name,result['version'][:12],i,result['action'],flush=True)
                self.send(pack(result))
            except Exception as e:
                print('已暂停',type(e).__name__,flush=True)
                self.send(pack(dict(error='无可用新信号或服务状态改变，已暂停。')),status=409)
    capture=threading.Lock()
    server=ThreadingHTTPServer(('127.0.0.1',a.port),Handler)
    host='127.0.0.1:'+str(server.server_port)
    url='http://'+host
    print(url+'/',flush=True)
    server.serve_forever()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--public',type=Path)
    group.add_argument('--sessions',nargs=3,type=Path)
    group.add_argument('--serve',action='store_true')
    p.add_argument('--port',type=int,default=0)
    p.add_argument('--device')
    a=p.parse_args()
    try:serve(a) if a.serve else train(a)
    except (ValueError,OSError,KeyError) as e:p.error(str(e))
