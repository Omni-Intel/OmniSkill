"""Create and verify Wave projects without executing author code."""
import argparse, os, sys
from pathlib import Path
import v3_project

def library():
    base=Path(os.environ['LOCALAPPDATA']) if sys.platform=='win32' else Path.home()/('Library/Application Support' if sys.platform=='darwin' else '.local/share')
    return base/'OmniWave/apps'

def require(condition,reason):
    if not condition:
        raise ValueError(reason)

def main(args):
    parser=argparse.ArgumentParser(prog='brain platform',allow_abbrev=False)
    sub=parser.add_subparsers(dest='action',required=True)
    for op in ('create','check','pack','publish','list'):
        cmd=sub.add_parser(op,allow_abbrev=False)
        if op!='list': cmd.add_argument('path',type=Path)
        if op=='create':
            for k in ('id','name','author'): cmd.add_argument('--'+k,required=True)
            cmd.add_argument('--kind',help='v3 起点的交互提示（trigger 计次）')
            v3_project.arguments(cmd)
        if op=='pack': cmd.add_argument('--out',type=Path,required=True)
    a=parser.parse_args(args)
    try:
        if a.action=='list':
            for path in sorted((library().parent/'apps-v3').glob('*.omniapp')):
                try:
                    v3_project.show(v3_project.codec.verify(path),path)
                except (ValueError,OSError) as exc:
                    print(path,exc)
            return
        if a.action=='create':
            return v3_project.create(a)
        require(v3_project.is_v3(a.path),'仅接受 v3 工程或原包。请保留历史原件，在新目录创建作品。')
        return v3_project.command(a,library())
    except (OSError,ValueError) as exc:
        parser.error(str(exc))
