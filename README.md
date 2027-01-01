# Omni EEG Skill · 五步创作

在 Codex、WorkBuddy 等 AI 工具里开发。说想法 → 定玩法 → 做应用 → 检查打包 → 导入 Wave 试玩。开发期间无需连接设备或打开设备页。见[新手指南](新手指南.md)。

## 安装或更新

把[固定版本的源码目录](https://github.com/Omni-Intel/OmniSkill/tree/45807b3d638e3a2f3de5e58e38093325ad48f63c/skills/omni-eeg)链接或下方一段完整指令复制到 AI 助手的新对话。保留已有修改，确认加载后再开新对话说「我要开发一个脑电应用」。前四步无需注册或连接设备。第五步导入 Wave 后，由本人选择设备。公开发布另行由本人在 Wave 确认具体版本和范围。

### 中文

```text
请只从以下 GitHub 固定源码安装全域脑电 Skill（omni-eeg）。
https://github.com/Omni-Intel/OmniSkill/tree/45807b3d638e3a2f3de5e58e38093325ad48f63c/skills/omni-eeg
核对 Git 提交 45807b3d638e3a2f3de5e58e38093325ad48f63c 和源码树 SHA-256 5cdaa3bc6883e60efdafee047cfdc77f5c1419f733e9fad02e1145c0fc379a69。已加载同版请复用。否则先征得我同意，再按客户端安全流程安装并核对实际加载版本。无法访问、权限不足或校验不符时停止并说明原因，不换用其他来源。只用虚拟信号做本地原型，不登录或投稿，不连接设备，不读取真实脑电或公司文件。
```

### English

```text
Install Omni EEG Skill (omni-eeg) only from this pinned GitHub source.
https://github.com/Omni-Intel/OmniSkill/tree/45807b3d638e3a2f3de5e58e38093325ad48f63c/skills/omni-eeg
Verify Git commit 45807b3d638e3a2f3de5e58e38093325ad48f63c and source tree SHA-256 5cdaa3bc6883e60efdafee047cfdc77f5c1419f733e9fad02e1145c0fc379a69. Reuse a matching loaded version. Otherwise ask me first, follow the client’s security checks and verify the loaded version. Stop and explain if access, permissions or verification fail. Do not substitute another source. Prototype locally with simulated signals only. Do not sign in, submit, connect devices or read real EEG or company files.
```

[源码清单](SOURCE_PROVENANCE_FIVE.json)记录固定提交的 202 个文件。

[五步创建与验包](skills/omni-eeg/references/creator-workflow.md)使用 v3，普通 Wave 打开「应用 → 导入本地应用」，选择交付的 .omniapp。详情展示所需点位与最低采样率，再由本人选择真实设备或虚拟设备。多人按 playerInputs 逐一核对。打包不等于实测，导入不等于发布。

本源码为内测，发布与再分发须经权利方授权。本地创作与运行不依赖测试后台。本人可任选实际满足声明点位、采样率和质量的真实设备、随机模拟或合法公开回放，分别真实标明来源；原始脑电默认留在本机。

[普通 Wave 创作与导入](skills/omni-eeg/references/omni-app.md)

## 单独的设备与数据任务（创作无需操作）

同一系统用户下，Skill 和 Wave 复用一个 [OmniRuntime](https://github.com/Omni-Intel/OmniRuntime)。Skill 按 API 1.0 和当前实际能力复用本机已核验的服务。有输入的作品需核对当前服务的通道能力。Apple 芯片 Mac 通过原生入口核验 Runtime 自带的私有运行环境。Windows x64 复用 Runtime 安装包内已经核验的共享私有解释器；缺失时自动获取同一个官方 Runtime 安装包。无需手动安装 Python，不修改系统解释器或 PATH。系统保护、权限或文件异常时停止。Windows 实机与真机采集尚未验收。

宿主通过 macOS 的 Unix 域套接字或 Windows 的命名管道连接服务。Skill 设备页只在本机提供，Runtime 无界面；普通连接和作品输入兼容须分别核对。真实、虚拟和公开回放均按实际点位、采样率和质量判断。保留系统蓝牙权限。原始脑电留在本机，向外部发送数据须另行确认。

开发者从仓库根目录可用 `skills/omni-eeg/scripts/setup-mac.command` 检查 Mac 环境，用 `skills/omni-eeg/scripts/setup-mac.command --brain runtime manager --status --requirements <本次需求文档绝对路径>` 查询当前已选择并连接的设备。Windows 入口为 `skills/omni-eeg/scripts/setup-windows.ps1`。两端默认均不下载、不选择设备。安装确认和后续命令见[设备与环境](skills/omni-eeg/references/devices.md)。普通用户由助手执行。

## 用自然语言指定模拟数据

- 做应用可以说「我没设备，带我做一个随模拟脑电改变节奏的音乐应用。」
- 接入助手可以说「现在能读到脑电吗？先告诉我当前的来源，不要启动新采集。」

自定义生成和导入记录属于单独的模拟与回放流程。Skill 设备页仅提供当前实际支持的来源，不会自动切换；未确认的回放点位不能作为作品输入。

试说“生成 8 通道、250 Hz 的合成波形，平静 10 秒，快乐 20 秒，再紧张 10 秒”，或“用 GamER 真实回放开心 5 秒和难过 5 秒”。[三级模拟与回放](skills/omni-eeg/references/simulation.md)支持定制 CSV 和桌面 Runtime。L1 用标签测试交互，L2 改变合成频点强度，L3 按需下载有标注的公开 EEG。标注不能当作识别结果。安装包不含参与者记录。

## 首次体验神经状态记忆

按上方普通对话流程安装，核实版本后在新对话发这句话。

> 请用 `$omni-eeg` 检查模型环境。用虚拟设备带我体验记住、重新校准、找回和删除。安装前说明需要哪些文件，等我确认。

[安装与隐私说明](skills/omni-eeg/references/memory.md) · [本机架构](ARCHITECTURE.md)

命令行用户可从仓库根目录执行下列命令。第一条只做离线回归，第二条明确授权安装 Skill、Python 依赖和指定版本的模型。默认安装到当前用户 .agents，指定 --target opencode 则安装到 .config/opencode。已通过 WorkBuddy 安装时改用 --target workbuddy 且省略 --install，避免覆盖现有技能。

```sh
python3 -IB -X utf8 test_runtime.py
python3 -IB -X utf8 verify_memory.py --install --out memory-01
```

Windows 使用 py -3.12 或已核实的 Python 3.12 x64 解释器完整路径。macOS 可使用 Python 3.12 或 Python 3.9 配合 uv。离线介质可追加 --bundle 路径 和 --wheels 路径。输出目录必须全新。打开其中 demo/index.html 查看模拟回放。失败可从终端和 acceptance.json 确认最后一步。验收使用临时记忆库，不读取个人书签。

## 在 WorkBuddy 验证本地基础模型

按[模型准备与验收说明](skills/omni-eeg/references/omnieeg.md)单独准备官方权重。安装包不含权重。然后新建任务，发送以下要求。

> 用 `$omni-eeg` 运行 OmniEEG-0.1 官方权重验收。只用虚拟数据，核对官方接口误差和坏信号拒识，给我回放页面。

测试输出 1024 维编码的摘要，没有专注、情绪或意图分类。虚拟窗口按加速顺序运行，不能据此推断真机实时性能。

## 在 Codex 中开始

安装后输入「用 $omni-eeg 带我做一个脑电应用」。
