"""Standalone app entry and shared SDK/virtual session startup."""
import contextlib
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


if __name__ == '__main__':
    import argparse
    from runtime_view import open_view
    parser = argparse.ArgumentParser()
    parser.add_argument('--source',choices=['virtual','real'])
    try:
        parser.add_argument('--no-open',action='store_true')
        args=parser.parse_args()
        open_view(args.source,auto_open=not args.no_open)
    except KeyboardInterrupt:
        print('已停止')
