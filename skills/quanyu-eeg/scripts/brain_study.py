"""Seven-day virtual study. No cloud, device, or always-on collection."""
import argparse,datetime as dt,http.server,json,re,secrets,shlex,subprocess,sys,webbrowser
from pathlib import Path
import brain_agent as agent
import brain_access as access
import brain_lab as lab
import brain_journey as j
import brain_insights as ins

from journey_cli import call,collect

ROOT=Path(__file__).resolve().parent
HELP={
 'missing':'先确认设备供电、距离和蓝牙权限。关闭其他占用连接的软件再扫描。仍找不到可先用虚拟设备。',
 'contact':'请按工作站标出的通道核对佩戴图，拨开头发，让电极轻贴头皮，再检查信号。不要凭颜色猜脑区。',
 'noise':'先保持静止并放松下颌，远离干扰源，再检查一次。异常期间不记录评分。',
 'unknown':'先遮住姓名、蓝牙地址和编号。在 Mac 同时按两个 Command 键，把工作站窗口附到对话，发送前检查内容。也可以只描述报错。'}
def today():return dt.date.today()
def create(s):
    key=call(s,lab.CREATE,a='轻音乐',b='安静',unit='道题',seconds=6)['id']
    with lab.edit(s,key,True) as p:
        p.update(study=today().isoformat(),objective='轻音乐和安静，哪种环境学习更顺手？')
    return key

def state(s,key):
    lab.require(re.fullmatch('[0-9a-f]{12}',key or ''),'请选择学习实验。')
    with lab.edit(s,key) as p:
        lab.require(p.get('study'),'这不是七天学习实验。')
        day=(today()-dt.date.fromisoformat(p['study'])).days+1
        valid,now=lab.study_days(p)
        n=len(p['rows'])
        job=j.view(p['jobs'][-1]) if p.get('jobs') else None
        model=lab.report(p)['model']
        pending=p['pending']
        message='每天各试一次轻音乐和安静。虚拟信号加速生成，不播放音乐。'
        if valid:
            means=[sum(r['rating'] for pair in valid for r in pair if r['side']==side)/len(valid) for side in 'AB']
            message=f'同日完整对比 {len(valid)} 次，轻音乐平均 {means[0]:.1f} 分，安静平均 {means[1]:.1f} 分。'
            if len(valid)>=7:
                message+=('两种环境相近，可按喜好选。' if abs(means[0]-means[1])<.5 else
                         '下次可以先试'+('轻音乐' if means[0]>means[1] else '安静')+'，换一组同难度题再验证。')
            else:message+='还不能下结论。'
        if pending:step='score'
        elif job and job['status'] in ('working','input_required'):step=job['status']
        elif len(valid)>=7 and model and model['version']==n:step='complete' if p.get('deployment') else 'review'
        elif len(valid)>=7:step='train'
        elif now>=2 or day<1:step='wait'
        else:step='collect'
        if day>7 and len(valid)<7:message+='有缺测，继续补齐七个完整对比日，不代填。'
        return dict(id=key,day=day,days=len(valid),today=now,n=n,step=step,summary=message,
                    condition=p[lab.condition(p)] if n<40 else '',model=model,task=job,virtual=True)

def studies(s):
    return [r['id'] for r in j.projects(s) if r.get('study')]

def report(s,key):
    r=state(s,key)
    actions=dict(score='有一轮未评分。记不清可以重做。',collect='准备好再做下一轮。',wait='今天先到这里，明天继续。',
      train='七组对比已完成，可以决定是否训练。',input_required='训练正在等你确认。',working='本机正在训练。',
      review='先比较误差，再决定是否模拟部署。',complete='已完成本地演练。')
    return dict(day=r['day'],step=r['step'],message='虚拟学习实验 · '+r['summary']+actions[r['step']])

def act(s,a):
    op=a.get('op')
    if op=='list':return dict(projects=[dict(id=r['id'],date=r['study'],n=r['completed'],pending=r['pending']) for r in j.projects(s) if r['study']])
    if op=='new':return state(s,create(s))
    key=a.get('id')
    r=state(s,key)
    step=r['step']
    if op=='read':return r
    lab.require(a.get('n')==r['n'],'进度已更新，请刷新。')
    if op=='collect' and step=='collect':
        lab.require(r['n']<40,'已到四十轮，请新建实验。')
        try:collect(s,key)
        except ValueError:raise ValueError('信号中断，本轮未保存。检查连接后可重试。')
    elif op=='score' and step=='score':
        call(s,lab.RATE,id=key,round=r['n']+1,rating=a['rating'],count=a['count'])
    elif op=='undo' and step=='score':call(s,lab.UNDO,id=key,round=r['n']+1)
    elif op=='train' and step=='train':call(s,j.TRAIN,id=key,review=True)
    elif op in ('continue','cancel') and step in ('working','input_required'):
        tid=r['task']['task_id']
        lab.require(a.get('task')==tid,'任务已变化。')
        if op=='cancel':call(s,j.CANCEL,task_id=tid)
        else:call(s,j.TRAIN,id=key,task_id=tid,decision=op)
    elif op=='deploy' and step=='review':call(s,ins.DEPLOY,id=key,target='local_mock')
    elif op=='replay' and step=='complete':
        d=j.projects(s,key)[0]['deployment']
        r['prediction']=call(s,ins.INVOKE,id=key,deployment_id=d['deployment_id'],round=1)['predicted_rating']
        return r
    else:raise ValueError('当前步骤已变化，请刷新确认。')
    return state(s,key)

def serve(s,show=True,page='study.html',handler=None):
    token=secrets.token_urlsafe(32)
    class Page(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send(self,payload,kind='application/json'):
            self.send_response(200)
            self.send_header('Content-Type',kind+'; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(payload)
        def do_GET(self):
            if self.path!='/' or self.headers.get('Host')!=host:return self.send_error(404)
            self.send((ROOT/page).read_bytes(),'text/html')
        def do_POST(self):
            if (self.path!='/step' or self.headers.get('Host')!=host or self.headers.get('Origin')!=origin
                or self.headers.get('X-Study')!=token):return self.send_error(403)
            try:
                n=int(self.headers['Content-Length'])
                lab.require(0<n<2048,'请求过长。')
                payload=json.loads(self.rfile.read(n))
                answer=handler(payload) if handler else act(s,payload)
            except (ValueError,KeyError,TypeError,AttributeError) as e:answer=dict(error=str(e)[:125])
            self.send(json.dumps(answer).encode())
    with http.server.HTTPServer(('127.0.0.1',0),Page) as httpd:
        host='127.0.0.1:'+str(httpd.server_port)
        origin='http://'+host
        url=origin+'/#'+token
        print(url,flush=True)
        if show:webbrowser.open(url)
        httpd.serve_forever()

def command(*args):
    return shlex.join([sys.executable,'-I','-B',str(ROOT/'brain'),*args])

def actions(folder):
    path=folder/'.codex/environments/environment.toml'
    path.parent.mkdir(parents=True,exist_ok=True)
    lines=['version = 1','name = "全域学习助手"','[setup]','script = ""']
    items={'七天学习助手':['study','open'],'查看进度':['journey','list'],'检查虚拟信号':['study','signal'],
           '语音实验':['journey','voice'],'训练和回放':['study','open'],'打开标注':['label','--help'],
           '运行浏览器验收':['study','test']}
    for label,args in items.items():
        cmd=command(*args) if label!='打开标注' else shlex.join([str(ROOT/'打开本地标注.command')])
        lines+=['','[[actions]]','name = '+json.dumps(label,ensure_ascii=False),'icon = "run"','command = '+json.dumps(cmd,ensure_ascii=False)]
    with path.open('x') as f:f.write('\n'.join(lines)+'\n')
    return str(path)

def plan(key):
    return dict(name='七天学习复盘',kind='heartbeat',rrule='FREQ=DAILY;BYHOUR=20;BYMINUTE=0;BYSECOND=0',status='PAUSED',
     prompt='只运行 '+command('study','report','--id',key)+' 。转述虚拟学习摘要和一个建议。不要采集、补分、启动训练或上传。七个完整对比日后提示停止任务。')

def main(argv):
    p=argparse.ArgumentParser(description='七天学习助手 · 仅虚拟设备')
    p.add_argument('action',choices='new open report automation actions signal test help'.split())
    p.add_argument('--id')
    p.add_argument('--no-open',action='store_true')
    p.add_argument('--image',type=Path,help='仅在本机识别主动指定的工作站截图')
    p.add_argument('--issue',choices=list(HELP),default='unknown')
    a=p.parse_args(argv)
    s=agent.Session()
    try:
        if a.action=='open':return serve(s,not a.no_open)
        if a.action=='actions':out=actions(Path.cwd())
        elif a.action=='signal':out=call(s,agent.QUALITY)
        elif a.action=='help':
            issue=a.issue
            if a.image:
                lab.require(a.image.is_file() and a.image.stat().st_size<25000000,'请选择小于 25 MB 的截图。')
                try:
                    proc=subprocess.run([ROOT/'StudyVisionMac',a.image.resolve()],capture_output=True,text=True,timeout=30)
                    issue=proc.stdout.strip() if proc.returncode==0 else 'unknown'
                except (OSError,subprocess.TimeoutExpired):issue='unknown'
                out='仅按截图文字初筛，请对照工作站实际状态。'+HELP.get(issue,HELP['unknown'])
            else:out=HELP[issue]
        elif a.action=='new':out=state(s,create(s))
        elif a.action=='test':
            import shutil
            node=shutil.which('node') or '/Applications/ChatGPT.app/Contents/Resources/node'
            raise SystemExit(subprocess.call([node,str(ROOT/'study_test.cjs')]))
        else:
            keys=studies(s)
            key=a.id or (keys[0] if len(keys)==1 else None)
            lab.require(key in keys,'请先选择学习项目。双击七天学习助手或用 --id 指明编号。')
            out=report(s,key) if a.action=='report' else plan(key)
        print(json.dumps(out,ensure_ascii=False) if isinstance(out,dict) else out)
    except FileExistsError:sys.exit('已有本地环境配置，已保留。可在桌面设置中添加操作。')
    except (ValueError,OSError) as e:sys.exit(str(e))
    except KeyboardInterrupt:pass
    finally:s.reset()
