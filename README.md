# 全域脑电 Skill · 对话安装

复制下方整段，在 WorkBuddy 或 OpenCode 空白项目的普通对话中粘贴并发送。由助手安装，按客户端提示确认。若有安全提示，请保留系统保护。

```text
请为当前 AI 助手安装 GitHub 上这个固定版本的全域脑电 Skill（omni-eeg），安装后核对实际加载的版本。请自动获取下方文件，核验 SHA-256 后按客户端安全流程安装。已有同版直接复用，有冲突先询问我。保留系统安全检查，失败时说明原因。不要安装 Python、启动采集或投稿。
https://raw.githubusercontent.com/Omni-Intel/OmniSkill/696d5e88d3d159e097b8bfeea9281277fccfb6df/omni-eeg.zip
SHA-256 d50554c6b15040a3a6504061ad11c0e0c007875e3be4a64c6f81ae7c536081f2
```

确认助手已加载 `omni-eeg` 后，新开对话说「我要开发一个脑电应用。」。先连接真实设备，没有可用硬件时可自行选择虚拟设备。采集和投稿须另行授权。采集期间，同一系统账户下的其他本机应用可读取开放指标。停止采集即停止共享。

本次预发布复用已有的官方 CPython（Apple 芯片 Mac 3.12，Windows x64 3.12 或 3.13）和 [OmniRuntime 2026.12.29.3](https://github.com/Omni-Intel/OmniRuntime/releases/tag/v2026.12.29.3)。[Windows 安装助手修订版](https://github.com/Omni-Intel/OmniRuntime/releases/tag/v2026.12.29.3-setup4)。由助手校验文件并请求系统正常打开，系统可能提示或拦截。请勿在对话里输入私人资料、脑电记录或公司文件。[共享读取 API（独立 SDK 仍为 3.12）](https://github.com/Omni-Intel/OmniRuntime/releases/tag/api-v1.0-preview.2)。当前联测限[独立测试站](https://wave-test.aicompare.club/store)试用身份，真实设备、Windows 实机及完整创作流程尚未验收。

## Install in chat

Copy this entire prompt into a normal conversation in an empty WorkBuddy or OpenCode project and send it.

```text
Install this pinned GitHub release of Omni EEG (omni-eeg) in the current AI assistant. Fetch the file below, verify its SHA-256 and use the normal secure installation process. Verify the version actually loaded. Reuse an exact match. Ask before replacing a different version. Keep security checks enabled and explain any failure. Do not install Python, start recording or submit an app.
https://raw.githubusercontent.com/Omni-Intel/OmniSkill/696d5e88d3d159e097b8bfeea9281277fccfb6df/omni-eeg.zip
SHA-256 d50554c6b15040a3a6504061ad11c0e0c007875e3be4a64c6f81ae7c536081f2
```

After the assistant confirms that omni-eeg is loaded, start a new chat and ask to build an EEG app. Prefer a physical device. If none is available, you can choose a virtual device. Recording and submission require separate consent. Other apps under your local account can read shared metrics while acquisition runs. Stop acquisition to stop sharing.

This preview reuses an existing official CPython (Apple Silicon Mac 3.12, Windows x64 3.12 or 3.13) and OmniRuntime 2026.12.29.3. Setup uses pinned downloads and the normal OS launch process. Your system may ask for confirmation or block launch. Keep system protections enabled. Use test identities only and keep private data out of chat. Physical devices, Windows and the full creator journey remain unverified.
