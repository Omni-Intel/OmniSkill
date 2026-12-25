"""Read a single active workstation session, never open the device or recordings."""
import contextlib
import http.client
import json
from runtime_panel import panel
import sys
import time

import signal_io
from runtime_core import Runtime
from runtime_transport import HOST, connect, serve


def status(port, virtual):
    if not 1 <= port <= 65535:
        raise ValueError('端口应为 1–65535')
    with contextlib.closing(http.client.HTTPConnection(HOST, port, timeout=1)) as conn:
        conn.request('GET', '/v1/status')
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError('请确认工作站 Web API 端口')
        data = json.loads(response.read(1048576))
    if not (data.get('connected') and data.get('streaming') and data.get('session_id')
            and data.get('stale') is False and data.get('epoch') is not None):
        raise ValueError('请在工作站连接设备并开始采集')
    transport = data.get('transport')
    if not transport or (transport == 'VIRTUAL_DEMO') != virtual:
        raise ValueError('来源不匹配。虚拟设备需加 --virtual，真机需单独确认。')
    return data


class GuiRuntime(Runtime):
    def __init__(self, port, seconds, virtual, initial):
        super().__init__(port='gui', seconds=seconds)
        self.gui_port = port
        self.virtual = virtual
        self.initial = initial
        self.preset = 'OmniBCI-' + initial['transport']
        self.stream.source = 'gui-virtual' if virtual else 'gui-live'
        self.names = None
        self.rows = []
        self.last = None

    def check(self):
        current = status(self.gui_port, self.virtual)
        if any(current.get(k) != self.initial.get(k)
               for k in ('transport','session_id','epoch','sample_rate_hz')):
            raise ValueError('工作站采集场次发生变化，请重新启动实时连接')
        if self.last is not None and current.get('latest_sequence') is not None:
            lag = (current['latest_sequence'] - self.last + 2**31) % 2**32 - 2**31
            if lag > current['sample_rate_hz'] * 2:
                raise ValueError('工作站数据延迟过高')

    def ingest(self, msg):
        hz = self.initial['sample_rate_hz']
        if msg['type'] != 'eeg' or msg['sample_rate_hz'] != hz or not 100 <= hz <= 4096:
            raise ValueError('转发中断或采样率变化')
        names = msg['channel_names']
        if self.names is not None and names != self.names:
            raise ValueError('通道变化')
        self.names = names
        for frame in msg['frames']:
            seq = frame['sequence']
            if not frame['valid'] or (self.last is not None and seq != (self.last+1) % 2**32):
                with self.lock:
                    self.rows.clear()
                    self.stream.reset('gap')
                    self.changed.notify_all()
                self.last = seq
                continue
            self.last = seq
            self.rows.append([len(self.rows)/hz, *frame['values_uv'], '', ''])
            if len(self.rows) == 2*hz:
                block = signal_io.session(self.preset,self.stream.source,hz,names,self.rows)
                self.rows.clear()
                self.check()
                with self.lock:
                    if self.valid():
                        self.publish(block)

    def produce(self):
        try:
            with connect(f'ws://{HOST}:{self.gui_port}/v1/stream',proxy=None,
                         open_timeout=3,close_timeout=.4,compression=None) as sock:
                self.check()
                check_at = time.monotonic()+1
                while self.valid():
                    self.ingest(json.loads(sock.recv(timeout=2)))
                    if time.monotonic() >= check_at:
                        self.check()
                        check_at = time.monotonic()+1
        except Exception as exc:
            if self.valid():
                self.failure = exc
        finally:
            self.done.set()


def run(args):
    try:
        initial = status(args.gui_port,args.virtual)
    except OSError as exc:
        raise ValueError('请检查工作站 Web API 已开启且端口正确') from exc
    if not args.virtual and (not sys.stdin.isatty() or input(
            f"读取当前 {initial['transport']} 真机流 {args.seconds} 秒？工作站继续录制，Runtime 在本机共享频段摘要，"
            "已接入的助手可能转发摘要。输入 YES 确认：") != 'YES'):
        raise ValueError('已取消')
    runtime = GuiRuntime(args.gui_port,args.seconds,args.virtual,initial)
    print('Ctrl+C 停止共享。结束采集和关闭转发请在工作站操作。',flush=True)
    try:
        with panel(runtime) if args.panel else contextlib.nullcontext():
            serve(runtime)
    except RuntimeError:
        if runtime.failure:
            raise ValueError('实时连接已结束，请检查采集、WebSocket 实时转发及设备状态。'+
                             (str(runtime.failure) if isinstance(runtime.failure,ValueError) else type(runtime.failure).__name__)) from None
        raise
