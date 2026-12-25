"""MCP views of saved observations, experiment reports and offline deployments."""
from collections import Counter,defaultdict
from datetime import datetime
import json
import secrets
import time

import brain_journal as journal
import brain_lab as lab
import brain_reference as ref

TIMELINE='get_brain_timeline'
ACTIVITY='record_activity'
PATTERN='get_personal_pattern'
REPORT='generate_brain_report'
TRACE='get_data_provenance'
DEPLOY='deploy_personal_model'
INVOKE='invoke_personal_model'
REMOVE='undeploy_personal_model'

TOOLS={
    TIMELINE:'按采样时间查已保存摘要。默认观察日志，可选 experiment_id 查实验。起止为 Unix 秒，左闭右开。',
    ACTIVITY:'为本人指定的一条已保存观察添加或更正活动标签。clear 移除标签。不会采集。',
    PATTERN:'按活动和建议汇总个人反馈，少于三个不同日期只报次数。可选时间范围。不推断心理状态。',
    REPORT:'生成本地中文报告。默认按时间范围汇总日志，可单独传 experiment_id 汇总完整实验。不会写入文件。',
    TRACE:'按 24 位观察或 12 位实验编号查看来源、特征方法与模型依据。不含端点或波形。',
    DEPLOY:'仅本机模拟 MaaS。保存实验的固定版本，替换本实验旧部署。没有上传或公网地址。',
    INVOKE:'用本机模拟部署预测指定实验已评分的一轮，明确标记训练内回放。不会重新采集。',
    REMOVE:'按实验与部署编号下线本地模拟版本，保留训练记录与当前模型。'
}
ACTIVITIES=['drawing','reading','studying','working','resting','exercise','other','clear']
LABELS=dict(zip(ACTIVITIES,['画画','阅读','学习','工作','休息','运动','其他','清除活动标签']))
STAMP=dict(type='integer',minimum=0,maximum=253402300799)
RANGE={'start_unix':STAMP,'end_unix':STAMP}
journal.OPTIONAL.update({
    TIMELINE:dict(RANGE,experiment_id=lab.ID),
    PATTERN:RANGE,
    REPORT:dict(RANGE,experiment_id=lab.ID)
})
DEPLOY_ID=dict(type='string',pattern='^[a-f0-9]{16}$')
journal.FIELDS.update({
    ACTIVITY:dict(id=journal.ID,activity=dict(type='string',enum=ACTIVITIES)),
    TRACE:dict(id=dict(type='string',pattern='^(?:[a-f0-9]{12}|[a-f0-9]{24})$')),
    DEPLOY:dict(id=lab.ID,target=dict(type='string',enum=['local_mock'])),
    INVOKE:dict(id=lab.ID,deployment_id=DEPLOY_ID,round=lab.ROUND),
    REMOVE:dict(id=lab.ID,deployment_id=DEPLOY_ID)
})
PROMPTS={
    TIMELINE:'读取保存时间、活动、评价与频段占比？',
    PATTERN:'按活动、建议和日期统计已保存评价？',
    REPORT:'生成并向助手返回本地汇总报告？',
    TRACE:'查询本次记录的测量时间、来源与处理方式？',
    DEPLOY:'在本机模拟 MaaS，将当前评分模型固定为可调用版本，替换此实验之前的模拟部署？不上传。',
    INVOKE:'用本机模拟版本回放指定轮次，返回预测和本人评分？',
    REMOVE:'下线指定的本机模拟部署？保留本地训练模型和成绩。'
}


def patterns(rows):
    buckets=defaultdict(list)
    for row in rows:
        buckets[row.get('activity','unmarked'),row['advice']].append(row)
    groups=[]
    for (activity,advice),items in sorted(buckets.items()):
        rated=[r for r in items if r['rating'] in ('helpful','unhelpful')]
        days={datetime.fromtimestamp(r['measured_at_unix']).date() for r in rated}
        counts=journal.summary(items)[advice]
        groups.append(dict(activity=activity,advice=advice,counts=counts,
                           distinct_rated_days=len(days),
                           helpful_fraction=round(counts['helpful']/len(rated),3) if len(days)>=3 else None))
    return dict(groups=groups,note='按本机日期统计。只在有明确评价的日期达到三天时给出有用比例。只反映本人反馈，不能推断因果。')


def snapshot(p):
    d=p.get('deployment')
    if d:
        return {k:v for k,v in d.items() if k!='weights'}


def deployment(p,name,args):
    d=p.get('deployment')
    if name==DEPLOY:
        model=p['model']
        lab.require(model and model['version']>=4,'请先开启学习并完成至少 4 轮。此门槛仅供演练。')
        if not d or d['version']!=model['version']:
            p['deployment']=dict(deployment_id=secrets.token_hex(8),deployed_at_unix=int(time.time()),
                                 target='local_mock',**model)
        return dict(status='active',deployment=snapshot(p))
    lab.require(d and d['deployment_id']==args['deployment_id'],'该模拟部署不存在或已失效。')
    if name==REMOVE:
        p.pop('deployment')
        return dict(status='removed')
    n=args['round']
    lab.require(n<=len(p['rows']),'只能回放已经提交评分的轮次。')
    row=p['rows'][n-1]
    return dict(deployment=snapshot(p),round=n,in_training_data=n<=d['version'],
                predicted_rating=lab.forecast(d,row),actual_rating=row['rating'],
                note='训练内回放只验证模型可调用，不能当作独立评测。')


def experiment(s,name,args,key,lo,hi):
    with lab.edit(s,key,write=name in (DEPLOY,REMOVE)) as p:
        if name in (DEPLOY,INVOKE,REMOVE):
            return dict(mock=True,uploaded=False,**deployment(p,name,args))
        rows=p['rows']
        if name==TIMELINE:
            entries=[dict(round=n,measured_at_unix=r['measured'],condition=p[r['side']],
                          rating=r['rating'],count=r['count'],alpha_fraction=r['alpha'],beta_fraction=r['beta'])
                     for n,r in enumerate(rows,1) if lo<=r['measured']<hi]
            return dict(experiment_id=key,entries=sorted(entries,key=lambda x:x['measured_at_unix']))
        report=lab.report(p)
        if name==TRACE:
            return dict(id=key,kind='experiment',seconds_per_round=p['seconds'],hz=p['hz'],
                        method=ref.METHOD,aggregation='mean_of_2s_windows',rounds=len(rows),
                        measured_at_unix=[r['measured'] for r in rows],pending=bool(p['pending']),
                        training_target='user_rating_1_to_5',features=['condition','alpha_fraction','beta_fraction'],
                        algorithm='recursive_least_squares' if p['model'] else None,
                        model=report['model'],deployment=snapshot(p),raw_saved=False)
        lines=[f"完成 {len(rows)} 轮，{report['pairs']} 组完整对照。"]
        if report['pairs']:
            for side in ('A','B'):
                lines.append(f"{p[side]}平均顺手 {report['rating'][side]} 分，平均完成 {report['count'][side]} {p['unit']}。")
        else:
            lines.append('暂无完整配对，不能比较。')
        m=report['model']
        if m and m['tests']:
            lines.append(f"预测平均误差 {m['mae']} 分，历史均分误差 {m['mean_baseline_mae']} 分，越低越好。")
        lines.append(report['note'])
        return dict(text=''.join(lines),summary=report,deployment=snapshot(p))


def observations(s,name,args,lo,hi):
    with journal.locked(s.mode) as path:
        rows=json.loads(path.read_text()) if path.exists() else []
        if name in (ACTIVITY,TRACE):
            row=next((r for r in rows if r['id']==args['id']),None)
            lab.require(row,'当前来源没有这条记录，请核对编号。')
            if name==TRACE:
                return dict(kind='observation',id=row['id'],method=row['method'],seconds=2,
                            measured_at_unix=row['measured_at_unix'],raw_saved=False,
                            activity_origin='user_tag' if 'activity' in row else None,
                            feedback_origin='user_rating' if row['rating'] else None)
            if args['activity']=='clear':
                row.pop('activity',None)
            else:
                row['activity']=args['activity']
            lab.require(lab.fresh(s),'授权已变化。')
            ref.write(path,json.dumps(rows))
            return dict(id=row['id'],activity=row.get('activity'))
        selected=sorted((r for r in rows if lo<=r['measured_at_unix']<hi),key=lambda r:r['measured_at_unix'])
        if name==TIMELINE:
            fields=('id','measured_at_unix','activity','rating','advice','alpha_fraction','beta_fraction')
            return dict(entries=[{k:r.get(k) for k in fields} for r in selected])
        if name==PATTERN:
            return patterns(selected)
        counts=Counter(r['rating'] for r in selected)
        text=(f"共 {len(selected)} 条已保存观察。有用 {counts['helpful']} 次，没用 {counts['unhelpful']} 次，"
              f"说不准 {counts['unsure']} 次，未评价 {counts[None]} 次。仅反映已保存的自评。")
        return dict(text=text,total=len(selected),by_advice=journal.summary(selected))


def run(s,name,args):
    lo=args.get('start_unix',0)
    hi=args.get('end_unix',253402300800)
    lab.require(lo<hi,'开始时间必须早于结束时间。')
    key=args.get('experiment_id')
    if name==REPORT and key:
        lab.require(not RANGE.keys() & args.keys(),'实验报告使用全部完整配对，请移除时间筛选。')
    if len(args.get('id',''))==12:
        key=args['id']
    if name==ACTIVITY:
        prompt=f"确认修改观察 {args['id'][-6:]} 的活动标签（{LABELS[args['activity']]}）？"
    else:
        prompt=PROMPTS[name]+(' 实验 '+key if key else '')
    lab.confirm(s,prompt)
    data=experiment(s,name,args,key,lo,hi) if key else observations(s,name,args,lo,hi)
    if name==REPORT:
        data['text']=('模拟演练。' if not s.port else '本机记录。')+data['text']
    return dict(schema='quanyu.insights.v1',source=s.mode,demo=not s.port,
                decision='historical_only' if s.port else 'simulation_only',**data)
