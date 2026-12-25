"""Fixed synthetic technical cases. No upload, device, real feedback or UI claims."""
import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--skill',type=Path,default=Path(__file__).resolve().parent/'skills/quanyu-eeg')
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--omnieeg',action='store_true')
    args=p.parse_args()
    scripts=args.skill.resolve()/'scripts'
    brain=scripts/'brain'
    root=args.out.resolve()
    root.mkdir(parents=True,exist_ok=False)
    report=dict(platform=platform.platform(),skill=str(scripts.parent),source='synthetic',
                desktop_ui_verified=False,hardware_verified=False,base_finetuned=False,maas_verified=False,cases=[])
    def save():
        (root/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    def case(code,name,fn):
        row=dict(id=code,name=name)
        try:
            row.update(evidence=fn(),status='pass')
        except Exception as e:
            row.update(error=str(e)[-640:],status='fail')
        report['cases'].append(row)
        print(code,row['status'],row.get('error',''),flush=True)
        save()
    def read(name):
        return json.loads((root/name).read_text(encoding='utf8'))
    def call(*argv,reject=None,model=False):
        proc=subprocess.run([sys.executable,'-IB','-X','utf8',str(brain),*map(str,argv)],
           cwd=root,env=real if model else env,capture_output=True,encoding='utf8',timeout=360)
        log=proc.stdout+proc.stderr
        if reject:
            require(proc.returncode!=0 and reject in log,log or 'unexpected success')
            return reject
        require(proc.returncode==0,log)
        return proc.stdout
    def cloud(*args):
        r=json.loads(call('cloud','--store','jobs',*args))
        require(r['mock'] and not r['uploaded'],'Not offline')
        return r
    def create():
        call('run','--out','music','--device','cyton','--seed',42,'--seconds',16,
             '--test',scripts/'music_test.py','--models','ratio,strict','--deploy','none')
        rows=read('music/app-tests.json')
        bpms=[x['result']['bpm'] for x in rows]
        require(len(rows)==16 and min(bpms)<max(bpms) and all(x['result']['ok'] for x in rows),'tempo')
        call('release','music')
        require([x.name for x in (root/'music/dist').iterdir()]==['index.html'],'release content')
        return dict(tests=len(rows),bpm_range=[min(bpms),max(bpms)])
    def reopen():
        path=root/'music/dist/index.html'
        before=path.read_bytes()
        call('release','music')
        require(path.read_bytes()==before,'release was not reproducible')
        source=before.decode('utf8').split('const D=',1)[1].lstrip()
        payload,_=json.JSONDecoder().raw_decode(source)
        require(payload==read('music/app-data.json') and 'raw' not in payload and
                'session' not in payload,'missing payload or raw data exposed')
        return dict(windows=len(payload['blocks']),same_bytes=True,ui_tested=False)
    def modified():
        path=root/'music/app.html'
        old=path.read_bytes()
        try:
            path.write_bytes(old+b'<!-- fixture -->')
            return call('release','music',reject='已改变')
        finally:
            path.write_bytes(old)
    def gate():
        summary=json.loads(call('runtime','test','--out','signal'))
        frames=read('signal/report.json')['frames']
        for state in ['poor_signal','invalid_window','disconnected','stale','stopped']:
            row=next(x for x in frames if x['reason']==state)
            require(row['abstain'] and 'bands' not in row,state)
        require(frames[-2]['baseline_windows']==10 and frames[-2]['reason']=='ready','recovery')
        require(summary['matched']==12 and summary['stopped'],'client mismatch')
        return dict(clients=summary['clients'],matched=12)
    def fit():
        task=cloud('finetune','--data','music/raw.csv','--submit-only')
        states=[task['status']]+[cloud('status',task['id'])['status'] for _ in range(2)]
        require(states==['queued','running','succeeded'],states)
        digest=cloud('download',task['id'],'--out','personal.json')['sha256']
        m=read('personal.json')
        canonical=json.dumps(m,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
        require(hashlib.sha256(canonical).hexdigest()==digest,'download digest mismatch')
        report['trained_model_sha256']=digest
        require(m['kind']=='centroid-v1' and len(m['counts'])==2,'personal classifier missing')
        return dict(kind=m['kind'],counts=m['counts'],sha256=digest)
    def compare():
        call('run','--seed',84,'--seconds',16,'--device','cyton','--models','personal.json,ratio,strict',
             '--out','heldout','--deploy','none','--test',scripts/'music_test.py')
        rows=read('heldout/benchmark.json')
        require(len(rows)==3 and all(r['n']==8 and r['score'] is not None for r in rows),'held-out scores')
        require(read('heldout/app-data.json')['pred']==rows[0]['outputs'],'wrong app model')
        return {r['model']:r['score'] for r in rows}
    def leakage():
        result=cloud('evaluate','--data','music/raw.csv','--models','personal.json')['result'][0]
        require(result['score'] is None and result['reason']=='训练集重复',result)
        return result
    def replay():
        job=cloud('evaluate','--data','heldout/raw.csv','--models','personal.json,ratio,strict')
        cloud('download',job['id'],'--out','evaluation.json')
        rows=read('evaluation.json')
        local=read('heldout/benchmark.json')
        require(len(rows)==len(local)==3 and all((x['outputs'],x['score'])==(y['outputs'],y['score'])
                for x,y in zip(rows,local)),'local/mock mismatch')
        return dict(predictions=sum(r['n'] for r in rows),uploaded=False)
    def cancel():
        job=cloud('evaluate','--data','music/raw.csv','--submit-only')
        require(cloud('cancel',job['id'])['status']=='cancelled','cancellation')
        require(not (root/'jobs'/job['id']/'request.json').exists(),'residual input')
        call('cloud','--store','jobs','download',job['id'],'--out','cancelled.json',reject='产物尚不可用')
        require(not (root/'cancelled.json').exists(),'invalid artifact')
        return 'cancelled'
    def deploy():
        call('deploy','heldout','--target','cloud')
        r=read('heldout/deploy.json')
        require(r['simulated'] and r['model']=='personal.json' and '未上传' in r['status'],'deployment')
        require(r['uploaded'] is False and r['model_sha256']==report['trained_model_sha256']
                ==read('heldout/benchmark.json')[0]['model_sha256'],'deployment version mismatch')
        return r
    def work(*args):
        return json.loads(call('work',*args))
    def experiment():
        project=work('new','轻音乐与安静，哪一种更适合写作？')
        require(project['step']=='base' and project['virtual'],'unexpected initial step')
        call('work','collect',reject='请先检查')
        require(work('base')['baseline']['windows']==10,'invalid baseline')
        high=work('test','--effect','花开')
        low=work('test','--effect','花开','--low')
        require(high['trigger'] and not low['trigger'],'mapping reversed')
        work('map','--effect','花开')
        call('work','collect','--scene','poor',reject='信号不稳')
        pending=work('collect')['pending']
        require(work('read')['pending']==pending,'pending round lost')
        call('work','collect',reject='不要重复采集')
        call('work','score','--token','invalid','--rating',3,'--count',1,reject='不会重复提交')
        saved=work('score','--token',pending['token'],'--rating',3,'--count',1)
        require(saved['total']==1 and not saved['analysis']['ready'],'premature recommendation')
        return dict(reopened=True,fixture_ratings=1,advice_ready=False)
    def quiet():
        rule=work('rule','工作45分钟后提醒我休息，开会别打扰')
        require(not rule['rule']['enabled'],'implicit activation')
        require(not work('preview','--minutes',44)['would_remind'],'too early')
        require(work('preview','--minutes',45)['would_remind'],'positive control failed')
        require(not work('preview','--minutes',45,'--low')['would_remind'],'low signal triggered')
        scenes=['meeting','mute','critical','poor','lost','stale']
        for scene in scenes:
            require(not work('preview','--scene',scene,'--minutes',45)['would_remind'],scene)
        status=work('read')
        require(not status['notice'] and not status['rule']['enabled'],'preview caused a notification')
        return dict(suppressed=scenes,preview_only=True)
    def agent():
        result=json.loads(call('runtime','test','--omnieeg','--out','memory',model=True))
        data=read('memory/report.json')
        mem=data['memory']
        first,second=[mem[key]['items'][0] for key in ('first_session','second_session')]
        require(result['passed'] and result['stopped'] and mem['remaining']==0 and mem['deleted']==2
            and first['id']!=second['id'] and mem['second_seed']==109 and mem['second_baseline_windows']==10
            and all(x['model_abstain'] and x['probability'] is None for x in data['frames']),'memory or abstention')
        return dict(matches=[first['label'],second['label']],deleted=2,checks=data['checks'])
    real=os.environ.copy()
    real.pop('OMNI_CLIENT_FILE',None)
    with tempfile.TemporaryDirectory() as home:
        env=dict(real,HOME=home,USERPROFILE=home)
        for code,name,fn in [
            ('A1','虚拟信号改变节拍，交付仅含页面',create),
            ('A2','修改后拒绝沿用旧验收',modified),
            ('A3','坏信号、丢样、断开、过期停用并重新校准',gate),
            ('A4','重新打包后一致，页面载荷可读且无原始波形',reopen),
            ('B1','分组训练本地分类器并核对产物',fit),
            ('B2','独立模拟场次对照两个内置规则并核对应用选择',compare),
            ('B3','重复训练集不给准确率',leakage),
            ('C1','本地与模拟服务逐窗一致',replay),
            ('C2','取消任务后清除输入并阻止下载',cancel),
            ('C3','模拟部署必须标记未上传并选择个人模型',deploy)]:
            case(code,name,fn)
        for code,name,fn in [('X2','个人实验校准与待评分恢复',experiment),('X3','预览提醒与六种静默场景',quiet)]:
            case(code,name,fn)
        if args.omnieeg:
            case('X1','官方编码器、助手权限、跨会话检索与删除',agent)
        else:
            report['cases'].append(dict(id='X1',status='skipped',reason='--omnieeg not requested'))
    save()
    if any(x['status']=='fail' for x in report['cases']):
        raise SystemExit(1)


if __name__=='__main__':
    main()
