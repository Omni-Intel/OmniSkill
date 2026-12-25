import argparse, json, shutil, subprocess, sys, time, webbrowser
from pathlib import Path
from signal_io import DEVICES,PRESETS,sim,read,save,capture,check,process,features
from models import BUILTIN,catalog,download,write,compare,train

ROOT=Path(__file__).resolve().parent
CLOUD='https://api.quanyu.example/v1/'
GUIDE="""采集建议
先取得参与者明确授权并约定删除与使用范围。使用匿名编号区分参与者和场次。
固定设备、参考方式、采样率和电极位置，检查接触质量，记录静息基线。
随机交替安排任务，每段记录起止标记和自评，保留不确定、运动和伪迹标记。
CSV 列为 time,CH1,CH2,...,label,marker。时间用秒，信号用 μV。
每个两秒窗口的 label 要一致，每类至少两窗。请按人或场次划分训练和测试集。
本地训练为频带特征最近质心分类。云端微调为模拟任务，下载的是本地分类器。
"""
def ask(title,default):
    return input(f'{title} [{default}] › ').strip() or default

def choose(title,options):
    print('\n'+title)
    keys=list(options)
    for i,k in enumerate(keys): print(f'  {i+1}  {k}   {options[k]}')
    while True:
        a=ask('输入编号或名称',keys[0])
        if a in keys:return a
        if a.isdigit() and 0<int(a)<=len(keys):return keys[int(a)-1]

def mock(out,action,**kw):
    payload=dict(simulated=True,url=CLOUD+action,status='模拟成功，未上传',**kw)
    write(out/(action+'.json'),payload)
    print('  [模拟] '+payload['url']+' · 未上传')

def render(template,path,data):
    html=Path(template).read_text()
    check('/*SESSION*/null' in html,'应用模板缺少 /*SESSION*/null 数据入口')
    payload=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<','\\u003c')
    path.write_text(html.replace('/*SESSION*/null',payload))

def acquire(a):
    if a.file:
        check(not a.live,'回放与真机采集不能同时指定')
        return read(a.file,a.rate)
    check(2<=a.seconds<=600,'单次采集时长 2–600 秒')
    if a.live:
        check(a.device!='omni-demo','请选择真实板卡或 sdk')
        return capture(a.device,a.seconds,a.port)
    check(a.device in DEVICES,'SDK 或 BrainFlow 需要 --live')
    return sim(a.device,a.seconds,a.seed)

def open_page(path):
    print('  '+str(path.resolve()))
    if sys.platform=='darwin':subprocess.run(['open',str(path)])
    else:webbrowser.open(path.resolve().as_uri())

def config_source(a):
    src=choose('01 / 选择信号来源',{'mock':'模拟设备','file':'回放 CSV / OpenBCI TXT','sdk':'全域 SDK','board':'BrainFlow 真机','gui':'OpenBCI 官方 GUI 收发'})
    if src=='gui':
        mode=choose('选择方向',{'send':'将模拟数据送入官方 GUI，同步保存','receive':'从官方 GUI 接收已连接设备的信号'})
        a.device=choose('板型',{k:str(DEVICES[k]) for k in ('cyton','ganglion','daisy')})
        a.seconds=int(ask('连接与录制秒数',60))
        check(2<=a.seconds<=600,'录制需要 2–600 秒')
        a.file='gui-'+str(time.time_ns())+'.csv'
        subprocess.run([str(ROOT/'brain'),'gui',mode,'--device',a.device,'--seconds',str(a.seconds),'--out',a.file],check=True)
        a.gui_source='模拟 / GUI 发送端' if mode=='send' else 'GUI 接收'
        return
    if src=='file':
        a.file=input('文件路径 › ').strip()
        a.rate=int(ask('采样率 Hz，0 为自动',0)) or None
        return
    a.live=src in ('sdk','board')
    if src=='sdk':a.device='sdk'
    else:
        choices={k:f'{n} 通道 · {hz} Hz' for k,(n,hz) in DEVICES.items() if not a.live or k!='omni-demo'}
        a.device=choose('设备',choices)
    if a.live:a.port=ask('设备地址或串口','')
    a.seconds=int(ask('采集秒数',12))

def pipeline(a,guided=False):
    if guided:
        print('\n∿　全域 CLI   /   逐步创建脑电应用　·　回车使用默认选项')
        a.title=ask('应用名称',a.title)
        config_source(a)
    check(2<=a.seconds<=600,'模拟时长应为 2–600 秒')
    raw=acquire(a)
    if hasattr(a,'gui_source'):raw['source']=a.gui_source
    out=Path(a.out or time.strftime('runs/%Y%m%d-%H%M%S')+'-'+str(time.time_ns()%100000)).resolve()
    out.mkdir(parents=True,exist_ok=False)
    print('项目目录',out,flush=True)
    save(raw,out/'raw.csv')
    print(f"  {raw['source']} · {raw['name']} · {len(raw['channels'])} 通道 · {raw['hz']} Hz · {len(raw['t'])} 点 · 估计缺样 {raw['gaps']}")
    if guided:
        preview=features(raw)
        make_pages(out,a,raw,raw,preview,[],['待选择']*len(preview),'未选择','raw','本地')
        save(raw,out/'processed.csv')
        open_page(out/'index.html')
        a.preset=choose('02 / 选择预处理方案',{k:PRESETS[k] for k in ['basic','clean','us','raw']})
        a.cloud=choose('执行位置',{'local':'本机','cloud':'模拟云端，数据留在本机'})=='cloud'
    if a.cloud:mock(out,'preprocess',preset=a.preset)
    s=process(raw,a.preset)
    save(s,out/'processed.csv')
    blocks=features(s)
    write(out/'features.json',blocks)
    (out/'采集指南.txt').write_text(GUIDE)
    if guided:
        print('\n03 / 应用开发　可用自己的 HTML 模板，或在流程结束后运行 brain ai 交给编程助手。')
        a.template=ask('模板路径，回车使用音乐示例','') or None
        print('\n04 / 批量测试',BUILTIN)
        print('可另开终端运行 ./brain models --search EEG 和 ./brain download，外部权重需适配。')
        a.models=ask('用逗号分隔模型名、分类器路径或 py:适配器.py',a.models)
        a.matrix=ask('同时模拟其他设备？ y/n','y')=='y'
    names=list(dict.fromkeys(n.strip() for n in a.models.split(',') if n.strip()))
    check(names,'至少选择一个模型')
    signals={s['source']+' / '+s['name']:s}
    if a.matrix:
        for key in DEVICES:
            if raw['source']=='模拟' and key==raw['name']:continue
            signals['模拟 / '+key]=process(sim(key,a.seconds,a.seed),a.preset)
    for f in a.batch:signals['回放 / '+str(Path(f).resolve())]=process(read(f,a.rate),a.preset)
    sets={k:blocks if v is s else features(v) for k,v in signals.items()}
    if 'cloud' in names:mock(out,'predict',model='cloud')
    def evaluate():
        rows=compare(sets,names,a.preset,out,signals)
        if a.test:run_test(a.test,sets,rows,out)
        for r in rows:
            print(' ',r['device'],r['model'],r['reason'] or str(r['score'])+'%',r['n'],'窗')
        return rows
    results=evaluate()
    if guided and ask('05 / 想用独立标注数据训练专属模型？ y/n','n')=='y':
        print(GUIDE)
        path=input('训练 CSV，留空跳过 › ').strip()
        if path:
            trained=features(process(read(path),a.preset))
            model=out/'personal.json'
            train(trained,model,a.preset)
            mock(out,'finetune',download=model.name)
            names.insert(0,str(model))
            results=evaluate()
    selected=choose('06 / 选择应用使用的模型',{n:BUILTIN.get(n,'个人模型') for n in names}) if guided else names[0]
    chosen=next(r for r in results if r['model']==selected)
    pred=chosen['outputs']
    make_pages(out,a,raw,s,blocks,results,pred,selected,a.preset,'云端模拟' if a.cloud else '本地')
    write(out/'project.json',dict(title=a.title,source=s['source'],device=s['name'],hz=s['hz'],preset=a.preset,model=selected,
                                   model_sha256=chosen.get('model_sha256'),preview_required=hasattr(a,'simulation')))
    if a.test:
        from release_check import receipt
        write(out/'tested.json',receipt(out,a.test))
    if guided:a.deploy=choose('部署方式',{'local':'本地离线应用','cloud':'云端模型与应用模拟部署'})
    if a.deploy and a.deploy!='none':deploy(out,a.deploy)
    print('工作台',out/'index.html','\n应用',out/'app.html')
    if guided or a.open:open_page(out/'index.html')
    return out

def run_test(script,sets,rows,out):
    # A user-selected application receives all cases as JSON on standard input.
    cases=[]
    for r in rows:
        for w,pred in zip(sets[r['device']],r['outputs']):
            cases.append(dict(device=r['device'],model=r['model'],t=w['t'],bands=w['bands'],prediction=pred))
    proc=subprocess.run([sys.executable,script],input=json.dumps(cases),capture_output=True,text=True,timeout=60)
    check(proc.returncode==0,proc.stderr or '应用测试异常')
    report=json.loads(proc.stdout)
    check(isinstance(report,list) and len(report)==len(cases) and all(isinstance(x,dict) and type(x.get('ok'))==bool for x in report),'应用须逐条返回包含 ok 布尔值的对象')
    write(out/'app-tests.json',[dict(case=c,result=r) for c,r in zip(cases,report)])
    passed=sum(r['ok'] for r in report)
    print(f'应用测试通过 {passed}/{len(report)}')
    check(passed==len(report),'应用测试失败，已停止部署。请检查 app-tests.json')

def make_pages(out,a,raw,s,blocks,results,pred,selected,preset,where):
    rounded=lambda xs:[[round(x,5) for x in ch] for ch in xs]
    app=dict(title=a.title,source=s['source'],name=s['name'],blocks=blocks,model=selected,pred=pred)
    if hasattr(a,'simulation'):
        app['simulation']=a.simulation
    if a.template and '/*COMPARE*/' in Path(a.template).read_text():
        app['comparisons']=[dict(device=Path(r['device']).name,model=Path(r['model']).name,
                                 outputs=r['outputs'],score=r['score'],reason=r['reason']) for r in results]
    write(out/'app-data.json',app)
    render(a.template or ROOT/'app.html',out/'app.html',app)
    session=dict(s,data=rounded(s['data']))
    render(ROOT/'studio.html',out/'index.html',dict(app,session=session,raw=rounded(raw['data']),
        results=results,plan=PRESETS[preset],where=where))

def deploy(out,target,preview_confirmed=False):
    cfg=json.loads((out/'project.json').read_text())
    if cfg.get('preview_required'):
        from starter import describe
        describe(json.loads((out/'app-data.json').read_text())['simulation'])
        check(preview_confirmed,'请先试用，收到反馈后用 release 和 --preview-confirmed 发布')
    if target=='cloud':mock(out,'deploy',application='app.html',model=cfg['model'],
                            model_sha256=cfg.get('model_sha256'),uploaded=False)
    else:
        dest=out/'dist'
        dest.mkdir(exist_ok=True)
        # Publish only the application, never the raw session.
        html=(out/'app.html').read_text().replace('<a href="index.html">返回工作台</a>','')
        (dest/'index.html').write_text(html)
        print('离线发布包',dest/'index.html')

def ai(a):
    path=Path(a.out)
    check(path.is_dir(),'请指定项目目录')
    target=path/'frontend'
    target.mkdir(exist_ok=True)
    if not (target/'app.html').exists():shutil.copy(ROOT/'app.html',target/'app.html')
    prompt='仅编辑当前目录 app.html，保留 /*SESSION*/null 注入点和 D 的字段约定。D.blocks 每项有 t、bands（δ θ α β γ 占比）、spectrum、label，D.pred 为预测标签。使用原生离线 HTML，不加载第三方服务。标明数据来源，不把功率等同情绪。需求：'+a.prompt
    (target/'TASK.md').write_text(prompt)
    print(target/'TASK.md','\n生成后请审核，再用 ./brain build 项目目录 打包。')
    if a.execute:
        exe=shutil.which('codex') or '/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex'
        subprocess.run([exe,'exec','--skip-git-repo-check','--sandbox','workspace-write',prompt],cwd=target,check=True)

def parser():
    p=argparse.ArgumentParser(prog='brain',description='全域 CLI · 直接运行进入向导')
    sub=p.add_subparsers(dest='cmd')
    sub.add_parser('lab',help='个人实验、事件订阅和本地持续学习')
    sub.add_parser('agent',help='个人助手 · 本地 MCP 配置、服务与行为演示')
    import label_session
    label_session.configure(sub.add_parser('label',help='本地看图标注 · 无设备也可使用'))
    q=sub.add_parser('chat',help='本地规则对话体验 · 脑电音乐')
    q.add_argument('prompt',nargs='?')
    import starter
    starter.configure(sub.add_parser('starter',help='制作可切换场景的模拟预览'))
    q=sub.add_parser('run',help='采集、预处理、批测和生成应用')
    q.add_argument('--out');q.add_argument('--title',default='我的脑电实验')
    q.add_argument('--file');q.add_argument('--rate',type=int)
    q.add_argument('--device',choices=[*DEVICES,'sdk','synthetic'],default='cyton')
    q.add_argument('--live',action='store_true');q.add_argument('--port',default='')
    q.add_argument('--seconds',type=int,default=12);q.add_argument('--seed',type=int,default=7)
    q.add_argument('--preset',choices=PRESETS,default='basic')
    q.add_argument('--models',default='ratio,strict,cloud');q.add_argument('--batch',nargs='*',default=[])
    q.add_argument('--test',help='用户应用的 Python 批测脚本');q.add_argument('--template');q.add_argument('--deploy',choices=['cloud','local','none'],default='local')
    for k in ['cloud','open','matrix']:q.add_argument('--'+k,action='store_true')
    q=sub.add_parser('train',help='训练本地分类器或模拟云端微调')
    q.add_argument('file');q.add_argument('--out',required=True);q.add_argument('--preset',choices=PRESETS,default='basic');q.add_argument('--cloud',action='store_true')
    q=sub.add_parser('monitor',help='终端实时监测、录制、可选 UDP 转发')
    q.add_argument('--device',choices=[*DEVICES,'sdk','synthetic'],default='cyton')
    q.add_argument('--live',action='store_true');q.add_argument('--port',default='')
    q.add_argument('--seconds',type=int,default=12);q.add_argument('--udp',type=int)
    q.add_argument('--out',default='record-'+time.strftime('%Y%m%d-%H%M%S')+'.csv')
    import openbci_bridge,environment
    environment.configure(sub)
    import cloud_mock
    cloud_mock.configure(sub)
    q=sub.add_parser('devices',help='发现全域 ESP32 设备')
    q.add_argument('--transport',choices=['serial','ble'],default='serial')
    q.add_argument('--eight-only',action='store_true',help='仅列出蓝牙全域八导候选，不连接')
    q.add_argument('--target',help='仅核对已确认的八导 BLE 端点')
    openbci_bridge.configure(sub)
    q=sub.add_parser('omni-gui',help='全域 OmniBCI 工作站，检查或打开，不自动采集')
    q.add_argument('action',choices=['status','open','install-confirmed','download-confirmed'] if sys.platform=='win32' else ['status','open','link'],nargs='?',default='status')
    q=sub.add_parser('openbci',help='启动本机安装的 OpenBCI GUI，使用原生硬件控件')
    q.add_argument('--app',default='OpenBCI_GUI')
    sub.add_parser('guide' ,help='采集与标注说明')
    q=sub.add_parser('models',help='模型列表与在线检索');q.add_argument('--search')
    q=sub.add_parser('download',help='下载外部权重')
    q.add_argument('repo');q.add_argument('file');q.add_argument('--sha256');q.add_argument('--out',default='weights')
    q=sub.add_parser('ai',help='生成 AI 开发任务或调用 Codex')
    q.add_argument('out');q.add_argument('prompt');q.add_argument('--execute',action='store_true')
    q=sub.add_parser('release',help='校验批测与制品后发布本地应用')
    q.add_argument('out',type=Path)
    q.add_argument('--preview-confirmed',action='store_true')
    for k in ['deploy','preview','build']:
        q=sub.add_parser(k,help={'deploy':'部署应用','preview':'打开工作台','build':'打包自定义页面'}[k]);q.add_argument('out',type=Path)
        if k=='deploy':q.add_argument('--target',choices=['local','cloud'],default='local')
    return p

def main():
    p=parser()
    guided=len(sys.argv)==1
    a=p.parse_args(['run'] if guided else None)
    try:
        if a.cmd=='run':pipeline(a,guided)
        elif a.cmd=='starter':
            import starter
            starter.preview(a,sys.modules[__name__])
        elif a.cmd=='label':
            import label_session
            label_session.serve(a)
        elif a.cmd=='cloud':
            import cloud_mock
            cloud_mock.run(a)
        elif a.cmd=='omni-gui':
            if sys.platform=='win32':
                import windows_gui
                windows_gui.run(a.action)
            else:
                import omni_gui
                if a.action=='link':omni_gui.link()
                else:omni_gui.run(a.action)
        elif a.cmd=='devices':
            from omni_device import discover
            discover(a.transport,a.eight_only,a.target)
        elif a.cmd=='env':
            import environment
            environment.run(a)
        elif a.cmd=='chat':
            from dialogue import run
            run(a.prompt)
        elif a.cmd=='gui':
            import openbci_bridge
            openbci_bridge.run(a)
        elif a.cmd=='monitor':
            from monitor import monitor
            monitor(a)
        elif a.cmd=='openbci':
            check(subprocess.run(['open','-a',a.app]).returncode==0,'请先安装 OpenBCI GUI，或用 --app 指定 .app 路径')
            print('完成后执行 ./brain run --file 录制文件.txt --open')
        elif a.cmd=='guide':print(GUIDE)
        elif a.cmd=='models':
            for k,v in BUILTIN.items():print(k,v)
            if a.search:catalog(a.search)
        elif a.cmd=='download':download(a.repo,a.file,Path(a.out),a.sha256)
        elif a.cmd=='train':
            path=Path(a.out)
            check(not path.exists(),'输出文件已存在，请换名')
            print(train(features(process(read(a.file),a.preset)),path,a.preset)['counts'])
            if a.cloud:mock(path.parent,'finetune',download=path.name)
        elif a.cmd=='release':
            from release_check import verify
            count=verify(a.out)
            deploy(a.out,'local',a.preview_confirmed)
            print('已校验',count,'条应用测试和制品摘要')
        elif a.cmd=='deploy':deploy(a.out,a.target)
        elif a.cmd=='preview':open_page(a.out/'index.html')
        elif a.cmd=='ai':ai(a)
        elif a.cmd=='build':
            render(a.out/'frontend/app.html',a.out/'app.html',json.loads((a.out/'app-data.json').read_text()))
            deploy(a.out,'local')
    except (Exception,KeyboardInterrupt) as e:
        sys.exit('已停止 · '+(str(e) or '输入中断')+'\n运行 ./brain --help 查看用法。')
