# OmniSkill · 全域脑电开发

[新手指南](新手指南.md) · 开发应用按五阶段十二步进行。实时通过 Runtime 直连 SDK 或使用内置虚拟源，工作站可用于调试或离线录制。第 08 步询问是否下载全域模型，第 09 步验证效果并按需补采或微调。规则演示无需下载权重。

[两类用户验收标准](ACCEPTANCE.md) · [五层架构与首次安装流程](ARCHITECTURE.md) · [三层应用用例](APP-LEVELS.md) · [共享设备和三端验收指南](README-p0.md) · Windows / macOS，运行时需要 Python 3.9+

第一次做脑电应用，可以先用虚拟设备跑通创意，无需工作站或真机 SDK。虚拟信号用于验证交互，不能说明真实脑电效果。虚拟设备免授权。首次连接真机时点击「连接并允许读取」，收到样本后记住该应用的选择。后续采集时应用自动续读，可在设置中撤销。

应用由 AI 根据创意自动命名。用户可以直接说「改叫月光小鱼」。同一项目保留 App ID，改名不会重置本机授权。新项目即使同名也单独授权。

## 第一次使用

先把技能包导入助手。无需预装 Omni Runtime。缺 Python 时，助手会先征求安装同意，准备好后继续原任务。安装、采集和分享分别确认。

- 做应用可以说「我没设备，带我做一个随模拟脑电改变节奏的音乐应用。」
- 接入助手可以说「现在能读到脑电吗？先告诉我来源，没有授权就不要开始。」
- 外部程序可直接查看[本机接口与授权](ARCHITECTURE.md#从进程接入)。

## 首次体验神经状态记忆

在 WorkBuddy 里从「添加技能 → 上传技能 → 选择 ZIP 文件」导入根目录含 SKILL.md 的技能包。建议先打开空白任务，发这句话。

> 请用全域脑电技能检查模型环境。用虚拟设备带我体验记住、重新校准、找回和删除。安装前说明需要哪些文件，等我确认。

[安装与隐私说明](skills/quanyu-eeg/references/memory.md) · [本机架构](ARCHITECTURE.md)

命令行用户可从仓库根目录执行下列命令。第一条只做离线回归，第二条明确授权安装 Skill、Python 依赖和指定版本的模型。默认安装到当前用户 .agents，指定 --target opencode 则安装到 .config/opencode。已通过 WorkBuddy 导入时改用 --target workbuddy 且省略 --install，避免覆盖手动安装的技能。

```sh
python3 -IB -X utf8 test_runtime.py
python3 -IB -X utf8 verify_memory.py --install --out memory-01
```

Windows 使用 py -3.12 或已核实的 Python 3.12 x64 解释器完整路径。macOS 可使用 Python 3.12 或 Python 3.9 配合 uv。离线介质可追加 --bundle 路径 和 --wheels 路径。输出目录必须全新。打开其中 demo/index.html 查看模拟回放。失败可从终端和 acceptance.json 确认最后一步。验收使用临时记忆库，不读取个人书签。

## 在 WorkBuddy 验证本地基础模型

按[模型准备与验收说明](skills/quanyu-eeg/references/omnieeg.md)单独准备官方权重。安装包不含权重。然后新建任务，发送以下要求。

> 用全域脑电技能运行 OmniEEG-0.1 官方权重验收。只用虚拟数据，核对官方接口误差和坏信号拒识，给我回放页面。

测试输出 1024 维编码的摘要，没有专注、情绪或意图分类。虚拟窗口按加速顺序运行，不能据此推断真机实时性能。

## 在 Codex 中开始

在一个空白项目打开新对话，发送下面这句话。无需 GitHub 账号。

> 请从 https://github.com/Omni-Intel/OmniSkill 安装 skills/quanyu-eeg。请把仓库克隆到临时目录，运行 python3 -IB install_global.py --skill-only，验证安装后停下。先不要安装 SDK、工作站或注册后台服务。

安装后重新打开 Codex，在空白项目新建对话，试着说：

> 我没有编程经验，想做一个脑电应用。请用 $quanyu-eeg 从第一步带我做。

第一轮应先展示五阶段十二步总览，只询问创意。等到用得上设备或依赖时，再说明原因并征得同意。

## 安装到 Codex（Git 和 Python 3.9+）

在没有同名 OmniSkill 子目录的位置打开终端。以下命令只安装 Skill，不安装 SDK、模型或后台服务。

**macOS**

```sh
git clone --depth 1 https://github.com/Omni-Intel/OmniSkill.git
cd OmniSkill
python3 -IB install_global.py --skill-only
```

**Windows PowerShell**

```powershell
git clone --depth 1 https://github.com/Omni-Intel/OmniSkill.git
cd OmniSkill
py -3 -IB -X utf8 install_global.py --skill-only
```

如果没有 py 启动器，可用 Python 3.9+ 的 python 命令替换 py -3。安装完成后重启 Codex，新开对话输入「我要开发一个脑电应用。」

**WorkBuddy** 用户可直接[下载 quanyu-eeg.zip](https://github.com/Omni-Intel/OmniSkill/releases/latest/download/quanyu-eeg.zip)并在添加技能时导入。

Codex 安装位置为 `~/.agents/skills/quanyu-eeg`。重复安装会校验文件，遇到本地修改会保留原目录并停止。只安装 Skill 不修改 Codex 的 MCP 和 Hook 配置。

如需体验完整 Agent 接入，在仓库根目录运行 `python3 -IB install_global.py` 或双击「安装全域脑电.command」。安装器会尝试为 Codex 注册本地虚拟设备 MCP 和 5 个 Hook。请核对安装输出和 Hook 授权。默认不启动监测。两个安装方式都不附带 OmniBCI SDK 和工作站。

- [Skill 说明](skills/quanyu-eeg/SKILL.md)
- [Agent 接入](skills/quanyu-eeg/scripts/Agent接入.md)
- [依赖与云端演练](skills/quanyu-eeg/scripts/开发环境与云端演练.md)

## 维护与验收

唯一入口为 [SKILL.md](skills/quanyu-eeg/SKILL.md)。新手流程、通用授权边界和模块选择放在入口，专项操作由 references 按任务加载。scripts/brain 调度本地能力。实验子流程由 brain_journey.catalog 读取内部 guide.md，避免宿主把它们重复识别为独立技能。

- 仅对话时无需运行脚本。脑电应用通过 `brain runtime app --out 新目录` 生成客户端，统一从 Runtime 读取原始样本。run 和 release 仅用于离线预览与验证。
- WorkBuddy 导入单独的技能 ZIP，根目录须含 SKILL.md。Windows 使用原生 Python 的 UTF-8 模式。Windows 真机、桌面导入及运行尚未实测。共享状态只读 MCP 可独立运行。work 的命令行支持个人实验，Windows 实机待验。旧版实验界面、监测、Agent 扩展和 Mac 工作站在 Windows 上不启用。
- 在仓库根目录运行 `python3 -IB verify_skill.py`，使用临时用户目录检查重复安装、入口、文件完整性、模拟应用生成、离线交付与修改后拒绝发布。命令后可追加一个不存在的 ZIP 路径打包。维护新增脚本时更新 install_global.py 的 FILES 清单。
