"""Reproducible synthetic signals, never human state estimates."""
import math
import random
import signal_io
from starter import TAGS

SCENES = ('normal', 'alpha', 'beta', 'poor', 'dropout', 'disconnect', 'reconnect') + tuple(TAGS)
PRESETS = {'omni-8ch': (8, 250), 'headband': (2, 256), 'cyton': (8, 250)}


def virtual_names(preset):
    return [f'CH{k+1}' for k in range(PRESETS[preset][0])]


def virtual_layout(names):
    """Synthetic device declaration only. Never apply this to hardware or recordings of people."""
    positions='Fp1 Fp2 C3 C4 P3 P4 O1 O2 F3 F4 T7 T8 P7 P8 Fz Cz'.split()
    from eeg_input import SITES
    positions.extend(site for site in SITES if site not in positions)
    return dict(sites=dict(zip(positions,names)),reference=None,evidence='synthetic')


def window(preset, scene, seed):
    n, hz = PRESETS[preset]
    rng = random.Random(seed)
    a, b = {'alpha': (17, 4), 'beta': (4, 17)}.get(scene, (10, 10))
    rows = []
    for i in range(2*hz + int(scene == 'dropout')):
        t = i / hz
        if scene == 'dropout' and i == hz:
            continue
        values = [a*math.sin(20*math.pi*t+k) + b*math.sin(40*math.pi*t+k)
                  + rng.gauss(0, 2) for k in range(n)]
        if scene == 'poor':
            values[0] = 0
        rows.append([t, *values, '', ''])
    return signal_io.session(preset, '模拟', hz, virtual_names(preset), rows)


def live_windows(port, seconds, active=None, monitor=None):
    from omni_device import source
    kwargs={} if active is None else {'active':active}
    if monitor is not None and hasattr(monitor,'device_layout'):
        kwargs['on_layout']=monitor.device_layout
    with source(port, seconds, **kwargs) as (hz, channels, samples):
        rows = []
        for t, values in samples:
            if monitor is not None:
                monitor.push(hz,channels,values)
                if seconds is None:
                    continue
            rows.append([t, *values, '', ''])
            if len(rows) == hz*2:
                yield signal_io.session('OmniBCI-8CH', 'sdk', hz, channels, rows)
                rows = []


BOARDS = {'cyton':0, 'ganglion':1, 'daisy':2}


def serial_candidates(device):
    """Enumerate only. USB metadata does not identify the paired board."""
    try:
        from serial.tools.list_ports import comports
        from brainflow.board_shim import BoardShim
        BoardShim.get_sampling_rate(BOARDS[device])
    except (ImportError, OSError, RuntimeError) as exc:
        raise ValueError('请在 Runtime 的 Python 环境准备 BrainFlow 和 pyserial，重启 Runtime 后再扫描') from exc
    return {p.device: '候选串口 · '+p.device+' · '+(p.description or '未知设备')
            for p in comports() if p.device and not p.device.endswith(('Bluetooth-Incoming-Port','debug-console'))}


def brainflow_windows(device, port, seconds, active=None, monitor=None):
    """Optional third-party adapter. Read complete time-stamped blocks in order."""
    import time
    from brainflow.board_shim import BoardShim, BrainFlowInputParams
    board_id = BOARDS[device]
    params = BrainFlowInputParams()
    params.serial_port = port
    board = BoardShim(board_id,params)
    hz = BoardShim.get_sampling_rate(board_id)
    indices = BoardShim.get_eeg_channels(board_id)
    stamp = BoardShim.get_timestamp_channel(board_id)
    channels = ['CH%d'%(i+1) for i in range(len(indices))]
    board.prepare_session()
    try:
        board.start_stream()
        try:
            end = float("inf") if seconds is None else time.monotonic()+seconds
            last = None
            received = time.monotonic()
            while time.monotonic()<end and (active is None or active()):
                count = board.get_board_data_count()
                if monitor is not None:
                    if count >= 4*hz or time.monotonic()-received > 5:
                        raise ValueError('BrainFlow stream stalled')
                    if not count:
                        time.sleep(.02)
                        continue
                    data = board.get_board_data(count)
                    for sample in zip(*(data[j] for j in indices)):
                        values = list(map(float,sample))
                        if not all(map(math.isfinite,values)):
                            raise ValueError('Invalid EEG sample')
                        monitor.push(hz,channels,values)
                    received = time.monotonic()
                    continue
                if count < 2*hz:
                    time.sleep(.05)
                    continue
                if count >= 4*hz:
                    raise ValueError('Backlogged device stream')
                data = board.get_board_data(2*hz)
                rows = [[float(data[stamp][i]),*[float(data[j][i]) for j in indices],'','']
                        for i in range(2*hz)]
                if last is not None and not 0<rows[0][0]-last<1.5/hz:
                    raise ValueError('Non-contiguous board stream')
                last = rows[-1][0]
                yield signal_io.session(device,'brainflow',hz,channels,rows)
        finally:
            board.stop_stream()
    finally:
        board.release_session()
