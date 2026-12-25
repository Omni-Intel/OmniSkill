"""Shared two-second quality and baseline policy. No storage or device access."""
import math
import statistics
import brain_reference as ref
import signal_io

WINDOWS = 10
TTL = 5
METHOD = 'median-10x2s-mains-v2'


def clean(block):
    # Exact 2 s windows span an integer number of 50/60 Hz cycles.
    hz = block['hz']
    size = 2*hz
    waves = [[fn(2*math.pi*f*i/hz) for i in range(size)]
             for f in (50,60) if 2*f<hz for fn in (math.cos,math.sin)]
    flags = {}
    ratios = []
    data = []
    for i,ch in enumerate(block['data'],1):
        mean = sum(ch)/size
        y = [x-mean for x in ch]
        power = sum(x*x for x in y)
        if power<.01*size or power>22500*size or max(y)-min(y)>500:
            flags[i]='flat_or_range'
        if max(abs(x-z) for x,z in zip(y,y[1:]))>120:
            flags[i]='abrupt_step'
        removed = 0
        for wave in waves:
            amp = 2*sum(x*w for x,w in zip(y,wave))/size
            removed += amp*amp*size/2
            y = [x-amp*w for x,w in zip(y,wave)]
        ratio = min(1,removed/(power or 1))
        if ratio>.35:
            flags[i]='mains'
        ratios.append(ratio)
        data.append(y)
    return dict(block,data=data),dict(channel_flags={str(k):v for k,v in flags.items()},
        max_mains_ratio=round(max(ratios),5),usable_channels=len(data)-len(flags))


class Baseline:
    def __init__(self):
        self.pairs = []
        self.layout = None

    def push(self, block):
        hz = block['hz']
        shape = (hz, tuple(block['channels']))
        if self.layout != shape:
            self.pairs.clear()
            self.layout = shape
        valid = (not block['gaps'] and len(block['t']) == 2 * hz
                 and all(math.isfinite(t) for t in block['t'])
                 and all(0<b-a<1.5/hz for a,b in zip(block['t'],block['t'][1:]))
                 and len(block['data']) == len(shape[1]) > 0
                 and all(len(col) == 2 * hz and all(map(math.isfinite, col))
                         for col in block['data']))
        self.cleaned = None
        detail = {}
        bad = []
        if valid:
            self.cleaned,detail = clean(block)
            bad = sorted(set(ref.suspect(block)) | set(map(int,detail['channel_flags'])))
        if not valid or bad:
            self.pairs.clear()
            return dict(quality='poor', reason='poor_signal' if bad else 'invalid_window',
                        diagnostics=detail,suspect_channels=bad, baseline_windows=0)
        pair = signal_io.features(self.cleaned)[0]['bands'][2:4]
        if len(self.pairs) < WINDOWS:
            self.pairs.append(pair)
        if len(self.pairs) < WINDOWS:
            return dict(quality='pass', diagnostics=detail, reason='calibrating', baseline_windows=len(self.pairs))
        baseline = [statistics.median(x) for x in zip(*self.pairs)]
        return dict(quality='pass', diagnostics=detail, reason='ready', baseline_windows=WINDOWS,
                    layout=[hz,list(shape[1])],
                    baseline_mad_pp=[round(100*statistics.median(abs(x-b) for x in col),4)
                                     for col,b in zip(zip(*self.pairs),baseline)],
                    bands=pair, baseline=baseline,
                    alpha_delta_pp=round(100*(pair[0]-baseline[0]), 3),
                    beta_delta_pp=round(100*(pair[1]-baseline[1]), 3))


class Stream:
    def __init__(self, source, session):
        self.source = source
        self.session = session
        self.seq = 0
        self.reset('connecting')

    def reset(self, reason):
        self.estimator = Baseline()
        self.latest = dict(reason=reason, quality='unknown', baseline_windows=0)
        self.at = None

    def push(self, block, now):
        if self.at is not None and not 0 <= now-self.at < TTL:
            self.reset('stale')
        self.latest = self.estimator.push(block)
        self.at = now
        self.seq += 1

    def read(self, now):
        if self.at is not None and not 0 <= now-self.at < TTL:
            self.reset('stale')
        result = dict(schema='omni.state.v1', source=self.source, session_id=self.session,
                      sequence=self.seq, measured_at=self.at,
                      expires_at=self.at+TTL if self.at is not None else None,
                      baseline_method=METHOD, method=ref.METHOD, probability=None,
                      confidence=None, **self.latest)
        result['abstain'] = result['reason'] != 'ready'
        result['decision'] = 'stop' if result['abstain'] else 'features_only'
        return result
