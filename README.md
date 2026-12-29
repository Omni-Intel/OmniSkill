# 全域脑电 Skill · 对话安装

复制下方整段，在 WorkBuddy、Codex 或 OpenCode 空白项目的普通对话中粘贴并发送。由助手安装，按客户端提示确认。若有安全提示，请保留系统保护。

```text
请为当前 AI 助手安装 GitHub 上这个固定版本的全域脑电 Skill（omni-eeg），安装后核对实际加载的版本。请自动获取下方文件，核验 SHA-256 后按客户端安全流程安装。已有同版直接复用，有冲突先询问我。保留系统安全检查，失败时说明原因。不要安装 Python、启动采集或投稿。
https://raw.githubusercontent.com/Omni-Intel/OmniSkill/a302b8853d2b509f40fa0e5b4b580b06cd80dcb2/omni-eeg.zip
SHA-256 3e1cf045a44b714f8ce5f18048b08d50e54ff980ca05dd19f260605eba30d39a
```

确认助手已加载 `omni-eeg` 后，新开对话说「我要开发一个脑电应用。」。先连接真实设备，没有可用硬件时可自行选择虚拟设备。采集和投稿须另行授权。采集期间，同一系统账户下的其他本机应用可读取开放指标。停止采集即停止共享。

本次预发布配套 [OmniRuntime 2026.12.29.6 及 API 开发包](https://github.com/Omni-Intel/OmniRuntime/releases/tag/v2026.12.29.6)。Skill 复用已有的官方 Python，Apple 芯片 Mac 需 3.12，Windows x64 需 3.12 或 3.13。首次使用会核对设备组件，缺失时自动准备。请保留系统保护，使用[测试站](https://wave-test.aicompare.club/store)专用账号。真实设备依赖授权宿主，本批 Wave 暂不支持直接蓝牙采集。全程验收和真机能力仍待验证。请勿在对话中输入个人资料、脑电记录或公司文件。

## Install in chat

Copy this entire prompt into a normal conversation in an empty WorkBuddy, Codex or OpenCode project and send it.

```text
Install this pinned GitHub release of Omni EEG (omni-eeg) in the current AI assistant. Fetch the file below, verify its SHA-256 and use the normal secure installation process. Verify the version actually loaded. Reuse an exact match. Ask before replacing a different version. Keep security checks enabled and explain any failure. Do not install Python, start recording or submit an app.
https://raw.githubusercontent.com/Omni-Intel/OmniSkill/a302b8853d2b509f40fa0e5b4b580b06cd80dcb2/omni-eeg.zip
SHA-256 3e1cf045a44b714f8ce5f18048b08d50e54ff980ca05dd19f260605eba30d39a
```

After the assistant confirms that omni-eeg is loaded, start a new chat and ask to build an EEG app. Prefer a physical device. If none is available, you can choose a virtual device. Recording and submission require separate consent. Other apps under your local account can read shared metrics while acquisition runs. Stop acquisition to stop sharing.

This preview uses OmniRuntime 2026.12.29.6 and an existing official CPython 3.12 on Apple Silicon or 3.12 or 3.13 on Windows x64. Missing device components are prepared automatically. Use test accounts only. Local applications under your OS user may read actively shared metrics. Stop acquisition to stop sharing. Physical devices require an authorized host. Direct Bluetooth acquisition in this Wave preview and end-to-end acceptance remain unverified.
