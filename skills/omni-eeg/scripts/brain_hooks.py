"""Codex lifecycle handlers. Only scoped tool outcomes may enter the local demo log."""
import json,re,sys,time
from contextlib import contextmanager
import fcntl
import brain_reference as ref

MATCH=r'^mcp__(?:omni|quanyu)[-_]eeg__[a-z_]+$'
EVENTS=('UserPromptSubmit','SessionStart','PreToolUse','PostToolUse','Stop')
SAFE={'cancel_brain_training','stop_brain_monitor','unsubscribe_brain_event','revoke_authorization'}
NODES={'set_brain_goal':'设置目标','start_brain_training':'提交训练','cancel_brain_training':'取消训练','get_signal_quality':'信号检查','get_brain_state':'状态读取','show_brain_panel':'自评卡片',
       'label_brain_window':'自评','create_personal_experiment':'创建实验','start_experiment_round':'开始一轮',
       'record_experiment_feedback':'记录反馈','compare_conditions':'比较结果','train_personal_model':'训练模型',
       'subscribe_brain_event':'短时监测','unsubscribe_brain_event':'停止监测'}
REMINDER='全域虚拟演示 · 要不要停一下，喝口水再继续？'

@contextmanager
def lock():
    ref.prepare()
    with (ref.root()/'context.lock').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        yield

def check_tool(tool):
    if tool in SAFE:return {}
    if ref.generation().startswith('pause:'):
        return dict(hookSpecificOutput=dict(hookEventName='PreToolUse',permissionDecision='deny',
                    permissionDecisionReason='全域读取已暂停。请由本人恢复授权后再试。'))
    # Never allow on behalf of the user. Codex and the server enforce approvals.
    from brain_panel import RISK
    if tool in RISK:
        return dict(hookSpecificOutput=dict(hookEventName='PreToolUse',
                    additionalContext='仅在本人要求且通过原有审批后执行。拒绝时停止，不要改走其他入口。'))
    return {}

def outcome(response):
    if not isinstance(response,dict):return
    data=response.get('structuredContent')
    if not isinstance(data,dict):
        content=response.get('content') or []
        if not content or not isinstance(content[0],dict):return
        data=json.loads(content[0].get('text','{}'))
    if not isinstance(data,dict):return
    if data.get('source')!='demo' and data.get('demo') is not True:return
    if response.get('isError') or data.get('quanyu_ok') is not True:return '未完成'
    if data.get('saved') is False:return '跳过'
    if data.get('quality')=='check' or data.get('decision')=='stop':return '未通过'
    return '完成'

def process(event,body,ctx):
    tool=None
    if event in ('PreToolUse','PostToolUse'):
        name=body.get('tool_name')
        if not isinstance(name,str) or not re.fullmatch(MATCH,name):return {}
        tool=name.split('__',2)[2]
        if event=='PreToolUse':return check_tool(tool)
        if tool not in NODES:return {}
    with lock():
        if not ctx.FILE.exists():return {}
        grant=json.loads(ctx.FILE.read_text())
        if not grant.get('lifecycle'):return {}
        state=ctx.current()
        if not state:return {}
        if event=='SessionStart':
            summary='已连接虚拟设备，基础信号检查通过。' if grant['scenario']!='monitor' else '已连接授权的菜单栏监测，基础信号检查通过。'
            return dict(hookSpecificOutput=dict(hookEventName=event,
                        additionalContext='全域启动检查 · '+summary+' 仅代表启动时的检查，本轮状态以发消息时的新提示为准。'))
        # The desktop monitor owns its own alerts. Never copy its data into the demo log.
        if grant['scenario']=='monitor':return {}
        if event=='PostToolUse' and grant.get('record'):
            status=outcome(body.get('tool_response'))
            if not status:return {}
            rows=grant.get('nodes',[])
            rows.append([int(time.time()),NODES[tool],status])
            grant['nodes']=rows[-30:]
        elif event=='Stop':
            if (grant['scenario']!='tired' or grant.get('notified') or body.get('stop_hook_active')
                or time.time()-grant['start']<6):return {}
            grant['notified']=True
        else:return {}
        if time.time()>=grant['until'] or grant['generation']!=ref.generation():return {}
        ref.write(ctx.FILE,json.dumps(grant,ensure_ascii=False))
        if event=='Stop' and not re.search('休息|歇一|喝口水',str(body.get('last_assistant_message') or '')):
            return dict(systemMessage=REMINDER)
    return {}

def run(event,ctx):
    try:
        body={}
        if event!='SessionStart':
            body=json.loads(sys.stdin.buffer.readline(2097152))
            if not isinstance(body,dict):return {}
        return process(event,body,ctx)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,RecursionError):
        return {}
