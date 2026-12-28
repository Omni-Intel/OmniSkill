"""Generate an auditable CSV timeline and replay it through the desktop Runtime."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import tempfile
import zlib
import emotion_archive as archive
from emotion_plan import parse,PROFILES


def rows(plan):
    n,hz=plan['channels'],plan['hz']
    rng=random.Random(plan['seed'])
    labels=sorted({s['label'] for s in plan['segments']})
    records={}
    if plan['dataset']=='MUSMET':
        records={k:archive.musmet(k,n) for k in labels}
    elif plan['dataset']=='GamER':
        records=archive.gamer(labels)
    for seg in plan['segments']:
        count=seg['seconds']*hz
        if records:
            yield from archive.resample(records[seg['label']],plan['native_hz'],hz,count)
        else:
            a,b=seg.get('amplitude_10_20_uV',(10,10))
            for i in range(seg['start'],seg['start']+count):
                t=2*math.pi*i/hz
                yield [a*math.sin(10*t+k)+b*math.sin(20*t+k)+rng.gauss(0,2) for k in range(n)]


def digest(file):
    sha=hashlib.sha256()
    with file.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):
            sha.update(b)
    return sha.hexdigest()


def generate(plan,folder,download):
    if plan['dataset'] and not download:
        raise ValueError('真实公开数据需同意下载并加 --download')
    if folder.exists():raise ValueError('请指定未使用的新目录')
    folder.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        work=Path(tmp)/'result'
        work.mkdir()
        path=work/'eeg.csv'
        with path.open('w',encoding='utf8',newline='') as f:
            writer=csv.writer(f)
            writer.writerow(['time',*plan['names'],'label','marker'])
            stream=rows(plan)
            for j,s in enumerate(plan['segments']):
                for i in range(s['seconds']*plan['hz']):
                    row=next(stream,None)
                    if row is None or len(row)!=plan['channels'] or not all(map(math.isfinite,row)):
                        raise ValueError('数据长度或数值异常')
                    writer.writerow([f"{(s['start']+i)/plan['hz']:.9f}",*row,s['label'],
                                     f"{plan['level']}-{j+1}" if i==0 else ''])
            if next(stream,None) is not None:raise ValueError('样本数超出计划')
        plan['sha256']=digest(path)
        (work/'manifest.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf8')
        work.rename(folder)
    return plan


class Recording:
    def __init__(self,folder):
        self.file=folder/'eeg.csv'
        p=self.plan=json.loads((folder/'manifest.json').read_text(encoding='utf8'))
        if p['level'] not in ('L1','L2','L3') or p['dataset'] not in (None,'MUSMET','GamER'):
            raise ValueError('未知来源')
        # Rebuild the canonical plan rather than trusting dimensions and timing in an edited manifest.
        groups=[]
        for s in p['segments']:
            if s['repeat']:groups[-1][1]+=s['seconds']
            else:groups.append([s['label'],s['seconds']])
        text=f"{p['channels']}通道{p['hz']}Hz "+','.join(k+str(t)+'秒' for k,t in groups)
        verified=parse(text,p['level'],p['dataset'],p['seed'],True)
        if json.loads(json.dumps(verified))!={k:v for k,v in p.items() if k!='sha256'} or digest(self.file)!=p['sha256']:
            raise ValueError('记录与计划不一致，请重新生成')
        self.title=p['level']+' · '+(p['dataset'] or '合成')+' · '+p['meaning']+f" · {p['seconds']} 秒"
        self.source='replay' if p['dataset'] else 'virtual'

    def feed(self,scope,rt):
        import time
        p=self.plan
        hz=p['hz']
        if digest(self.file)!=p['sha256']:
            raise ValueError('回放文件在打开后被更改')
        with self.file.open(encoding='utf8',newline='') as f:
            start=time.monotonic()
            # Rewind the verified file, keeping one stream clock and bounded memory.
            while rt.valid():
                f.seek(0)
                reader=csv.reader(f)
                if next(reader,None)!=['time',*p['names'],'label','marker']:
                    raise ValueError('CSV 头不符')
                base=scope.cursor
                for i,row in enumerate(reader):
                    if i%max(1,hz//50)==0:
                        rt.done.wait(max(0,start+(base+i)/hz-time.monotonic()))
                        if not rt.valid():return
                    values=list(map(float,row[1:-2]))
                    if len(values)!=p['channels'] or not all(map(math.isfinite,values)) or i>=p['samples']:
                        raise ValueError('CSV 数据异常')
                    scope.push(hz,p['names'],values)
                if scope.cursor-base!=p['samples']:raise ValueError('CSV 长度不符')
                if not scope.loop_playback:
                    rt.done.wait(max(0,start+p['seconds']+.45-time.monotonic()))
                    return


def main(args):
    cli=argparse.ArgumentParser()
    sub=cli.add_subparsers(dest='action',required=True)
    for name in ('plan','generate'):
        p=sub.add_parser(name)
        p.add_argument('text')
        p.add_argument('--level',choices=['L1','L2','L3'])
        p.add_argument('--dataset',choices=['MUSMET','GamER'])
        p.add_argument('--seed',type=int,default=7)
        p.add_argument('--loop',action='store_true')
        if name=='generate':
            p.add_argument('--out',type=Path,required=True)
            p.add_argument('--download',action='store_true')
    sub.add_parser('play').add_argument('folder',type=Path)
    a=cli.parse_args(args)
    try:
        if a.action=='play':
            from runtime_view import open_view
            return open_view('virtual',recording=Recording(a.folder))
        plan=parse(a.text,a.level,a.dataset,a.seed,a.loop)
        if a.action=='generate':
            generate(plan,a.out,a.download)
        print(json.dumps(plan,ensure_ascii=False))
    except BlockingIOError:
        cli.error('已有 Runtime 运行，等当前采集结束并退出后再回放')
    except (ValueError,KeyError,TypeError,OSError,IndexError,zlib.error) as e:
        cli.error(str(e))
