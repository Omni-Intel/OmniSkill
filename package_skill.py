"""Build the local Skill candidate from the explicit install list without installing it."""
from pathlib import Path
import argparse
import ast
import hashlib
import json
import zipfile

ROOT=Path(__file__).resolve().parent
SRC=ROOT/'skills/omni-eeg'


def build(destination):
    import install_global, lint_active_skill
    lint_active_skill.check(ROOT)
    scripts={'scripts/'+name for name in install_global.FILES}
    docs={'SKILL.md','agents/openai.yaml'}
    docs.update('references/'+name for name in (
        'agent.md','build.md','consumer-ux.md','creator-workflow.md','delivery.md','design.md','device-layout.md',
        'devices.md','eeg-input.md','experiments.md','labels.md',
        'layout.example.json','memory.md','models.md','monitor.md','omni-app.md','omnieeg.md',
        'runtime.md','simulation.md'))
    files={p.relative_to(SRC).as_posix():p for p in SRC.rglob('*') if p.is_file()}
    if any(p.is_symlink() for p in SRC.rglob('*')) or set(files)!=scripts|docs:
        raise ValueError('Skill 目录与安装清单不一致，停止打包')
    if 'scripts/runtime_latest.py' not in files or any(n.endswith(('.pyc','runtime-lock.json')) for n in files):
        raise ValueError('发行包必须使用 API 发现和最新兼容版下载器')
    data={name:p.read_bytes() for name,p in files.items()}
    native=data['scripts/OmniSkillBootstrap']
    if (native[:4]!=bytes.fromhex('cffaedfe') or len(native)>1048576 or
        b'expected='+hashlib.sha256(native).hexdigest().encode() not in data['scripts/setup-mac.command'].splitlines()):
        raise ValueError('Mac 入口或摘要异常，停止打包')
    for name,b in data.items():
        if name.endswith('.py') or name=='scripts/brain':
            compile(b,name,'exec')
    with zipfile.ZipFile(destination,'x') as target:
        for name,b in sorted(data.items()):
            info=zipfile.ZipInfo(name,(2026,12,29,0,0,0))
            info.create_system=3
            execute=name in {'scripts/brain','scripts/OmniSkillBootstrap','scripts/MonitorPanel','scripts/StudyVisionMac'} or name.endswith('.command')
            info.external_attr=(0o100755 if execute else 0o100644)<<16
            target.writestr(info,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(destination) as z:
        if {n:z.read(n) for n in z.namelist()}!=data:
            raise RuntimeError('工件回读与源文件不一致')
    return dict(files=len(data),sha256=hashlib.sha256(destination.read_bytes()).hexdigest(),api='1.0')


if __name__=='__main__':
    import sys
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(ROOT))
    parser=argparse.ArgumentParser()
    parser.add_argument('destination',type=Path,help='new output file')
    print(json.dumps(build(parser.parse_args().destination)))
