"""Offline mock API: no external transport, with optional loopback HTTP server."""
import json,math,re,shutil,tempfile,uuid
from pathlib import Path
from signal_io import check,read,process,features,PRESETS
from models import train,compare,load_model,checksum

BASE='https://api.quanyu.example/v1'
DEFAULT=Path('.quanyu/mock-cloud')
def configure(sub):
    p=sub.add_parser('cloud',help='本机模拟评测、微调、任务和模型下载')
    p.add_argument('--store',type=Path,default=DEFAULT)
    q=p.add_subparsers(dest='action',required=True)
    for action in ['evaluate','finetune']:
        c=q.add_parser(action)
        c.add_argument('--data',required=True,type=Path)
        c.add_argument('--preset',choices=PRESETS,default='basic')
        c.add_argument('--submit-only',action='store_true')
        if action=='evaluate':c.add_argument('--models',default='ratio,strict')
    for action in ['status','download','cancel']:
        c=q.add_parser(action);c.add_argument('id')
        if action=='download':c.add_argument('--out',type=Path,required=True)
    c=q.add_parser('serve');c.add_argument('--port',type=int,default=9077)

def put(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2))
    tmp.replace(path)
def get(path):return json.loads(path.read_text())
def windows(data):
    check(isinstance(data,list) and 1<=len(data)<=20000,'需要 1–20000 个完整特征窗口')
    for row in data:
        b=row['bands'];label=row.get('label','')
        check(isinstance(b,list) and len(b)==5 and all(type(x) in (float,int) and math.isfinite(x) and 0<=x<=1 for x in b),'频带特征不合法')
        check(isinstance(label,str) and len(label)<=120,'标签格式错误')
    return [dict(t=2*i,bands=w['bands'],label=w.get('label','')) for i,w in enumerate(data)]

class MockAPI:
    def __init__(self,root):self.root=Path(root)
    def route(self,method,path,body=None):
        payload=self.handle(method,path,body or {})
        return dict(mock=True,uploaded=False,endpoint=BASE+path,**payload)
    def handle(self,method,path,body):
        if method=='POST' and path in ('/evaluations','/finetunes'):
            samples=windows(body['windows'])
            preset=body.get('preset','basic')
            check(preset in PRESETS,'未知预处理')
            models=body.get('models',['ratio','strict'])
            check(isinstance(models,list) and 0<len(models)<=10,'评测模型列表为空或过长')
            for model in models:
                if isinstance(model,str):
                    check(model in ('ratio','strict'),'仅允许内置模型或模型数据，服务不接收路径')
                else:
                    check(isinstance(model,dict) and model.get('kind')=='centroid-v1' and model.get('preset')==preset,'模型与预处理不匹配')
                    centers=model.get('centers')
                    check(isinstance(centers,dict) and len(centers)>=2 and isinstance(model.get('train_hash'),str),'个人模型缺少类别或训练摘要')
                    windows([dict(bands=b,label=k) for k,b in centers.items()])
            job=uuid.uuid4().hex
            folder=self.root/job;folder.mkdir(parents=True,mode=0o700)
            put(folder/'request.json',dict(windows=samples,models=models,preset=preset))
            state=dict(id=job,status='queued',task=path[1:],windows=len(samples),preset=preset)
            put(folder/'job.json',state)
            return state
        m=re.fullmatch(r'/jobs/([0-9a-f]{32})(/artifact)?',path)
        check(m and method in ('GET','DELETE'),'未知接口或任务编号')
        folder=self.root/m[1]
        check((folder/'job.json').is_file(),'任务不存在')
        state=get(folder/'job.json')
        if m[2]:
            check(method=='GET' and state['status']=='succeeded','产物尚不可用')
            return dict(id=state['id'],artifact=get(folder/'artifact.json'),sha256=state['sha256'])
        if method=='DELETE':
            check(state['status'] in ('queued','running'),'任务已结束')
            state['status']='cancelled'
        elif state['status']=='queued':state['status']='running'
        elif state['status']=='running':
            try:
                req=get(folder/'request.json')
                if state['task']=='finetunes':
                    obj=train(req['windows'],folder/'artifact.json',state['preset'])
                    state['result']=dict(kind='centroid-v1',counts=obj['counts'])
                else:
                    names=[]
                    for i,model in enumerate(req['models']):
                        if isinstance(model,str):names.append(model)
                        else:
                            dest=folder/f'personal-{i+1}.json'
                            put(dest,model);names.append(str(dest))
                    with tempfile.TemporaryDirectory() as tmp:
                        rows=compare({'mock':req['windows']},names,state['preset'],Path(tmp))
                    for row in rows:row['model']=Path(row['model']).name
                    put(folder/'artifact.json',rows)
                    state['result']=[{k:r[k] for k in ('model','n','labeled','score','reason')} for r in rows]
                state['status']='succeeded'
                state['sha256']=checksum(get(folder/'artifact.json'))
                state['artifact_url']=BASE+path+'/artifact'
            except Exception as e:
                state.update(status='failed',error=str(e))
        put(folder/'job.json',state)
        if state['status'] in ('succeeded','failed','cancelled'):(folder/'request.json').unlink(missing_ok=True)
        return state

def serve(api,port):
    from http.server import BaseHTTPRequestHandler,HTTPServer
    class Handler(BaseHTTPRequestHandler):
        def handle_request(self):
            try:
                check(self.headers.get('Host') in (f'127.0.0.1:{port}',f'localhost:{port}') and not self.headers.get('Origin'),'仅供本机非浏览器客户端')
                check(self.path.startswith('/v1/'),'路径必须以 /v1/ 开始')
                size=int(self.headers.get('Content-Length','0'))
                check(0<=size<=4*1024*1024,'请求过大')
                if self.command=='POST':check(self.headers.get_content_type()=='application/json','要求 JSON')
                body=json.loads(self.rfile.read(size)) if size else {}
                result=api.route(self.command,self.path[3:],body)
                self.send_response(202 if self.command=='POST' else 200)
            except Exception as e:
                self.send_response(400);result=dict(mock=True,uploaded=False,error=str(e))
            data=json.dumps(result,ensure_ascii=False).encode()
            self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
        do_POST=do_GET=do_DELETE=handle_request
        def log_message(self,*args):pass
    with HTTPServer(('127.0.0.1',port),Handler) as srv:
        print('Mock http://127.0.0.1:%d/v1'%port,flush=True)
        srv.serve_forever()

def run(a):
    api=MockAPI(a.store)
    if a.action=='serve':return serve(api,a.port)
    if a.action in ('evaluate','finetune'):
        rows=features(process(read(a.data),a.preset))
        body=dict(preset=a.preset,windows=[dict(bands=r['bands'],label=r['label']) for r in rows])
        if a.action=='evaluate':body['models']=[load_model(name.strip(),a.preset) for name in a.models.split(',')]
        result=api.route('POST','/evaluations' if a.action=='evaluate' else '/finetunes',body)
        if not a.submit_only:
            for _ in range(2):result=api.route('GET','/jobs/'+result['id'])
    else:
        path='/jobs/'+a.id
        if a.action=='download':
            result=api.route('GET',path+'/artifact')
            obj=result.pop('artifact')
            check(checksum(obj)==result['sha256'],'产物摘要不符，停止写入')
            with a.out.open('x') as f:json.dump(obj,f,ensure_ascii=False,indent=2)
            result['saved']=str(a.out)
        else:result=api.route('DELETE' if a.action=='cancel' else 'GET',path)
    print(json.dumps(result,ensure_ascii=False))
    if result.get('status')=='failed':raise SystemExit(1)
