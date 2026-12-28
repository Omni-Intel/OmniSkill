"""Local backend entry. Run with python3 runtime_app.py."""
import sys
from pathlib import Path

if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parent))
from runtime_client import batches
import eeg_input


def get_eeg_requirements():
    return eeg_input.load(Path(__file__).with_name('eeg-input.json'))


def on_samples(frame):
    # Replace with application logic. Each row contains one sample in μV.
    if frame is None:
        print('信号不可用，清空旧数据并暂停反馈。',flush=True)
        return
    source = {'sdk':'真机','virtual':'虚拟','brainflow':'BrainFlow','replay':'公开回放'}[frame['source']]
    print(f"{source} · {frame['hz']} Hz · {len(frame['names'])} 通道 · "
          f"收到 {len(frame['rows'])} 行 · 游标 {frame['cursor']}",flush=True)


def run(address,token=None,consume=on_samples):
    adapter=eeg_input.Input(get_eeg_requirements())
    try:
        for frame in batches(address,token):
            adapter.accept(frame,consume)
    finally:
        consume(None)


class Analysis:
    def __init__(self):
        self.input=eeg_input.Input(get_eeg_requirements())
        self.processor=Processor()

    def add(self, frame):
        return self.input.accept(frame, self.on_input)

    def on_input(self, frame):
        if frame is None:
            self.processor=Processor()
            return dict(mode='waiting',note=self.input.reason or '映射变更，重新校准')
        return self.processor.add(frame)


class Processor:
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
