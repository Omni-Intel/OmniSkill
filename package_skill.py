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
    import install_global
    scripts={'scripts/'+name for name in install_global.FILES}
    docs={'SKILL.md','agents/openai.yaml'}
    docs.update('references/'+name for name in (
        'agent.md','build.md','consumer-ux.md','delivery.md','design.md','device-layout.md',
        'devices.md','eeg-input.md','example.html','experiments.md','labels.md',
        'layout.example.json','memory.md','models.md','monitor.md','omni-app.md','omnieeg.md',
        'runtime.md','simulation.md'))
    files={p.relative_to(SRC).as_posix():p for p in SRC.rglob('*') if p.is_file()}
    if any(p.is_symlink() for p in SRC.rglob('*')) or set(files)!=scripts|docs:
        raise ValueError('Skill 目录与安装清单不一致，停止打包')
    lock=files['scripts/runtime-lock.json'].read_bytes()
    if hashlib.sha256(lock).hexdigest()!='556755478ead60d04e877afe8efb2f011b57f528dfc3fd49562710e10269690c':
        raise ValueError('设备组件版本锁不一致')
    tree=ast.parse(files['scripts/runtime_probe.py'].read_bytes())
    digest=next(ast.literal_eval(x.value) for x in tree.body if isinstance(x,ast.Assign)
                and getattr(x.targets[0],'id','')=='LINK_SHA256')
    links=json.loads(lock)['links']
    if digest!=links['312'] or hashlib.sha256(files['scripts/runtime_link.pyc'].read_bytes()).hexdigest()!=digest:
        raise ValueError('共享连接器与封存摘要不一致')
    if hashlib.sha256(files['scripts/runtime_link313.pyc'].read_bytes()).hexdigest()!=links['313']:
        raise ValueError('Windows 3.13 连接器与版本不一致')
    data={name:p.read_bytes() for name,p in files.items()}
    for name,b in data.items():
        if name.endswith('.py') or name=='scripts/brain':
            compile(b,name,'exec')
    with zipfile.ZipFile(destination,'x') as target:
        for name,b in sorted(data.items()):
            info=zipfile.ZipInfo(name,(2026,12,29,0,0,0))
            info.create_system=3
            execute=name in {'scripts/brain','scripts/MonitorPanel','scripts/StudyVisionMac'} or name.endswith('.command')
            info.external_attr=(0o100755 if execute else 0o100644)<<16
            target.writestr(info,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(destination) as z:
        if {n:z.read(n) for n in z.namelist()}!=data:
            raise RuntimeError('工件回读与源文件不一致')
    return dict(files=len(data),sha256=hashlib.sha256(destination.read_bytes()).hexdigest(),link=digest)


if __name__=='__main__':
    import sys
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(ROOT))
    parser=argparse.ArgumentParser()
    parser.add_argument('destination',type=Path,help='new output file')
    print(json.dumps(build(parser.parse_args().destination)))
