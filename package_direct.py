"""Export only the pinned launcher, sharing the verified user installation."""
from pathlib import Path
import shutil
import sys

src=Path(__file__).resolve().parent/'skills/omni-eeg/scripts'
def export(target):
    target.mkdir(parents=True,exist_ok=False)
    for name in ('runtime_loader.py','runtime_latest.py','runtime_fetch.py','runtime_probe.py','runtime_direct.py','python_host.py'):
        shutil.copy2(src/name,target/name)
    cmd=target/'启动实时版.command'
    cmd.write_text("""#!/bin/bash
set -eu
cd "$(dirname "$0")"
exec "${OMNI_PYTHON:-python3}" -IB -X utf8 runtime_direct.py
""")
    cmd.chmod(0o755)
    (target/'使用说明.md').write_text('使用已安装的 OmniRuntime。本地预览仅提供虚拟设备，启动前需安装匹配的运行库。',encoding='utf8')
if __name__=='__main__':export(Path(sys.argv[1]))
