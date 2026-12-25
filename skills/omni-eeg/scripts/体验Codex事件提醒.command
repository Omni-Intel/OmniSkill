#!/bin/zsh
set -eu
export PATH="$PATH:/Applications/ChatGPT.app/Contents/Resources:/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin:/opt/homebrew/bin:/usr/local/bin"
here="${0:A:h}"
echo '虚拟演示 · 不读取真实脑电。连接成功并模拟 6 秒后将向已登录的 Codex 发出一条固定的测试请求，可能消耗额度。回复显示在这里。'
command -v codex >/dev/null && command -v node >/dev/null || { echo '需要 Codex CLI 和 Node 20+，也可双击「测试休息提醒.command」离线体验。'; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
if [[ "$(node "$here/mcp_demo.cjs" "$here/brain")" != virtual-rest ]]; then
  echo '未收到虚拟事件，未发出请求。'
  exit 1
fi
echo '虚拟测试 · 要不要先休息一下？正在等待 Codex 回复…'
codex exec --ephemeral --skip-git-repo-check --sandbox read-only -o "$work/answer" '这是虚拟测试。只用一句简短中文提醒我休息，带上“虚拟测试”。不调用工具。' >/dev/null 2>"$work/log" || { echo 'Codex 暂时不可用，请检查登录和网络。虚拟测试 · 要不要休息一下？'; exit 1; }
cat "$work/answer"
echo
