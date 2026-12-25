"""Bounded local journal. No waveforms, free text, identity or device addresses."""
import fcntl
import json
import os
import re
import time
from contextlib import contextmanager

import brain_reference as ref

SAVE = 'save_brain_observation'
HISTORY = 'get_brain_history'
INDEX = 'get_feedback_history'
FEEDBACK = 'submit_feedback'
PROFILE = 'get_brain_profile'
FORGET = 'forget_brain_observation'
ADVICE = {'break':'休息一下','brief':'缩短回复','quiet':'减少打扰','continue':'继续当前任务'}
RATINGS = {'helpful':'有用','unhelpful':'没用','unsure':'说不准'}
TOOLS = {
    SAVE:'仅本人要求时保存刚读到的合格状态摘要和建议类别，最多保留最近 30 条。不会采集。',
    INDEX:'查找或更正评价时使用。只返回最近 30 条的编号、时间、建议和反馈，不返回频段数值。',
    HISTORY:'本人要求时查本机最近 5 条历史摘要。不是实时状态。',
    FEEDBACK:'仅记录本人对指定建议的明确评价，可更正。禁止代猜。',
    PROFILE:'按建议统计本人反馈次数，不返回具体脑电。不能用于推断个人状态或疗效。',
    FORGET:'按本人要求删除指定的一条本地观察和反馈。'
}
ID = dict(type='string',pattern='^[a-f0-9]{24}$')
FIELDS = {SAVE:{'advice':dict(type='string',enum=list(ADVICE))},
          FEEDBACK:{'id':ID,'rating':dict(type='string',enum=list(RATINGS))},
          FORGET:{'id':ID}}


OPTIONAL={}

def schema(name):
    fields = FIELDS.get(name,{})
    return dict(type='object',properties={**fields,**OPTIONAL.get(name,{})},required=list(fields),additionalProperties=False)


def valid(name,args):
    fields = FIELDS.get(name,{})
    required=fields.keys()
    fields={**fields,**OPTIONAL.get(name,{})}
    if not isinstance(args,dict) or not required<=args.keys()<=fields.keys():
        return False
    for k,v in args.items():
        rule=fields[k]
        if type(v) is not {'integer':int,'boolean':bool,'string':str}[rule['type']]:
            return False
        if 'enum' in rule and v not in rule['enum']:
            return False
        if 'pattern' in rule and not re.fullmatch(rule['pattern'],v):
            return False
        if isinstance(v,str) and len(v)>rule.get('maxLength',64):
            return False
        if type(v) is int and not rule.get('minimum',v)<=v<=rule.get('maximum',v):
            return False
    return True


@contextmanager
def locked(mode):
    ref.prepare()
    with (ref.root()/'journal.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        yield ref.root()/('journal-'+mode+'.json')


def clear(mode,approve):
    if mode=='sdk' and not approve('删除本账号全部真机观察和评价？不影响参考记录、原始导出或聊天历史。'):
        return '已取消。'
    with locked(mode) as path:
        path.unlink(missing_ok=True)
    return '该来源的本地观察和评价已清除。'


def summary(rows):
    counts={}
    for row in rows:
        bucket=counts.setdefault(row['advice'],dict(helpful=0,unhelpful=0,unsure=0,pending=0))
        bucket[row['rating'] or 'pending']+=1
    return counts


def run(session,name,args):
    result=dict(schema='quanyu.journal.v1',source=session.mode,demo=not session.port,
                decision='historical_only' if session.port else 'simulation_only')
    def fail(message):
        return dict(result,error=message,decision='stop')
    snap=session.observation
    if name==SAVE and (not snap or time.monotonic()-snap[0]>90):
        return fail('没有 90 秒内可保存的合格观察。请先征得本人同意再读取状态。')
    suffix=args.get('id','')[-6:]
    prompts={
        SAVE:'保存刚才两秒的时间、频段占比和建议「'+ADVICE.get(args.get('advice'),'')+'」？本账号保留最近 30 条，满后淘汰最早一条。',
        INDEX:'向当前助手提供最多 30 条记录的编号、时间、建议和评价？不含脑电数值。宿主可能发给云端。',
        HISTORY:'向当前助手提供最近 5 条真机观察的时间、频段占比、活动、建议与反馈？宿主可能发给云端。',
        PROFILE:'向当前助手提供真机建议与反馈的分类计数？宿主可能发给云端。',
        FEEDBACK:'将记录 '+suffix+' 的评价设为「'+RATINGS.get(args.get('rating'),'')+'」？将替换旧评价。',
        FORGET:'删除记录 '+suffix+' 和对应评价？此操作无法撤销。'
    }
    if session.port and not session.consent(prompts[name]):
        return fail('本次未获授权。')
    with locked(session.mode) as path:
        if session.generation!=ref.generation():
            return fail('访问设置已改变。')
        rows=json.loads(path.read_text()) if path.exists() else []
        if name==INDEX:
            fields=('id','measured_at_unix','advice','rating')
            return dict(result,entries=[{k:r[k] for k in fields} for r in reversed(rows)])
        if name==HISTORY:
            return dict(result,entries=rows[-5:][::-1],total=len(rows))
        if name==PROFILE:
            return dict(result,total=len(rows),counts=summary(rows))
        if name==SAVE:
            if time.monotonic()-snap[0]>90 or time.monotonic()>=session.until:
                return fail('观察或会话已过期。')
            row=dict(snap[1],advice=args['advice'],rating=None)
            if any(x['id']==row['id'] for x in rows):
                return fail('同一窗口只能保存一次。')
            rows.append(row)
        else:
            row=next((x for x in rows if x['id']==args['id']),None)
            if row is None:
                return fail('当前来源没有这条记录。请核对记录。')
            if name==FORGET:
                rows.remove(row)
            else:
                row['rating']=args['rating']
        ref.write(path,json.dumps(rows[-30:]))
        if name==SAVE:
            session.observation=None
        return dict(result,id=row['id'],status={SAVE:'saved',FORGET:'deleted',FEEDBACK:'updated'}[name])
