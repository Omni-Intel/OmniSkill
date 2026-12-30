"""Skill step 03. One loopback HTML view, verified local relay, no capture owner."""
import argparse
import base64
import hashlib
import socket
import time
import http.client
import json
import os
import queue
import threading
import re
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import runtime_loader as loader
import runtime_probe as probe

REQUEST_SCHEMA = 'omni.runtime.device-requirements/1'


class ManagerUnavailable(RuntimeError):
    pass


class SharedSourceUnavailable(RuntimeError):
    """The chosen source is not currently verifiable through shared metrics."""
    pass


SHARING_HINT = ('当前所选设备未出现在本机指标共享的活动来源中。请在 Skill 设备页核对设备仍已连接，'
                '由本人开启本机指标共享；不会替你开始采集或开启原始脑电共享。')


def require(condition):
    if not condition:
        raise ValueError('设备来源或接口校验异常，已停止。')


def read_requirements(path):
    """Reject missing or ambiguous confirmed input; this document has no commands."""
    path = Path(path)
    if path.suffix != '.omnirequirements':
        raise ValueError('请先确认第02步要求并保存为 .omnirequirements 文档。')
    from runtime_probe import _unique
    raw = loader._binding_bytes(path, 4096)
    req = json.loads(raw, object_pairs_hook=_unique)
    if (type(req) is not dict or set(req) != {'schema','sites','minHz'} or
            req['schema'] != REQUEST_SCHEMA or type(req['minHz']) is not int or
            not 0 < req['minHz'] <= 2**53-1 or type(req['sites']) is not list or not 1 <= len(req['sites']) <= 128):
        raise ValueError('需求未确认或格式不正确；不能以空需求判定设备就绪。')
    names = set()
    for row in req['sites']:
        if (type(row) is not dict or set(row) != {'site','required'} or
                type(row['required']) is not bool or type(row['site']) is not str or
                not re.fullmatch(r'[A-Z][A-Z0-9]{0,11}', row['site']) or
                re.fullmatch(r'CH[0-9]+', row['site']) or row['site'] in
                {'UNKNOWN','NONE','NA','NULL','REF','GND','REFERENCE','UNSPECIFIED'} or row['site'] in names):
            raise ValueError('电极位置须是互不重复的规范位置，而非硬件通道号。')
        names.add(row['site'])
    return req, loader.sha(raw)


def current(_confirmed=False):
    root, _ = loader.ensure()
    signed = loader.discover(root.parent)
    require(signed and root.name == signed['version'])
    return root, signed


def status_match(req, selected, actual):
    """Independently compare actual reported input; connected is not compatible."""
    require(type(actual) is dict and actual.get('device_id') == selected['id'] and
            actual.get('provenance') == selected['source'] and actual.get('epoch') == selected['epoch'])
    connected = actual.get('connected') is True
    source = selected['source']
    hz = actual.get('hz')
    require(type(hz) is int and hz >= 0 and type(actual.get('channels')) is list)
    rows = actual['channels']
    by_site = {}
    seen_channels = set()
    unmapped_channels = []
    channel_map = []
    mapped = actual.get('mapping_confirmed') is True
    for row in rows:
        require(type(row) is dict and type(row.get('name')) is str and
                (row.get('site') is None or type(row.get('site')) is str))
        if row['name'] in seen_channels: mapped = False
        seen_channels.add(row['name'])
        site = (row.get('site') or '').upper()
        if (not re.fullmatch(r'[A-Z][A-Z0-9]{0,11}',site) or re.fullmatch(r'CH[0-9]+',site) or
                site in {'UNKNOWN','NONE','NA','NULL','REF','GND','REFERENCE','UNSPECIFIED'}):
            unmapped_channels.append(row['name']); continue
        if site in by_site: mapped = False
        channel_map.append([row['name'],site])
        by_site[site] = row.get('valid') is True and row.get('quality') in ('良好','一般')
    required = [r['site'] for r in req['sites'] if r['required']]
    optional = [r['site'] for r in req['sites'] if not r['required']]
    missing = [s for s in required if s not in by_site]
    invalid = [s for s in required if s in by_site and not by_site[s]]
    rate_ok = hz >= req['minHz']
    compatible = mapped and not missing and rate_ok
    ready = connected and compatible and not invalid and actual.get('connection_ready') is True
    return {'connected':connected, 'source':source, 'device_id':selected['id'], 'epoch':selected['epoch'],
            'mapping_confirmed':mapped, 'hz':hz, 'minHz':req['minHz'], 'sample_rate_ok':rate_ok,
            'required_sites':required, 'optional_sites':optional, 'actual_sites':list(by_site), 'channel_map':channel_map,
            'missing_required':missing, 'missing_optional':[s for s in optional if s not in by_site],
            'invalid_required':invalid, 'unmapped_channels':unmapped_channels, 'compatible':compatible, 'ready':ready,
            'connection_ready':actual.get('connection_ready') is True,
            'quality_ready':actual.get('quality_ready') if type(actual.get('quality_ready')) is bool else None,
            'metrics_shared_verified':True, 'raw_sharing_verified':False,
            'unit':actual.get('unit') if isinstance(actual.get('unit'),str) and actual['unit'] else None,
            'reference':actual.get('reference') if isinstance(actual.get('reference'),str) and actual['reference'] else None}


def shared_match(choices, selected):
    """Only Runtime-managed sharing, never legacy synthetic list exceptions."""
    require(type(choices) is list)
    matches=[r for r in choices if type(r) is dict and r.get('id')==selected['id'] and
             r.get('provenance')==selected['source'] and r.get('connected') is True and
             r.get('epoch')==selected['epoch']]
    if not matches:raise SharedSourceUnavailable(SHARING_HINT)
    require(len(matches)==1)
    share=matches[0].get('share')
    require(type(share) is dict and {'metrics','raw'}.issubset(share) and
            share['metrics'] is True and type(share['raw']) is bool)
    return share


class Relay:
    """Serialize calls to one authenticated, role-limited local connector."""
    def __init__(self, root, role):
        self.root, self.role = root, role
        self.serial = 0

    def __enter__(self):
        link, expected = probe.relay_identity(self.root)
        args = probe.link_args(loader.verify_host(), self.root)
        require(Path(args[-3]) == link and args[-1] == 'skill')
        args[-1] = self.role
        self.sender = peer = None
        options = {}
        if self.role == 'local-app' and os.name != 'nt':
            self.sender, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
            self.sender.settimeout(3)
            self.peer_fd = peer.fileno()
            options['pass_fds'] = (self.peer_fd,)
        try:
            self.child = subprocess.Popen(args, cwd=self.root, env=probe.link_env(),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                close_fds=True, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0), **options)
        except BaseException:
            if self.sender: self.sender.close()
            raise
        finally:
            if peer: peer.close()
        self.messages = queue.Queue(maxsize=2)

        def read():
            try:
                for line in iter(lambda:self.child.stdout.readline(65537), b''):
                    self.messages.put_nowait(line)
                    if len(line)>65536: break
            finally:
                self.messages.put_nowait(b'')
        threading.Thread(target=read,daemon=True).start()
        try:
            self.call('runtime.negotiate',versions=[probe.API])
            self.identity = probe.health(self.call('runtime.health'),self.child.pid,expected=expected)
            self.refresh()
            return self
        except BaseException:
            self.close()
            raise

    def refresh(self):
        caps = probe.capabilities(self.call('runtime.capabilities'),'shared.list','connect','status','disconnect')
        policy = caps.get('source_sharing',{})
        require(policy.get('policy')=='manager-owner-epoch/2' and
                policy.get('metrics_default') is False and policy.get('raw_default') is False and
                policy.get('source_selection')=='user' and policy.get('attach_only') is True and
                policy.get('consumer_extends_capture') is False)
        if self.role=='local-app':
            control = caps.get('device_control',{})
            methods = {'devices.'+k for k in ('managed.list','managed.select','disconnect',
                'share.status','share.set','quality','confirmMapping','scan.start','scan.cancel','scan.results')}
            if not (methods.issubset(caps['methods']) and control.get('policy')=='runtime-owner/1'
                    and control.get('owner_lifetime')=='runtime' and control.get('user_action_required') is True):
                raise ManagerUnavailable('INCOMPATIBLE · 缺少共享设备控制接口。')
        self.caps = caps

    def call(self, rpc, **params):
        self.serial += 1
        packet = dict(api=probe.API,id=self.serial,method=rpc,params=params)
        self.child.stdin.write((json.dumps(packet,allow_nan=False)+'\n').encode())
        self.child.stdin.flush()
        try:
            return probe.response(self.messages.get(timeout=15),self.serial)
        except queue.Empty as exc:
            self.close()
            raise RuntimeError('设备响应超时，请重新打开设备页。') from exc

    def invoke(self, conn, revision):
        """Forward the accepted socket intact. Never assert foreground from Python."""
        try:
            if os.name == 'nt':
                transport = base64.b64encode(conn.share(self.child.pid)).decode('ascii')
            else:
                require(socket.send_fds(self.sender, [b'A'], [conn.fileno()]) == 1)
                transport = self.peer_fd
            return self.call('browser.invoke', revision=revision, transport=transport)
        except probe.ApiError:
            raise
        except Exception:
            self.close()
            raise

    def close(self):
        if self.sender: self.sender.close()
        if self.child.stdin.closed: return
        try: self.child.stdin.close()
        except OSError: pass
        try: self.child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.child.kill()
            self.child.wait()
            raise RuntimeError('设备连接器未正常释放。')
        self.child.stdout.close()
        require(self.child.returncode==0)

    def __exit__(self,*args):
        self.close()


def reader_status(root, selected):
    with Relay(root,'reader') as relay:
        call = relay.call
        bound = False
        try:
            initial = shared_match(call('devices.shared.list'),selected)
            call('devices.connect',key=selected['id'])
            bound = True
            first = call('devices.status')
            final = shared_match(call('devices.shared.list'),selected)
            second = call('devices.status')
            probe.health(call('runtime.health'),relay.child.pid,relay.identity)
            return first,second,initial,final
        except probe.ApiError as exc:
            if exc.code in ('REVOKED','DISCONNECTED','NOT_AUTHORIZED'):
                raise SharedSourceUnavailable(SHARING_HINT) from exc
            raise
        finally:
            if bound: require(call('devices.release') is True)


def preview(item, profiles):
    """Only registry-bound layouts. A BLE name alone proves no wiring."""
    source = item['source']
    count = item.get('channels')
    if source=='virtual':
        matches = [p for p in profiles if p.get('category')=='synthetic' and p.get('device_id')==item['id']]
    elif source=='replay':
        matches = [p for p in profiles if p.get('category')=='public-replay' and p.get('model')==item['model']
                   and p.get('hz')==item.get('hz') and p.get('channels')==count]
    else:
        matches = [p for p in profiles if p.get('id')==item.get('profile_id') and p.get('category')=='ble']
    profile = matches[0] if len(matches)==1 else {}
    if profile and source!='sdk':
        require(profile['channels']==count and profile['hz']==item['hz'])
    if source=='sdk' and not profile:
        # The scan can declare a model without a binding. Show only its
        # documented channel order, never infer electrode wiring or live Hz.
        docs = [p for p in profiles if p.get('category')=='ble' and p.get('model')==item['model']
                and p.get('channel_names') and p.get('channels')==len(p['channel_names'])]
        if len(docs)==1:
            profile = dict(channels=docs[0]['channels'],channel_names=docs[0]['channel_names'],
                           mapping='型号档案仅声明通道顺序，实际接线和采样率待核实。')
    n = profile.get('channels',count)
    rows = []
    if type(n) is int and 0<n<=4096:
        names = profile.get('channel_names') or ['CH'+str(i+1) for i in range(n)]
        require(len(names)==n)
        rows = [dict(name=k,site=profile.get('sites',{}).get(k)) for k in names]
    return dict(id=item['id'],label=item.get('label') or item['model'],source=source,
                hz=item.get('hz') or profile.get('hz'),channels=rows,reference=profile.get('reference'),
                basis=profile.get('mapping') or '未提供可核实的布局，连接后核对。')


def selection(row):
    return dict(id=row['id'],source=row['provenance'],epoch=row['epoch'])


class Picker:
    def __init__(self,relay,path):
        self.relay, self.path = relay,path
        self.req, self.digest = read_requirements(path)
        self.selected = None
        self.job = ''
        self.scan = ''
        self.found = []
        self.revision = 0
        self.origin = None
        self.prepared = {}
        self.actions = []
        self.context = None
        self.prepared_at = 0
        self.error = ''
        self.outcome = 0
        self.mapping_token = None
        self.enabled = relay.caps['device_control'].get('browser_action') == 'loopback-navigation/1'

    def devices(self):
        caps = self.relay.caps
        return [preview(d,caps['profiles']) for d in self.found + caps['virtual_devices']]

    def scanned(self,result):
        self.scan = result['state']
        self.job = result.get('job','') if self.scan=='scanning' else ''
        if self.scan=='found':
            self.found = [dict(d,source='sdk') for d in result['results']]

    def snapshot(self):
        call = self.relay.call
        if self.job:
            result = call('devices.scan.results',key=self.job)
            require(result.get('job')==self.job)
            self.scanned(result)
        active = call('devices.managed.list')
        current = None
        self.mapping_token = None
        if self.selected:
            match = [r for r in active if r['selected'] and selection(r)==self.selected]
            if len(match)==1:
                state = call('devices.status')
                check = status_match(self.req,self.selected,state)
                quality = call('devices.quality')
                require(all(quality.get(k)==state.get(k) for k in ('epoch','provenance','hz','connected')))
                require([(r['name'],r.get('site')) for r in state['channels']]==
                        [(r['name'],r.get('site')) for r in quality['channels']])
                latest = status_match(self.req,self.selected,dict(state,channels=quality['channels']))
                rows = [{k:r.get(k) for k in ('name','site','quality','valid')} for r in quality['channels']]
                share = call('devices.share.status')
                require(share['id']==self.selected['id'] and share['epoch']==self.selected['epoch'])
                self.mapping_token = state.get('mapping_token')
                current = dict(self.selected,hz=check['hz'],channels=rows,reference=check['reference'],
                    connected=check['connected'],compatible=check['compatible'],ready=check['ready'] and latest['ready'],
                    confirmed=check['mapping_confirmed'],confirmable=bool(state.get('mapping_token')),
                    overall=quality.get('overall'),share=share['share'],cursor=quality.get('cursor'))
            else:
                self.selected = None
                self.error = '选用的设备或采集已变化，请重新核对。'
                self.invalidate()
        return dict(requirement=self.req,devices=self.devices(),active=active,current=current,
                    scan=self.scan,revision=self.revision,create='devices.synthetic.create' in self.relay.caps['methods'])

    def plans(self, snap):
        """Describe exact permitted commands. No arguments are accepted from HTML."""
        if self.job:
            yield 'scan', '', 'devices.scan.cancel', dict(key=self.job), ''
            return
        yield 'scan', '', 'devices.scan.start', {}, ''
        if snap['create']:
            cfg = self.relay.caps['synthetic_config']
            sites = [s['site'] for s in self.req['sites']]
            hz = max(self.req['minHz'],cfg['minHz'])
            if len(sites)<=cfg['maxSites'] and hz<=cfg['maxHz']:
                yield 'create', '', 'devices.synthetic.create', dict(sites=sites,hz=hz), ''
        active = {r['id']:r for r in snap['active']}
        require(len(active)==len(snap['active']))
        current = snap['current']
        ids = [r['id'] for r in snap['devices']]
        require(len(ids)==len(set(ids)))
        for key in ids:
            if key not in active:
                yield 'start', key, 'devices.connect', dict(key=key,consent=True), ''
        for key,row in active.items():
            if row['epoch'] and (not current or key!=current['id']):
                yield 'start', key, 'devices.managed.select', dict(key=key), row['epoch']
        if current and current['epoch']:
            key, epoch = current['id'], current['epoch']
            yield 'stop', key, 'devices.disconnect', dict(key=key,consent=True), epoch
            if self.mapping_token:
                yield 'confirm', key, 'devices.confirmMapping', dict(key=self.mapping_token), epoch
            for button,scope in [('metrics','metrics.read'),('raw','channels.local')]:
                value = current['share'][button]
                require(type(value) is bool)
                if value or current['connected']:
                    yield button, key, 'devices.share.set', dict(scope=scope,enabled=not value,
                        consent=True,sourceId=key,epoch=epoch), epoch

    def invalidate(self):
        self.revision += 1
        self.prepared.clear()
        self.actions.clear()
        self.context = None

    def prepare(self, snap):
        if not self.enabled: return
        plans = list(self.plans(snap))
        if self.context == plans:
            if time.monotonic()-self.prepared_at < 61: return
        elif self.context is not None:
            self.invalidate()
        prepared, actions = {}, []
        for button, key, method, params, epoch in plans:
            result = self.relay.call('browser.prepare', origin=self.origin, revision=self.revision,
                                     method=method, params=params, epoch=epoch)
            intent = result['intent']
            require(bool(re.fullmatch('[0-9a-f]{64}',intent)) and intent not in prepared)
            prepared[intent] = (button,key,method,epoch)
            actions.append(dict(button=button,id=key,intent=intent))
        self.context, self.prepared, self.actions = plans, prepared, actions
        self.prepared_at = time.monotonic()

    def dispatch(self, data):
        require(read_requirements(self.path)==(self.req,self.digest))
        require(data in ({'action':'state'},{'action':'receipt'}))
        snap = self.snapshot()
        if data['action']=='receipt':
            return dict(selected=self.selected,revision=self.revision,requirements_sha256=self.digest)
        self.prepare(snap)
        return dict(snap,revision=self.revision,actions=self.actions,outcome=self.outcome,
                    error=self.error,enabled=self.enabled)

    def invoke(self, conn):
        try:
            require(self.enabled and self.prepared and read_requirements(self.path)==(self.req,self.digest))
            response = self.relay.invoke(conn,self.revision)
            button,key,method,epoch = self.prepared[response['intent']]
            result = response['result']
            if method=='devices.scan.start':
                self.found = []
                self.selected = None
                self.scanned(result)
            elif method=='devices.scan.cancel':
                self.job,self.scan = '','cancelled'
            elif button=='create':
                self.relay.refresh()
            elif button=='start':
                self.selected = None
                rows = [r for r in self.relay.call('devices.managed.list') if r['id']==key and r['selected']]
                require(len(rows)==1 and (not epoch or rows[0]['epoch']==epoch))
                self.selected = selection(rows[0])
            elif button=='stop':
                self.selected = None
            self.error = ''
        except probe.ApiError as exc:
            self.error = ('未能验证本次点击，请在当前设备页操作。' if exc.code=='NOT_AUTHORIZED'
                          else '设备操作未完成，请核对设备和当前状态。') + '（'+exc.code+'）'
        except (OSError,RuntimeError,ValueError,KeyError,IndexError,TypeError):
            self.error = '本次操作未核实，请核对当前设备及需求。'
        finally:
            self.outcome += 1
            self.invalidate()


# Only this exact request line can enter the trusted transport. No buffered
# reader may consume even one byte of it before the relay performs validation.
PAGE_SHA256 = 'be029011deeca1b2850952efc666695303179f83b366176b6977f8e4e5663891'
ACTION_PREFIX = b'POST /picker/action '


class Handler(BaseHTTPRequestHandler):
    def handle(self):
        deadline = time.monotonic()+5
        while True:
            prefix = self.connection.recv(len(ACTION_PREFIX),socket.MSG_PEEK)
            if not prefix: return
            if prefix == ACTION_PREFIX:
                with self.server.lock:
                    self.server.picker.invoke(self.connection)
                self.connection.settimeout(5)
                self.connection.sendall(b'HTTP/1.1 204 No Content\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n')
                return
            if not ACTION_PREFIX.startswith(prefix):
                return super().handle()
            if time.monotonic()>=deadline: return
            time.sleep(.005)

    def log_message(self,*args):
        pass

    def reply(self,status,data=None):
        html = isinstance(data,bytes)
        body = data if html else json.dumps(data,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Connection','close')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Referrer-Policy','same-origin')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'sha256-" + self.server.script_hash + "'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path!='/' or self.headers.get_all('Host')!=[self.server.host]:
            return self.reply(403)
        self.reply(200,self.server.page)

    def do_POST(self):
        h = self.headers.get_all
        if (self.path!='/picker' or h('Host')!=[self.server.host] or
            h('Origin')!=['http://'+self.server.host] or h('X-Open')!=['picker'] or
            h('Sec-Fetch-Site') not in (None,['same-origin']) or h('Transfer-Encoding') or
            h('Content-Type')!=['application/json'] or len(h('Content-Length',[]))!=1):
            return self.reply(403)
        try:
            n = int(self.headers['Content-Length'])
            require(0<n<=16384)
            data = json.loads(self.rfile.read(n),object_pairs_hook=probe._unique,parse_constant=probe._nonfinite)
            if data not in ({'action':'state'},{'action':'receipt'}): return self.reply(403)
            with self.server.lock:
                result = self.server.picker.dispatch(data)
        except probe.ApiError as exc:
            return self.reply(409,dict(error=str(exc)))
        except (OSError,RuntimeError,ValueError,KeyError,IndexError,TypeError,RecursionError):
            return self.reply(409,dict(error='操作未核实，请检查设备和本次需求，刷新后重试。'))
        self.reply(200,result)


class Server(ThreadingHTTPServer):
    allow_reuse_address = False

    def __init__(self,picker):
        self.lock = threading.Lock()
        self.picker = picker
        self.page = Path(__file__).with_name('device_picker.html').read_text(encoding='utf-8').encode()
        require(hashlib.sha256(self.page).hexdigest()==PAGE_SHA256)
        script, = re.findall(b'<script>(.*?)</script>',self.page,re.S)
        self.script_hash = base64.b64encode(hashlib.sha256(script).digest()).decode('ascii')
        super().__init__(('127.0.0.1',0),Handler)
        self.host = '127.0.0.1:'+str(self.server_port)
        if picker: picker.origin = 'http://'+self.host

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request,client_address)

    def get_request(self):
        sock,addr = super().get_request()
        sock.settimeout(10)
        return sock,addr


def locator(path):
    # Only the listening port, never a source, permission or EEG record.
    key = loader.sha(os.fsencode(Path(path).resolve()))
    folder = Path.home()/'.quanyu-eeg'/'picker'
    loader.safe(folder.parent)
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    loader.safe(folder)
    return folder/key


def open_manager(root,signed,path):
    with Relay(root,'local-app') as relay, Server(Picker(relay,path)) as server:
        require(loader.discover(root.parent)==signed)
        server.picker.snapshot()
        portfile = locator(path)
        with tempfile.NamedTemporaryFile(dir=portfile.parent,delete=False) as f:
            f.write(str(server.server_port).encode())
        os.replace(f.name,portfile)
        try:
            print(json.dumps(dict(url='http://'+server.host+'/',connected=None,
                browser_action=server.picker.enabled,
                requirements_sha256=server.picker.digest)),flush=True)
            server.serve_forever()
        finally:
            if portfile.exists() and portfile.read_bytes()==str(server.server_port).encode():
                portfile.unlink()


def state_receipt(path,digest):
    port = int(loader._binding_bytes(locator(path),5))
    require(1024<=port<=65535)
    conn = http.client.HTTPConnection('127.0.0.1',port,timeout=10)
    try:
        conn.request('POST','/picker',b'{"action":"receipt"}',headers={
            'Origin':'http://127.0.0.1:'+str(port),'X-Open':'picker','Content-Type':'application/json'})
        response = conn.getresponse()
        require(response.status==200)
        result = json.loads(response.read(8192),object_pairs_hook=probe._unique)
        require(result['requirements_sha256']==digest)
        return port,result
    finally:
        conn.close()


def manager_status(root, signed, request_path):
    req,digest=read_requirements(request_path)
    result={'ready':False, 'connected':False, 'compatible':False, 'metrics_shared_verified':False,
            'raw_sharing_verified':False,'requirements_sha256':digest}
    try:before=state_receipt(request_path,digest)
    except (FileNotFoundError,ConnectionError):return dict(result,connected=None,compatible=None,reason='尚未收到 Skill 设备页的当前选择；请打开设备页，选择设备并共享本机指标后重试。')
    selected=before[1]['selected']
    if selected is None:
        return dict(result,connected=None,compatible=None,reason='尚未选择本次应用的来源，请在 Skill 设备页明确选择；其他活动连接可能仍在采集。')
    try:
        first,second,initial_share,final_share=reader_status(root,selected)
    except SharedSourceUnavailable:
        return dict(result, connected=None, compatible=None, metrics_shared_verified=False,
                    raw_sharing_verified=False, reason=SHARING_HINT)
    one,two=status_match(req,selected,first),status_match(req,selected,second)
    after=state_receipt(request_path,digest)
    require(before==after and
            read_requirements(request_path)==(req,digest) and loader.discover(root.parent)==signed)
    # No continuity claim: two snapshots only establish stable identity and
    # matching status. If a required field changed or poor quality was seen, fail closed.
    # Global quality may change for unrelated channels without changing this task.
    # Only task-required quality and source/input binding determine readiness.
    require({k:v for k,v in one.items() if k!='quality_ready'}==
            {k:v for k,v in two.items() if k!='quality_ready'})
    require(initial_share['metrics'] is True and final_share['metrics'] is True)
    # The global raw switch is informational, not a lease or proof of raw access.
    return dict(two, requirements_sha256=digest, raw_share_enabled=final_share['raw'],
                reason='' if two['ready'] else '当前连接、点位、采样率或信号质量不满足本次要求。')


def main(argv):
    parser = argparse.ArgumentParser(prog='brain runtime manager', allow_abbrev=False)
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--open', action='store_true')
    action.add_argument('--status', action='store_true')
    parser.add_argument('--requirements', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        read_requirements(args.requirements)  # reject incomplete input before install or launch
        root,signed = current()
        if args.open:
            return open_manager(root,signed,args.requirements)
        report = manager_status(root,signed,args.requirements)
        print(json.dumps(report, ensure_ascii=False))
    except (ManagerUnavailable, ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(2, str(exc) + '\n')
