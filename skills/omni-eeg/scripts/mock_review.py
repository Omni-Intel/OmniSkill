"""Local stand-in. Reviews are independent of the participant's original self-report."""
import json,os,tempfile,time
from pathlib import Path
from hashlib import sha256

def examples():
    return [dict(id='demo'+str(n),image=name,original=label,kind='demo',version=1,
                 reviewed=None,returned=False,training_eligible=False)
            for n,(name,label) in enumerate([('湖畔日落','positive'),('雨后的山谷','neutral'),('夜航','unsure')],1)]

def review(root,action,d,labels):
    folder=root/'模拟复核'
    store=folder/'tasks.json'
    tasks=json.loads(store.read_text()) if store.exists() else examples()
    if action=='list':return dict(tasks=tasks)
    if action=='submit':
        is_note=bool(d.get('note'))
        ref=d.get('note') if is_note else d.get('trial')
        if not isinstance(ref,str) or not ref.isascii() or not ref.isalnum() or len(ref)>32:
            raise ValueError('缺少标记编号。')
        source=root/'补记'/(ref+'.json') if is_note else root/ref/'rating.json'
        if not source.is_file():raise ValueError('找不到原始记录，请重新加载。')
        r=json.loads(source.read_text())
        if r['image']!=d.get('image') or r['label']!=d.get('label'):
            raise ValueError('原始记录已更新，请刷新后重试。')
        kind='note' if is_note else 'trial'
        key=sha256(json.dumps([kind,ref,r['image'],r['label']]).encode()).hexdigest()[:16]
        if not any(t['id']==key for t in tasks):
            tasks.insert(0,dict(id=key,kind=kind,ref=ref,image=r['image'],original=r['label'],
                              version=1,reviewed=None,returned=False,training_eligible=False))
    elif action=='reset-demo':
        tasks=[t for t in tasks if t['kind']!='demo']+examples()
        key='demo1'
    else:
        key=d.get('id')
        t=next((x for x in tasks if x['id']==key),None)
        if not t or d.get('version')!=t['version']:raise ValueError('任务已更新，请刷新页面。')
        if action=='decide' and d.get('label') in labels:
            t.update(reviewed=d['label'],returned=False,reviewed_at=time.time())
        elif action=='return' and t['reviewed']:
            t.update(returned=True,returned_at=time.time())
        else:raise ValueError('请先选择复核标签。')
        t['version']+=1
    folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    with tempfile.NamedTemporaryFile(mode='w',dir=folder,delete=False) as f:
        json.dump(tasks,f,ensure_ascii=False,indent=2)
    os.replace(f.name,store)
    return dict(tasks=tasks,id=key)
