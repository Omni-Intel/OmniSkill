#!/bin/zsh
set -eu
brain="$HOME/.agents/skills/quanyu-eeg/scripts/brain"
if [[ ! -f "$brain" ]]; then
  echo '请先双击同一文件夹里的「安装全域脑电.command」。'
  exit 1
fi
echo '全域本地标注将使用浏览器打开。完成后关闭此终端窗口或按 Control+C。'
exec python3 -I -B "$brain" label --open --out "$HOME/Library/Application Support/Quanyu/labels"
