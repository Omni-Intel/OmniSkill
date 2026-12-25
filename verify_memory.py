"""Local Windows/macOS acceptance. Uses the installed Skill, never real hardware."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

BASE=Path(__file__).resolve().parent


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--target',choices=['opencode','workbuddy','agents'],default='agents')
    parser.add_argument('--install',action='store_true',help='Install the skill and its model dependencies')
    parser.add_argument('--bundle',type=Path)
    parser.add_argument('--wheels',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    home=Path.home()
    folder={'opencode':'.config/opencode','workbuddy':'.workbuddy','agents':'.agents'}[args.target]
    brain=home/folder/'skills/quanyu-eeg/scripts/brain'
    evidence=dict(platform=platform.platform(),python=platform.python_version(),
                  skill_present_before=brain.is_file(),target=args.target,passed=False)
    def save():
        (out/'acceptance.json').write_text(json.dumps(evidence,indent=2),encoding='utf8')
    def call(*argv):
        return subprocess.check_output([sys.executable,'-IB','-X','utf8',*map(str,argv)],
                                       text=True,encoding='utf8',timeout=2400)
    def runtime(*argv):
        return json.loads(call(brain,'runtime',*argv))
    save()
    if args.install:
        print(call(BASE/'install_global.py','--skill-only' if args.target=='agents' else '--'+args.target))
    evidence['before']=runtime('model','check')
    save()
    if args.install:
        options=[]
        if args.bundle:
            options+=['--bundle',args.bundle.resolve()]
        if args.wheels:
            options+=['--wheels',args.wheels.resolve()]
        evidence['install']=runtime('model','install','--confirm',*options)
        save()
    evidence['after']=runtime('model','check')
    save()
    if not evidence['after']['ready']:
        raise RuntimeError('No verified model environment')
    result=runtime('test','--omnieeg','--out',out/'demo')
    evidence['runtime']=result
    save()
    report=json.loads((out/'demo/report.json').read_text(encoding='utf8'))
    m=report['memory']
    one,two=[m[k]['items'][0] for k in ('first_session','second_session')]
    if not (result['passed'] and result['stopped'] and result['matched']==12 and
            report['source']=='virtual' and not report['hardware_verified'] and
            report['encoder']['direct_api_max_abs_error']<1e-5 and
            m['second_id']!=result['session_id'] and m['second_baseline_windows']==10 and
            one['label']=='模拟写作片段' and two['label']=='普通节律' and
            one['id']!=two['id'] and m['remaining']==0 and m['deleted']==2 and
            all(('foundation' in x)==(not x['abstain']) and x['model_abstain'] for x in report['frames'])):
        raise RuntimeError('Acceptance failed')
    evidence['passed']=True
    evidence['cosines']=[one['cosine'],two['cosine']]
    evidence['finished_at']=time.time()
    save()
    print('PASS',evidence['platform'],result['session_id'],evidence['cosines'],out/'demo/index.html')


if __name__=='__main__':
    main()
