"""OmniBCI ESP32 eight-channel capture using the official Board API."""
from contextlib import contextmanager
from signal_io import check
import math

def board_api():
    try:from omnibci import Board
    except ImportError as e:raise RuntimeError('未加载官方 omnibci，请运行 ./brain env setup --only sdk') from e
    return Board

def discover(kind,eight_only=False,target=None):
    if eight_only or target is not None:
        check(kind=='ble','八导筛选只适用于蓝牙发现')
        if target is not None:
            check(target.startswith('ble://') and len(target)>6,'请使用已核实的蓝牙端点，不能用地址猜测端点')
        found=board_api().discover(transport='ble',timeout=10)
        endpoints=sorted({d.endpoint for d in found if getattr(d,'name',None)=='OmniBCI-8CH'
                          and str(getattr(d,'endpoint','')).startswith('ble://')})
        if target is not None:
            endpoints=[e for e in endpoints if e==target]
        if not endpoints:
            print('没有找到指定的全域八导。' if target else '没有发现可识别的全域八导。')
            return
        print(f'发现 {len(endpoints)} 个八导候选，未连接、未采集。')
        for endpoint in endpoints:print(endpoint)
        return
    board=board_api()
    devices=board.discover(transport='ble',timeout=10) if kind=='ble' else board.discover()
    for dev in devices:print(getattr(dev,'name',''),getattr(dev,'endpoint',dev))
    if not devices:print('未发现设备。检查串口占用、供电及蓝牙权限。')

@contextmanager
def source(port,seconds,active=lambda: True,on_layout=None):
    check(port,'先用 ./brain devices 获取端点，再指定 --port')
    uri='serial://'+port if port.startswith('/dev/') or port.upper().startswith('COM') else port
    check(uri.startswith(('ble://','serial://')),'当前支持 ESP32 八导 USB 串口或 BLE 发现的 endpoint')
    with board_api().connect(uri,timeout=20) as board:
        if not active():
            raise RuntimeError('授权已结束')
        from layout_protocol import negotiate,require_layout
        profile=negotiate(board) if uri.startswith('ble://') else None
        if not active():
            raise RuntimeError('采集已取消')
        board.start()
        try:
            first=board.read(1,timeout=5)
            hz=int(first.sample_rate_hz)
            check(hz in (250,500,1000),'采样率不在已支持范围')
            channels=['CH%d'%(i+1) for i in range(8)]
            if profile:
                require_layout(profile['hz']==hz)
            if on_layout:
                on_layout(profile)
            def samples():
                n=0;batch=first;previous=None
                while (seconds is None or n<hz*seconds) and active():
                    if profile:
                        require_layout(getattr(batch,'layout_id',None)==profile['layout_id']
                                       and getattr(batch,'revision',None)==profile['revision']
                                       and batch.sample_rate_hz==profile['hz'])
                    size=len(batch.eeg_uv)
                    check(int(batch.sample_rate_hz)==hz and 0<size and (seconds is None or size<=hz*seconds-n),'采样率或批次长度异常')
                    for j in range(size):
                        idx=int(batch.sample_indices[j])
                        check(previous is None or idx==previous+1,'检测到丢样或乱序，停止分析')
                        check(bool(batch.valid[j]),'固件报告无效样本，停止分析')
                        values=list(map(float,batch.eeg_uv[j]))
                        check(len(values)==8 and all(map(math.isfinite,values)),'当前仅接入有效八导信号')
                        previous=idx;n+=1
                        yield idx/hz,values
                    if (seconds is None or n<hz*seconds) and active():
                        count=hz//10 if seconds is None else min(hz//4,hz*seconds-n)
                        batch=board.read(count,timeout=5)
            yield hz,channels,samples()
        finally:board.stop()


def impedance_report(scan):
    """Only surface SDK-accepted values, never turn missing channels into zero."""
    if len(scan.values_kohm)!=8 or not 0<scan.mask<=255:
        raise ValueError('无效的八导阻抗结果')
    threshold=float(scan.open_threshold_kohm)
    if not math.isfinite(threshold) or threshold<=0:
        raise ValueError('阻抗阈值无效')
    channels=[]
    for i,value in enumerate(scan.values_kohm):
        bit=1<<i
        if not scan.mask&bit:
            state='disabled'
        elif scan.clipped_mask&bit:
            state='clipped'
        elif scan.open_mask&bit:
            state='open'
        elif value is None or not math.isfinite(value) or value<0:
            state='invalid'
        elif value>=threshold:
            state='open'
        else:
            state='measured'
        channels.append(dict(name=f'CH{i+1}',state=state,kohm=value if state=='measured' else None))
    return dict(channels=channels,threshold=threshold)
