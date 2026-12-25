"""Per-process MCP scope. A host chooses a profile at startup, never in tool input."""
import datetime as dt,json,re
import brain_reference as ref
import brain_lab as lab
import brain_insights as ins
import brain_journey as journey
import brain_journal as journal

BASE=set('list_authorizations revoke_authorization get_signal_quality list_brain_skills'.split())
ROLES={
 'study':BASE|{'get_brain_state'},
 'work':BASE|{'get_monitor_status'},
 'game':BASE|{'get_brain_state','subscribe_brain_event','read_brain_events','unsubscribe_brain_event'},
 'experiment':BASE|set(lab.TOOLS)|set(journey.TOOLS)|{ins.REPORT,ins.TRACE},
 'developer':None}
ROLES['experiment'].discard(lab.DELETE)
STARTERS={
 'first':('我的第一个脑电应用','先讲五步，只问我想解决什么。没有设备可以先用虚拟设备。'),
 'idea':('帮我想个点子','从学习、创作、休息里给一个简单例子，等我选。'),
 'game':('做一个小游戏','先确认玩法，再用虚拟信号试玩，信号差时暂停。'),
 'agent':('接入我的助手','先确认用途和允许读取的范围，优先只读，不启动监测。'),
 'study':('七天学习助手','比较音乐和安静时学习是否顺手。先讲七天计划，等我同意创建虚拟实验。'),
 'report':('看我的数据','只读已授权的摘要，标明来源，样本不足就直说。'),
 'train':('训练自己的评分模型','核对进度，先说明本地训练限制，等我确认。'),
 'resume':('继续昨天的开发','只查询现有项目，若有待评分先问我，不自动采集。'),
 'help':('看工作站截图','只分析我主动附上的截图，先提醒遮住身份和设备编号。不清楚就问，不猜通道。')}
TEMPLATES={'daily/{date}':'当天摘要','weekly/{week}':'自然周摘要','experiments/{id}':'指定实验',
 'models/{id}/{version}':'模型评测','sessions/{id}/quality':'已保存轮次的质量信息','activities/{activity}':'活动摘要'}
PREFIX='brain://me/'
def allowed(s,name):
    mask=ROLES[getattr(s,'role','developer')]
    return mask is None or name in mask

def catalog(role):
    developer=role=='developer'
    exp=role=='experiment'
    study=role=='study'
    templates=[dict(name=v,uriTemplate=PREFIX+k,mimeType='application/json') for k,v in TEMPLATES.items()
               if developer or (exp and not k.startswith('activities')) or (study and k.startswith(('daily','weekly')))]
    resources={k:v for k,v in journey.RESOURCES.items() if developer or (exp and k in ('projects','models'))}
    if developer or role=='work':resources['work']='工作安排建议（需本人先共享）'
    prompts=[dict(name=k,description=t,arguments=[]) for k,(t,_) in STARTERS.items()
             if developer or (exp and k in ('resume','study','train','report','help')) or k in ('agent','help','idea')]
    return dict(templates=templates,resources=resources,prompts=prompts,panel=developer,events=developer or role=='game')

def prompt(role,params):
    name=params.get('name')
    lab.require(name in [p['name'] for p in catalog(role)['prompts']] and not params.get('arguments'),'模板不存在或参数错误。')
    title,text=STARTERS[name]
    return dict(description=title,messages=[dict(role='user',content=dict(type='text',text=title+'。'+text))])

def completion(s,p):
    name=p['argument']['name']
    uri=p['ref'].get('uri')
    values=[]
    allowed_templates=[d['uriTemplate'] for d in catalog(s.role)['templates']]
    if uri in allowed_templates and '{'+name+'}' in uri:
        today=dt.date.today()
        if name in ('date','week'):
            values=list(dict.fromkeys((today-dt.timedelta(days=i)).strftime('%Y-%m-%d' if name=='date' else '%G-W%V') for i in range(35)))
        elif name=='activity':values=ins.ACTIVITIES[:-1]
        elif name in ('id','version'):
            rows=journey.projects(s)
            if name=='id':values=[r['id'] for r in rows][:100]
            else:
                key=p.get('context',{}).get('arguments',{}).get('id')
                values=sorted(set(str(m['version']) for r in rows if r['id']==key for m in [r['model'],r['deployment']] if m))
    return dict(completion=dict(values=[v for v in values if v.startswith(p['argument']['value'])]))

def period(kind,value):
    if kind=='daily':
        start=dt.date.fromisoformat(value)
        lab.require(start.isoformat()==value,'日期格式请用 YYYY-MM-DD。')
        return start,start+dt.timedelta(days=1)
    lab.require(re.fullmatch(r'\d{4}-W\d{2}',value),'周格式请用 YYYY-Www。')
    start=dt.date.fromisocalendar(int(value[:4]),int(value[-2:]),1)
    return start,start+dt.timedelta(days=7)

def read(s,uri):
    lab.require(lab.fresh(s),'权限已变化。')
    c=catalog(s.role)
    if uri==PREFIX+'work' and 'work' in c['resources']:
        import brain_work
        lab.require(s.mode=='demo','工作助手仅支持虚拟演练。')
        info=brain_work.shared()
        lab.require(lab.fresh(s),'授权已改变。')
        return dict(uri=uri,mimeType='application/json',text=json.dumps(info,ensure_ascii=False))
    if uri in [PREFIX+k for k in c['resources']]:return journey.resource(s,uri)
    lab.require(isinstance(uri,str) and uri.startswith(PREFIX),'地址无效。')
    lab.require(any(re.fullmatch(re.sub(r'\{\w+\}','[a-z0-9W-]+',d['uriTemplate']),uri) for d in c['templates']),'没有此资源。')
    kind,value,*rest=uri[len(PREFIX):].split('/')
    data=dict(source=s.mode,demo=s.mode=='demo')
    if kind=='activities':
        lab.require(value in ins.ACTIVITIES[:-1],'活动不存在。')
        entries=journey.expect(s.call(ins.TIMELINE,{}))['entries']
        matches=[r for r in entries if r['activity']==value]
        data.update(activity=value,total=len(matches),helpful=sum(m['rating']=='helpful' for m in matches))
    elif kind in ('daily','weekly'):
        start,end=period(kind,value)
        total=score=0
        for row in journey.projects(s):
            with lab.edit(s,row['id']) as p:
                if s.role=='study' and not p.get('study'):continue
                for r in p['rows']:
                    if start<=dt.date.fromtimestamp(r['measured'])<end:
                        score+=r['rating'];total+=1
        data.update(period=value,rounds=total,mean_rating=round(score/total,2) if total else None)
    else:
        lab.require(re.fullmatch('[a-f0-9]{12}',value),'编号错误。')
        r=journey.projects(s,value)[0]
        if kind=='experiments':data.update(experiment=r)
        elif kind=='sessions':
            data.update(accepted=r['completed']+int(r['pending']),note='仅保存通过筛查的轮次。无法还原接触阻抗或失败次数。')
        else:
            with lab.edit(s,value) as p:
                versions=[r['model'],r['deployment']]+[t.get('result') for t in reversed(p.get('jobs',[]))]
                found=next((m for m in versions if m and str(m['version'])==rest[0]),None)
                lab.require(found,'此版本无保留摘要。')
                data.update(model=found)
    lab.require(lab.fresh(s),'授权已改变。')
    return dict(uri=uri,mimeType='application/json',text=json.dumps(data,ensure_ascii=False))

PREVIEW='preview_service_consent'
def preview(s):
    """Inert, loopback-only consent rehearsal. No credentials or grants."""
    import http.server,threading,secrets
    if getattr(s,'preview',None):s.preview.shutdown()
    path='/'+secrets.token_hex(18)
    class Page(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            if self.headers.get('Host')!=host or self.path!=path or not lab.fresh(s):return self.send_error(404)
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write("""<!doctype html><meta name=viewport content="width=device-width, initial-scale=1"><title>全域 · 模拟授权</title>
<style>body{max-width:520px;margin:10vh auto;padding:24px;color:#17483b;font:18px/1.7 system-ui}button{background:#17483b;color:white;padding:14px;border-radius:12px;border:0;font:inherit}</style>
全域智能 · 仅演练<h1>允许学习助手查看每日汇总吗？</h1><p>示例范围为轮数与平均自评分。不含原始脑电、身份和其他项目。不需要输入账号。不会上传或改变任何权限。</p>
<div><button onclick="this.parentNode.textContent='已演练同意。没有实际授权。'">模拟同意</button> <button onclick="this.parentNode.textContent='已取消。'">取消</button></div>""".encode())
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Page)
    host='127.0.0.1:'+str(server.server_port)
    s.preview=server
    def run():
        try:server.serve_forever(poll_interval=.1)
        finally:server.server_close()
    threading.Thread(target=run,daemon=True).start()
    timer=threading.Timer(180,server.shutdown)
    timer.daemon=True
    timer.start()
    return dict(demo=True,authorized=False,url='http://'+host+path,message='仅演练，不登录、不上传。三分钟内可在本机打开。')
