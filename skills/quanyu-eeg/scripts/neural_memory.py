"""Explicit embedding storage. No raw data. One local OS account per person."""
import json
import math
import secrets
import statistics
import struct
import time

SCHEMA = ('CREATE TABLE IF NOT EXISTS vectors (id TEXT PRIMARY KEY, partition TEXT, '
          'label TEXT, at REAL, session TEXT, seq INTEGER, a REAL, b REAL, feature BLOB)')
VECTOR = struct.Struct('<1024f')


def compare_baselines(rows, state):
    # Weight sessions equally even when one session has many bookmarks.
    sessions = {}
    for _,_,at,sid,_,a,b,_ in rows:
        if sid!=state['session_id'] and at<state['measured_at']:
            sessions.setdefault(sid,(at,a,b))
    def describe(values):
        if not values:
            return dict(sessions=0)
        ref = [statistics.median(col) for col in zip(*[v[1:] for v in values])]
        return dict(sessions=len(values),median=ref,
                    delta_pp=[round(100*(x-y),3) for x,y in zip(state['bands'],ref)])
    today = time.localtime(state['measured_at'])[:3]
    history = list(sessions.values())
    return dict(current=state['baseline'],
                today=describe([v for v in history if time.localtime(v[0])[:3]==today]),
                recent=describe(history[:30]))


def apply(store,cmd,state,body,encoder):
    if not state.get('foundation') or encoder is None or encoder.vector is None:
        return dict(abstain=True,reason='embedding_unavailable',items=[])
    model = state['foundation']
    partition = json.dumps([state['source'],state['device'],state['layout'],state['method'],
                            state['baseline_method'],model['id'],model['revision'],encoder.names,'mean-v1'])
    v = tuple(map(float,encoder.vector))
    if len(v)!=1024 or not math.isclose(math.hypot(*v),1,abs_tol=1e-4):
        raise ValueError('Invalid feature')
    sid,seq = state['session_id'],state['sequence']
    if cmd=='remember':
        label = body['label'].strip()
        if (not 1<=len(label)<=120 or not label.isprintable() or
                body['window'] not in ('now',f'{sid}:{seq}')):
            raise ValueError('Label invalid or window changed')
        key = secrets.token_hex(12)
        store.execute('INSERT INTO vectors VALUES(?,?,?,?,?,?,?,?,?)',
                      (key,partition,label,state['measured_at'],sid,seq,*state['baseline'],VECTOR.pack(*v)))
        return dict(id=key,session_id=sid,sequence=seq,source=state['source'],kind='embedding')
    rows = store.execute('SELECT id,label,at,session,seq,a,b,feature FROM vectors '
                         'WHERE partition=? ORDER BY at DESC',(partition,)) if store.path.exists() else []
    items = []
    for key,label,at,session,n,_,_,feature in rows:
        if (sid,seq)==(session,n) or len(feature)!=VECTOR.size:
            continue
        saved = VECTOR.unpack(feature)
        if not math.isclose(math.hypot(*saved),1,abs_tol=1e-4):
            continue
        cosine = sum(x*y for x,y in zip(v,saved))
        items.append(dict(id=key,label=label,at=at,cosine=round(max(-1,min(1,cosine)),7)))
    return dict(abstain=False,source=state['source'],metric='omnieeg_cosine',
                baselines=compare_baselines(rows,state),
                items=sorted(items,key=lambda x:-x['cosine'])[:5])
