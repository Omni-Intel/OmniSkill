#!/bin/zsh
set -eu
cd "${0:A:h}"
echo '首次使用请在 Codex CLI 的 /hooks 逐项审核全域的 5 条命令。'
echo '接下来 5 分钟，在所有启用了此 Hook 的 Codex 对话中，共享模拟休息提示。会进入模型上下文，不含真实脑电。'
echo '本机暂存最近 30 个模拟步骤的时间、名称和结果，关闭共享清除。满 6 秒后在回答结束时最多提示一次休息。'
echo '同意请直接按回车，其他输入取消。'
read -r choice || exit 1
[[ -z "$choice" ]] || exit 0
/usr/bin/python3 -I -B ./brain agent context demo --record
echo '新建聊天问「请检查虚拟设备」，换个聊天说「我想给刚才两秒的感受打分」。'
echo '双击「查看模拟实验步骤.command」查看结果。双击「停止跨对话感知.command」关闭并清除临时步骤。'
