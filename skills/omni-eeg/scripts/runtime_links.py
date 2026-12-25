"""Per-user discovery and durable, revocable, read-only app approvals."""
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import threading
import time

from runtime_transport import exclusive, private_file
from contextlib import contextmanager

ROOT=Path.home()/'.quanyu-eeg'/'links'


class Links:
    def __init__(self,root=ROOT):
        self.lock=threading.RLock()
        self.path=root/'grants.json'
        self.boot=secrets.token_hex(32)
        self.records=json.loads(self.path.read_text()) if self.path.exists() else {}
        self.pending={}

    def verify_app(self,data):
        app_id=data['app_id']
        if not isinstance(app_id,str) or len(app_id)>150 or not re.fullmatch(r'[a-z][a-z0-9]*(?:\.[a-z][a-z0-9]*){2,}',app_id):
            raise ValueError('无效的 App ID')
        key_id=hashlib.sha256(('app-id:'+app_id).encode()).hexdigest()
        path=self.path.parent.parent/'app-keys'/(key_id+'.key')
        if path.is_symlink():
            raise ValueError('无效的应用密钥')
        key=path.read_text().encode()
        message=':'.join((self.boot,data['nonce'],app_id,data['name']))
        if not secrets.compare_digest(hashlib.sha256(key).hexdigest(),data['id']) or not secrets.compare_digest(
                hmac.digest(key,message.encode(),'sha256').hex(),data.get('signature','')):
            raise ValueError('应用身份校验失败')
        return app_id

    def request(self,data,virtual=False):
        ident,name,nonce=data['id'],data['name'],data['nonce']
        if (not re.fullmatch('[0-9a-f]{64}',ident) or not re.fullmatch('[0-9a-f]{32}',nonce)
                or not re.fullmatch(r'[\w .()（）·-]{1,60}',name)):
            raise ValueError()
        app_id=self.verify_app(data) if 'app_id' in data else None
        with self.lock:
            rec=self.records.get(ident)
            if rec and rec.get('app_id') and rec['app_id']!=app_id:
                raise ValueError('应用身份不匹配')
            if rec and app_id and rec['name']!=name:
                rec=dict(rec,name=name,app_id=app_id)
                updated={**self.records,ident:rec}
                private_file(self.path,updated)
                self.records=updated
            if rec:
                state=rec['status'] if rec['name']==name else 'denied'
            else:
                self._expire()
                if ident not in self.pending and len(self.pending)>=20:
                    raise ValueError()
                if self.pending.get(ident,{}).get('app_id') and not app_id:
                    raise ValueError('缺少应用身份')
                self.pending[ident]={'name':name,'seen':time.monotonic(),'app_id':app_id}
                state='pending'
            # A virtual stream needs no persistent decision, even after real access was revoked.
            if virtual:
                state='allowed'
            proof=hmac.digest(self.boot.encode(),(nonce+ident+state).encode(),'sha256').hex()
            return dict(status=state,proof=proof)

    def _expire(self):
        self.pending={k:v for k,v in self.pending.items() if time.monotonic()-v['seen']<10}

    def listing(self):
        with self.lock:
            self._expire()
            return [dict(id=k,name=v['name'],status=v.get('status','pending'))
                    for k,v in {**self.pending,**self.records}.items()]

    def decide(self,ident,status):
        with self.lock:
            self._expire()
            item=self.pending.get(ident) or self.records.get(ident)
            if not item or status not in ('allowed','denied'):
                raise ValueError('授权请求已过期')
            updated=dict(self.records)
            updated[ident]=dict(name=item['name'],status=status)
            if item.get('app_id'):
                updated[ident]['app_id']=item['app_id']
            private_file(self.path,updated)
            self.records=updated
            self.pending.pop(ident,None)

    def on_connected(self,app):
        ident,name=app['id'],app['name']
        with self.lock:
            self._expire()
            if self.pending.get(ident,{}).get('name')!=name:
                raise ValueError('应用请求已变化，请重新打开设置')
        def commit():
            with self.lock:
                self._expire()
                if self.pending.get(ident,{}).get('name')==name:
                    self.decide(ident,'allowed')
        return commit

    def allows(self,token,virtual=False):
        if not token or not token.isascii():
            return False
        with self.lock:
            if virtual:
                self._expire()
            entries = {**self.pending,**self.records} if virtual else self.records
            for ident,rec in entries.items():
                if not virtual and rec['status']!='allowed':
                    continue
                expected=hmac.digest(self.boot.encode(),('read:'+ident).encode(),'sha256').hex()
                if secrets.compare_digest(expected,token):
                    if ident in self.pending:
                        rec['seen']=time.monotonic()
                    return True
            return False


@contextmanager
def publish(port):
    with exclusive(ROOT):
        links=Links()
        path=ROOT/'service.json'
        private_file(path,dict(port=port,boot=links.boot))
        try:
            yield links
        finally:
            path.unlink(missing_ok=True)
