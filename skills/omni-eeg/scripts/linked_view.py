"""Short-lived local picker for the Skill's own simulated/replay session only."""
import argparse, hashlib, hmac, http.client, json, os, re, secrets, subprocess, sys, tempfile, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from runtime_loader import ensure,verify_host,target,safe,discover
from runtime_probe import health,link_env,link_args
from shared_device import Pipe,require,sources,options,inspect_source,package_input

HOST='127.0.0.1'
TTL=600
MAPPING_CSS=""".mapTable{margin:10px 0;max-height:clamp(190px,33vh,360px);overflow:auto;scrollbar-gutter:stable;border-radius:12px;border:1px solid #dce4df}
.mapTable:empty{display:none}
.mapTable table{width:100%;border-collapse:collapse;font-size:15px;text-align:left;font-variant-numeric:tabular-nums}
.mapTable td,.mapTable th{padding:7px 10px;color:#233c35;border-bottom:1px solid #e6ece8}
.mapTable caption{text-align:left;padding:8px 10px;background:#fff;color:#304b44;font-size:14px}
.mapTable th{background:#eef3ee;position:sticky;top:0;font-weight:500}
.mapTable .need td{background:#ddf4e9;color:#07482f;font-weight:650}
.mapTable .bad td{background:#fff1df;color:#852e00}
@media(max-width:460px){.mapTable td,.mapTable th{font-size:13px;padding:6px 5px}}
"""
MAPPING_JS="""function fillSources(select,profiles){
 const keep=select.value;
 const placeholder=new Option('请选择设备','',true,true);placeholder.disabled=true;
 select.replaceChildren(placeholder,...profiles.map(p=>new Option(p.label+(p.hz?' · '+p.hz+' Hz':''),p.id)));
 select.value=profiles.some(p=>p.id===keep)?keep:'';
}
function showInput(element,demand){
 if(!demand){element.textContent='';return}
 element.textContent=(demand.title?'《'+demand.title+'》':'')+(demand.names.length?
  '需要'+(demand.kind==='channels'?'通道 ':'点位 ')+demand.names.join('、')+' · 至少 '+demand.minHz+' Hz':'未申请通道权限');
}
function showChannels(element,source,preview){
 const offset=element.dataset.source===source?.id?element.scrollTop:0;
 element.dataset.source=source?.id||'';
 if(!source?.channels.length){element.replaceChildren();return}
 const table=document.createElement('table'),head=table.createTHead().insertRow();
 const ear=source.channels.some(c=>/^(EAR[LR]|[LR][1-8])$/i.test(c.site));
 table.createCaption().textContent=source.channels.length+' 个测量通道 · 电极参考 '+(source.reference||'待核实')+
  (ear?' · 耳内或耳周自定义位置，非标准头皮点位':'');
 for(const title of ['通道','点位','质量','作品要求']){
  const cell=document.createElement('th');cell.scope='col';cell.textContent=title;head.append(cell)
 }
 const body=table.createTBody();
 for(const channel of source.channels){
  const row=body.insertRow();
  if(channel.required)row.classList.add('need');
  if(!channel.site||(!preview&&!channel.valid))row.classList.add('bad');
  for(const value of [channel.name,channel.site||'未配置',channel.quality,channel.required?'★ 所需':'—'])
   row.insertCell().textContent=value;
 }
 element.replaceChildren(table);element.scrollTop=offset;
}"""
PAGE="""<!doctype html><html lang="zh-CN"><meta charset=utf-8>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>选择设备 · Omni</title>
<style nonce="@N">
*{box-sizing:border-box}body{font:16px/1.6 system-ui;color:#191919;margin:0 auto;padding:clamp(20px,6vw,64px);max-width:760px}b{color:#ba4600}h1{margin:8px 0 24px}h2{font-size:18px;margin-bottom:6px}p,small{color:#555}hr{border:0;border-top:1px solid #ddd;margin:24px 0}
button,select{font:inherit;padding:11px 16px;margin:6px 4px 6px 0;border:1px solid #ccc;border-radius:12px;background:white;color:#111;max-width:100%}
button{cursor:pointer}button:first-of-type{background:#141414;color:white}button:disabled{opacity:.5}
@mappingCSS
</style>
<main><b>Omni　/　03</b><h1>选择设备</h1>
<h2>真实设备</h2><p>此为独立专项页面，不用于第03步。真实设备通过可信 OmniRuntime 原生设备管理器选择，本页不会扫描、连接或读取真实设备。</p><button id="scan">如何连接真实设备</button><p id="physical" role="status"></p>
<hr><h2>虚拟设备</h2><label>信号来源
<select id="source"><option value="" disabled selected>请选择设备</option></select></label>
<p id="needs"></p><p id="hint">模拟信号仅用于验证流程。</p>
<button id="start" disabled>开始模拟</button><button id="stop" disabled>停止本页连接</button>
<hr><h2 id="quality" role="status">正在核对连接…</h2><p id="detail"></p><div id="channels" class="mapTable" tabindex="0" aria-label="通道映射与质量"></div>
<p id="expiry"></p><small>只显示本次信号质量。停止本页不会中断 Wave。关闭网页不会立即停止，请先点停止。</small></main>
<script nonce="@N">
const $=id=>document.getElementById(id),pick=$('source'),start=$('start'),stop=$('stop');
const ticket=location.hash.slice(1);history.replaceState(null,'',location.pathname);
@mappingJS
let busy=false,current='',valid=!!ticket,profiles=[],live=null;
function display(){
 const preview=profiles.find(p=>p.id===pick.value&&p.id!==current);
 const data=preview||live;
 $('quality').textContent=preview?preview.label+' · 连接前预览':
  current?(live.connected?live.label+' · '+live.overall:'信号已中断，请停止后重新连接'):'未连接';
 $('detail').textContent=data&&(preview||current)?(data.hz?data.hz+' Hz · ':'')+
  (data.ready?'已就绪，请回到对话回复「已开始」':data.reason):'';
 showChannels($('channels'),data,!!preview);
}
function update(){
 const replay=pick.value==='musmet';
 $('hint').textContent=(replay?'公开回放仅可查看质量。':'模拟信号仅用于验证流程。')+
  (current&&current!==pick.value?'当前仍连接 '+live.label+'。切换前请核对所选设备。':'');
 start.textContent=!pick.value?'选择来源后开始':current===pick.value?'已连接':(current?'切换至':'开始')+(replay?'回放':'模拟');
 start.disabled=!valid||busy||!pick.value||current===pick.value;pick.disabled=!valid||busy;
 $('scan').disabled=!valid||busy||!!current;
 stop.disabled=!valid||busy||!current;
}
pick.onchange=()=>{update();display()};
async function request(op){
 if(busy||!valid)return;
 busy=true;update();
 if(op!=='status')$('quality').textContent=op==='stop'?'正在停止…':'正在连接并检查信号…';
 try{
  const r=await fetch('/session',{method:'POST',headers:{'X-Omni-View':ticket,'Content-Type':'text/plain'},body:op,redirect:'error',credentials:'omit',cache:'no-store'});
  if(!r.ok)throw Error();
  const s=await r.json();
  if(s.profiles){profiles=s.profiles;fillSources(pick,profiles)}
  showInput($('needs'),s.demand);
  const changed=current!==(s.selected||'');
  current=s.selected||'';
  live={...s,id:current};
  if(changed)pick.value=current;
  display();
  $('expiry').textContent='本机共享服务已核验 · 本页约 '+Math.ceil(s.remaining/60)+' 分钟后自动结束';
 }catch(e){
  valid=false;$('quality').textContent='连接已结束或链接无效，请回到原对话重新获取。';
  $('detail').textContent='';$('channels').replaceChildren();$('expiry').textContent='';
 }finally{busy=false;update()}
}
$('scan').onclick=()=>{$('physical').textContent='请在 OmniRuntime 原生设备管理器搜索实际设备，核对后本人连接并授权。当前版本没有该入口时停止，不用本页替代。';};start.onclick=()=>request(pick.value);stop.onclick=()=>request('stop');
if(valid){
 request('catalog');setInterval(()=>{if(!document.hidden)request('status')},1500);
}else{
 $('quality').textContent='请从原对话打开「选择设备」';
 $('detail').textContent='此窗口没有连接凭据。请在原对话点击完整链接，或让助手重新打开设备页。';
 update();
}
</script></html>""".replace("@mappingCSS",MAPPING_CSS).replace("@mappingJS",MAPPING_JS)

def record(demand=None):
    # Per project and connector version. Never in the installed package tree.
    folder=target()[0]/'skill-views'
    signed=discover(folder.parent)
    require(signed,'未发现可信服务')
    digest=signed['relay']
    ident=hashlib.sha256(os.fsencode(Path.cwd())+os.fsencode(HERE)+digest.encode()+(demand or {}).get('digest','').encode()).hexdigest()
    return folder/(ident+'.json')

def mac(key,body):
    return hmac.new(key,body,hashlib.sha256).hexdigest()

def snapshot(server,op):
    call=server.call
    require(time.monotonic()<server.deadline,'设备页已到期')
    if op in server.sources:
        call('connect',op)
    elif op=='stop':
        require(call('disconnect') is True,'停止失败')
    else:require(op in ('status','catalog'),'设备操作无效')
    status=call('status')
    h=health(call('health'),server.child.pid,server.identity)
    expected=op if op in server.sources else '' if op=='stop' else None
    result,server.binding=inspect_source(call,status,server.sources,server.demand,expected)
    if op=='catalog':result['profiles']=options(server.sources,server.demand)
    return dict(result,compatible=True,version=h['version'],demand=server.demand,
                remaining=max(0,int(server.deadline-time.monotonic())))

class Page(BaseHTTPRequestHandler):
    frame_policy=""
    def log_message(self,*args):pass
    def reply(self,code,body=b'',nonce='',proof=''):
        self.send_response(code)
        self.send_header('Content-Type',('text/html' if nonce else 'application/json')+'; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Cross-Origin-Opener-Policy','same-origin')
        self.send_header('Content-Security-Policy',self.frame_policy+"default-src 'none'; script-src 'nonce-"+nonce+"'; style-src 'nonce-"+nonce+"'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        if proof:self.send_header('X-View-Proof',proof)
        self.end_headers()
        self.wfile.write(body)
    def local(self):
        return self.client_address[0]==HOST and self.headers.get_all('Host')==[self.server.authority]
    def do_GET(self):
        if not self.local() or self.path!='/':return self.reply(403)
        nonce=secrets.token_hex(16)
        self.reply(200,getattr(self.server,'page',PAGE).replace('@N',nonce).encode(),nonce)
    def do_POST(self):
        s=self.server
        if not self.local() or self.headers.get('Transfer-Encoding') is not None:return self.reply(403)
        length=self.headers.get_all('Content-Length',[])
        if len(length)!=1 or not re.fullmatch('[1-9][0-9]?',length[0]):return self.reply(400)
        body=self.rfile.read(int(length[0]))
        proof=b''
        if self.path=='/session':
            if (self.headers.get_all('Origin')!=['http://'+s.authority] or
                    self.headers.get('Sec-Fetch-Site','same-origin')!='same-origin' or
                    self.headers.get_all('Content-Type')!=['text/plain'] or
                    self.headers.get_all('X-Omni-View')!=[s.ticket]):return self.reply(403)
            if body==b'quit' and hasattr(s,'render'):
                s.deadline=0
                return self.reply(200,b'{}')
            op=body.decode('ascii','replace')
            if op not in ('catalog','status','stop') and op not in s.sources:return self.reply(403)
        elif self.path=='/check' and self.headers.get('Origin') is None:
            if not re.fullmatch(rb'(status|stop) [a-f0-9]{48}',body) or not hmac.compare_digest(
                    self.headers.get('X-View-Request','').encode(),mac(s.key,body).encode()):return self.reply(403)
            proof=body
            op=body.split()[0].decode()
        else:return self.reply(403)
        try:
            result=snapshot(s,op)
            if hasattr(s,'render'):result=s.render(result)
            if proof:result.update(pid=s.identity['pid'],instance=s.identity['instance'],ticket=s.ticket)
            out=json.dumps(result,allow_nan=False).encode()
        except Exception:
            s.deadline=0
            return self.reply(503)
        self.reply(200,out,proof=mac(s.key,proof+b' '+out) if proof else '')
        if proof and op=='stop':s.deadline=0

class Local(HTTPServer):
    allow_reuse_address=False
    def get_request(self):
        sock,addr=super().get_request()
        sock.settimeout(2)
        return sock,addr
    def handle_error(self,*args):pass

def private(p):
    safe(p)
    if os.name=='posix' and p.exists():
        require(not p.stat().st_mode&0o077,'请检查本机设备页记录的私有权限')

def serve(demand=None):
    if os.name=='posix':os.umask(0o077)
    root,_=ensure()
    exe=verify_host()
    path=record(demand)
    path.parent.mkdir(mode=0o700,exist_ok=True)
    private(path.parent)
    private(path)
    opts=dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name=='nt' else {}
    with Local((HOST,0),Page) as s,subprocess.Popen(
        link_args(exe,root),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
        cwd=root,env=link_env(),close_fds=True,**opts) as child:
        s.child=child
        s.call=Pipe(child).send
        s.timeout=.4
        s.key=secrets.token_bytes(32)
        s.ticket=secrets.token_urlsafe(32)
        s.authority=HOST+':'+str(s.server_port)
        info=json.dumps(dict(port=s.server_port,key=s.key.hex())).encode()
        try:
            s.identity=s.call('health')
            require(s.identity['devices']==0,'设备页必须独立连接')
            s.sources=sources(s.call)
            s.demand=demand
            s.deadline=time.monotonic()+TTL
            snapshot(s,'status')
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
                f.write(info)
            os.replace(f.name,path)
            while time.monotonic()<s.deadline and child.poll() is None:
                s.handle_request()
        finally:
            try:
                child.stdin.close()
                child.wait(timeout=5)
            except (OSError,subprocess.TimeoutExpired):
                child.kill()
                child.wait()
            if path.exists() and not path.is_symlink() and path.read_bytes()==info:
                path.unlink()

def inspect(op='status',link=False,demand=None):
    path=record(demand)
    if not path.exists():return None
    private(path.parent)
    private(path)
    try:
        row=json.loads(path.read_bytes())
        port=row['port']
        require(type(port) is int and 1024<=port<=65535 and re.fullmatch('[a-f0-9]{64}',row['key']),'设备页登记异常')
        key=bytes.fromhex(row['key'])
    except FileNotFoundError:return None
    challenge=(op+' '+secrets.token_hex(24)).encode()
    h=http.client.HTTPConnection(HOST,port,timeout=16)
    try:
        h.request('POST','/check',challenge,{'X-View-Request':mac(key,challenge)})
        r=h.getresponse()
        data=r.read(65537)
        require(r.status==200 and len(data)<=65536 and hmac.compare_digest(
            r.getheader('X-View-Proof','').encode(),mac(key,challenge+b' '+data).encode()),'本机设备页身份未通过核验，请重试')
        result=json.loads(data)
        ticket=result.pop('ticket')
        if link:result['link']='http://'+HOST+':'+str(port)+'/#'+ticket
        return result
    except ConnectionRefusedError:return None
    finally:h.close()

def main(args):
    parser=argparse.ArgumentParser(prog='brain runtime view',allow_abbrev=False)
    group=parser.add_mutually_exclusive_group()
    for opt in ('link','status','stop'):group.add_argument('--'+opt,action='store_true')
    parser.add_argument('--package',type=Path,help='按已核验的作品包标示输入要求，仅查看，不开局')
    a=parser.parse_args(args)
    want_link=not(a.stop or a.status)
    try:
        demand=package_input(a.package)
        result=inspect('stop' if a.stop else 'status',want_link,demand)
        if result is None and want_link:
            root,_=ensure()
            exe=verify_host()
            link_args(exe,root)
            opts=dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name=='nt' else dict(start_new_session=True)
            child=subprocess.Popen([str(exe),'-ISB','-X','pycache_prefix=/dev/null',str(HERE/'linked_view.py'),'serve',*([str(a.package.absolute())] if a.package else [])],
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                close_fds=True,env=link_env(),**opts)
            limit=time.monotonic()+35
            while time.monotonic()<limit and child.poll() is None:
                result=inspect(link=True,demand=demand)
                if result:break
                time.sleep(.15)
            require(result is not None,'设备页尚未就绪。请先检查共享组件版本和系统许可。')
        if not result:result=dict(active=None,selected=None,connected=False,ready=False,remaining=0)
        print(json.dumps(result,ensure_ascii=False))
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,subprocess.SubprocessError,http.client.HTTPException) as e:
        parser.error(str(e) if isinstance(e,(RuntimeError,ValueError)) else '本机设备页不可用，请检查后重试。')

if __name__=='__main__' and sys.argv[1:2]==['serve']:
    serve(package_input(Path(sys.argv[2]) if len(sys.argv)==3 else None))
