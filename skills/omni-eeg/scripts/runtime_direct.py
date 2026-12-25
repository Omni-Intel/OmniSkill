"""Standalone app entry and shared SDK/virtual session startup."""
import contextlib
import importlib.util
import subprocess
import os
from pathlib import Path
import sys

if __name__ == '__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parent))

from runtime_core import Runtime
from runtime_transport import serve


def start_session(seconds, show_panel, *, port=None, board=None, preset='omni-8ch', encoder_factory=None):
    if not 2 <= seconds <= 900:
        raise ValueError('请选择 2–900 秒')
    if os.environ.get('OMNI_CLIENT_FILE'):
        raise ValueError('只读客户端不能启动采集')
    if port is not None:
        if not port.strip():
            raise ValueError('设备端点为空')
        if not board:
            from omni_device import board_api
            board_api()
        retry = '' if board else '掉线后仅在本次授权内重试原端点，最多两次。'
        if not sys.stdin.isatty() or input(
                f'连接 {port} 并采集 {seconds} 秒？{retry}同一账号的本机程序可读取摘要，'
                '已接入的助手可能转发。默认不保存原始脑电。Ctrl+C 停止。输入 YES 确认：') != 'YES':
            raise ValueError('已取消')
    runtime = Runtime(preset,port=port,seconds=seconds,board=board,
                      encoder=encoder_factory() if encoder_factory else None)
    view = contextlib.nullcontext()
    if show_panel:
        from runtime_panel import panel
        view = panel(runtime)
    try:
        with view:
            serve(runtime)
    except RuntimeError:
        if runtime.failure:
            raise RuntimeError('采集已停止，请检查设备、权限和占用情况。'+type(runtime.failure).__name__) from None
        raise


def sdk_python(directory):
    """Check SDK support before binding sockets, including virtual-to-BLE switches."""
    if os.environ.get('OMNI_CLIENT_FILE') or os.environ.get('OMNI_RUNTIME_REEXEC'):
        return
    try:
        from omnibci import Board
        if callable(Board.discover) and callable(Board.connect):
            return
    except Exception:
        pass
    rel='Scripts/python.exe' if os.name=='nt' else 'bin/python'
    explicit=Path(os.environ.get('OMNI_PYTHON') or '.')
    candidates=[explicit] if explicit.is_absolute() else []
    candidates.append(directory/'.eeg-env'/rel)
    if directory.name=='runtime':
        candidates.append(directory.parent/'.eeg-env'/rel)
    candidates.append(Path.home()/'.quanyu-eeg'/'sdk-env'/rel)
    probe='from omnibci import Board; assert callable(Board.discover) and callable(Board.connect)'
    if importlib.util.find_spec('brainflow') is not None:
        probe+='; import brainflow'
    for py in candidates:
        if not py.is_file() or py==Path(sys.executable):
            continue
        try:
            result=subprocess.run([str(py),'-IB','-c',probe],timeout=4,
                                  stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if result.returncode==0:
                return py
        except (OSError,subprocess.TimeoutExpired):
            continue


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--source',choices=['virtual','real'])
    try:
        parser.add_argument('--no-open',action='store_true')
        args=parser.parse_args()
        py=sdk_python(Path(__file__).resolve().parent)
        if py:
            cmd=[str(py),'-IB','-X','utf8',str(Path(__file__).resolve()),*sys.argv[1:]]
            env=dict(os.environ,OMNI_RUNTIME_REEXEC='1')
            if os.name=='nt':
                sys.exit(subprocess.call(cmd,env=env))
            os.execve(str(py),cmd,env)
        from runtime_view import open_view
        open_view(args.source,auto_open=not args.no_open)
    except KeyboardInterrupt:
        print('已停止')
