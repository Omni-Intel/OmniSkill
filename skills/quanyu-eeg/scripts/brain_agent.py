"""Local, single-client MCP server. No listening socket or arbitrary file input."""
import argparse, csv, json, os, subprocess, sys, tempfile, time
from pathlib import Path
import signal_io
import brain_reference as ref
import brain_journal as journal
import brain_lab as lab
import brain_panel as panel
import background_monitor as bg
import brain_insights as insights
import brain_journey as journey
import brain_access as access

QUALITY, STATE, EXPORT = 'get_signal_quality', 'get_brain_state', 'export_raw_eeg'
COMPARE = 'compare_brain_reference'
ACCESS, REVOKE = 'list_authorizations', 'revoke_authorization'
TOOLS = {
    access.PREVIEW:'用户主动要求时预览本机网页授权流程，仅演练，不改变权限。',
    ACCESS:'查看本工具进程已获的会话读取权限和剩余秒数。不读取脑电。',
    REVOKE:'按本人要求停用当前工具进程，清除其会话权限。其他助手不受影响。',
    **journal.TOOLS,
    **journey.TOOLS,
    **lab.TOOLS,
    **panel.TOOLS,
    **bg.TOOLS,
    **insights.TOOLS,
    COMPARE: '用户主动要求时，与本机一次 20 秒睁眼参考比较。每次真机比较单独确认，只返回差值。',
    QUALITY: '检查最近两秒信号的平线与异常波动，不能代替阻抗检测。',
    STATE: '读取两秒频段占比与事件建议。模拟结果不可用于本人，不能推断情绪、注意力或睡眠。',
    EXPORT: '仅当用户要求时，逐次确认将刚才的两秒原始数据保存到本机。不会返回波形。'
}
EVENTS = {'focus':'暂缓非紧急提醒', 'tired':'缩短回复，询问是否稍后继续',
          'sleep':'保存播放进度并暂停', 'poor':'停止依据脑电调整行为，恢复常规设置',
          'unknown':'询问本人感受，由本人决定是否休息'}

def policy(event, quality, action='suggest', allowed=()):
    """Host-side example. Only these reversible local actions are eligible."""
    if action in ('payment','contract','diagnosis','infer_intent'):
        return 'blocked'
    if action in ('message','calendar','upload','export'):
        return 'confirm_each_time'
    if quality != 'pass' or event not in ('focus','tired','sleep'):
        return 'stop'
    expected = {'focus':'defer_nonurgent','tired':'brief','sleep':'pause_with_bookmark'}
    return 'local' if action == expected[event] and action in allowed else 'suggest_only'

def approve(message):
    script = '''on run argv
    set resultBox to display dialog (item 1 of argv) with title "全域脑电 · 本地 Agent" buttons {"拒绝", "允许"} default button "拒绝" cancel button "拒绝" giving up after 45
    if gave up of resultBox then return "no"
    return button returned of resultBox
end run'''
    try:
        p = subprocess.run(['/usr/bin/osascript','-e',script,message],
                           capture_output=True,text=True,timeout=50)
        return p.returncode == 0 and p.stdout.strip() == '允许'
    except (OSError,subprocess.TimeoutExpired):
        return False

def capture(port, seconds=2):
    from omni_device import source
    with source(port,seconds) as (hz,channels,stream):
        rows = [[t,*values,'',''] for t,values in stream]
    if len(rows) != seconds*hz:
        raise ValueError('incomplete')
    return signal_io.session('agent','sdk',hz,channels,rows)

def export_csv(s, mode):
    with tempfile.NamedTemporaryFile('w',prefix='EEG-'+mode+'-',suffix='.csv',
                                     dir=Path.home(),newline='',delete=False) as f:
        writer = csv.writer(f)
        writer.writerow(['time',*s['channels'],'label','marker'])
        writer.writerows(zip(s['t'],*s['data'],s['labels'],s['marks']))
        return Path(f.name).name

class Session:
    role='developer'
    def __init__(self, port=None, event='unknown', consent=approve):
        self.port, self.event, self.consent = port, event, consent
        self.mode = 'sdk' if port else 'demo'
        self.revoked = False
        self.grants = set()
        self.pending_label = None
        self.observation = None
        self.until = 0
        self.window = None

        self.generation = ref.generation()

    def reset(self):
        lab.stop(self)
        self.pending_label = None
        self.observation = None
        self.grants.clear()
        self.window = None
        self.until = 0

    def call(self, name, args=None):
        if not access.allowed(self,name):return dict(error='当前助手没有这项权限。',decision='stop')
        current = ref.generation()
        if current != self.generation or current.startswith('pause:'):
            self.reset()
            self.generation = current
        if current.startswith('pause:'):
            if name==bg.STOP:
                return bg.run(self,name,args or {})
            return dict(error='本机已暂停所有助手读取。',decision='stop')
        if name == REVOKE:
            self.reset()
            self.revoked = True
        if name in (ACCESS,REVOKE):
            remaining = max(0,int(self.until-time.monotonic()))
            return dict(scope='this_process',profile=self.role,revoked=self.revoked,
                        grants=sorted(self.grants) if remaining else [],
                        expires_in_seconds=remaining if self.grants else 0)
        if self.revoked:
            return dict(error='本助手进程已停用。重新使用需重启此服务并重新授权。',decision='stop')
        if name==access.PREVIEW:return access.preview(self)
        if name in bg.TOOLS:
            return bg.run(self,name,args if args is not None else {})
        if name in journey.TOOLS:
            if not journal.valid(name,args or {}):return dict(error='项目或任务编号无效。')
            try:result=journey.run(self,name,args or {})
            except ValueError as e:return dict(error=str(e),decision='stop')
        elif name in panel.TOOLS:
            if not journal.valid(name,args or {}):return dict(error='标注参数无效。')
            result=panel.run(self,name,args or {})
        elif name in lab.TOOLS or name in insights.TOOLS:
            args={} if args is None else args
            if not journal.valid(name,args):
                return dict(error='实验参数无效，请核对编号、评分、完成量和时间。',decision='stop')
            try:
                result=(lab if name in lab.TOOLS else insights).run(self,name,args)
            except ValueError as e:
                return dict(error=str(e),decision='stop')
        elif name in journal.TOOLS:
            args = {} if args is None else args
            if not journal.valid(name,args):
                return dict(error='参数无效。',decision='stop')
            result = journal.run(self,name,args)
        else:
            if getattr(self,'watch',None) and self.watch.thread.is_alive():
                return dict(error='正在监听，请先等本轮结束或停止订阅。',decision='stop')
            if name in (QUALITY,STATE,COMPARE):
                self.observation = None
            result = self._call(name)
        if current != ref.generation():
            self.reset()
            return dict(error='访问设置已改变，已停止。',decision='stop')
        return result

    def _call(self, name):
        now = time.monotonic()
        if now >= self.until:
            self.grants.clear()
            self.window = None
        if self.window and now-self.captured > 10:
            self.window = None
        result = dict(source=self.mode, demo=not self.port, schema='quanyu.eeg.v1')
        if name == COMPARE:
            if self.port and not self.consent('仅本次允许当前助手比较本账号的睁眼参考？请确认同一人、同一佩戴位置、仍睁眼。将读取或新采 2 秒，返回频段差值，宿主可能发送到云端。'):
                return dict(result,error='未授权本次比较。',decision='stop')
            if not ref.file(self.port).exists():
                return dict(result,reference='missing',decision='stop',suggestion='还没有参考，先问用户是否愿意建立。')
        if name == EXPORT:
            if self.window is None:
                return dict(result,error='没有最近 10 秒内的片段，请重新检查信号。')
            if not self.consent(f'仅本次保存刚才 2 秒{"真机" if self.port else "模拟"}原始脑电 CSV 到个人主目录？其他有文件权限的程序可能读取。不会上传。'):
                return dict(result,error='未授权，本次未导出。')
            if self.generation != ref.generation() or time.monotonic() >= self.until or time.monotonic()-self.captured > 60:
                return dict(result,error='授权或片段过期，请重新检查。')
            return dict(result,local_file=export_csv(self.window,self.mode))
        if self.port and name != COMPARE and name not in self.grants:
            scope = '信号质量' if name == QUALITY else '频段占比和信号质量'
            if not self.consent(f'允许当前 Agent 每次调用时连接全域八导采集 2 秒，读取{scope}？摘要可能由宿主发送给云模型。授权至进程退出，最长 15 分钟。关闭此工具服务可撤销。'):
                self.window = None
                return dict(result,error='未授权，请停止读取。',decision='stop')
            if time.monotonic() >= self.until:
                self.grants.clear()
                self.window = None
                self.until = time.monotonic()+900
            self.grants.add(name)
        if name == COMPARE and time.monotonic() >= self.until:
            self.reset()
            self.until = time.monotonic()+60
        if not self.port:
            self.until = now+900
        if self.generation != ref.generation():
            return dict(result,error='访问设置已改变。',decision='stop')
        if self.window is None or time.monotonic()-self.captured > 3:
            self.window = None
            try:
                s = capture(self.port) if self.port else signal_io.sim('omni-demo',2,7)
            except Exception:
                return dict(result,error='未取得连续八导数据。检查 SDK、供电、佩戴和设备占用后重试。',decision='stop')
            self.captured = time.monotonic()
            self.window_id = os.urandom(12).hex()
            self.measured = int(time.time())
            if self.captured >= self.until:
                return dict(result,error='授权已过期。',decision='stop')
            self.window = s
        s = self.window
        suspect = ref.suspect(s)
        result.update(measured_at_unix=self.measured, sample_rate_hz=s['hz'],
                      channel_count=len(s['data']),expires_at_unix=self.measured+3)
        event = 'unknown' if self.port else self.event
        if suspect or s['gaps'] or event == 'poor':
            event = 'poor'
        q = 'check' if event == 'poor' else 'pass'
        result.update(quality=q, suspect_channels=suspect, seconds=2,
                      age_s=round(time.monotonic()-self.captured,2),
                      screening='仅筛查平线和大幅波动，不能确认接触或心理状态')
        if q != 'pass':
            return dict(result,event='poor',decision='stop',suggestion=EVENTS['poor'])
        if name == COMPARE:
            reference = ref.read(self.port,s)
            if isinstance(reference,str):
                return dict(result,reference=reference,decision='stop',suggestion='没有可比较的参考。请检查设备、时间与佩戴条件。')
            bands = signal_io.features(s)[0]['bands']
            changes = [round(100*(v-base),2) for v,base in zip(bands[2:4],reference['median'])]
            return dict(result,reference='matched',reference_at_unix=reference['recorded'],
                        reference_seconds=ref.SECONDS,method=ref.METHOD,alpha_delta_pp=changes[0],
                        beta_delta_pp=changes[1],decision='ask_user' if self.port else 'simulation_only',
                        suggestion='只描述与一次参考的百分点差异。不能判断疲劳或效率，请询问本人。')
        if name == STATE:
            bands = signal_io.features(s)[0]['bands']
            result.update(method=ref.METHOD,alpha_fraction=round(bands[2],4),beta_fraction=round(bands[3],4),
                          event=event,suggestion=EVENTS[event],decision='ask_user' if self.port else 'simulation_only')
            self.observation = (self.captured,dict(id=self.window_id,
                measured_at_unix=self.measured,method=ref.METHOD,
                alpha_fraction=result['alpha_fraction'],beta_fraction=result['beta_fraction']))
        return result

def dispatch(session, req):
    if not isinstance(req,dict) or req.get('jsonrpc')!='2.0':
        return dict(jsonrpc='2.0',id=None,error=dict(code=-32600,message='Invalid request'))
    if 'id' not in req:
        return
    out = dict(jsonrpc='2.0',id=req['id'])
    method, p = req.get('method'),req.get('params',{})
    if not isinstance(p,dict):
        return dict(out,error=dict(code=-32602,message='Invalid params'))
    role=getattr(session,'role','developer')
    catalog=access.catalog(role)
    if method == 'initialize':
        session.reset()
        v = p.get('protocolVersion')
        caps=p.get('capabilities')
        caps=caps.get('elicitation') if isinstance(caps,dict) else None
        session.old_form=v=='2025-06-18'
        session.forms=isinstance(caps,dict) and ('form' in caps or not caps)
        session.requests={}
        result = dict(protocolVersion=v if v in ('2024-11-05','2025-03-26','2025-06-18','2025-11-25') else '2025-06-18',
                      capabilities={'tools':{},'resources':{},'prompts':{},'completions':{}},instructions=panel.GUIDE,serverInfo=dict(name='quanyu-eeg',version='1.6'))
    elif method=='resources/list':
        result=dict(resources=([dict(uri=panel.URI,name='全域 · 信号与自评',mimeType=panel.MIME)] if catalog['panel'] else [])+[
            dict(uri='brain://me/'+k,name=v,mimeType='application/json') for k,v in catalog["resources"].items()])
    elif method=='resources/templates/list':
        result=dict(resourceTemplates=catalog['templates'])
    elif method=='prompts/list':result=dict(prompts=catalog['prompts'])
    elif method in ('prompts/get','completion/complete'):
        try:
            result=access.prompt(role,p) if method=='prompts/get' else access.completion(session,p)
        except (ValueError,TypeError,KeyError,AttributeError):
            return dict(out,error=dict(code=-32602,message='请检查参数或权限。'))
    elif method=='resources/read' and catalog['panel'] and p.get('uri')==panel.URI:
        result=dict(contents=[panel.content()])
    elif method=='resources/read':
        try:result=dict(contents=[access.read(session,p['uri'])])
        except (ValueError,OSError,AttributeError,KeyError,TypeError):
            return dict(out,error=dict(code=-32602,message='资源不存在、已暂停或没有获得授权。'))
    elif method == 'ping':
        if role=='developer' and p.get('listen_monitor') and hasattr(session,'listen_monitor'):
            session.listen_monitor()
        result = {}
    elif method == 'tools/list':
        result = dict(tools=[panel.describe(k,v) for k,v in TOOLS.items() if access.allowed(session,k)])
    elif method == 'tools/call':
        name = p.get('name')
        if not isinstance(name,str) or name not in TOOLS or not journal.valid(name,p.get('arguments',{})):
            return dict(out,error=dict(code=-32602,message='Unknown tool or arguments'))
        try:
            data = session.call(name,p.get('arguments',{}))
        except Exception:
            session.reset()
            data = dict(error='本地工具失败，停止依据脑电做判断。',decision='stop')
        data=dict(data,quanyu_ok='error' not in data)
        result = dict(structuredContent=data,content=[dict(type='text',text=json.dumps(data,ensure_ascii=False))],isError='error' in data)
    else:
        return dict(out,error=dict(code=-32601,message='Method not found'))
    return dict(out,result=result)

def example():
    """A minimal host with reversible in-memory settings and no external effects."""
    allowed = {'defer_nonurgent','brief','pause_with_bookmark'}
    actions = {'focus':'defer_nonurgent','tired':'brief','sleep':'pause_with_bookmark'}
    notices = {'focus':'画画时先收起普通提醒，紧急提醒照常。',
               'tired':'只说一句。你感觉累了吗？要不要先歇一会儿？',
               'sleep':'已记下播放位置，随时可以从这里继续。'}
    settings = {}
    for event in ('focus','tired','sleep','poor'):
        session = Session(event=event)
        q = session.call(QUALITY)
        state = session.call(STATE) if q.get('quality') == 'pass' else q
        key = state.get('event','unknown')
        action = actions.get(key)
        decision = policy(key,state.get('quality'),action,allowed)
        if decision == 'local':
            settings[action] = True
            print('模拟 ·',notices[key])
        else:
            settings.clear()
            print('模拟 · 信号不稳，已恢复普通模式。你可以直接告诉我你的感受。')
    return settings

def main():
    if sys.argv[2:3]==['label']:
        parser=argparse.ArgumentParser()
        source=parser.add_mutually_exclusive_group(required=True)
        source.add_argument('--port')
        source.add_argument('--demo',choices=EVENTS)
        a=parser.parse_args(sys.argv[3:])
        return panel.interactive(Session(a.port,a.demo))
    if sys.argv[2:]==['permissions']:
        print(json.dumps({k:('prompt' if k in panel.RISK else 'host_default') for k in TOOLS},indent=2))
        return
    if sys.argv[2:]==['panel-spec']:
        print(json.dumps(dict(profiles={role:access.catalog(role) for role in access.ROLES},form=panel.form(),guide=panel.GUIDE,skills=journey.catalog(),resources=journey.RESOURCES,uri=panel.URI,mime=panel.MIME),ensure_ascii=False))
        return
    if sys.argv[2:3]==['context']:
        import brain_context
        return brain_context.main(sys.argv[3:])
    if sys.argv[2:3] == ['monitor']:
        bg.main(sys.argv[3:])
        return
    if sys.argv[2:3] == ['rest']:
        import rest_prompt
        rest_prompt.main(Session,sys.argv[3:])
        return
    if sys.argv[2:] == ['tools']:
        print(json.dumps(dispatch(None,dict(jsonrpc='2.0',id=1,method='tools/list'))['result'],
                         ensure_ascii=False,indent=2))
        return
    if sys.argv[2:3] == ['clear-history']:
        parser = argparse.ArgumentParser()
        parser.add_argument('source',choices=['sdk','demo'])
        args = parser.parse_args(sys.argv[3:])
        print(journal.clear(args.source,approve))
        return
    if sys.argv[2:3] in (['reference'],['pause'],['resume']):
        cmd = sys.argv[2]
        parser = argparse.ArgumentParser()
        port = None
        if cmd == 'reference':
            parser.add_argument('action',choices=['create','forget'])
            src = parser.add_mutually_exclusive_group(required=True)
            src.add_argument('--demo',action='store_true')
            src.add_argument('--port')
            args = parser.parse_args(sys.argv[3:])
            cmd,port = args.action,args.port
        else:
            parser.parse_args(sys.argv[3:])
        try:
            print(ref.manage(cmd,port,approve,capture))
        except Exception:
            sys.exit('操作失败。请检查本机目录权限、设备占用和信号质量。')
        return
    if sys.argv[2:] == ['example']:
        example()
        return
    parser = argparse.ArgumentParser(epilog='其他入口有 rest、tools、example、reference、pause、resume，详见 Agent接入.md')
    parser.add_argument('mode',choices=['config','serve'])
    parser.add_argument('--profile',choices=list(access.ROLES),default='developer')
    parser.add_argument('--events-worker',action='store_true',help=argparse.SUPPRESS)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',choices=EVENTS)
    src.add_argument('--port')
    a = parser.parse_args(sys.argv[2:])
    os.environ['QY_MCP_PROFILE']=a.profile
    if a.mode == 'config':
        args = ['-I','-B',str(Path(__file__).resolve().with_name('brain')),'agent','serve',*sys.argv[3:]]
        print(json.dumps({'mcpServers':{'quanyu-eeg':dict(command=sys.executable,args=args)}},ensure_ascii=False,indent=2))
        return
    import brain_events, itertools, threading
    first=[] if a.events_worker else [brain_events.preface()]
    # Keep native SDK logging away from the stdio protocol.
    with os.fdopen(os.dup(1),'w',encoding='utf8') as wire:
        os.dup2(2,1)
        session = Session(a.port,a.demo)
        session.role=a.profile
        lock=threading.Lock()
        def send(msg):
            with lock:
                print(json.dumps(msg,ensure_ascii=False),file=wire,flush=True)
        stop=brain_events.bind(session,send) if a.events_worker else None
        for line in itertools.chain(filter(bool,first),sys.stdin):
            try:
                req=json.loads(line)
                if isinstance(req,dict) and 'method' not in req:
                    saved=getattr(session,'requests',{}).pop(req.get('id'),None)
                    if not saved:continue
                    original,token=saved
                    answer=req.get('result',{})
                    fields=answer.get('content') if isinstance(answer,dict) and answer.get('action')=='accept' else None
                    if not isinstance(fields,dict) or set(fields)!={'mood','intensity'}:fields={'skip':True}
                    req=dict(jsonrpc='2.0',id=original,method='tools/call',params=dict(name=panel.LABEL,arguments=dict(fields,window_id=token)))
                reply=dispatch(session,req)
                if reply and getattr(session,'forms',False) and req.get('method')=='tools/call' and isinstance(req.get('params'),dict) and req['params'].get('name')==panel.LABEL:
                    token=reply.get('result',{}).get('structuredContent',{}).get('window_id')
                    if token:
                        ident='qy-'+token
                        for original,_ in session.requests.values():
                            send(dict(jsonrpc='2.0',id=original,error=dict(code=-32603,message='片段已由新采集替换。')))
                        session.requests.clear()
                        session.requests[ident]=(req['id'],token)
                        form=panel.form()
                        if session.old_form:form.pop('mode')
                        reply=dict(jsonrpc='2.0',method='elicitation/create',id=ident,params=form)
            except (ValueError,RecursionError,TypeError):
                reply = dict(jsonrpc='2.0',id=None,error=dict(code=-32700,message='Parse error'))
            if reply:
                send(reply)
        if stop:
            stop.set()
        session.reset()
