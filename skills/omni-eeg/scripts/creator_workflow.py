"""Skill-only guided creation gate, not a platform/package/Runtime authorization boundary.

Records actual stage evidence in a separate creator task directory. No EEG data,
credentials, model inference or automatic cloud uploads are stored here.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from runtime_device_manager import read_requirements
import creator_runner as runner
import runtime_loader as loader
from runtime_probe import _unique

SCHEMA='omni.creator-workflow/3'
STATE='.omni-creator-state.json'
TITLES = ('说想法','定玩法','做应用','检查打包','导入 Wave 试玩')
CHECKS = ('prepare','choose','test','create','pack','verify-package')


def require(ok, message):
    if not ok: raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def json_file(path,limit=65536):
    return json.loads(loader._binding_bytes(Path(path),limit),object_pairs_hook=_unique)


def asset_hash(path):
    import app_v3
    loader.safe(path)
    return app_v3.sha256(path)


def workspace(path):
    root=Path(path).absolute().resolve()
    loader.safe(root)
    require(root.is_dir(),'请先创建独立的创作者任务目录。')
    return root


def inside(root,path):
    p=Path(path)
    p=(p if p.is_absolute() else root/p).absolute()
    real=p.resolve()
    require(root in real.parents and p.is_file() and not p.is_symlink(),
            '证据和需求文件须位于本次创作任务目录；不读取外部文件或链接。')
    return real


def save(root,state):
    path=root/STATE
    loader.safe(path)
    fd,temp=tempfile.mkstemp(prefix='.creator-state-',dir=root)
    try:
        with os.fdopen(fd,'w',encoding='utf8') as f:
            json.dump(state,f,ensure_ascii=False,indent=2,allow_nan=False);f.flush();os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)


def load(root):
    try: s=json_file(root/STATE,8*1024*1024)
    except FileNotFoundError:raise ValueError('尚未登记前两步确认的需求；先 creator begin。') from None
    require(type(s) is dict and s.get('schema')==SCHEMA and s.get('purpose') in ('eeg','display','rule','model','no-input') and
            type(s.get('checks')) is dict and type(s.get('goal')) is str,'创作阶段记录无效或来自旧版自报验证流程；请保留原目录，在新任务目录重新确认。')
    return s


def invalidate(root,s,first,reason):
    for key in CHECKS[CHECKS.index(first):]:
        s['checks'].pop(key,None)
    s['blocked']={'check':first,'reason':reason,'at':time.time()}
    save(root,s)


def complete(root,s,key,verdict,summary,evidence):
    s['checks'][key]={'verdict':verdict,'summary':summary,'evidence':evidence,'at':time.time()}
    s.pop('blocked',None)
    save(root,s)
    step=3 if key in ('prepare','choose','test','create') else 4
    return dict(step=step,title=f'第 {step}/5 步 · {TITLES[step-1]}',verdict=verdict,
                summary=summary,evidence=evidence,next=next_step(s),gui_verified=False)


def previous(s,key):
    for n in CHECKS[:CHECKS.index(key)]:
        r=s['checks'].get(n,{})
        ev=r.get('evidence',{}); verdict=r.get('verdict')
        valid=type(ev) is dict and verdict in ('PASS','N/A')
        if valid:
            if n=='prepare':valid=(verdict=='N/A' and ev.get('reason')=='no-input') if s['purpose']=='no-input' else bool(ev.get('plan_sha256')) and (verdict=='N/A' and bool(ev.get('reason')) or verdict=='PASS' and ev.get('basis')==runner.BASIS and bool(ev.get('fixture_sha256')) and bool(ev.get('report_sha256')))
            elif n=='choose':valid=verdict=='PASS' and ev.get('user_confirmed') is True and bool(ev.get('choice_sha256'))
            elif n=='test':valid=(verdict=='N/A' and ev.get('reason')=='no-input') if s['purpose']=='no-input' else verdict=='PASS' and ev.get('basis')==runner.BASIS and bool(ev.get('fixture_sha256')) and bool(ev.get('report_sha256')) and ev.get('human_verified') is False
            elif n=='create':valid=verdict=='PASS' and bool(ev.get('path'))
            elif n=='pack':valid=verdict=='PASS' and bool(ev.get('package_sha256'))
        require(valid,f'缺少 {n} 的有效记录，不能执行 {key}。')


def begin(root,goal,purpose,requirements,confirmed):
    require(confirmed and goal.strip() and len(goal)<=512,'前两步须经本人确认目标和需求。')
    require((purpose=='no-input')==(requirements is None),'无输入需明确确认；脑电作品不能据空需求就绪。')
    req_path=None; req_digest=None
    if requirements:
        path=inside(root,requirements); _,req_digest=read_requirements(path);req_path=str(path.relative_to(root))
    old=None
    if (root/STATE).exists():old=load(root)
    # Deliberately begin a new verified journey if requirements/goal change;
    # no old calibration or acceptance evidence is inherited.
    if old and (old['goal'],old['purpose'],old['requirements_sha256'],old['requirements'])==(goal,purpose,req_digest,req_path):
        return {'state':'reused','next':next_step(old)}
    state=dict(schema=SCHEMA,goal=goal,purpose=purpose,requirements=req_path,requirements_sha256=req_digest,checks={})
    save(root,state)
    return {'state':'begun','next':3,'requirements_sha256':req_digest}


def next_step(s):
    if 'verify-package' in s['checks']:return 5
    if 'create' in s['checks']:return 4
    return 3


def requirements(root,s):
    if s['purpose']=='no-input':return None
    path=inside(root,s['requirements']);req,sha=read_requirements(path)
    if sha!=s['requirements_sha256']:
        invalidate(root,s,'prepare','已确认需求文档变化，重新确认第02步。')
        raise ValueError('需求已变化；请重新由本人确认第02步，不能沿用旧证据。')
    return path,req


def prepare(root,s,plan_path,fixtures=None):
    previous(s,'prepare');invalidate(root,s,'prepare','第3步重新检查')
    if s['purpose']=='no-input':return complete(root,s,'prepare','N/A','无脑电输入，无需信号预处理。',{'reason':'no-input'})
    requirements(root,s)
    require(plan_path is not None,'请说明本作品实际采用的预处理及必需输入元数据。')
    p=inside(root,plan_path); plan=json_file(p)
    require(type(plan) is dict and set(plan)=={'mode','method','reason','requiredMetadata','artifacts','adapter','delivery'} and plan['mode'] in ('passthrough','implementation') and
            type(plan['method']) is str and plan['method'].strip() and type(plan['reason']) is str and plan['reason'].strip() and
            type(plan['requiredMetadata']) is list and all(v in ('unit','reference','rawContinuity') for v in plan['requiredMetadata']) and
            len(set(plan['requiredMetadata']))==len(plan['requiredMetadata']),'预处理计划缺少方法、理由或明确元数据要求。')
    proof={'plan':str(p.relative_to(root)),'plan_sha256':asset_hash(p),
           'verify_in_wave':plan['requiredMetadata'],'hardware_verified':False}
    if plan['mode']=='passthrough':
        require(fixtures is None and plan['adapter'] is None and plan['artifacts']==[] and plan['delivery']=={},'直通输入不能伪装执行预处理。')
        return complete(root,s,'prepare','N/A','本任务明确使用原样输入，无额外预处理；输入元数据待 Wave 运行时核验。',dict(proof,reason=plan['reason']))
    require(fixtures is not None,'需预先定义本任务实际预处理的正常和异常输入及预期输出；停在第3步。')
    resources=runner.seal_artifacts(root,plan['artifacts'])
    adapter=runner.seal_adapter(root,plan['adapter'],resources)
    delivery=runner.seal_delivery(root,plan['delivery'],resources)
    challenge=dict(stage='prepare',requirements_sha256=s['requirements_sha256'],input_source='synthetic',
                   plan_sha256=proof['plan_sha256'],adapter_sha256=runner.digest(adapter),delivery_sha256=runner.digest(delivery),nonce=os.urandom(16).hex())
    report=runner.run(root,adapter,resources,str(inside(root,fixtures).relative_to(root)),challenge)
    require(asset_hash(p)==proof['plan_sha256'],'预处理方案运行时变化。')
    requirements(root,s)
    receipt=save_report(root,'prepare',report)
    return complete(root,s,'prepare','PASS','可信Skill实际调用预处理适配入口并独立核对正常/异常合成输入输出；未处理真人原始脑电。',
                    dict(proof,**receipt,delivery=delivery,real_raw_processed=False))


def choice_info(root,path,no_input=False):
    p=inside(root,path);a=json_file(p)
    require(type(a) is dict and set(a)=={'kind','name','reason','artifacts','validationScope','adapter','delivery'} and
            a['validationScope'] in ('component-only','human-required','live-raw-required') and a['kind'] in ('none','rule','model') and
            all(type(a[k]) is str and a[k].strip() for k in ('name','reason')), '模型/规则选择声明无效。')
    artifacts=runner.seal_artifacts(root,a['artifacts'])
    adapter=runner.seal_adapter(root,a['adapter'],artifacts,required=not no_input)
    if no_input:
        require(a['kind']=='none' and a['adapter'] is None and a['delivery'] is None and artifacts=={},'无输入任务不能暗中声明脑电算法或依赖。')
        delivery=None
    else:
        from app_v3 import _safe
        d=a['delivery']
        require(type(d) is dict and set(d)=={'entry','entrySource','entryMode','files','models'} and type(d['entry']) is str and d['entry'].lower().endswith(('.html','.htm')),'必须声明将实际消费选定算法的最终作品入口及功能资源对应关系。')
        _safe(d['entry']);files=runner.seal_delivery(root,d['files'],artifacts)
        require(type(d['models']) is list and all(type(m) is dict and set(m)=={'path','loader','format','license'} and
                all(type(v) is str and v for v in m.values()) and m['path'] in files and m['loader'] in files for m in d['models']),
                '交付模型/加载器必须来自本轮声明并验证的资源。')
        require(a['kind']!='model' or bool(d['models']),'选择真实模型须声明最终包模型资源和加载入口。')
        delivery={'entry':d['entry'],'files':files,'models':d['models'],'entry_proof':runner.entry_proof(root,d,files)}
    return {'choice':str(p.relative_to(root)),'choice_sha256':asset_hash(p),'kind':a['kind'],'name':a['name'],
            'reason':a['reason'],'artifacts':artifacts,'adapter':adapter,'delivery':delivery,'validation_scope':a['validationScope']}


def choose(root,s,path,confirmed):
    previous(s,'choose');invalidate(root,s,'choose','第3步重新选择')
    requirements(root,s)
    require(confirmed,'第3步需要本人知情确认模型、规则或不需要模型的选择。')
    evidence=choice_info(root,path,s['purpose']=='no-input')
    expected='none' if s['purpose'] in ('display','no-input') else s['purpose']
    require(s['purpose']=='eeg' or evidence['kind']==expected,'所选推理方式与已确认的创作目标不一致，请先明确变更目标。')
    return complete(root,s,'choose','PASS','已记录本人确认的'+evidence['name']+'；不强制下载模型。',dict(evidence,user_confirmed=True))


def choice_current(root,s):
    old=s['checks']['choose']['evidence']
    try:now=choice_info(root,old['choice'],s['purpose']=='no-input')
    except (ValueError,OSError,KeyError) as exc:
        invalidate(root,s,'choose','模型/算法声明或已确认资源无法读取。')
        raise ValueError('模型/算法资源已变化，重新确认第3步。') from exc
    if old.get('user_confirmed') is not True:
        invalidate(root,s,'choose','模型/算法缺用户确认。');raise ValueError('重新确认第3步。')
    if {k:old[k] for k in now}!=now:
        # A route-only correction is not a new model/algorithm choice. Do not
        # make a user mechanically re-confirm an unchanged algorithm; rerun component checks.
        keys=('kind','name','reason','artifacts','adapter','validation_scope')
        route_only=(all(old.get(k)==now.get(k) for k in keys) and old.get('delivery') and now.get('delivery') and
                    all(old['delivery'].get(k)==now['delivery'].get(k) for k in ('files','models')))
        if route_only:
            s['checks']['choose']['evidence']=dict(now,user_confirmed=True)
            invalidate(root,s,'test','功能入口路由更新，模型/算法选择未变；需重验组件。')
            raise ValueError('功能入口已变化，回第3步重验，不重复询问未改变的模型选择。')
        invalidate(root,s,'choose','模型/算法声明或已确认资源发生变化。')
        raise ValueError('模型/算法已变化，重新确认第3步。')
    return now


def save_report(root,step,report):
    name=f'.omni-creator-validation-{step}.json'
    path=root/name;loader.safe(path)
    raw=runner.canonical(report)
    fd,temp=tempfile.mkstemp(prefix='.creator-validation-',dir=root)
    try:
        with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)
    return {'basis':runner.BASIS,'report':name,'report_sha256':hashlib.sha256(raw).hexdigest(),
            'fixture':report['fixture'],'fixture_sha256':report['fixture_sha256'],'adapter':report['adapter'],
            'artifacts':report['artifacts'],'context_sha256':report['context_sha256'],
            'checks':[{k:v for k,v in r.items() if k!='actual_output'} for r in report['cases']]}


def check_report(root,s,step):
    proof=s['checks'][str(step)]['evidence']
    if proof.get('basis')!=runner.BASIS:return
    try:
        require(asset_hash(inside(root,proof['report']))==proof['report_sha256'],'独立输出报告已改变。')
        require(asset_hash(inside(root,proof['fixture']))==proof['fixture_sha256'],'预期/输入用例已改变。')
        runner.check_resources(root,proof['artifacts'])
        report=json_file(inside(root,proof['report']),70*1024*1024)
        own=Path(runner.__file__).resolve()
        ctx=report.get('context',{})
        require(report.get('runner_sha256')=={'python':runner.artifact(own),'js':runner.artifact(own.with_name('creator_adapter.cjs'))} and
                report.get('context_sha256')==proof['context_sha256']==runner.digest(ctx) and report.get('adapter')==proof['adapter'] and
                report.get('artifacts')==proof['artifacts'] and report.get('fixture_sha256')==proof['fixture_sha256'] and
                ctx.get('stage')==step and ctx.get('requirements_sha256')==s['requirements_sha256'] and
                ctx.get('input_source')=='synthetic' and ctx.get('plan_sha256')==s['checks']['prepare']['evidence']['plan_sha256'],
                '验证驱动、合成用例标记、需求、上下文或实际依赖与本轮输出证据不符。')
        if step=='prepare':
            require(ctx.get('adapter_sha256')==runner.digest(proof['adapter']) and ctx.get('delivery_sha256')==runner.digest(proof['delivery']),'预处理适配入口或交付绑定不一致。')
        if step=='test':
            choice={k:v for k,v in s['checks']['choose']['evidence'].items() if k!='user_confirmed'}
            require(ctx.get('choice_sha256')==choice['choice_sha256'] and ctx.get('choice_binding_sha256')==runner.digest(choice),'本轮真实算法/模型选择与验证证据不一致。')
        require([{k:v for k,v in r.items() if k!='actual_output'} for r in report['cases']]==proof['checks'] and
                all(r['output_sha256']==runner.digest({'schema':runner.OUTPUT_SCHEMA,'accepted':r['accepted'],'output':r['actual_output']}) for r in report['cases']),
                '实际输出记录与本轮摘要不一致。')
    except (OSError,ValueError,KeyError) as exc:
        invalidate(root,s,step,str(exc));raise ValueError(f'第{step}步验证资源或证据已变化，请重验。') from exc


def check_plan_current(root,s):
    p=s['checks']['prepare']['evidence']
    if 'plan' in p:
        try:require(asset_hash(inside(root,p['plan']))==p['plan_sha256'],'预处理计划发生变化。')
        except (OSError,ValueError) as exc:
            invalidate(root,s,'prepare',str(exc))
            raise ValueError('预处理计划已变化，回第3步。') from exc
    check_report(root,s,'prepare')


def test(root,s,fixtures):
    previous(s,'test');invalidate(root,s,'test','第3步重新验证')
    check_plan_current(root,s);choice=choice_current(root,s)
    if s['purpose']=='no-input':
        return complete(root,s,'test','N/A','无脑电输入，无模型/脑电反馈需校准；作品交互仍在第5步真实验收。',{'reason':'no-input','choice':choice})
    requirements(root,s)
    require(fixtures is not None,'请先提供本任务所选算法、模型或显示/断流逻辑的实际正反输入及预定期待。纯展示不跳过验证。')
    challenge=dict(stage='test',requirements_sha256=s['requirements_sha256'],input_source='synthetic',choice_sha256=choice['choice_sha256'],choice_binding_sha256=runner.digest(choice),
                   plan_sha256=s['checks']['prepare']['evidence']['plan_sha256'],nonce=os.urandom(16).hex())
    report=runner.run(root,choice['adapter'],choice['artifacts'],str(inside(root,fixtures).relative_to(root)),challenge)
    choice_current(root,s);check_plan_current(root,s);requirements(root,s)
    receipt=save_report(root,'test',report)
    return complete(root,s,'test','PASS','可信Skill实际调用本人选择的算法/模型/展示适配入口，独立核对合成输入输出与异常拒识；不代表真人或成品GUI通过。',
                    dict(receipt,choice=choice,human_verified=False,real_hardware_verified=False))


def app_args(args):
    import v3_project
    parser=argparse.ArgumentParser(prog='brain creator create',allow_abbrev=False)
    parser.add_argument('path',type=Path)
    for k in ('id','name','author'):parser.add_argument('--'+k,required=True)
    parser.add_argument('--kind');v3_project.arguments(parser)
    return parser.parse_args(args)


def create(root,s,args):
    previous(s,'create');invalidate(root,s,'create','正在核对工程');check_plan_current(root,s);choice=choice_current(root,s)
    check_report(root,s,'test')
    a=app_args(args)
    if s['purpose']!='no-input' and (a.entry or 'main.html')!=choice['delivery']['entry']:
        invalidate(root,s,'test','作品实际入口变更。')
        raise ValueError('作品实际入口须与第3步所选交付入口一致，回第3步。')
    # Ordinary single-source journey. Separate professional/multi-role/explicit
    # device-specific authoring remains in the generic platform CLI, not banned.
    require(not a.example and not a.player_inputs and not a.channels,'本次普通创作证据只覆盖已确认单源标准点位；多人、设备专用或示例须具备独立真实验证，不可冒用本任务记录。')
    out=(a.path if a.path.is_absolute() else root/a.path).resolve()
    a.path=out
    require(out!=root and root in out.parents,'作品目录须与创作状态目录分开，且在本任务目录内，不将阶段/设备状态打进作品。')
    if s['purpose']=='no-input':require(a.no_input,'本任务已确认无脑电输入。')
    else:
        _,req=requirements(root,s)
        require((a.reference or 'device')=='device','普通作品使用设备参考。')
        require(not a.no_input and a.sites is not None and a.min_hz is not None,'需显式声明作品实际点位与最低采样率。')
        actual=[x.strip().upper() for x in a.sites.split(',')]
        required={x['site'] for x in req['sites'] if x['required']};allowed={x['site'] for x in req['sites']}
        require(required.issubset(actual) and set(actual).issubset(allowed) and
                a.min_hz==req['minHz'],
                '最终点位或最低采样率与第02步确认需求不一致，不能进入第4步。')
    import v3_project
    v3_project.create(a)
    return complete(root,s,'create','PASS','已根据声明和组件检查创建作品工程；第5步真实试玩仍待验证。',{'path':str(out),'choice_sha256':choice['choice_sha256']})


def final_dependencies(s,choice):
    if s['purpose']=='no-input':return {}
    combined=dict(s['checks']['prepare']['evidence'].get('delivery',{}))
    for name,item in choice['delivery']['files'].items():
        require(name not in combined or combined[name]['sha256']==item['sha256'],'预处理与模型交付依赖相互冲突。')
        combined[name]=item
    return combined


def check_candidate_package(root,s,choice,doc,package):
    try:
        if s['purpose']=='no-input':
            require(doc.get('input') is None,'最终包与已确认无脑电输入不一致。')
            return {}
        _,req=requirements(root,s)
        inp=doc.get('input')
        require(type(inp) is dict and inp['kind']=='sites' and inp['minHz']==req['minHz'], '最终包输入声明与已验证任务不一致。')
        required={r['site'] for r in req['sites'] if r['required']}; allowed={r['site'] for r in req['sites']}
        require(required.issubset(inp['names']) and set(inp['names']).issubset(allowed) and
                inp.get('unit')=='uV' and inp.get('reference')=='device',
                '最终包更换了本任务输入点位、单位或参考。')
        require(doc['entry']==choice['delivery']['entry'],'最终包改变了第3步确认的实际入口。')
        entry_proof=choice['delivery']['entry_proof']
        if entry_proof['mode']=='exact':sig=doc['files'][doc['entry']]['sha256']
        else:
            import zipfile
            with zipfile.ZipFile(package) as z, z.open(doc['entry']) as f:sig=runner.route_fingerprint(f)
        require(sig==entry_proof['fingerprint'],'最终包功能入口/脚本路由与第3步验证时不同。')
        require(doc['models']==choice['delivery']['models'],'最终模型与加载器清单已变化。')
        dependencies=final_dependencies(s,choice)
        for name,item in dependencies.items():
            require(doc['files'].get(name,{}).get('sha256')==item['sha256'],'最终包算法/模型/预处理依赖已改变：'+name)
        declared={m[k] for m in doc['models'] for k in ('path','loader')}
        require(declared.issubset(dependencies),'最终包存在未经本轮验证的模型资源或加载器。')
        if choice['kind']=='model':require(bool(declared),'选择了模型但最终包未声明实际模型资源。')
        return {name:item['sha256'] for name,item in dependencies.items()}
    except (ValueError,KeyError,TypeError) as exc:
        invalidate(root,s,'test',str(exc))
        raise ValueError('最终作品入口/算法依赖或输入发生变化，先重验第3步（选择改变还须重新确认第3步）：'+str(exc)) from exc


def review_existing(root,s,app_path):
    """After evidence invalidation, safely resume the existing draft, not overwrite."""
    previous(s,'create');invalidate(root,s,'create','正在核对工程');check_plan_current(root,s);choice=choice_current(root,s);check_report(root,s,'test')
    app=(app_path if app_path.is_absolute() else root/app_path).resolve()
    require(root in app.parents and app.is_dir(),'请选择本次任务已有作品草稿。')
    if s['purpose']!='no-input':requirements(root,s)
    import app_v3 as codec
    with tempfile.TemporaryDirectory(dir=root,prefix='.creator-review-') as d:
        review=Path(d)/'review.omniapp';doc=codec.build(app,review)
        check_candidate_package(root,s,choice,doc,review)
    return complete(root,s,'create','PASS','原草稿已按本次真实功能依赖重新核对，可继续打包；未覆盖或重建原工程。',{'path':str(app),'choice_sha256':choice['choice_sha256']})


def pack_guided(root,s,output):
    previous(s,'pack');invalidate(root,s,'pack','等待打包');check_plan_current(root,s);choice=choice_current(root,s);check_report(root,s,'test')
    prior=s['checks']['create']['evidence']; app=Path(prior['path']).resolve()
    require(root in app.parents and app.is_dir(),'当前任务已创建的作品目录无法确认。')
    target=(output if output.is_absolute() else root/output).absolute()
    require(target.suffix=='.omniapp' and root in target.resolve().parents and app not in target.resolve().parents and not os.path.lexists(target),
            '请在本任务独立作品目录外指定新的.omniapp文件。')
    if s['purpose']!='no-input':requirements(root,s)
    import app_v3 as codec
    with tempfile.TemporaryDirectory(dir=target.parent,prefix='.creator-pack-') as d:
        staged=Path(d)/'candidate.omniapp';doc=codec.build(app,staged)
        dependencies=check_candidate_package(root,s,choice,doc,staged)
        choice_current(root,s);check_plan_current(root,s);check_report(root,s,'test')
        if s['purpose']!='no-input':requirements(root,s)
        sha=codec.sha256(staged);os.link(staged,target)
    require(codec.sha256(target)==sha,'最终包落盘后摘要变化。')
    return complete(root,s,'pack','PASS','已验本次原包、实际入口与已验证功能依赖；请在普通Wave导入此精确包，第5步仍待真实交互验收。',
                    dict(prior,package=str(target.relative_to(root)),package_sha256=sha,entry=doc['entry'],functional_dependencies=dependencies))


def verify_guided_package(root,s,package):
    previous(s,'verify-package');invalidate(root,s,'verify-package','等待验包');check_plan_current(root,s);choice=choice_current(root,s);check_report(root,s,'test')
    prior=s['checks']['pack']['evidence'];path=inside(root,package)
    import app_v3 as codec
    doc=codec.verify(path);deps=check_candidate_package(root,s,choice,doc,path);sha=codec.sha256(path)
    require(prior.get('package_sha256')==sha and prior.get('functional_dependencies')==deps,'不是本任务最后验收的原包；请先用creator pack重新打包（仅素材变化无需重跑算法）。')
    complete(root,s,'verify-package','PASS','已验包，待导入 Wave。',{'package_sha256':sha})
    return {'input':doc.get('input'),'validation_scope':choice['validation_scope'],
            'human_verified':False,'next':5,'title':'第 5/5 步 · 导入 Wave 试玩','hardware_verified':False,'ready_for_wave_import':True,'package_sha256':sha,'entry':doc['entry'],'functional_dependencies':deps,'gui_verified':False}


def main(argv):
    p=argparse.ArgumentParser(prog='brain creator',allow_abbrev=False)
    sub=p.add_subparsers(dest='action',required=True)
    for action in ('begin','status','prepare','choose','test','create','review-app','pack','verify-package'):
        q=sub.add_parser(action,allow_abbrev=False);q.add_argument('--project',type=Path,required=True)
        if action=='begin':
            q.add_argument('--goal',required=True);q.add_argument('--purpose',choices=('eeg','display','rule','model','no-input'),required=True)
            q.add_argument('--requirements',type=Path);q.add_argument('--confirmed',action='store_true')
        if action=='prepare':
            q.add_argument('--plan',type=Path);q.add_argument('--fixtures',type=Path)
        if action=='choose':q.add_argument('--choice',type=Path,required=True);q.add_argument('--confirmed',action='store_true')
        if action=='test':q.add_argument('--fixtures',type=Path)
        if action=='create':q.add_argument('args',nargs=argparse.REMAINDER)
        if action=='review-app':q.add_argument('--app',type=Path,required=True)
        if action=='pack':q.add_argument('--out',type=Path,required=True)
        if action=='verify-package':q.add_argument('--package',type=Path,required=True)
    a=p.parse_args(argv)
    try:
        root=workspace(a.project)
        if a.action=='begin':report=begin(root,a.goal,a.purpose,a.requirements,a.confirmed)
        else:
            s=load(root)
            if a.action=='status':report={'next':next_step(s),'checks':s['checks'],'blocked':s.get('blocked'),'historical':True,'device_check_in_wave':s['purpose']!='no-input'}
            elif a.action=='create':report=create(root,s,a.args[1:] if a.args[:1]==['--'] else a.args)
            elif a.action=='review-app':report=review_existing(root,s,a.app)
            elif a.action=='pack':report=pack_guided(root,s,a.out)
            elif a.action=='verify-package':report=verify_guided_package(root,s,a.package)
            else:report={'prepare':lambda:prepare(root,s,a.plan,a.fixtures),
                         'choose':lambda:choose(root,s,a.choice,a.confirmed),'test':lambda:test(root,s,a.fixtures)}[a.action]()
        print(json.dumps(report,ensure_ascii=False,allow_nan=False))
    except (ValueError,OSError,RuntimeError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        # Preserve any earlier-stage invalidation, but keep the precise current
        # blockage if the attempted step itself failed. No false completion.
        if a.action in CHECKS and 's' in locals() and 'root' in locals():
            key=s.get('blocked',{}).get('check',a.action)
            if key not in s['checks']:
                s['blocked']={'check':key,'reason':str(exc),'at':time.time()}
                save(root,s)
        p.exit(2,str(exc)+'\n')
