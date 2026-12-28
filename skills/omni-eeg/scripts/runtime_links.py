"""Local desktop discovery. Session-bound grants."""
from contextlib import contextmanager, ExitStack
import json,hashlib,secrets,threading,time,re
from pathlib import Path
from runtime_transport import exclusive, private_file


@contextmanager
def publish(port,ws,discovery):
    root=Path.home()/'.quanyu-eeg'/'links'
    alternate=root.with_name('links-v2')
    with ExitStack() as stack:
        if (alternate/'service.json').exists():
            root=alternate
        try:
            stack.enter_context(exclusive(root))
        except OSError:
            # Never replace a legacy process's discovery file or its session.
            if root==alternate or json.loads((root/'service.json').read_text()).get('protocol')=='omni.local.v3':
                raise
            root=alternate
            stack.enter_context(exclusive(root))
        path=root/'service.json'
        private_file(path,dict(port=port,ws=ws,protocol='omni.local.v3',discovery=discovery))
        try:
            yield root.parent/'runtime-v2' if root==alternate else None
        finally:
            path.unlink(missing_ok=True)


class Access:
    """Only the console may decide. Discovery permits requests, never data."""
    def __init__(self):
        self.discovery=secrets.token_urlsafe(32)
        self.owner=secrets.token_urlsafe(32)
        self.lock=threading.RLock()
        self.records={}
        self.events=[]
        self.opened=0
        self.tickets={}

    def ticket(self):
        with self.lock:
            now=time.monotonic()
            self.tickets={k:v for k,v in self.tickets.items() if v>now}
            key=secrets.token_urlsafe(32)
            self.tickets[key]=now+30
            return key

    def redeem(self,ticket):
        with self.lock:
            if not isinstance(ticket,str) or self.tickets.pop(ticket,0)<=time.monotonic():
                raise PermissionError()
            return dict(key=self.owner)

    def matches(self,headers,name,value):
        return headers.get_all(name)==[value]

    def identity(self,headers):
        values=headers.get_all('Authorization') or []
        if len(values)!=1 or not re.fullmatch(r'Bearer [A-Za-z0-9_-]{43,64}',values[0]):
            return None
        return hashlib.sha256(values[0].encode()).hexdigest()

    def binding(self,src):
        rt=src.runtime
        if rt and rt.valid():
            return rt.stream.session,rt.monitor.epoch
        return None

    def record(self,entry,status):
        entry['status']=status
        self.events.append(dict(at=int(time.time()),name=entry['name'],scope=entry['scope'],status=status))
        self.events=self.events[-32:]

    def permits(self,src,headers,scope):
        with self.lock:
            row=self.records.get(self.identity(headers))
            return bool(row and row['scope']==scope and row['status']=='allowed' and
                        row['until']>time.monotonic() and row['binding']==self.binding(src))

    def request(self,src,headers,data):
        ident=self.identity(headers)
        name=data.get('name','')
        scope=data.get('scope')
        if not ident or not self.matches(headers,'X-Discovery',self.discovery) or scope not in ('raw','control'):
            raise PermissionError()
        if not isinstance(name,str) or not 1<=len(name)<=180 or not name.isprintable():
            raise ValueError('无效的应用名称')
        with self.lock:
            now=time.monotonic()
            binding=self.binding(src)
            if not binding:return dict(status='waiting')
            self.listing(src)
            row=self.records.get(ident)
            if row is None:
                if len(self.records)>=32:raise PermissionError()
                row=dict(id=secrets.token_hex(12),name=name,scope=scope,until=now+120,binding=binding)
                self.records[ident]=row
                self.record(row,'pending')
            if row['name']!=name or row['scope']!=scope:raise PermissionError()
            return dict(status=row['status'])

    def listing(self,src):
        with self.lock:
            now=time.monotonic()
            for key,row in list(self.records.items()):
                if row['binding']!=self.binding(src) or row['until']<=now:
                    self.record(row,'expired')
                    del self.records[key]
            return [{k:r[k] for k in ('id','name','scope','status')} for r in self.records.values() if r['status']!='denied']

    def decide(self,src,data):
        with self.lock:
            self.listing(src)
            for row in self.records.values():
                if row['id']==data.get('id') and row['status']!='denied':
                    allow=data.get('allow') is True
                    if allow and row['status']!='pending':break
                    row['until']=time.monotonic()+(900 if allow else 120)
                    self.record(row,'allowed' if allow else 'denied')
                    return {}
            raise PermissionError()
