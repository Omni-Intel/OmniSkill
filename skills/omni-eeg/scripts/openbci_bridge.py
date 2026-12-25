"""Native OpenBCI integration. BrainFlow owns the wire format and board lifecycle."""
import csv
import ipaddress
import math
import os
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager, ExitStack
from pathlib import Path

from signal_io import check, sim, read, DEVICES

ROOT = Path.cwd() if Path(__file__).with_name(".bundled").exists() else Path(__file__).resolve().parent
PROFILES = {'cyton': (0,'Cyton'), 'ganglion': (1,'Ganglion'), 'daisy': (2,'Cyton + Daisy')}
DOWNLOAD = 'https://openbci.com/downloads/'

def configure(sub):
    p=sub.add_parser('gui',help='连接 OpenBCI GUI，实时推送或接收 BrainFlow 数据')
    p.add_argument('action',choices=('open','doctor','send','receive','check','export'),nargs='?',default='send')
    p.add_argument('--app',help='OpenBCI GUI 的 .app 路径')
    p.add_argument('--device',choices=PROFILES,default='cyton')
    inputs=p.add_mutually_exclusive_group()
    inputs.add_argument('--file',help='录制的全域 CSV 或 OpenBCI GUI TXT')
    inputs.add_argument('--live',action='store_true',help='直接采集 BrainFlow 真机')
    p.add_argument('--port',default='',help='真机串口')
    p.add_argument('--group',default='239.255.42.99')
    p.add_argument('--udp',type=int,default=6677)
    p.add_argument('--seconds',type=int,default=120)
    p.add_argument('--out',type=Path,help='导出文件或采集 CSV，拒绝覆盖已有文件')
    p.add_argument('--no-open',action='store_true',help='GUI 已在运行')
    p.add_argument('--allow-multicast',action='store_true',help='允许将录制数据或真机数据通过未加密局域网组播发送')

def find_app(explicit=None):
    if explicit:
        return Path(explicit).expanduser() if Path(explicit).expanduser().is_dir() else None
    for base in (Path('/Applications'),Path.home()/'Applications',ROOT/'tools'):
        for pattern in ('*OpenBCI*.app','*OpenBCI*/*OpenBCI*.app'):
            for path in base.glob(pattern):
                if 'gui' in path.name.lower():return path
    return None

def launch(a):
    app=find_app(a.app)
    check(app is not None,'未找到 OpenBCI GUI。请从 '+DOWNLOAD+' 安装至应用程序，或用 --app 指定 .app 路径')
    subprocess.run(['open',str(app.resolve())],check=True)

def api():
    from brainflow.board_shim import BoardShim,BoardIds,BrainFlowInputParams
    return BoardShim,BoardIds,BrainFlowInputParams

def doctor(a):
    print('OpenBCI GUI',find_app(a.app) or '未找到 · '+DOWNLOAD)
    try:
        Board,_,_=api()
        print('BrainFlow 已加载，Cyton 采样率',Board.get_sampling_rate(0),'Hz')
    except Exception as e:
        print('BrainFlow 未就绪',e,'\n运行 ./setup-gui.command 安装独立环境')
    print('仅模拟收发验证请运行 ./brain gui check')

def validate(s,key):
    n,hz=DEVICES[key]
    check((len(s['channels']),s['hz'])==(n,hz),f'{key} 需要 {n} 通道 {hz} Hz。请匹配 --device，不自动补通道或重采样')
    check(not s['gaps'],'存在时间缺口，请先检查或修复数据')

def marker(m):
    if not m:return 0
    try:
        x=float(m)
        return x if math.isfinite(x) else 1
    except ValueError:return 1

def export_gui(s,path):
    # OpenBCI GUI v5 Cyton playback layout. Preserve the first eight channels in µV.
    validate(s,'cyton')
    from datetime import datetime
    names=['Sample Index']+['EXG Channel '+str(i) for i in range(8)]
    names+=['Accel Channel '+str(i) for i in range(3)]+['Other']*7
    names+=['Analog Channel '+str(i) for i in range(3)]+['Timestamp','Marker Channel','Timestamp (Formatted)']
    epoch=time.time()-s['t'][-1]
    with path.open('x',newline='') as f:
        f.write('%OpenBCI Raw EEG Data\n%Number of channels = 8\n%Sample Rate = 250 Hz\n%Board = OpenBCI_GUI$BoardCytonSerial\n')
        f.write(', '.join(names)+'\n')
        for i,x in enumerate(zip(*s['data'])):
            stamp=epoch+s['t'][i]
            vals=[i%256,*x,*([0]*13),stamp,marker(s['marks'][i]),datetime.fromtimestamp(stamp).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]]
            f.write(', '.join(map(str,vals))+'\n')
    print('GUI 回放文件',path.resolve(),'· Playback → Select File → Start Session → Start Data Stream')

def playback_file(s,path,Board,bid):
    # BrainFlow playback consumes one tab-delimited package per line, not GUI TXT.
    channels=Board.get_eeg_channels(bid)
    check(len(channels)==len(s['data']) and Board.get_sampling_rate(bid)==s['hz'],'BrainFlow 板卡描述不匹配')
    row_count=Board.get_num_rows(bid)
    number=Board.get_package_num_channel(bid)
    stamp=Board.get_timestamp_channel(bid)
    event=Board.get_marker_channel(bid)
    base=time.time()
    with path.open('x') as f:
        for i,x in enumerate(zip(*s['data'])):
            row=[0.0]*row_count
            row[number]=i%256
            row[stamp]=base+s['t'][i]
            row[event]=marker(s['marks'][i])
            for index,v in zip(channels,x):row[index]=v
            f.write('\t'.join(map(str,row))+'\n')

@contextmanager
def streaming(board,uri=None,loop=False):
    board.prepare_session()
    try:
        if loop:
            board.config_board('loopback_true')
            board.config_board('new_timestamps')
        if uri:board.add_streamer(uri)
        board.start_stream()
        try:yield board
        finally:board.stop_stream()
    finally:board.release_session()

def receiver(a,lib,bid):
    Board,Ids,Params=lib
    params=Params()
    params.master_board=bid
    params.ip_address=a.group
    params.ip_port=a.udp
    return Board(Ids.STREAMING_BOARD.value,params)

def sender(a,lib,bid,stack,s):
    Board,Ids,Params=lib
    params=Params()
    if a.live:
        params.serial_port=a.port
        board=Board(bid,params)
    else:
        path=Path(stack.enter_context(tempfile.TemporaryDirectory()))/'samples.csv'
        playback_file(s,path,Board,bid)
        params.master_board=bid
        params.file=str(path)
        board=Board(Ids.PLAYBACK_FILE_BOARD.value,params)
    return stack.enter_context(streaming(board,f'streaming_board://{a.group}:{a.udp}',not a.live))

def verify_data(data,s,Board,bid):
    # Match a contiguous run even when multicast starts midway through a cycle.
    idx=Board.get_eeg_channels(bid)
    check(data.shape[1]>=16,'未收到足够数据，检查组播接口、端口、系统权限与防火墙')
    for start in range(len(s['t'])):
        if all(math.isclose(float(data[ch,j]),s['data'][k][(start+j)%len(s['t'])],abs_tol=1e-5)
               for j in range(16) for k,ch in enumerate(idx)):
            return
    raise ValueError('接收内容与模拟源不符，检查板型和端口冲突')

def collect(board,Board,bid,path,seconds):
    idx=Board.get_eeg_channels(bid)
    event=Board.get_marker_channel(bid)
    hz=Board.get_sampling_rate(bid)
    count=0
    deadline=time.monotonic()+seconds
    with path.open('x',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['time',*['CH%d'%(k+1) for k in range(len(idx))],'label','marker'])
        while time.monotonic()<deadline:
            time.sleep(.2)
            data=board.get_board_data()
            for j in range(data.shape[1]):
                writer.writerow([count/hz,*[float(data[k,j]) for k in idx],'',float(data[event,j]) or ''])
                count+=1
            f.flush()
            print(f'\r已收到 {count} 点 / 通道',end='',flush=True)
    print()
    check(count>=hz*2,'少于两秒数据，请核对 GUI 的 Network、板型和地址。已保留文件 '+str(path))
    print('回放与分析 ./brain run --file',path,'--open')

def run(a):
    if a.action=='doctor':return doctor(a)
    if a.action=='open':return launch(a)
    check(2<=a.seconds<=3600 and 1<=a.udp<=65535,'时长 2–3600 秒，端口 1–65535')
    check(ipaddress.IPv4Address(a.group).is_multicast,'需要 IPv4 组播地址')
    check(not a.live or a.action=='send','--live 仅用于 send')
    check(not a.file or a.action in ('send','export'),'--file 仅用于 send 或 export')
    check(not a.out or a.action in ('receive','export','send'),'此命令不写入 --out')
    check(not a.out or not a.out.exists(),'输出文件已存在，请换名')
    if a.action=='send' and (a.live or a.file):
        check(a.allow_multicast,'录制或真机数据可能被同网段设备收到。仅在可信隔离网络中明确使用 --allow-multicast')
    if a.live:check(a.port,'请用 --port 指定串口')
    bid,title=PROFILES[a.device]
    s=None
    if not a.live and a.action!='receive':
        s=read(a.file) if a.file else sim(a.device,12,7)
        validate(s,a.device)
    if a.action=='export':
        return export_gui(s,a.out or Path('OpenBCI-Playback.txt'))
    try:lib=api()
    except ImportError as e:raise ValueError('缺少 BrainFlow，先运行 ./setup-gui.command。离线可用 ./brain gui export') from e
    Board,_,_=lib
    print(f'{title}  ·  {a.group}  ·  {a.udp}  ·  BrainFlow 未加密组播',flush=True)
    if a.action!='check' and not a.no_open:launch(a)
    with ExitStack() as stack:
        if a.action in ('receive','check'):
            rx=stack.enter_context(streaming(receiver(a,lib,bid)))
        if a.action=='receive':
            print('在 GUI 的 BrainFlow Streamer 选择 Network，设置上面的地址和端口，启动采集。')
            return collect(rx,Board,bid,a.out or Path(time.strftime('gui-%Y%m%d-%H%M%S.csv')),a.seconds)
        if a.action=='send':
            print('GUI 选择 Streaming (from external)，填写上面三项，点击 Start Session 和 Start Data Stream。')
        tx=sender(a,lib,bid,stack,s)
        if a.action=='check':
            limit=time.monotonic()+6
            while rx.get_board_data_count()<32 and time.monotonic()<limit:time.sleep(.1)
            verify_data(rx.get_board_data(),s,Board,bid)
            print('通过 · BrainFlow 收发数据逐通道匹配，尚未验证 GUI 窗口。')
            return
        print('发送端已启动 ·', '真实设备' if a.live else '录制回放' if a.file else '模拟数据','· Ctrl+C 停止。GUI 无回执。',flush=True)
        if a.out:return collect(tx,Board,bid,a.out,a.seconds)
        count=0
        for _ in range(a.seconds):
            time.sleep(1)
            count+=tx.get_board_data().shape[1]
            print(f'\r发送端已采集 {count} 点 / 通道',end='',flush=True)
        print()
        check(count>0,'发送端未产生采样数据')
