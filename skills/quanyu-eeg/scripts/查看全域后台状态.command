#!/bin/zsh
set -eu
cd -- "${0:A:h}"
brain="$HOME/.agents/skills/quanyu-eeg/scripts/brain"
if [[ ! -f "$brain" ]]; then
  echo '请先双击同目录中的「安装全域脑电.command」。'
  exit 1
fi
exec python3 -I -B "$brain" agent monitor status
