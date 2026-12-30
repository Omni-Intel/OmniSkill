"""Sample application using only quality, never a capture server or raw data."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import eeg_input

def get_eeg_requirements():
    return eeg_input.load(HERE/'eeg-input.json')

class Processor:
    def __init__(self):
        self.spec=get_eeg_requirements()
    def add(self,status):
        spec=self.spec
        missing={site.upper() for g in spec['regions'] for site in g['sites']}
        valid=[row for row in status['channels'] if row['valid'] is True]
        missing.difference_update(row['site'].upper() for row in valid)
        reason=''
        if not status['connected']:reason='尚未连接'
        elif status['active']=='replay':reason='回放点位未核实，仅查看质量'
        elif spec['reference'] is not None:reason='当前未核实参考方式，不能判断兼容'
        elif missing:reason='缺少有效点位 '+'、'.join(sorted(missing))
        elif status['hz']<spec['min_hz']:reason='当前采样率不满足要求'
        elif not valid or (spec['mode']=='all' and len(valid)!=len(status['channels'])):
            reason='请检查通道质量'
        elif not status['ready']:reason=status['reason'] or '等待稳定信号'
        return dict(status,ready=not reason,reason=reason)

if __name__=='__main__':
    from runtime_home import launch
    launch(HERE,Processor().add)
