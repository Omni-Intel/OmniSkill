"""Local linear SVM feasibility check. No network, one feature vector per viewing."""
import argparse,csv,json,tempfile,time
from pathlib import Path
import numpy as np

def features(a,hz):
    if hz not in (250,500,1000) or a.shape!=(4*hz,8) or not np.isfinite(a).all():
        raise ValueError('需要连续 4 秒、8 导有效数据')
    if (np.ptp(a,axis=0)==0).any():raise ValueError('存在平线通道')
    spectrum=np.abs(np.fft.rfft((a-a.mean(axis=0))*np.hanning(len(a))[:,None],axis=0))**2
    f=np.fft.rfftfreq(len(a),1/hz)
    return np.log(np.concatenate([spectrum[(f>=lo)&(f<hi)].mean(axis=0) for lo,hi in
                                  [(1,4),(4,8),(8,13),(13,30),(30,40)]])+1e-12)
def train(x,y):
    if set(y)!={-1,1}:raise ValueError('需要正负两类同步自评')
    mean=x.mean(axis=0);scale=x.std(axis=0).clip(min=1e-6)
    z=np.column_stack(((x-mean)/scale,np.ones(len(x))))
    w=np.zeros(z.shape[1])
    weights=np.where(y>0,0.5/(y>0).sum(),0.5/(y<0).sum())
    rate=1/(0.1+2*np.linalg.norm(z*np.sqrt(weights[:,None]),ord=2)**2)
    for _ in range(600):
        residual=np.maximum(0,1-y*(z@w))
        w-=rate*(0.1*np.r_[w[:-1],0]-2*z.T@(weights*y*residual))
    return dict(mean=mean.tolist(),scale=scale.tolist(),coef=w[:-1].tolist(),bias=float(w[-1]))
def predict(model,x):
    return np.sign(((x-model['mean'])/model['scale'])@model['coef']+model['bias'])
def data(root,synthetic=False):
    x=[];y=[];images=set()
    for meta in sorted(root.glob('*/rating.json')):
        r=json.loads(meta.read_text())
        if r.get('source')!=('synthetic' if synthetic else 'OmniBCI-8CH'):continue
        if r.get('label') not in ('positive','negative') or r.get('trial')!=meta.parent.name:continue
        with (meta.parent/'eeg.csv').open() as f:rows=list(csv.DictReader(f))
        if not rows or rows[0]['marker']!=r['trial'] or any(row['label']!=r['label'] for row in rows):
            raise ValueError('记录和标签不一致')
        if not np.allclose([float(row['time']) for row in rows],np.arange(len(rows))/r['hz']):
            raise ValueError('时间不连续')
        x.append(features(np.array([[float(row['CH'+str(i)]) for i in range(1,9)] for row in rows]),r['hz']))
        images.add(r['image']);y.append(1 if r['label']=='positive' else -1)
    if set(y)!={-1,1}:raise ValueError('当前缺少正负两类配对数据。补记、演示和模拟复核不进入训练。')
    return np.array(x),np.array(y),images

def demo():
    rng=np.random.default_rng(42)
    with tempfile.TemporaryDirectory() as tmp:
        groups=[]
        for group,n in [('train',40),('test',12)]:
            for i in range(n):
                name=group+str(i);p=Path(tmp)/group/name;p.mkdir(parents=True)
                label='positive' if i%2 else 'negative'
                t=np.arange(1000)/250
                a=rng.normal(size=(1000,8))
                # Artificial tones validate the pipeline only, never used with human data.
                a[:,0]+=np.sin(t*2*np.pi*(6 if i%2 else 17))
                (p/'rating.json').write_text(json.dumps(dict(image=name,trial=name,source='synthetic',hz=250,label=label)))
                with (p/'eeg.csv').open('w') as f:
                    w=csv.writer(f);w.writerow(['time']+['CH'+str(j) for j in range(1,9)]+['label','marker'])
                    for j,row in enumerate(a):w.writerow([t[j],*row,label,name if j==0 else ''])
            groups.append(data(Path(tmp)/group,True))
        (x,y,a),(test,truth,b)=groups
        assert not a&b
        begin=time.perf_counter()
        model=train(x,y)
        ms=(time.perf_counter()-begin)*1000
        predicted=predict(json.loads(json.dumps(model)),test)
        assert np.array_equal(predicted,truth)
        print(f'PASS 仅合成信号。训练 {len(x)} 段，独立测试 {len(test)} 段，{x.shape[1]} 个特征，拟合耗时 {ms:.1f} ms。不代表情绪识别能力。')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--demo',action='store_true')
    parser.add_argument('--train',type=Path)
    parser.add_argument('--validate',type=Path)
    parser.add_argument('--out',type=Path)
    a=parser.parse_args()
    if a.demo:demo()
    elif a.train and a.validate and a.out:
        x,y,ids=data(a.train);v,t,other=data(a.validate)
        if ids&other:parser.error('请使用不同场次且不重复图片的验证集')
        model=train(x,y)
        pred=predict(model,v)
        with a.out.open('x') as f:json.dump(dict(type='personal-linear-svm-v1',model=model),f)
        print('独立验证段数',len(t),'正负类平均召回率',np.mean([np.mean(pred[t==c]==c) for c in (-1,1)]))
    else:parser.error('指定 --demo 或提供独立场次 --train --validate --out')
