# 用对话安装全域脑电 Skill

**在电脑上打开一个空白项目。** 点下面代码框右上角的复制按钮，把整段发到 WorkBuddy、Codex 或 OpenCode 的普通对话里。由助手下载和核验，遇到确认提示时，请先核对来源。

```text
请为当前助手安装全域脑电 Skill（omni-eeg）。
从此地址下载并核对 SHA-256，按客户端安全流程安装。
同版直接复用，替换前先问我。确认实际加载的版本。
不要安装 Python、启动采集或投稿。失败时说明原因。
https://raw.githubusercontent.com/Omni-Intel/OmniSkill/fb83986da3be3c9e6f679f4f6af74ee16ca9a6a8/omni-eeg.zip
SHA-256 6b90996ac13e9333e0edc6282f0a5c688657348e3ae1a674510e9d32dad9c828
```

安装后新开对话，发送「**我要开发一个脑电应用。**」

- **环境**　创作工具复用已有官方 Python。Apple 芯片 Mac 需 3.12，Windows x64 需 3.12 或 3.13。
- **设备**　优先连接真实设备。没有设备时可自行选择虚拟输入。此版 Wave 尚不能直接通过蓝牙采集。
- **隐私**　采集和发布分别授权。共享期间，本机同一账户下的应用可读开放指标。停止采集即停止共享。

仅使用[测试站](https://wave-test.aicompare.club/store)专用账号。请勿提交私人资料或原始脑电。配套 [OmniRuntime 2026.12.29.6](https://github.com/Omni-Intel/OmniRuntime/releases/tag/v2026.12.29.6)。

## Install through chat

Open an empty project on your computer. Use the copy button inside the block below. Send the whole message in a normal WorkBuddy, Codex or OpenCode chat.

```text
Install Omni EEG (omni-eeg) in this assistant.
Fetch the file below and verify its SHA-256. Use the normal secure installer.
Reuse an exact match. Ask before replacing a version. Check what was loaded.
Do not install Python, record signals or submit an app. Explain any failure.
https://raw.githubusercontent.com/Omni-Intel/OmniSkill/fb83986da3be3c9e6f679f4f6af74ee16ca9a6a8/omni-eeg.zip
SHA-256 6b90996ac13e9333e0edc6282f0a5c688657348e3ae1a674510e9d32dad9c828
```

In a new conversation, say **I want to build an EEG app.**

- **Environment**　Use an existing official Python 3.12 on Apple Silicon or 3.12 or 3.13 on Windows x64.
- **Devices**　Prefer a physical device. If unavailable, you can choose virtual input. This Wave preview does not support direct Bluetooth acquisition.
- **Privacy**　Recording and publication need separate consent. Other apps under your OS account can read shared metrics during acquisition. Stop recording to stop sharing. Use test accounts only. Keep personal data and raw EEG private.
