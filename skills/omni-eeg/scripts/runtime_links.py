"""Per-user discovery and automatic read-only access for this Runtime process."""
import hashlib
import hmac
from pathlib import Path
import re
import secrets
import threading

from runtime_transport import exclusive, private_file
from contextlib import contextmanager

ROOT=Path.home()/'.quanyu-eeg'/'links'


class Links:
    def __init__(self,root=ROOT):
        self.lock=threading.RLock()
        self.root=root
        self.boot=secrets.token_hex(32)
        self.read_token=secrets.token_urlsafe(32)
        self.readers={}

    def verify_app(self,data):
        app_id=data['app_id']
        if not isinstance(app_id,str) or len(app_id)>150 or not re.fullmatch(r'[a-z][a-z0-9]*(?:\.[a-z][a-z0-9]*){2,}',app_id):
            raise ValueError('无效的 App ID')
        key_id=hashlib.sha256(('app-id:'+app_id).encode()).hexdigest()
        path=self.root.parent/'app-keys'/(key_id+'.key')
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
            # Support clients shipped before automatic access. Never persist a reader list.
            if ident in self.readers and self.readers[ident]!=app_id:
                raise ValueError('应用身份不匹配')
            if ident not in self.readers and len(self.readers)>=256:
                raise ValueError('旧版客户端数量已达上限')
            self.readers[ident]=app_id
            proof=hmac.digest(self.boot.encode(),(nonce+ident+'allowed').encode(),'sha256').hex()
            return dict(status='allowed',proof=proof)

    def allows(self,token):
        if not token or not token.isascii():
            return False
        if secrets.compare_digest(token,self.read_token):
            return True
        with self.lock:
            return any(secrets.compare_digest(token,hmac.digest(
                self.boot.encode(),('read:'+ident).encode(),'sha256').hex()) for ident in self.readers)


@contextmanager
def publish(port):
    with exclusive(ROOT):
        links=Links()
        path=ROOT/'service.json'
        private_file(path,dict(port=port,boot=links.boot,read_token=links.read_token))
        try:
            yield links
        finally:
            path.unlink(missing_ok=True)
