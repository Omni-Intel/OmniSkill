"""One local reference per OS account and source. Never store samples."""
import hashlib
import json
import os
import statistics
import tempfile
import time
from pathlib import Path

import signal_io

SECONDS = 20
METHOD = 'relative-power-1-45hz-v1'


def root():
    return Path.home()/'.quanyu-eeg'/'agent'


def file(port):
    return root()/('sdk.json' if port else 'demo.json')


def prepare():
    root().mkdir(parents=True, mode=0o700, exist_ok=True)
    if root().is_symlink() or getattr(root(),'is_junction',lambda:False)():
        raise ValueError('目录不可用')
    if os.name=='nt':
        return
    if root().stat().st_uid != os.getuid():
        raise ValueError('目录不可用')
    root().chmod(0o700)


def generation():
    try:
        return (root()/'access').read_text()
    except FileNotFoundError:
        return 'open:initial'


def write(path, data):
    prepare()
    with tempfile.NamedTemporaryFile('w', dir=root(), delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def switch(action):
    write(root()/'access',action+':'+os.urandom(12).hex())


def suspect(s):
    return [i+1 for i,x in enumerate(s['data'])
            if not (0.1 < statistics.pstdev(x) < 150) or max(x)-min(x)>500]


def signature(port):
    return hashlib.sha256((port or 'demo').encode()).hexdigest()


def build(port, stream):
    hz = stream['hz']
    if stream['gaps'] or len(stream['t']) != SECONDS*hz:
        raise ValueError('片段不完整')
    for i in range(0,SECONDS*hz,2*hz):
        if suspect({'data':[ch[i:i+2*hz] for ch in stream['data']]}):
            raise ValueError('有异常窗口')
    bands = [b['bands'] for b in signal_io.features(stream)]
    return dict(method=METHOD, endpoint=signature(port), hz=hz, channels=len(stream['data']),
                recorded=int(time.time()), windows=len(bands),
                median=[statistics.median(b[k] for b in bands) for k in (2,3)])


def read(port, stream):
    try:
        data = json.loads(file(port).read_text())
        if (data['method'] != METHOD or data['endpoint'] != signature(port)
                or data['hz'] != stream['hz'] or data['channels'] != len(stream['data'])
                or data['windows'] != SECONDS//2):
            return 'incompatible'
        if not 0 <= time.time()-data['recorded'] <= 86400:
            return 'expired'
        a,b = data['median']
        if not (0 <= a <= 1 and 0 <= b <= 1):
            return 'invalid'
        return data
    except FileNotFoundError:
        return 'missing'
    except (OSError,ValueError,KeyError,TypeError):
        return 'invalid'


def manage(action, port, approve, capture):
    if action in ('pause','resume'):
        if action == 'resume' and not approve('恢复本机全域 Agent 服务的访问入口？真机读取仍需另行授权。'):
            return '保持原有设置。'
        switch(action)
        return '所有本机助手已暂停，后续请求将被拒绝。' if action=='pause' else '已恢复入口，真机需重新授权。'
    if action == 'forget':
        if port and not approve('删除本账号真机参考摘要？无法撤回已发给助手的结果。'):
            return '已取消。'
        file(port).unlink(missing_ok=True)
        return '本地参考已清除。'
    before = generation()
    if before.startswith('pause:'):
        return '已暂停，未采集。'
    if port and not approve('请保持睁眼安静坐好。采集全域八导 20 秒，替换本账号此前的真机参考。仅保存频段中位数、时间、采样参数和端点摘要到本机，不保留波形。其他助手比较时需单独确认。'):
        return '未同意，未采集。'
    if generation()!=before:
        return '访问设置已改变，未采集。'
    stream = capture(port,SECONDS) if port else signal_io.sim('omni-demo',SECONDS,17)
    data = build(port,stream)
    if generation()!=before:
        return '访问设置已改变，未保存。'
    write(file(port),json.dumps(data))
    return ('真机' if port else '模拟')+'参考已保存。限 24 小时内同一人、相同佩戴和睁眼条件下比较。'
