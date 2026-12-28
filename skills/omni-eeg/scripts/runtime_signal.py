"""Causal desktop EEG views. No dependencies, model inference or acquisition."""
from collections import deque
from math import cos, exp, isfinite, pi, tan

EYE, MUSCLE, MOTION, RAIL, FLAT, LOST, SETTLING = (1, 2, 4, 8, 16, 32, 64)
UNCERTAIN = 128
REASONS = {EYE:'ocular', MUSCLE:'muscle', MOTION:'motion', RAIL:'saturation',
           FLAT:'flatline', LOST:'unrecoverable', SETTLING:'settling', UNCERTAIN:'uncertain'}
INVALID = RAIL | FLAT | LOST | SETTLING


def coefficients(hz, mains):
    # Port of runtime_view.html guiChannel / OmniBCI GUI SignalFilter.
    # The HP pair rejects DC. Leave transition room on low-rate streams.
    for highpass, cutoff in ((True, 1), (False, min(50, .45*hz))):
        k = tan(pi*cutoff/hz)
        q = k*k
        for angle in (pi/8, 3*pi/8):
            damping = 2*k*cos(angle)
            a = 1+damping+q
            b = (1 if highpass else q)/a
            yield b, (-2 if highpass else 2)*b, 2*(q-1)/a, (1-damping+q)/a
    width = tan(pi*1.6/hz)
    for f in range(mains, hz, mains):
        if f >= hz/2:
            break
        c = -2*cos(2*pi*f/hz)/(1+width)
        yield 1/(1+width), c, c, (1-width)/(1+width)


class Burst:
    """A high level only becomes actionable after a distinct onset."""
    def __init__(self, hz, threshold, ratio, hold, limit, paired=False):
        self.threshold, self.ratio = threshold, ratio
        self.paired = paired
        self.hold, self.limit = round(hold*hz), round(limit*hz)
        self.width = max(1,round(.1*hz))
        self.peaks = deque(maxlen=14)
        self.count = self.age = self.left = 0
        self.peak = self.reference = 0.

    def step(self, level):
        self.peak = max(level,self.peak)
        self.count += 1
        if self.count == self.width:
            self.peaks.append(self.peak)
            self.count = self.peak = 0
            # Keep the preceding 1.2 s of peaks, excluding the last 200 ms
            # so that an event's own rising edge cannot mask its onset.
            if len(self.peaks)==self.peaks.maxlen:
                # A single prior step should not hide its return edge.
                earlier = list(self.peaks)[:-2]
                self.reference = sorted(earlier)[-2] if self.paired else max(earlier)

        high = level > self.threshold
        if not self.left and high and len(self.peaks)==self.peaks.maxlen and level>self.reference*self.ratio:
            self.age = 0
            self.left = self.hold
        if self.left:
            self.age += 1
            self.left = self.hold if high and self.age<self.limit else self.left-1
        return bool(self.left), high and not self.left


class Channel:
    def __init__(self, hz, stages):
        self.hz, self.stages = hz, stages
        self.slow = 1-exp(-2*pi*4/hz)
        self.energy = 1-exp(-1/(.06*hz))
        self.reset()

    def reset(self):
        self.delay = [[0., 0.] for _ in self.stages]
        self.previous = self.offset = None
        self.low = self.power = self.last = self.older = 0.
        self.lost = self.flat = self.motion = self.tail = self.tail_hold = 0
        self.eye = Burst(self.hz,45,1.7,.18,.5)
        self.muscle = Burst(self.hz,18**2,1.7**2,.08,1.1)
        self.step_edge = Burst(self.hz,120,2,.05,.05,paired=True)
        self.warmup = int(self.hz*3.33)+1

    def step(self, x):
        if not isfinite(x) or abs(x) >= 187499:
            self.reset()
            return None, None, RAIL if isfinite(x) else LOST
        if self.previous is None:
            self.offset = self.previous = x
        delta = abs(x-self.previous)
        self.previous = x
        self.flat = self.flat+1 if delta == 0 else 0
        if delta > 1000:
            self.lost = int(self.hz*3.33)+1

        # Subtract initial DC for the same steady-state start as guiChannel.
        y = x-self.offset
        for (b, c, a1, a2), state in zip(self.stages, self.delay):
            out = b*y+state[0]
            state[0] = c*y-a1*out+state[1]
            state[1] = b*y-a2*out
            y = out

        # Slow large deflections, sustained fast curvature and abrupt steps
        # are proxies only. Hold briefly through zero crossings.
        self.low += self.slow*(y-self.low)
        curvature = (y-2*self.last+self.older)*(self.hz/250)**2
        self.power += self.energy*(curvature*curvature-self.power)
        self.older, self.last = self.last, y
        # A raw step alone may be mains interference removed by the notches.
        edge,_ = self.step_edge.step(delta)
        if (edge and abs(y)>100) or delta>1000:
            self.motion = int(.6*self.hz)
            # A confirmed step can leave a slow HP transient after the edge.
            # Only reduce this tail if the pre-step background was quiet.
            if self.eye.reference < self.eye.threshold or self.tail:
                self.tail = int(.9*self.hz)
        else:
            self.motion = max(0,self.motion-1)
        self.tail = max(0,self.tail-1)
        if self.tail and abs(self.low)>self.eye.threshold:
            self.tail_hold = int(.15*self.hz)
        else:
            self.tail_hold = max(0,self.tail_hold-1)
        eye,slow_unknown = self.eye.step(abs(self.low))
        muscle,fast_unknown = self.muscle.step(self.power)
        flags = 0
        clean = y
        if self.motion:
            flags |= MOTION
            clean *= .35
        elif self.tail and self.tail_hold:
            flags |= MOTION
            clean -= .85*self.low
        else:
            if eye:
                flags |= EYE
                clean -= .85*self.low
            if muscle:
                flags |= MUSCLE
                clean = .4*clean+.6*(.15 if eye else 1)*self.low
            if not flags and (slow_unknown or fast_unknown):
                flags |= UNCERTAIN
        if self.lost:
            self.lost -= 1
            flags |= LOST
        if self.warmup:
            self.warmup -= 1
            flags |= SETTLING
        if self.flat >= self.hz/2:
            flags |= FLAT
        if abs(y)>500:
            flags |= LOST
        return y, None if flags & INVALID else clean, flags


class Pipeline:
    """One bounded, acquisition-ordered history per mains setting."""
    def __init__(self, hz, mains, names):
        if not 8 <= hz <= 8192:
            raise ValueError('Unsupported processing rate')
        stages = list(coefficients(hz, mains))
        self.channels = [Channel(hz, stages) for _ in names]
        self.history = deque(maxlen=5*hz)
        self.settings = dict(highpass_hz=1, lowpass_hz=min(50,.45*hz), mains_hz=mains,
                             notch_hz=list(range(mains,(hz+1)//2,mains)), bandwidth_hz=1.6)

    def push(self, row, reset=False):
        if reset:
            for ch in self.channels:
                ch.reset()
        self.history.append(tuple(zip(*(ch.step(x) for ch,x in zip(self.channels,row)))))

    def read(self, mode, count):
        frames = list(self.history)[-count:] if count else []
        result = dict(mode=mode, processing=self.settings,
                      rows=[f[0 if mode=='filtered' else 1] for f in frames])
        if mode=='cleaned':
            result.update(flags=[f[2] for f in frames], flag_names=REASONS)
        return result


def quality(flags, names):
    summary = []
    for i,name in enumerate(names):
        combined = 0
        for row in flags:
            combined |= row[i]
        valid = bool(flags) and not combined & INVALID
        score = (0 if not valid else
                 .35 if combined & MOTION else
                 .6 if combined & (EYE|MUSCLE) else
                 .8 if combined & UNCERTAIN else 1)
        summary.append(dict(name=name, valid=valid, score=score,
                            reasons=[v for k,v in REASONS.items() if combined & k]))
    return summary
