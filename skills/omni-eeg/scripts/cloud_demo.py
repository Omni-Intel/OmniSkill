"""Reproducible offline CLI/API exercise using only bundled synthetic input."""
from pathlib import Path
import tempfile,json,subprocess,sys
root=Path(__file__).resolve().parent
def main():
    base=Path.cwd()/'runs';base.mkdir(exist_ok=True)
    out=Path(tempfile.mkdtemp(prefix='cloud-',dir=base))
    def call(*args):
        return subprocess.run([sys.executable,str(root/'brain'),*map(str,args)],cwd=Path.cwd(),text=True,capture_output=True,check=True).stdout
    def cloud(*args):
        resp=json.loads(call('cloud','--store',out/'jobs',*args))
        if not resp['mock'] or resp['uploaded']:raise ValueError('需要本地模拟模式')
        return resp
    print('纯本机演练 · 全程使用合成信号，不上传')
    events=[]
    def task(kind,path,*args):
        x=cloud(kind,'--data',path,*args,'--submit-only')
        for status in ('queued','running','succeeded'):
            if x['status']!=status:raise ValueError(str(x))
            print(x['task'],status,x['id'],flush=True)
            events.append(x)
            if status!='succeeded':x=cloud('status',x['id'])
        return x
    train=out/'training'
    call('run','--seed',42,'--seconds',16,'--out',train,'--deploy','none')
    fit=task('finetune',train/'raw.csv')
    model=out/'personal.json'
    cloud('download',fit['id'],'--out',model)
    models=str(model)+',ratio,strict'
    run=out/'validation'
    call('run','--seed',84,'--seconds',16,'--models',models,'--out',run,'--deploy','none')
    result=task('evaluate',run/'raw.csv','--models',models)
    cloud('download',result['id'],'--out',out/'result.json')
    local=json.loads((run/'benchmark.json').read_text())
    remote=json.loads((out/'result.json').read_text())
    if len(remote)!=3 or any((a['outputs'],a['score'])!=(b['outputs'],b['score']) for a,b in zip(local,remote)):
        raise ValueError('本地预测与模拟服务不一致')
    (out/'history.json').write_text(json.dumps(events,ensure_ascii=False,indent=2))
    print('通过 · 三个模型各 8 窗，预测与本地一致。',out)
if __name__=='__main__':main()
