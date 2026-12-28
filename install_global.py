"""Offline, self-contained per-user installation. No package downloads."""
from pathlib import Path
import sys,hashlib,json,shutil,tempfile,os,datetime
ROOT=Path(__file__).resolve().parent
FILES='''workstation.py starter.py starter.html python-windows.cmd vendor/websockets-15.0.1-py3-none-any.whl vendor/websockets-LICENSE.txt
neural_memory.py model_manager.py omni_encoder.py runtime_core.py runtime_mcp.py runtime_policy.py runtime_decoder.py runtime_transport.py runtime_gui.py runtime_panel.py runtime_direct.py runtime_view.py runtime_control.py runtime_play.py runtime_play.html eeg-input.json eeg_input.py runtime_signal.py runtime_links.py runtime_view.html runtime_client.py runtime_app.py virtual_check.py emotion_archive.py emotion_plan.py emotion_studio.py runtime_app.html runtime_home.py app_profile.py app_package.py mac_webview.m mobile_project.py mobile/mobile-input.js mobile/mobile-runtime.js mobile/mobile-settings.js mobile/mobile.html mobile/App.swift mobile/project.pbxproj mobile/AndroidManifest.xml mobile/MainActivity.java omni-ble-address vendor/corebluetooth-address-LICENSE.txt runtime_live.html omni_runtime.py runtime_sources.py runtime_check.py neural_state.py runtime_demo.html
brain brain_work.py work_design.py work.html 我的最佳工作状态.command brain_study.py brain_access.py study.html study_test.cjs StudyVisionMac StudyVision.m 七天学习助手.command brain_journey.py journey_cli.py journey_goal.py 继续我的实验.command 语音实验助手.command
journey-skills/qy-experiment/guide.md journey-skills/qy-training/guide.md journey-skills/qy-voice/guide.md
brain_hooks.py brain_context.py brain_panel.py brain_panel.html
强制参考虚拟脑电.command 切换自动参考.command 切换强制参考.command 查看脑电参考模式.command 体验跨对话感知.command 停止跨对话感知.command 查看模拟实验步骤.command
 brain_events.py mcp_events.cjs mcp_demo.cjs 体验Codex事件提醒.command MCP-Events-LICENSES.txt background_monitor.py MonitorPanel MonitorPanel.m 开启全域后台提醒.command 停止全域后台提醒.command 查看全域后台状态.command brain_reference.py brain_insights.py MCP工具清单.json brain_lab.py 个人实验助手.md
体验个人实验助手.command 开始纸笔实验.command brain_journal.py brain_agent.py rest_prompt.py 测试休息提醒.command Agent接入.md 暂停所有助手读取.command cli.py windows_gui.py omni_gui.py omni_launch.html signal_io.py models.py monitor.py environment.py env_plan.py openbci_bridge.py omni_device.py layout_protocol.py runtime_apps.py scene.py recipe.py cover.jpg releases.json transport.py pilot_cli.py cloud_mock.py cloud_demo.py release_check.py app.html studio.html music_test.py dialogue.py label_session.py fit.html hardware.html collection.html services.html adult-acceptance.md heart.py heart.html labels_lite.html 打开本地标注.command label.html mock_review.py review.html personal_svm.py readiness.py 开发环境与云端演练.md'''.split()
MARKER='.omni-eeg-manifest.json'
LEGACY_NAME='quanyu-eeg'
LEGACY_MARKER='.quanyu-manifest.json'

def manifest(root,marker=MARKER):
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob('*')) if p.is_file() and p!=root/marker and '__pycache__' not in p.parts}
def install(target='.agents'):
    base=Path.home()/target/'skills'
    dest=base/'omni-eeg'
    base.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base.parent) as tmp:
        stage=Path(tmp)/'omni-eeg'
        scripts=stage/'scripts'
        scripts.mkdir(parents=True)
        shutil.copyfile(ROOT/'skills/omni-eeg/SKILL.md',stage/'SKILL.md')
        for f in FILES:
            (scripts/f).parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(ROOT/'skills/omni-eeg/scripts'/f,scripts/f)
        (scripts/'.bundled').touch()
        source=ROOT/'skills/omni-eeg'
        for folder,pattern in [('agents','*.yaml'),('references','*.md')]:
            (stage/folder).mkdir()
            paths=list((source/folder).glob(pattern))
            if folder=='references':
                paths.extend([source/folder/'layout.example.json',source/folder/'example.html'])
            for path in paths:
                if path.is_symlink():raise ValueError('不安装链接文件')
                shutil.copy2(path,stage/folder/path.name)
        expected=manifest(stage)
        (stage/MARKER).write_text(json.dumps(expected,sort_keys=True))
        legacy=base/LEGACY_NAME
        moves=[]
        for current,marker in ((legacy,LEGACY_MARKER),(dest,MARKER)):
            if current.is_symlink():
                raise ValueError('目标为链接，已保留原目录')
            if not current.exists():
                continue
            if (not (current/marker).is_file() or any(p.is_symlink() for p in current.rglob('*'))
                    or manifest(current,marker)!=json.loads((current/marker).read_text())):
                raise ValueError(f'{current} 来源未知或含本地改动，已保留。请先确认并移出旧版。')
            if current==legacy and target=='.agents':
                codex=Path(os.environ.get('CODEX_HOME',Path.home()/'.codex'))
                for name in ('config.toml','hooks.json'):
                    cfg=codex/name
                    if cfg.is_file() and LEGACY_NAME in cfg.read_text(encoding='utf8'):
                        raise ValueError(f'{cfg} 仍引用旧版。请先迁移 MCP 或 Hook 配置，原目录已保留。')
            if current==dest and expected==manifest(dest):
                continue
            moves.append(current)
        if not moves and dest.exists():
            print('已是当前版本',dest)
            return
        moved=[]
        try:
            if moves:
                backups=base.parent/'omni-eeg-backups'
                backups.mkdir(exist_ok=True)
                directory=Path(tempfile.mkdtemp(dir=backups,prefix=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-')))
                for current in moves:
                    backup=directory/current.name
                    current.rename(backup)
                    moved.append((current,backup))
            if not dest.exists():
                stage.rename(dest)
        except BaseException:
            for current,backup in reversed(moved):
                backup.rename(current)
            raise
        for _,backup in moved:
            print('旧版备份',backup)
        if sys.argv[1:] in (['--skill-only'],['--workbuddy'],['--opencode']):
            print('已安装',dest,'。新开对话开始体验。')
            return
        print('已安装',dest,'。双击「我的最佳工作状态.command」从零创建工作助手。双击「七天学习助手.command」体验虚拟学习实验。双击「继续我的实验.command」从零开始或继续上次进度，也可用「语音实验助手.command」。已包含本地标注和后台服务。可双击「开启全域后台提醒.command」体验虚拟设备。新开 Codex 会话说“打开全域本地标注”，或双击“打开本地标注.command”。')
def register_codex():
    """Register local stdio only for the actual login or an explicitly isolated Codex home."""
    import pwd,subprocess
    home=Path.home()
    codex_home=Path(os.environ.get('CODEX_HOME',home/'.codex'))
    if home.resolve()!=Path(pwd.getpwuid(os.getuid()).pw_dir).resolve() and not codex_home.resolve().is_relative_to(home.resolve()):
        return
    cli=shutil.which('codex')
    if not cli:
        candidate=Path('/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex')
        if not candidate.is_file():
            print('未找到 Codex。已安装本地服务，可按 Agent接入.md 配置其他助手。')
            return
        cli=str(candidate)
    def run(*args):
        return subprocess.run([cli,'mcp',*args],capture_output=True,text=True,timeout=15,env={**os.environ,'CODEX_HOME':str(codex_home)})
    try:
        codex_home.mkdir(parents=True,exist_ok=True,mode=0o700)
        sys.path.insert(0,str(ROOT/'skills/omni-eeg/scripts'))
        import brain_context
        try:
            brain_context.register(codex_home,home/'.agents/skills/omni-eeg/scripts/brain')
            print('已安装 5 项全域 Hook，默认不共享。请在 Codex CLI 输入 /hooks 逐项核对全域命令。')
        except (ValueError,OSError) as e:print('已保留原配置，Hook 未注册。',e)
        cfg=codex_home/'config.toml'
        brain=home/'.agents/skills/omni-eeg/scripts/brain'
        def add_prompts():
            from brain_panel import RISK
            if cfg.is_symlink() or not cfg.is_file():return
            old=cfg.read_text()
            if '[mcp_servers.omni-eeg]' not in old or 'mcp_servers.omni-eeg.tools' in old:return
            extra=''.join('\n[mcp_servers.omni-eeg.tools.'+k+']\napproval_mode = "prompt"\n' for k in sorted(RISK))
            with tempfile.TemporaryDirectory(dir=codex_home) as tmp:
                draft=Path(tmp)/'config.toml'
                draft.write_text(old+extra)
                draft.chmod(0o600)
                check=subprocess.run([cli,'mcp','get','omni-eeg'],env=dict(os.environ,CODEX_HOME=tmp),
                                     capture_output=True,timeout=15)
                if check.returncode or cfg.read_text()!=old:
                    print('保留原配置，未写入按工具审批策略。')
                    return
                os.replace(draft,cfg)
            print('已设置 %s 个敏感工具调用前询问。'%len(RISK))
        existing=run('get','omni-eeg','--json')
        if existing.returncode==0:
            reg=json.loads(existing.stdout).get('transport',{})
            if (reg.get('type')=='stdio' and reg.get('args')==['-I','-B',str(brain),'agent','serve','--demo','unknown']
                and str(reg.get('command','')).endswith('/python3')):
                add_prompts()
            print('保留已有的 omni-eeg MCP 连接。')
            return
        if cfg.exists() and 'mcp_servers.omni-eeg' in cfg.read_text():
            print('检测到已有配置，请在 Codex 检查 omni-eeg。')
            return
        brain=home/'.agents/skills/omni-eeg/scripts/brain'
        added=run('add','omni-eeg','--',sys.executable,'-I','-B',str(brain),'agent','serve','--demo','unknown')
        if added.returncode==0:
            add_prompts()
            print('Codex 已注册 omni-eeg（虚拟设备）。新开会话生效，未自动开始监测。')
            return
    except (OSError,subprocess.TimeoutExpired):
        pass
    print('本地服务已安装。未自动注册 MCP，可按 Agent接入.md 手动添加。')


if __name__=='__main__':
    try:
        if sys.argv[1:] not in ([], ["--skill-only"],["--workbuddy"],["--opencode"]): raise SystemExit("Usage: python3 install_global.py [--skill-only | --workbuddy | --opencode]")
        if os.name=='nt' and not sys.argv[1:]:
            raise SystemExit('Windows 请使用 --skill-only。完整安装依赖 macOS。')
        target = {'--workbuddy':'.workbuddy','--opencode':'.config/opencode'}.get(next(iter(sys.argv[1:]),''),'.agents')
        install(target)
        if sys.argv[1:]: raise SystemExit(0)
        register_codex()
        if (ROOT/'OmniBCI-macOS-arm64.zip').exists():
            sys.path.insert(0,str(ROOT/'skills/omni-eeg/scripts'))
            import omni_gui
            try:print(omni_gui.install(ROOT))
            except Exception as e:
                print('Skill 已保留。工作站安装失败。',e,file=sys.stderr)
                raise SystemExit(2)
    except PermissionError as err:
        raise SystemExit(f'安装未完成。没有权限访问 {err.filename}。请在当前 Mac 账号下直接运行安装全域脑电.command，无需 sudo。')
    except (ValueError,OSError) as err:
        raise SystemExit(f'安装未完成。{err}')
