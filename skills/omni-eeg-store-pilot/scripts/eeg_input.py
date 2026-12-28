"""Omni input v1: portable requirements, session-local channel evidence."""
import json
import math
from pathlib import Path

DEFAULT = dict(schema='omni.input.v1', mode='all', regions=[], min_hz=1, reference=None)
# Supported scalp labels, not anatomical localization or a default wiring diagram.
SITES = ('Fp1 Fpz Fp2 AF7 AF3 AFz AF4 AF8 F7 F5 F3 F1 Fz F2 F4 F6 F8 '
         'FT7 FC5 FC3 FC1 FCz FC2 FC4 FC6 FT8 T7 C5 C3 C1 Cz C2 C4 C6 T8 '
         'TP7 CP5 CP3 CP1 CPz CP2 CP4 CP6 TP8 P7 P5 P3 P1 Pz P2 P4 P6 P8 '
         'PO7 PO3 POz PO4 PO8 O1 Oz O2 Iz A1 A2 M1 M2').split()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(value):
    return isinstance(value, str) and 0 < len(value) <= 64 and value == value.strip() and value.isprintable()


def validate(spec):
    require(isinstance(spec, dict) and set(spec) == set(DEFAULT) and spec['schema'] == DEFAULT['schema'],
            '需要完整的 omni.input.v1 声明')
    require(type(spec['min_hz']) is int and spec['min_hz'] > 0, '最低采样率无效')
    require(spec['reference'] is None or text(spec['reference']), '参考方式无效')
    groups = spec['regions']
    require(isinstance(groups, list) and spec['mode'] == ('sites' if groups else 'all'), '请声明采集位置或明确选择 all')
    seen, labels = set(), set()
    for g in groups:
        require(isinstance(g, dict) and set(g) == {'region','sites'} and text(g['region'])
                and g['region'] not in labels, '脑区标签必须唯一')
        labels.add(g['region'])
        require(isinstance(g['sites'], list) and g['sites'], '缺少电极位置')
        for site in g['sites']:
            require(site in SITES and site not in seen, '未知或重复电极位置 '+str(site))
            seen.add(site)
    return spec


def load(path):
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), '缺少应用输入声明或路径无效')
    return validate(json.loads(path.read_text(encoding='utf8')))


def layout(names, sites, reference, evidence):
    require(isinstance(sites, dict) and all(k in SITES and text(v) and v in names for k,v in sites.items()),
            '请检查电极名和本次实际通道名')
    require(len(set(names)) == len(names) and len(set(sites.values())) == len(sites), '禁止同一通道绑定多个位置')
    require(reference is None or text(reference), '参考方式无效')
    require(evidence in ('confirmed','fixed','recording','synthetic'), '请注明接线依据')
    return dict(sites=sites, reference=reference, evidence=evidence)


def bind(spec, frame):
    """Return an ordered frame without mutating the shared batch."""
    validate(spec)
    names = frame['names']
    require(names and len(set(names)) == len(names), '通道名缺失或重复')
    require(frame['hz'] >= spec['min_hz'], '采样率不足')
    require(not frame.get('stale') and frame['rows'], '等待最新数据')
    if spec['mode'] == 'all' and spec['reference'] is None:
        return frame
    meta = frame.get('montage') or {}
    allowed = {'sdk':('fixed','confirmed'), 'brainflow':('fixed','confirmed'),
               'virtual':('synthetic',), 'replay':('recording',)}
    require(meta.get('evidence') in allowed.get(frame['source'], ()), '等待本次设备的电极位置确认')
    profile = layout(names, meta.get('sites'), meta.get('reference'), meta['evidence'])
    require(spec['reference'] in (None, profile['reference']), '参考方式不匹配或未确认')
    positions = [s for group in spec['regions'] for s in group['sites']]
    missing = [s for s in positions if s not in profile['sites']]
    require(not missing, '缺少采集位置 '+', '.join(missing))
    selected = [profile['sites'][s] for s in positions] or list(names)
    indices = [names.index(n) for n in selected]
    result = dict(frame, names=selected, positions=positions, montage=profile)
    for field in ('rows','flags'):
        if field in frame:
            require(all(len(row)==len(names) for row in frame[field]), '数据列数异常')
            result[field] = [[row[i] for i in indices] for row in frame[field]]
    if 'quality' in frame:
        q = {item['name']:item for item in frame['quality']}
        require(all(q.get(n,{}).get('valid') is True for n in selected), '所需通道质量不合格')
        result['quality'] = [q[n] for n in selected]
    require(all(x is not None and math.isfinite(x) for row in result['rows'] for x in row), '所需通道数据无效')
    return result


class Input:
    """Reset consumers on transitions, including layout changes without an epoch change."""
    def __init__(self, spec):
        self.spec = validate(spec)
        self.key = None
        self.reason = ''

    def accept(self, frame, consume):
        if frame is None:
            self.key = None
            self.reason = '等待新样本'
            return consume(None)
        try:
            mapped = bind(self.spec, frame)
        except (ValueError, KeyError, TypeError) as exc:
            self.key = None
            self.reason = str(exc)
            return consume(None)
        key = json.dumps([frame.get(k) for k in ('session_id','epoch','source','hz','names','montage')], sort_keys=True)
        if self.key is not None and (key != self.key or frame.get('gap')):
            consume(None)
        self.key = key
        self.reason = ''
        return consume(mapped)
