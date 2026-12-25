"""Manage the pinned CPU encoder independently from the offline Skill."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
import omni_encoder as oe

ARCHIVE = '391900cccf9e7239f914f6baa775a829b6d9d741069033ba9e74a41ecafd6246'
SOURCE = 'https://codeload.github.com/Omni-Intel/OmniEEG-0.1/tar.gz/'+oe.CODE


def run(cmd):
    subprocess.run(list(map(str,cmd)),check=True,stdout=sys.stderr)


CRT = 'msvc_runtime-14.51.36231-cp312-cp312-win_amd64.whl'
CRT_URL = 'https://files.pythonhosted.org/packages/98/33/be9ef68901200813fc174a06758b4ae48ca4eb58fa783280dd879d5fd048/'+CRT
CRT_HASH = '89f70d1a37bb64164cdb09d02dd82d6b1400e1310be2995b4ed5a9f23efe2222'


def ensure_windows_runtime(wheels):
    # PyTorch includes sys.exec_prefix/Library/bin in its DLL search path.
    if os.name != 'nt':
        return
    import ctypes
    try:
        ctypes.WinDLL('msvcp140.dll',winmode=0x800)  # System32
        return
    except OSError:
        pass
    import sysconfig
    if sysconfig.get_platform() != 'win-amd64':
        raise ValueError('Install the Microsoft Visual C++ runtime for this architecture first')
    with tempfile.TemporaryDirectory(dir=oe.HOME) as tmp:
        wheel=(wheels or Path(tmp))/CRT
        if wheels is None:
            with urllib.request.urlopen(CRT_URL,timeout=90) as r, wheel.open('wb') as w:
                shutil.copyfileobj(r,w)
        elif not wheel.is_file():
            raise ValueError('Missing Visual C++ runtime. Add '+CRT+' to --wheels or install Microsoft VC++ x64')
        oe.verify(wheel,CRT_HASH)
        dest=oe.HOME/'venv'/'Library'/'bin'
        dest.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(wheel) as archive:
            for entry in archive.namelist():
                if not entry.startswith('msvc_runtime-14.51.36231.data/data/') or not entry.endswith('.dll') or entry.count('/')!=2:
                    continue
                staged=Path(tmp)/Path(entry).name
                staged.write_bytes(archive.read(entry))
                os.replace(staged,dest/staged.name)


def available():
    if not oe.PYTHON.is_file():
        return False
    try:
        run([oe.PYTHON,'-IB','-c',
             "import torch, scipy.signal, omnieeg, huggingface_hub; assert omnieeg.__version__=='0.1.0'"])
        return True
    except (OSError,subprocess.CalledProcessError):
        return False


MODEL = 'OmniEEG-0.1-Large'


# The assistant maps a stated goal to a task. A candidate is not a loaded decoder.
TASKS = {
    'raw': (None, 'display', '按实际采样率显示原始波形，验证计数、通道和断流清空。无需模型或个体校准。'),
    'bandpower': ('Welch PSD', 'signal_processing', '计算约定频段的功率占比，核对电极位置、伪迹与对照条件。只报告节律变化。'),
    'motor-imagery': ('CSP + LDA', 'train_validate', '先做左右手二分类，需运动区通道、同步试次标签和独立场次复测。'),
    'ssvep': ('CCA', 'validate', '比较枕区信号与已知刺激频率及谐波的相关性，需核对刺激时序并测试无目标时的误触。'),
    'erp': ('Regularized LDA', 'train_validate', '按事件对齐目标和非目标试次，验证触发延迟并按场次留出测试。'),
    'emotion': ('Bandpower + linear SVM', 'train_validate', '先限定一个自评维度，按本人同步评分训练，跨场次验证。刺激类别不能代替自评。'),
    'attention': ('Logistic regression', 'train_validate', '用任务探针的走神报告定义标签，比较行为基线和加入脑电特征后的误报与漏报。'),
    'fatigue': ('Logistic regression', 'train_validate', '先明确疲劳自评或反应时指标，按场次验证，并排除动作伪迹。'),
    'classification': (None, 'clarify', '需要区分哪些类别，怎样获得独立标签？'),
}
ALIASES = {'waveform':'raw', 'alpha':'bandpower', 'motor_imagery':'motor-imagery',
           'mi':'motor-imagery', 'p300':'erp', 'focus':'attention', 'embedding':'encoder',
           'similarity':'encoder', 'omnieeg':'encoder'}


# Versioned upstream source distributions, not fitted EEG classifiers.
PACKAGES = {
    'mne': 'https://files.pythonhosted.org/packages/49/95/7f452591f863ca9d5a98b171ca6d2b3c357e94ca02e02a87149776a7db8e/mne-1.8.0.tar.gz',
    'scikit-learn': 'https://files.pythonhosted.org/packages/9e/a5/4ae3b3a0755f7b35a280ac90b28817d1f380318973cff14075ab41ef50d9/scikit_learn-1.6.1.tar.gz',
    'scipy': 'https://files.pythonhosted.org/packages/ae/00/48c2f661e2816ccf2ecd77982f6605b2950afe60f60a52b4cbbc2504aa8f/scipy-1.13.1.tar.gz',
}
IMPLEMENTATIONS = {
    'bandpower': ('scipy',),
    'motor-imagery': ('mne','scikit-learn'),
    'ssvep': ('scikit-learn',),
    'erp': ('scikit-learn',),
    'emotion': ('scipy','scikit-learn'),
    'attention': ('scikit-learn',),
    'fatigue': ('scikit-learn',),
}
WEIGHT_BASE = f'https://huggingface.co/{oe.MODEL_ID}/resolve/{oe.REVISION}/'


def recommend(use=None, commercial=False):
    key = (use or '').strip().lower()
    task = ALIASES.get(key, key)
    if task != 'encoder' or commercial:
        if task == 'encoder':
            name, action, reason = None, 'check_license', '先用频带特征相似度作对照。商用须另核许可，当前不推荐下载非商业权重。'
        else:
            name, action, reason = TASKS.get(task, (None, 'clarify', '应用需要分析什么，怎样确认结果正确？'))
        return dict(use=use, task=task, model=name, action=action, reason=reason,
                    download_kind='algorithm_source' if name else None,
                    download_urls={p:PACKAGES[p] for p in IMPLEMENTATIONS[task]} if name else {},
                    download=False, install_required=False, ready=False,
                    supported=[], commercial=commercial, tasks=[*TASKS, 'encoder'])
    status = inspect()
    parent = oe.HOME
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    free = shutil.disk_usage(parent).free
    if status['ready']:
        action, reason = 'reuse', '已校验本机 Large，可提取特征，不能直接识别心理状态。'
    elif 'model.safetensors' in status['invalid_or_missing'] and free < 1_380_000_000:
        action, reason = 'free_space', '空间不足，请先腾出权重、依赖和临时文件所需空间。'
    else:
        action, reason = 'ask_before_install', '可选用 Large 提取特征。全套权重约 1.38 GB，另需依赖和临时空间，安装前征得同意。'
    return dict(use=use, task=task, model=MODEL, action=action, reason=reason, download=False,
                install_required=not status['ready'], ready=status['ready'],
                source='https://huggingface.co/'+oe.MODEL_ID+'/tree/'+oe.REVISION,
                download_kind='pretrained_encoder', download_sha256=oe.ASSETS.copy(),
                download_urls={key:WEIGHT_BASE+key for key in oe.ASSETS},
                sizes_millions={'Large':282}, supported=['Large'], free_bytes=free,
                license='CC BY-NC 4.0', weights_dir=status['weights_dir'])


def inspect():
    failed = []
    for name,digest in oe.ASSETS.items():
        try:
            oe.verify(oe.WEIGHTS/name,digest)
        except (OSError,ValueError):
            failed.append(name)
    env = available()
    return dict(oe.status(),model=MODEL,invalid_or_missing=failed,environment_ready=env,
                ready=env and not failed,code_revision=oe.CODE,weights_dir=str(oe.WEIGHTS))


def prepare(confirm,bundle=None,wheels=None):
    if not confirm:
        raise ValueError('Installation requires --confirm after consent for dependencies and weights')
    plan = inspect()
    if plan['ready']:
        return dict(plan,changed=False)
    oe.HOME.mkdir(parents=True,exist_ok=True,mode=0o700)
    uv = shutil.which('uv')
    if not uv and os.name!='nt' and (Path.home()/'.local/bin/uv').is_file():
        uv = str(Path.home()/'.local/bin/uv')
    if wheels and not wheels.is_dir():
        raise ValueError('Wheel directory not found')
    if bundle:
        oe.verify(bundle/'repo.tar.gz',ARCHIVE)
        for name in plan['invalid_or_missing']:
            oe.verify(bundle/name,oe.ASSETS[name])
    if not plan['environment_ready']:
        if not oe.PYTHON.exists():
            if (oe.HOME/'venv').exists():
                raise ValueError('Incomplete venv directory. Back it up before retrying.')
            if uv:
                run([uv,'venv','--python','3.12',oe.HOME/'venv'])
            elif (3,10)<=sys.version_info[:2]<=(3,13):
                run([sys.executable,'-I','-m','venv',oe.HOME/'venv'])
            else:
                raise ValueError('Run with Python 3.12 or install uv first')
        ensure_windows_runtime(wheels)
    if not plan['environment_ready'] and not (os.name=='nt' and available()):
        with tempfile.TemporaryDirectory(dir=oe.HOME) as tmp:
            source = Path(tmp)/'omnieeg-0.1.0.tar.gz'
            cached = (bundle or oe.HOME)/'repo.tar.gz'
            if cached.is_file():
                shutil.copyfile(cached,source)
            else:
                with urllib.request.urlopen(SOURCE,timeout=120) as r, source.open('wb') as w:
                    shutil.copyfileobj(r,w)
            oe.verify(source,ARCHIVE)
            pip = [uv,'pip','install','--python',oe.PYTHON] if uv else [oe.PYTHON,'-I','-m','pip','install']
            if wheels:
                pip.extend(['--no-index','--find-links',wheels.resolve()])
            run([*pip,'scipy',source])
    if plan['invalid_or_missing']:
        oe.WEIGHTS.mkdir(exist_ok=True)
        staging = oe.HOME/'download'
        if bundle:
            staging.mkdir(exist_ok=True)
            for name in plan['invalid_or_missing']:
                shutil.copyfile(bundle/name,staging/name)
        else:
            run([oe.PYTHON,'-IB','-c',
                 'from huggingface_hub import snapshot_download; import sys; '
                 'snapshot_download(sys.argv[1],revision=sys.argv[2],local_dir=sys.argv[3],allow_patterns=sys.argv[4:],force_download=True)',
                 oe.MODEL_ID,oe.REVISION,staging,*plan['invalid_or_missing']])
        for name in plan['invalid_or_missing']:
            oe.verify(staging/name,oe.ASSETS[name])
        for name in plan['invalid_or_missing']:
            os.replace(staging/name,oe.WEIGHTS/name)
    final = inspect()
    if not final['ready']:
        raise ValueError('Model environment verification failed')
    return dict(final,changed=True)
