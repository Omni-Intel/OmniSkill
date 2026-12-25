"""Per-user installation of the pinned, portable OmniBCI standard build."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

VERSION = '0.7.5'
ASSET = f'omnibci-gui_v{VERSION}_unified_x86_64-pc-windows-msvc.exe'
SHA256 = '1300a79d7d9b3f40453458b097d544a3c6b8a4c500dd218ceba1d00497be1d22'
REPO = 'Omni-Intel/omnibci-gui'


def verify(path):
    if (path.is_symlink() or not path.is_file() or path.stat().st_size != 10940416
            or hashlib.sha256(path.read_bytes()).hexdigest() != SHA256):
        raise ValueError(f'工作站文件与官方标准版不符，未覆盖、未启动。请核对 {path}')


def install(source, dest):
    # Windows rename refuses to replace a file created concurrently.
    verify(source)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / ASSET
        import ctypes
        # CopyFileW retains Windows security streams, including Zone.Identifier.
        if not ctypes.windll.kernel32.CopyFileW(str(source), str(stage), True):
            raise ctypes.WinError()
        verify(stage)
        stage.rename(dest)


def run(action):
    arch = os.environ.get('PROCESSOR_ARCHITEW6432') or platform.machine()
    if os.name != 'nt' or arch.lower() not in ('amd64', 'x86_64'):
        raise ValueError('此工作站包仅支持 Windows x64，未安装。')
    base = Path(os.environ['LOCALAPPDATA'])
    if not base.is_absolute():
        raise ValueError('无法确认当前用户的安装目录')
    dest = base / 'Programs' / 'OmniBCI' / ASSET
    cache = base / 'OmniSkill' / 'packages' / ASSET
    sources = [cache, Path.home() / 'Downloads' / ASSET]
    info = dict(version=VERSION, path=str(dest), installed=False,
                hardware_verified=False, launch_requested=False)
    if dest.exists() or dest.is_symlink():
        verify(dest)
    elif action == 'open':
        raise ValueError('尚未安装工作站，请先确认安装。')
    else:
        source = next((p for p in sources if p.exists() or p.is_symlink()), None)
        if source:
            verify(source)
        if action == 'status':
            info.update(offline_ready=bool(source), package=str(source or cache))
            print(json.dumps(info, ensure_ascii=False))
            return
        if action == 'install-confirmed':
            if not source:
                raise ValueError(f'没有离线包。请取得官方文件 {ASSET}，或确认从私有仓库下载。')
            install(source, dest)
        elif action == 'download-confirmed':
            if source:
                raise ValueError('已有本地包，请使用离线安装。')
            gh = shutil.which('gh.exe')
            if not gh or not Path(gh).is_absolute() or Path(gh).parent.resolve() == Path.cwd().resolve():
                raise ValueError('未找到可用 GitHub CLI，请向全域获取官方离线包。')
            with tempfile.TemporaryDirectory() as tmp:
                env = dict(os.environ, GH_PROMPT_DISABLED='1', GH_HOST='github.com')
                try:
                    subprocess.run([gh, 'release', 'download', 'v'+VERSION, '--repo',
                                    'github.com/'+REPO, '--pattern', ASSET, '--dir', tmp],
                                   cwd=tmp, env=env, check=True, timeout=180,
                                   stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                    raise ValueError('下载失败，请核对网络与私库权限或向全域获取离线包。') from exc
                install(Path(tmp) / ASSET, dest)
        else:
            raise ValueError('Windows 工作站请使用 status 或 open。')
        verify(dest)
    info['installed'] = True
    if action == 'open':
        os.startfile(str(dest))
        info['launch_requested'] = True
    print(json.dumps(info, ensure_ascii=False))
