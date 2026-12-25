"""Export the local example with only Runtime modules. No Skill or workstation."""
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parent
src=ROOT/'skills/omni-eeg/scripts'
files="""runtime_direct.py runtime_view.py runtime_links.py runtime_view.html omni-ble-address vendor/corebluetooth-address-LICENSE.txt runtime_panel.py runtime_live.html runtime_core.py
runtime_transport.py runtime_sources.py emotion_studio.py emotion_archive.py emotion_plan.py runtime_policy.py runtime_decoder.py
brain_reference.py signal_io.py omni_device.py neural_state.py neural_memory.py starter.py
vendor/websockets-15.0.1-py3-none-any.whl vendor/websockets-LICENSE.txt""".split()


def export(target):
    target.mkdir(parents=True,exist_ok=False)
    for name in files:
        dest=target/'runtime'/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(src/name,dest)
    cmd=target/'启动实时版.command'
    cmd.write_text("""#!/bin/bash
set -eu
cd "$(dirname "$0")"
py="${OMNI_PYTHON:-python3}"
if [[ -z "${OMNI_PYTHON:-}" && -x .eeg-env/bin/python ]]; then
    py="$PWD/.eeg-env/bin/python"
fi
exec "$py" -IB -X utf8 runtime/runtime_direct.py
""")
    cmd.chmod(0o755)
    (target/'使用说明.md').write_text("""# Omni Runtime · 本地设备与波形

1. 在 Mac 上双击「启动实时版.command」。无需工作站、WorkBuddy 或 Skill。虚拟体验需 Python 3.9 或更高版本。
2. 自动弹出本机页面。点「虚拟设备 → 开始模拟」，或「真实设备 → 蓝牙 BLE / USB 串口 → 扫描设备」，核对八导端点并确认采集。先释放工作站等程序的设备连接。
3. 蓝牙列表优先显示系统返回的 MAC，无法读取时显示设备 ID。macOS 地址查询采用可选私有接口，地址可能变化。切换来源前先核对设备，切换后清空旧波形。
4. 在「开发者接口」复制 WebSocket 或 HTTP 地址直接使用。桌面 Runtime 只监听 127.0.0.1，读取和控制都无需令牌。能连接本机端口的程序（包括其他系统账户的程序）均可读取采集中的原始脑电、启动或停止采集、切换设备和退出服务。页面的真机确认弹窗不限制直接调用。
5. 本机仅缓存最近 5 秒波形，不做频段分析，不保存脑电文件。采集无倒计时，关网页不会停采。点「停止采集」释放设备，按 Ctrl+C 退出服务。

真机仅支持已适配的 OmniBCI ESP32 八导。需另备含官方 omnibci SDK 的 Python 环境，可将其放在应用目录 .eeg-env 或用 OMNI_PYTHON 指定解释器。项目本机已验证可导入 SDK 0.3.6。未附带模型、SDK 或 Python。本包为桌面开发示例。
""",encoding='utf8')


if __name__=='__main__':
    export(Path(sys.argv[1]))
