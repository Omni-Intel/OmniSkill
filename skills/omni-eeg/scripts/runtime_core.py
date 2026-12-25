"""One bounded producer. No transport, UI, or assistant dependencies."""
import contextlib
import secrets
import threading
import time
import brain_reference as ref
from neural_state import Stream
from runtime_policy import Grants, Trigger
from runtime_decoder import decode
import runtime_sources as src


class Runtime:
    def __init__(self, preset='omni-8ch', port=None, seconds=300, manual=False, board=None, decoder=None, encoder=None):
        if board and (not port or board not in ('cyton','daisy','ganglion')):
            raise ValueError('Board requires a serial port')
        if port is not None and not port.strip():
            raise ValueError('Empty device endpoint')
        self.lock = threading.RLock()
        self.done = threading.Event()
        self.generation = ref.generation()
        self.deadline = float("inf") if seconds is None else time.time()+seconds
        self.duration = seconds
        self.until = float("inf") if seconds is None else time.monotonic()+seconds
        self.failure = None
        self.grants = Grants(self.deadline)
        self.trigger = Trigger()
        self.changed = threading.Condition(self.lock)
        self.encoder = encoder
        self.embedding = None
        self.decoder = decoder
        self.decoded = None
        self.board = board
        self.port = port
        self.monitor = None
        self.manual = manual
        self.preset = board or ('omni-8ch' if port else preset)
        self.scene = 'normal'
        self.stream = Stream('brainflow' if board else 'sdk' if port else 'virtual', secrets.token_hex(10))

    def valid(self):
        if (time.monotonic() >= self.until or time.time() >= self.deadline or self.generation.startswith('pause:')
                or self.generation != ref.generation()):
            self.done.set()
        return not self.done.is_set()

    def tick(self):
        if self.scene != 'disconnect':
            frame = src.window(self.preset, self.scene, self.stream.seq)
            self.publish(frame)

    def publish(self, block):
        self.stream.push(block,time.time())
        raw = self.stream.read(time.time())
        if self.encoder is not None:
            self.embedding = None
            if raw['abstain']:
                self.encoder.reset()
            else:
                try:
                    self.embedding = self.encoder.encode(self.stream.estimator.cleaned,raw['sequence'])
                except Exception:
                    self.encoder.reset()
                    self.stream.reset('encoder_error')
                    raw = self.stream.read(time.time())
        self.stream.estimator.cleaned = None
        self.decoded = decode(self.decoder,raw)
        self.trigger.observe(raw)
        self.changed.notify_all()

    def action(self, cmd, body, token):
        with self.lock:
            scope = cmd if cmd in ('state','recall','events') else 'admin'
            if not self.valid() or not self.grants.allows(token,scope):
                raise PermissionError()
            if cmd=='grant':
                return self.grants.issue(body['name'],body['scopes'],body['seconds'])
            if cmd=='clients':
                return dict(clients=self.grants.listing())
            if cmd=='revoke':
                removed = self.grants.clients.pop(body['client_id'],None)
                self.changed.notify_all()
                return dict(revoked=bool(removed))
            if cmd in ('remember','bookmarks','recall','forget'):
                return self.memory.apply(cmd,self.handle('state'),body,self.encoder)
            return self.handle('state' if cmd=='events' else cmd)

    def handle(self, cmd):
        with self.lock:
            if cmd == 'stop':
                self.done.set()
            if not self.valid():
                self.stream.reset('stopped')
            elif cmd == 'state':
                pass
            elif self.port:
                raise ValueError('Controls disabled for SDK')
            elif cmd in src.SCENES:
                if self.scene == 'disconnect' and cmd not in ('reconnect','disconnect'):
                    raise ValueError('Reconnect first')
                if cmd in ('disconnect','reconnect'):
                    self.stream.reset('disconnected' if cmd == 'disconnect' else 'connecting')
                self.scene = 'normal' if cmd == 'reconnect' else cmd
                if self.monitor:
                    self.monitor.clear()
                else:
                    self.tick()
            elif cmd == 'step' and self.manual:
                self.tick()
            else:
                raise ValueError('Unknown operation')
            state = self.stream.read(time.time())
            state.update(device=self.preset, session_expires_at=self.deadline if self.duration is not None else None)
            if not self.port:
                state['scene'] = self.scene
                if self.scene in src.TAGS:
                    # Independent scripted input, never feed it into the decoder.
                    state['scene'] = 'scenario'
                    if not state['abstain']:
                        state['simulated_input'] = dict(code=self.scene,label=src.TAGS[self.scene],origin='scripted')
            state.update(decode(None,state) if state['abstain'] else self.decoded)
            if self.encoder is not None:
                if state['abstain']:
                    self.embedding = None
                    self.encoder.reset()
                elif self.embedding is not None:
                    state['foundation'] = self.embedding.copy()
                    if self.decoder is None:
                        state.update(model_reason='no_task_head',decision='embedding_only')
            state['trigger'] = self.trigger.observe(state)
            if not state['model_abstain']:
                state['decision']='decoded'
            if cmd!='state':
                self.changed.notify_all()
            return state

    def read_device(self):
        attempts = 0
        while self.valid():
            try:
                source = (src.brainflow_windows(self.board,self.port,self.duration,self.valid,self.monitor) if self.board
                          else src.live_windows(self.port,self.duration,self.valid,self.monitor))
                with contextlib.closing(source) as blocks:
                    for block in blocks:
                        with self.lock:
                            if not self.valid():
                                return
                            self.publish(block)
                return
            except Exception as exc:
                if not self.valid():
                    return
                if self.board or attempts >= 2:
                    raise
                import omnibci
                if not isinstance(exc,(omnibci.DisconnectedError,omnibci.DeviceTimeoutError,
                                      omnibci.TransportError)):
                    raise
                attempts += 1
                with self.changed:
                    if self.monitor:
                        self.monitor.clear()
                    self.stream.reset('reconnecting')
                    self.embedding = self.decoded = None
                    if self.encoder:
                        self.encoder.reset()
                    self.changed.notify_all()
                self.done.wait(min(attempts,max(0,self.until-time.monotonic())))

    def produce(self):
        try:
            if self.port:
                self.read_device()
            elif self.monitor:
                self.monitor.simulate(self)
            else:
                while self.valid():
                    with self.lock:
                        self.tick()
                    self.done.wait(2)
        except Exception as exc:
            self.failure = exc
        finally:
            self.done.set()
