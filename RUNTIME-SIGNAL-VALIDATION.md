# 桌面 Runtime 实时脑电处理验证

仅用于合成信号的软件验证，不代表实际佩戴效果。

## 如何接入

在 Runtime 页面提供的 HTTP 或 WS 地址后加 `?mode=filtered` 或 `?mode=cleaned`。默认 Raw 保留原协议。详见 [实时样本接口](skills/omni-eeg/references/runtime.md#实时样本接口)。实现位于 skills/omni-eeg/scripts 下的 runtime_signal.py、runtime_view.py、runtime_client.py。应用生成、直接打包、应用打包和全局安装清单已包含新模块。

## 可复现实验

在临时 HOME 内运行 Python 3.12 的 `python3 -IB -m unittest discover`、`node test_wave_display.js` 和 `node test_runtime_consent_ui.js`。

- test_runtime_links.py 在临时目录启动完整虚拟服务两轮，检查不同模式的 WS 连续游标、HTTP 同一场次重读、停止与退出。
- test_runtime_signal.py 在隔离回环端口同时订阅三种模式，用确定性数据逐项核对 HTTP 和 WS，验证不确定点在 HTTP 和 WS 返回相同标记并保留滤后值、非法参数、饱和、超大跳变、平线、换采样规格、清空和跨越五秒环形缓冲后的状态。用 100、125、250、256、500、1000 Hz 采样测试 10 Hz 信号及可用工频谐波。250、500、1000 Hz 另用页面 guiChannel 逐点对照五秒整数输入（30000 µV 偏置，10 Hz 振幅 15 和 50 Hz 振幅 700 的叠加取整），最大绝对差小于 0.000016 µV。
