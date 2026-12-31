"""Trusted Skill driver: actual adapter output, independent fixture assertions.

This is a local authored component test, not a sandbox or scientific/GUI proof.
Expected answers stay in the runner; only per-case actual input enters child.
"""
import argparse
import asyncio
import contextlib
import codecs
from html.parser import HTMLParser
import hashlib
import importlib.util
import inspect
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
import app_v3 as codec
import runtime_loader as loader
from runtime_probe import _unique

BASIS='synthetic-independent-runner'
FIXTURE_SCHEMA='omni.creator-fixtures/2'
OUTPUT_SCHEMA='omni.creator-adapter-output/1'
MAX_FIXTURE=8*1024*1024
MAX_OUTPUT=1024*1024


def require(ok,msg):
    if not ok:raise ValueError(msg)


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')


def digest(value):return hashlib.sha256(canonical(value)).hexdigest()


def no_nonfinite(value):raise ValueError('声明或输出含非有限数值。')


def parse(raw):
    return json.loads(raw,object_pairs_hook=_unique,parse_constant=no_nonfinite)


def artifact(path):
    loader.safe(path)
    return codec.sha256(path)


def local(root,name):
    require(type(name) is str and name and not Path(name).is_absolute(),'验证资源应为本任务内的相对路径。')
    codec._safe(name)
    p=root/name
    require(p.is_file() and not p.is_symlink() and p.resolve()==p and root in p.parents,'验证资源不存在、包含链接或越出任务目录。')
    return p


def seal_artifacts(root,names):
    require(type(names) is list and all(type(v) is str for v in names) and len(set(names))==len(names),'验证资源清单无效。')
    codec._paths(names)
    return {name:artifact(local(root,name)) for name in names}


def seal_adapter(root,spec,artifacts,required=True):
    if not required and spec is None:return None
    require(type(spec) is dict and set(spec)=={'path','function'} and type(spec['path']) is str and
            spec['path'] in artifacts and type(spec['function']) is str and
            re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,127}',spec['function']), '必须声明已选资源内的实际算法/预处理适配入口及函数名。')
    path=local(root,spec['path'])
    require(path.suffix.lower() in ('.py','.js','.cjs','.mjs'),'使用实际Python/JS薄适配器调用任意获准的本地实现；不自动下载工具。')
    return dict(spec,sha256=artifacts[spec['path']])


def seal_delivery(root,files,artifacts,required=True):
    require(type(files) is dict and all(type(k) is str and type(v) is str for k,v in files.items()),'作品算法依赖映射必须为路径对象。')
    codec._paths(list(files))
    require(not required or files,'必须将实际已选、已验证的功能算法/模型资源与最终作品路径对应。')
    return {k:{'source':v,'sha256':artifacts[v]} for k,v in files.items() if check_delivery(v,artifacts)}


def check_delivery(source,artifacts):
    require(source in artifacts,'最终作品相关依赖必须是本次已确认和验证的实际资源。')
    return True


def pointer(value,path):
    if path=='':return value
    require(type(path) is str and path.startswith('/'),'断言路径需为JSON Pointer。')
    for raw in path[1:].split('/'):
        require(re.search(r'~(?![01])',raw) is None,'无效JSON Pointer转义。')
        part=raw.replace('~1','/').replace('~0','~')
        if type(value) is dict:
            require(part in value,'实际输出缺少预期字段 '+path);value=value[part]
        elif type(value) is list:
            require(re.fullmatch(r'0|[1-9][0-9]*',part) and len(part)<=10 and int(part)<len(value),'实际输出缺少预期数组元素 '+path);value=value[int(part)]
        else:raise ValueError('实际输出无法访问预期路径 '+path)
    return value


def finite(x):
    try:return type(x) in (int,float) and math.isfinite(x)
    except OverflowError:return False


def assertion(output,rule):
    require(type(rule) is dict and type(rule.get('path')) is str,'无效独立断言。')
    op=rule.get('op'); path=rule['path']
    # Never accept a report's verdict flags as evidence of algorithm output.
    require(all(seg.lower() not in ('passed','pass','success','verdict','checks','challenge') for seg in path.split('/')),
            '断言必须验证实际算法输出，而非作者自报测试结果。')
    value=pointer(output,path)
    if op=='eq':
        require(set(rule)=={'path','op','value'},'等值断言字段无效。')
        ok=canonical(value)==canonical(rule['value'])
    elif op=='approx':
        require(set(rule)=={'path','op','value','absTolerance'} and finite(rule['value']) and finite(rule['absTolerance']) and rule['absTolerance']>=0,'近似断言无效。')
        ok=finite(value) and abs(value-rule['value'])<=rule['absTolerance']
    elif op=='range':
        require(set(rule)=={'path','op','minimum','maximum'} and finite(rule['minimum']) and finite(rule['maximum']) and rule['minimum']<=rule['maximum'],'范围断言无效。')
        ok=finite(value) and rule['minimum']<=value<=rule['maximum']
    else:raise ValueError('未知独立断言类型。')
    require(ok,'实际适配器输出与事先确认的断言不符：'+path+' '+str(op))


def read_fixtures(root,path):
    p=local(root,path);raw=loader._binding_bytes(p,MAX_FIXTURE); doc=parse(raw)
    require(type(doc) is dict and set(doc)=={'schema','cases'} and doc['schema']==FIXTURE_SCHEMA and
            type(doc['cases']) is list and 2<=len(doc['cases'])<=64,'需本次任务预先定义的独立合成正反输入与输出期待。')
    names=set(); inputs=set(); kinds=set()
    for c in doc['cases']:
        require(type(c) is dict and set(c)=={'name','kind','input','expect'} and type(c['name']) is str and
                c['name'].strip() and len(c['name'])<=128 and c['name'] not in names and c['kind'] in ('positive','negative') and
                type(c['expect']) is list and len(c['expect'])<=128,'无效或重复的验证用例。')
        key=digest(c['input']);require(key not in inputs,'正反用例必须有不同的实际输入。')
        require((bool(c['expect']) if c['kind']=='positive' else c['expect']==[]),'正例必须断言真实输出；负例由可信runner独立要求拒识和空反馈。')
        # Structural check; the actual predicate is evaluated only on actual output.
        for rule in c['expect']:
            require(type(rule) is dict and set(rule) in ({'path','op','value'},{'path','op','value','absTolerance'},{'path','op','minimum','maximum'}) and
                    rule.get('op') in ('eq','approx','range') and type(rule.get('path')) is str,'独立输出断言格式无效。')
        names.add(c['name']); inputs.add(key); kinds.add(c['kind'])
    require(kinds=={'positive','negative'},'至少一个正常输入和一个应安全拒识的异常输入。')
    return doc,hashlib.sha256(raw).hexdigest()


def check_resources(root,artifacts):
    require(all(artifact(local(root,k))==v for k,v in artifacts.items()),'已选择的算法、权重或适配资源发生变化。')


def validation_node():
    # The Mac launcher deliberately clears PATH. Follow only the active host
    # pointer, never search caches, pick a version by date or alter PATH.
    if sys.platform == 'darwin':
        home = Path.home()
        versions = home / '.workbuddy/binaries/node/platforms/darwin-arm64/versions'
        marker = versions / 'current'
        for path in (*reversed(versions.relative_to(home).parents), versions.relative_to(home)):
            loader.safe(home / path)
        loader.safe(marker)
        if marker.exists():
            require(marker.is_file() and marker.stat().st_size <= 128, '宿主 Node 版本记录异常。')
            version = marker.read_text(encoding='ascii').strip()
            require(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._+-]*',version), '宿主 Node 版本记录无效。')
            folder = versions / version
            node = folder / 'bin/node'
            for path in (folder, folder / 'bin', node):
                loader.safe(path)
            require(node.is_file() and os.access(node, os.X_OK), '宿主当前 Node 不可用，请检查宿主组件。')
            return str(node)
    node = shutil.which('node')
    require(node and os.path.isabs(node), '宿主未提供可用的 Node，请检查宿主环境后重试本步，无需另装 Node。')
    return node


def invoke(staging,adapter,input_value):
    """Invoke actual exported function; do not hand expected outputs to author code."""
    entry=local(staging,adapter['path']); here=Path(__file__).resolve()
    if entry.suffix.lower()=='.py':cmd=[sys.executable,'-IB',str(here),'--invoke-python',str(entry),adapter['function']]
    else:
        node=validation_node()
        cmd=[node,str(here.with_name('creator_adapter.cjs')),str(entry),adapter['function']]
    env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','LC_ALL','SYSTEMROOT','WINDIR','TMPDIR','TMP','TEMP')}
    env['PYTHONDONTWRITEBYTECODE']='1'
    # Locally authored/approved code only. This is not an OS sandbox. No raw
    # data or credentials sent; expected answers and fixture file absent in cwd.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc=subprocess.run(cmd,input=canonical(input_value),cwd=staging,env=env,stdout=out,stderr=err,timeout=60,check=False)
        length=out.seek(0,os.SEEK_END);require(proc.returncode==0 and 0<length<=MAX_OUTPUT,'实际算法执行失败、退出异常或输出超限。')
        out.seek(0); raw=out.read(MAX_OUTPUT+1)
    answer=parse(raw);canonical(answer)
    require(type(answer) is dict and set(answer)=={'schema','accepted','output'} and answer['schema']==OUTPUT_SCHEMA and
            type(answer['accepted']) is bool and (answer['output'] is not None if answer['accepted'] else answer['output'] is None),
            '实际适配器必须返回可验证的数据输出或明确空反馈拒识，不能返回自报passed。')
    if type(answer['output']) is dict:
        require(not any(k in answer['output'] for k in ('checks','challenge','passed','verdict')),
                '实际输出不能包含自报测试通过的回执字段。')
    return answer


def run(root,adapter,artifacts,fixture_name,context):
    require(adapter and adapter['path'] in artifacts and artifacts[adapter['path']]==adapter['sha256'],'未绑定选择后的真实适配入口。')
    require(fixture_name not in artifacts,'预期答案文档不得交给算法适配器。')
    fixtures,fixture_sha=read_fixtures(root,fixture_name)
    check_resources(root,artifacts)
    own=Path(__file__).resolve(); runner_hashes={'python':artifact(own),'js':artifact(own.with_name('creator_adapter.cjs'))}
    results=[]
    with tempfile.TemporaryDirectory(prefix='omni-creator-check-') as d:
        stage=Path(d).resolve()
        for name,h in artifacts.items():
            src=local(root,name); dest=stage/name;dest.parent.mkdir(parents=True,exist_ok=True)
            with codec._open(src) as inp,dest.open('xb') as out:shutil.copyfileobj(inp,out)
            require(artifact(dest)==h,'复制到验证区期间算法资源发生变化。')
        for case in fixtures['cases']:
            check_resources(stage,artifacts)
            answer=invoke(stage,adapter,case['input'])
            if case['kind']=='positive':
                require(answer['accepted'] is True,'正常输入被实际适配器拒绝：'+case['name'])
                for rule in case['expect']:assertion(answer['output'],rule)
            else:
                require(answer['accepted'] is False and answer['output'] is None,'异常输入未被真实适配器安全拒识：'+case['name'])
            check_resources(stage,artifacts)
            results.append({'name':case['name'],'kind':case['kind'],'input_sha256':digest(case['input']),
                            'expect_sha256':digest(case['expect']),'output_sha256':digest(answer),
                            'assertions':len(case['expect']),'accepted':answer['accepted'],
                            'actual_output':answer['output']})
    check_resources(root,artifacts)
    require(read_fixtures(root,fixture_name)==(fixtures,fixture_sha),'预先确定的用例或期待在运行期间发生变化。')
    require(runner_hashes=={'python':artifact(own),'js':artifact(own.with_name('creator_adapter.cjs'))},'可信验证驱动在运行期间变化。')
    return {'basis':BASIS,'context':context,'context_sha256':digest(context),'fixture':fixture_name,'fixture_sha256':fixture_sha,
            'adapter':adapter,'artifacts':artifacts,'runner_sha256':runner_hashes,'cases':results}


class EntryRoute(HTMLParser):
    """Conservative executable HTML route fingerprint, not a semantic JS proof."""
    def __init__(self):super().__init__(convert_charrefs=False);self.hash=hashlib.sha256();self.script=False
    def mark(self,*values):
        raw=canonical(values);self.hash.update(len(raw).to_bytes(8,'big'));self.hash.update(raw)
    def handle_starttag(self,tag,attrs):
        tag=tag.lower();attrs=[(k.lower(),v) for k,v in attrs]
        if tag in ('script','base','iframe','object','embed') or tag=='link' and any(k=='rel' and v in ('modulepreload','preload') for k,v in attrs):
            self.mark('entry',tag,attrs)
        dynamic=[(k,v) for k,v in attrs if k.startswith(('on','data-')) or k=='srcdoc' or type(v) is str and v.lstrip().lower().startswith('javascript:')]
        if dynamic:self.mark('dynamic',tag,dynamic)
        if tag=='script':self.script=True
    def handle_startendtag(self,tag,attrs):self.handle_starttag(tag,attrs);self.handle_endtag(tag)
    def handle_endtag(self,tag):
        if tag.lower()=='script':self.mark('end','script');self.script=False
    def handle_data(self,data):
        if self.script:self.mark('code',data)
    def handle_entityref(self,name):
        if self.script:self.mark('entity',name)
    def handle_charref(self,name):
        if self.script:self.mark('char',name)
    def handle_comment(self,data):
        if self.script:self.mark('comment',data)


def route_fingerprint(stream):
    parser=EntryRoute();decoder=codecs.getincrementaldecoder('utf8')('strict')
    try:
        for block in iter(lambda:stream.read(65536),b''):parser.feed(decoder.decode(block))
        parser.feed(decoder.decode(b'',final=True));parser.close()
    except UnicodeError as exc:raise ValueError('此HTML入口不是可核实的UTF-8路由；用完整功能入口资源精确模式核验。') from exc
    return parser.hash.hexdigest()


def entry_proof(root,delivery,files):
    source=delivery['entrySource']; mode=delivery['entryMode']; path=local(root,source)
    require(mode in ('route','exact'),'必须明确最终HTML入口是独立功能路由或经验证的完整功能资源。')
    if mode=='exact':
        require(delivery['entry'] in files and files[delivery['entry']]['source']==source,
                '完整功能入口必须列在已确认并验证的交付资源中。')
        sig=artifact(path)
    else:
        with codec._open(path) as f:sig=route_fingerprint(f)
    return {'mode':mode,'source':source,'fingerprint':sig}


def python_worker(path,func):
    # The parent invokes this fixed, trusted wrapper. The actual chosen
    # implementation receives only the case input, never test verdicts.
    data=parse(sys.stdin.buffer.read(MAX_FIXTURE+1))
    sys.path.insert(0,str(path.parent));sys.path.insert(0,str(Path.cwd()))
    spec=importlib.util.spec_from_file_location('omni_author_adapter',path)
    require(spec is not None and spec.loader is not None,'无实际Python适配模块。')
    module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module
    with contextlib.redirect_stdout(sys.stderr):
        spec.loader.exec_module(module)
        fn=getattr(module,func,None);require(callable(fn),'适配器未导出所声明函数。')
        output=fn(data)
        if inspect.isawaitable(output):output=asyncio.run(output)
    sys.stdout.buffer.write(canonical(output))


if __name__=='__main__':
    require(len(sys.argv)==4 and sys.argv[1]=='--invoke-python','仅供可信Skill验证驱动调用。')
    python_worker(Path(sys.argv[2]),sys.argv[3])
