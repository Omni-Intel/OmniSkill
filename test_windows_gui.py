"""Exercise a real signed-off release in an isolated Windows profile, without opening it."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parent / 'skills' / 'quanyu-eeg' / 'scripts'
sys.path.insert(0, str(root))
import windows_gui as gui


def verify(package):
    if os.name != 'nt':
        raise SystemExit('Run on Windows x64 with the official EXE as the only argument')
    gui.verify(package)
    with tempfile.TemporaryDirectory(prefix='Omni QA ') as folder:
        home = Path(folder)
        env = dict(os.environ, LOCALAPPDATA=folder, USERPROFILE=folder)

        def run(action, ok=True):
            result = subprocess.run([sys.executable, '-IB', '-X', 'utf8', root/'brain',
                                     'omni-gui', action], cwd=home, env=env,
                                    capture_output=True, encoding='utf8', timeout=25)
            assert (result.returncode == 0) == ok, result.stderr
            if ok:
                info = json.loads(result.stdout)
                assert not info['launch_requested'] and not info['hardware_verified']
                return info

        initial = run('status')
        assert not initial['installed'] and not initial['offline_ready']
        dest = Path(initial['path'])
        cache = Path(initial['package'])
        assert home in dest.parents and home in cache.parents
        run('install-confirmed', False)
        run('open', False)
        cache.parent.mkdir(parents=True)
        cache.write_bytes(b'invalid')
        run('install-confirmed', False)
        assert not dest.exists()
        shutil.copyfile(package, cache)
        assert run('status')['offline_ready'] and not dest.exists()
        assert run('install-confirmed')['installed']
        stamp = dest.stat().st_mtime_ns
        assert run('install-confirmed')['installed'] and dest.stat().st_mtime_ns == stamp
        gui.verify(dest)
        dest.write_bytes(b'changed')
        run('open', False)
        run('install-confirmed', False)
        assert dest.read_bytes() == b'changed'
    print('PASS Windows GUI offline, no launch, isolated profile removed')


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
