"""Optional OmniEEG-0.1 raw-window encoder. No networking or task classifier."""
import hashlib
import math
import os
from pathlib import Path
import sys
import time

MODEL_ID = 'omni-intel/OmniEEG-0.1'
REVISION = '4df0dc8eccec1e476e7a196f7846c6a89b6b9f7e'
CODE = '4f3d64c0f849d8be078e02cd84c3d822178ffa89'
HOME = Path.home()/'.quanyu-eeg'/'models'/'OmniEEG-0.1'
WEIGHTS = HOME/'weights'
PYTHON = HOME/'venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
ASSETS = {
    'model.safetensors':'0026d3b6f6040ec5efee23f569094b45c60c0cf831a98f0f4ddef57c78f61db8',
    'brain_atlas_forward.safetensors':'e8cc7a7eb1fe8a8deca715d3cc160529559a210aefe93a7a02d038666e9a7c90',
    'config.json':'9c05d08ddc4929b458c50125c395ec6e08bfface08b72fbd1102d2cb1ce69982',
    'brain_atlas_meta.json':'062d1136bb881b2679f6979a922762eb6e30c78a7396f54e9e80449b9b5debc1',
}
# Synthetic fixtures only. No hardware channel numbering is implied.
DEMO8 = ('Fp1','Fp2','C3','C4','P3','P4','O1','O2')


def verify(path, expected):
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for part in iter(lambda:f.read(4*1024*1024),b''):
            digest.update(part)
    if digest.hexdigest()!=expected:
        raise ValueError('OmniEEG asset verification failed: '+path.name)


def status():
    missing = [key for key in ASSETS if not (WEIGHTS/key).is_file()]
    return dict(id=MODEL_ID,revision=REVISION,assets_present=not missing,missing=missing,
                isolated_python=PYTHON.is_file(),task_head=False,license='CC BY-NC 4.0')


def channels_for(args):
    if args.command=='live':
        if not args.channels:
            raise ValueError('Real EEG requires --channels with the verified electrode order')
        names = tuple(n.strip() for n in args.channels.split(','))
        count = {'ganglion':4,'daisy':16}.get(args.board,8)
        if len(names)!=count or not all(names):
            raise ValueError('Electrode count must match the selected device')
        return names
    return ('O1','O2') if getattr(args,'device',None)=='headband' else DEMO8


def interpreter():
    if PYTHON.is_file():
        return str(PYTHON)
    return sys.executable


class Encoder:
    def __init__(self, names):
        t0 = time.perf_counter()
        for file,digest in ASSETS.items():
            verify(WEIGHTS/file,digest)
        os.environ['HF_HUB_OFFLINE']='1'
        import torch
        import numpy as np
        from omnieeg import OmniEEG, resolve_channel_positions
        from scipy.signal import resample_poly
        self.names = tuple(names)
        pos = resolve_channel_positions(self.names,strict=True)
        if len(torch.unique(pos,dim=0))!=len(self.names):
            raise ValueError('Repeated electrode positions')
        self.torch, self.np, self.resample = torch,np,resample_poly
        torch.set_num_threads(min(4,os.cpu_count() or 1))
        self.model = OmniEEG.from_pretrained(WEIGHTS,device='cpu',local_files_only=True).eval()
        self.params = sum(p.numel() for p in self.model.parameters())
        with torch.inference_mode():
            self.pos,self.atlas = self.model.encode_layout(channel_names=self.names)
        self.load_ms = round(1000*(time.perf_counter()-t0),1)
        self.calls = 0
        self.reset()

    def reset(self):
        self.reference = None
        self.vector = None
        self.ref_seq = None

    def encode(self,block,seq):
        """Keep current and reference vectors in process. Publish only scalar summaries."""
        begin = time.perf_counter()
        np,torch = self.np,self.torch
        hz = block['hz']
        x = np.asarray(block['data'],dtype=np.float32)
        if not isinstance(hz,int) or x.shape!=(len(self.names),hz*2) or not np.isfinite(x).all():
            raise ValueError('Expected one complete finite two-second window in montage order')
        if hz!=200:
            gcd = math.gcd(hz,200)
            x = self.resample(x,200//gcd,hz//gcd,axis=-1)
        if x.shape!=(len(self.names),400):
            raise ValueError('Invalid resampled length')
        tensor = torch.from_numpy(np.ascontiguousarray(x[None],dtype=np.float32))
        with torch.inference_mode():
            pooled = self.model.extract_features(tensor,pos_mri=self.pos,atlas_prior=self.atlas,pool='mean')
            self.calls += 1
            if tuple(pooled.shape)!=(1,1024) or not torch.isfinite(pooled).all().item():
                raise ValueError('Invalid encoder output')
            vec = pooled[0].float().cpu().numpy().copy()
        norm = float(np.linalg.norm(vec))
        if not math.isfinite(norm) or norm<=1e-8:
            raise ValueError('Degenerate embedding')
        self.vector = vec/norm
        if self.reference is None:
            self.reference = self.vector.copy()
            self.ref_seq = seq
        cosine = float(np.clip(self.vector @ self.reference,-1,1))
        return dict(id=MODEL_ID,revision=REVISION,dimensions=1024,input_hz=hz,model_hz=200,
                    samples=400,reference_sequence=self.ref_seq,cosine_to_reference=round(cosine,7),
                    inference_ms=round(1000*(time.perf_counter()-begin),2))
