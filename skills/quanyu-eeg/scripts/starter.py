"""Offline novice previews. Scenario tags are test inputs, never estimates."""
import json
import sys
from pathlib import Path

SCENARIOS = {
    'focus': ('专注轻提醒', [('focused','专注','保持安静'),('drifting','走神','轻轻提醒一下，回来吧'),('back','回到专注','提醒已解除')]),
    'mood': ('心情调色盘', [('calm','平静','湖水蓝'),('happy','开心','日光橙'),('sad','难过','雨雾紫'),('tense','紧张','珊瑚红')]),
    'rest': ('休息提示', [('awake','清醒','继续工作'),('tired','疲劳','休息一下，看看远处'),('rested','恢复','提示已解除')]),
    'rhythm': ('节律观察', [('alpha','α 占优','慢节拍'),('beta','β 占优','快节拍')]),
}
TAGS = {key:name for scene,(_,items) in SCENARIOS.items() if scene!='rhythm' for key,name,_ in items}


def explain(scene):
    if scene=='rhythm':
        return '合成波形经滤波后，每两秒比较 α 和 β 相对功率，驱动节拍提示。'
    return '界面直接读取预设标签。频段计算只用于独立的合成数据批测，没有参与界面判断。'


def describe(simulation):
    print('本次应用实际依据 · '+explain(simulation['scene'])+
          ' 未调用 OmniEEG、下游识别模型或共享服务。')


def configure(parser):
    parser.add_argument('--out',required=True)
    parser.add_argument('--scene',choices=SCENARIOS,required=True)
    parser.add_argument('--sequence',help='按顺序排列的场景代码，逗号分隔；每项两秒')
    parser.add_argument('--message',help='替换第二个状态的应用反馈')


def preview(a,cli):
    title,items = SCENARIOS[a.scene]
    choices = [list(x) for x in items]
    if a.message:
        if not a.message.strip() or len(a.message)>80:
            raise ValueError('请用 1–80 字写反馈')
        choices[1][2]=a.message
    keys = [x[0] for x in choices]
    plan = a.sequence.split(',') if a.sequence else (keys if a.scene!='focus' else ['focused','drifting','drifting','back'])
    if a.scene=='rhythm' and a.sequence:
        raise ValueError('节律模式由各窗实际功率决定')
    if not 2<=len(plan)<=300 or not set(plan)<=set(keys+['poor','disconnect','recover']):
        raise ValueError('请给出 2–300 个场景，选自 '+','.join(keys+['poor','disconnect','recover']))
    if plan[0] not in keys:
        raise ValueError('开头请先指定一种正常输入，便于对照异常前后的反馈')
    root=Path(__file__).resolve()
    args=cli.parser().parse_args(['run','--out',a.out,'--title',title,'--device','omni-demo',
        '--seconds',str(max(12,2*len(plan))),'--models','ratio,strict','--template',str(root.with_suffix('.html')),
        '--test',str(root),'--deploy','none'])
    args.simulation=dict(scene=a.scene,choices=choices,sequence=plan,
                         driver='band_ratio' if a.scene=='rhythm' else 'scripted_labels',
                         explanation=explain(a.scene),foundation_model_used=False)
    out=cli.pipeline(args)
    describe(args.simulation)
    print('第 4/5 步 · 请先试用',out/'app.html')
    print('模拟回放，无共享连接。请等用户试过并反馈，再进入第 5 步。')


if __name__=='__main__':
    cases=json.load(sys.stdin)
    results=[]
    for row in cases:
        b=row['bands']
        label='alpha' if b[2] > b[3]*(2.5 if row['model']=='strict' else 1) else 'beta'
        results.append(dict(ok=len(b)==5 and all(0<=p<=1 for p in b) and label==row['prediction']))
    print(json.dumps(results))
