import subprocess, sys, csv, hashlib, json, math, os, statistics, time
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlencode,quote
from signal_io import check,features,process,sim,DEVICES

BUILTIN={'ratio':'α / β 功率比较','strict':'高阈值 α 检测','cloud':'全域云模型占位 · 本地 ratio'}
def write(path,obj):
    Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False))

def predict(m,b):
    if isinstance(m,dict):
        distances={k:math.dist(v,b) for k,v in m['centers'].items()}
        return min(distances,key=distances.get)
    return 'alpha' if b[2]>(2.5 if m=='strict' else 1)*b[3] else 'beta'

def train(blocks,path,preset):
    groups={}
    for w in blocks:
        if w['label']: groups.setdefault(w['label'],[]).append(w['bands'])
    check(len(groups)>=2 and min(map(len,groups.values()))>=2,'每类至少需要两个连续 2 秒的纯标签窗口，至少两类')
    obj=dict(kind='centroid-v1',preset=preset,centers={k:list(map(statistics.mean,zip(*v))) for k,v in groups.items()},
             train_hash=signature(blocks),counts={k:len(v) for k,v in groups.items()})
    write(path,obj)
    return obj

def signature(blocks):
    return hashlib.sha256(json.dumps([w['bands'] for w in blocks]).encode()).hexdigest()

def checksum(obj):
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def load_model(name,preset):
    if name in BUILTIN: return name
    m=json.loads(Path(name).read_text())
    check(m['kind']=='centroid-v1' and m['preset']==preset,'请使用同一预处理配置的全域 centroid-v1 模型')
    return m

def compare(sets,names,preset,out,signals=None):
    results=[]; rows=[]
    for name in names:
        external=name.startswith('py:')
        m=None if external else load_model(name,preset)
        for device,blocks in sets.items():
            if external:
                src=signals[device]
                payload=json.dumps({k:src[k] for k in ('channels','hz','data','preset')})
                start=time.perf_counter_ns()
                proc=subprocess.run([sys.executable,name[3:]],input=payload,capture_output=True,text=True,timeout=600)
                check(proc.returncode==0,proc.stderr or '适配器执行失败')
                external_us=(time.perf_counter_ns()-start)/1000/len(blocks)
                predictions=json.loads(proc.stdout)
                check(isinstance(predictions,list) and len(predictions)==len(blocks) and all(isinstance(v,str) for v in predictions),'适配器须为每个完整 2 秒窗口返回一个字符串标签')
            same=isinstance(m,dict) and m['train_hash']==signature(blocks)
            metrics=[]; elapsed=[]; outputs=[]
            classes=set(m['centers'] if isinstance(m,dict) else ['alpha','beta'])
            mismatch=not external and any(w['label'] and w['label'] not in classes for w in blocks)
            for block in blocks:
                start=time.perf_counter_ns()
                pred=predictions[len(outputs)] if external else predict(m,block['bands'])
                elapsed.append(external_us if external else (time.perf_counter_ns()-start)/1000)
                outputs.append(pred)
                label=block['label']
                if label: metrics.append(int(label==pred))
                rows.append([device,name,block['t'],label,pred])
            reason='训练集重复' if same else '标签不匹配' if mismatch else '无标签' if not metrics else ''
            results.append(dict(device=device,model=name,n=len(blocks),labeled=len(metrics),reason=reason,
                score=None if reason else round(100*statistics.mean(metrics),2),
                us=round(statistics.median(elapsed),2),outputs=outputs))
            if isinstance(m,dict):results[-1]["model_sha256"]=checksum(m)
    with (out/'predictions.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['device','model','time','label','prediction'])
        writer.writerows([["'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v for v in row] for row in rows])
    write(out/'benchmark.json',results)
    return results

def catalog(query):
    url='https://huggingface.co/api/models?'+urlencode(dict(search=query,limit=100,sort='downloads',direction=-1,full='true'))
    with urlopen(url,timeout=15) as r: items=json.load(r)
    for item in items:
        files=[s['rfilename'] for s in item.get('siblings',[]) if s['rfilename'].endswith('.safetensors')]
        licenses=[x for x in item.get('tags',[]) if x.startswith('license:')]
        print(item['id'],','.join(licenses) or '许可待核实',*files)
    print('公开搜索结果不等于可商用或可直接推理。请核实模型卡、许可、通道与任务头。')

def download(repo,file,dest,sha):
    check(repo.count('/')==1 and file.endswith(('.safetensors','.json')) and all(
        x not in ('','.','..') for x in (repo+'/'+file).split('/')),'请指定 owner/repo 和 safetensors 或 json 文件')
    url='https://huggingface.co/'+quote(repo)+'/resolve/main/'+quote(file)
    path=dest/repo/file
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.part')
    digest=hashlib.sha256()
    with urlopen(url,timeout=60) as r,tmp.open('wb') as f:
        while True:
            buf=r.read(1024*1024)
            if not buf: break
            f.write(buf); digest.update(buf)
    check(not sha or digest.hexdigest()==sha.lower(),'校验失败，未安装')
    os.replace(tmp,path)
    print(path,digest.hexdigest())
