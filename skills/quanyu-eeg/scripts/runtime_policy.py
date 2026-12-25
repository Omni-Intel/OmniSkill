"""Session-scoped capabilities and opt-in, local-only feature bookmarks."""
import json
import math
import re
import secrets
import sqlite3
import neural_memory
import time
from contextlib import closing

SCOPES = {'state','events','recall'}


class Grants:
    """Called under Runtime.lock. Server stores no reusable grants across runs."""
    def __init__(self, deadline):
        self.owner = secrets.token_urlsafe(32)
        self.deadline = deadline
        self.clients = {}

    def issue(self, name, scopes, seconds):
        if (not isinstance(name,str) or not re.fullmatch(r'[\w .-]{1,48}',name)
                or type(seconds) is not int or not 1 <= seconds <= 900
                or not isinstance(scopes,list) or not scopes or not set(scopes) <= SCOPES):
            raise ValueError('Invalid client grant')
        cid = secrets.token_hex(10)
        self.clients[cid] = dict(client_id=cid, name=name, scopes=sorted(set(scopes)),
            expires_at=min(self.deadline,time.time()+seconds),token=secrets.token_urlsafe(32))
        return self.clients[cid].copy()

    def allows(self, token, scope):
        if not token or time.time() >= self.deadline:
            return False
        if secrets.compare_digest(token,self.owner):
            return True
        return any(time.time()<v['expires_at'] and scope in v['scopes']
                   and secrets.compare_digest(v['token'],token) for v in self.clients.values())

    def listing(self):
        return [{k:v for k,v in c.items() if k!='token'} for c in self.clients.values()
                if c['expires_at']>time.time()]


class Memory:
    """Partition by signal source, hardware layout and feature version."""
    def __init__(self,root):
        self.path = root/'bookmarks.sqlite3'

    def execute(self,sql,params):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('PRAGMA secure_delete=ON')
            db.execute(neural_memory.SCHEMA)
            db.execute('CREATE TABLE IF NOT EXISTS marks (id TEXT PRIMARY KEY, partition TEXT, '
                       'label TEXT, at REAL, alpha REAL, beta REAL)')
            return db.execute(sql,params).fetchall()

    def apply(self,cmd,state,body,encoder=None):
        if cmd=='forget':
            if not self.path.exists():
                return {'deleted':False}
            key = body['id']
            if not re.fullmatch('[0-9a-f]{24}',key):
                raise ValueError('Invalid id')
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute('PRAGMA secure_delete=ON')
                db.execute(neural_memory.SCHEMA)
                removed = db.execute('DELETE FROM vectors WHERE id=?',(key,)).rowcount
                return {'deleted':bool(removed or db.execute('DELETE FROM marks WHERE id=?',(key,)).rowcount)}
        if cmd=='bookmarks':
            rows = self.execute('SELECT id,label,at,partition FROM marks ORDER BY at DESC',()) if self.path.exists() else []
            features = self.execute('SELECT id,label,at,partition FROM vectors',()) if self.path.exists() else []
            items = [dict(id=i,label=l,at=t,source=json.loads(p)[0],kind=k)
                     for k,records in [('bands',rows),('embedding',features)] for i,l,t,p in records]
            return {'items':sorted(items,key=lambda x:-x['at'])}
        if state['abstain']:
            return dict(abstain=True,reason=state['reason'],items=[])
        if body.get('embedding') is True:
            return neural_memory.apply(self,cmd,state,body,encoder)
        partition = json.dumps([state[k] for k in ('source','device','layout','method','baseline_method')])
        a,b = state['alpha_delta_pp'],state['beta_delta_pp']
        if cmd=='remember':
            label = body['label'].strip()
            if (not 1<=len(label)<=120 or not label.isprintable() or
                    body['window'] not in ('now',state['session_id']+':'+str(state['sequence']))):
                raise ValueError('Label invalid or window changed')
            key = secrets.token_hex(12)
            self.execute('INSERT INTO marks VALUES(?,?,?,?,?,?)',
                         (key,partition,label,state['measured_at'],a,b))
            return dict(id=key,source=state['source'],session_id=state['session_id'],sequence=state['sequence'])
        rows = self.execute('SELECT id,label,at,alpha,beta FROM marks WHERE partition=?',(partition,)) if self.path.exists() else []
        items = [dict(id=i,label=l,at=t,distance_pp=round(math.hypot(a-x,b-y),3))
                 for i,l,t,x,y in rows if t!=state['measured_at']]
        return dict(source=state['source'],abstain=False,metric='alpha_beta_delta_l2_pp',
                    items=sorted(items,key=lambda item:item['distance_pp'])[:5])


class Trigger:
    """Only transitions and sustained spectral shifts, never intent or diagnoses."""
    def __init__(self):
        self.last = None
        self.direction = 0
        self.fired = float('-inf')
        self.event = None

    def observe(self,s):
        key = s['sequence'],s['reason']
        if self.last == key:
            return self.event
        previous = self.last
        self.last = key
        self.event = None
        if s['abstain']:
            self.direction = 0
            if not previous or previous[1]!=s['reason']:
                self.event = 'suspended'
        elif not previous or previous[1]!='ready':
            self.direction = 0
            self.event = 'ready'
        else:
            delta = s['alpha_delta_pp']
            direction = 1 if delta>=10 else -1 if delta<=-10 else 0
            if direction and direction==self.direction and time.monotonic()-self.fired>=30:
                self.event = 'alpha_rise' if direction==1 else 'alpha_fall'
                self.fired = time.monotonic()
            self.direction = direction
        return self.event
