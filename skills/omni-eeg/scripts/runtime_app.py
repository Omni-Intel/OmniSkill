"""Local backend entry. Run with python3 runtime_app.py."""
import sys
from pathlib import Path

if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parent))
from runtime_client import batches


def on_samples(frame):
    # Replace with application logic. Each row contains one sample in μV.
    if frame is None:
        print('信号不可用，清空旧数据并暂停反馈。',flush=True)
        return
    source = {'sdk':'真机','virtual':'虚拟','brainflow':'BrainFlow','replay':'公开回放'}[frame['source']]
    print(f"{source} · {frame['hz']} Hz · {len(frame['names'])} 通道 · "
          f"收到 {len(frame['rows'])} 行 · 游标 {frame['cursor']}",flush=True)


def run(address,token=None,consume=on_samples):
    try:
        for frame in batches(address,token):
            consume(frame)
    finally:
        consume(None)


class Analysis:
    def add(self,frame):
        # Replace this with the app's own processing. A fresh instance is made on gaps.
        if frame.get('segment'):
            return dict(mode='live',source=frame['level']+' · '+(frame['dataset'] or '模拟')+' · '+frame['meaning'],
                        value='标注 · '+frame['segment']['label'],
                        note=f"{frame['hz']} Hz · {len(frame['names'])} 通道 · {frame['cursor']} 个样本 · 非识别结果")
        return dict(mode='live',source={'sdk':'真实设备','virtual':'虚拟设备','brainflow':'BrainFlow','replay':'公开回放'}[frame['source']],
                    value=f"{frame['cursor']} 个样本",note=f"{frame['hz']} Hz · {len(frame['names'])} 通道")


if __name__=='__main__':
    from runtime_home import launch
    label=Path(__file__).with_name('app-name.txt')
    launch(label.read_text(encoding='utf8').strip() if label.exists() else label.parent.name,Analysis,'runtime_app.html')
