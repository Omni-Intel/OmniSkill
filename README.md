# 历史审阅分支 · 已停止 ZIP 分发 / Archived review branch

本分支仅保留历史源代码与版本记录，不再提供ZIP安装入口。当前公开源码路径：https://github.com/Omni-Intel/OmniSkill/tree/016646190eb54259650d2451ae81c0c4b2a1ae08/skills/omni-eeg。请在普通创作助手对话中使用该路径，按客户端安全流程固定提交并核验加载版本。当前真实新手完整验收尚未通过；不得沿用下方历史安装方式。

<details><summary>历史审阅记录（非安装指引）</summary>

# 冻结 Skill 源码审阅候选（非正式发布）

候选来源 commit 0519cddd03db1e0950303ec9991b682ba5c1365d；整合冻结 r4 manifest SHA-256 107a2f2eb1636b78f1f1bfbed3860b54224b3e8e31bbadd2516b90717de2d05c。本分支仅供源码审阅，不包含 ZIP，不提供本候选的下载或安装入口。原冻结包 SHA-256 3d91e7c58bceea50a339b3a0b499c67dd066ed838f138bc1748ac6b09c0f8bec（199文件）仅作追溯校验，并非一个新的发行工件。

A0 PASS，A1 BLOCKED，Q09 NOT_RUN；不是正式版本，不是已通过真实玩家验收的工件。本候选保留冻结 Runtime 版本绑定，未通过新手真实冷安装/完整双角色验收。v3 仅同批 Mac 内部 Preview 虚拟信号，未公开上架、未通过 Windows 实体机和真实设备。以下安装说明是原始源码所附的流程契约，不代表该分支已经发布可安装版本；既有公开主分支和 Release 的安装入口不变。

# Omni EEG · 独立域名联测

独立试用候选，发布与再分发须经权利方授权。仅限本地审阅。仅接受同一批次的测试后台，公开发行待审。真实设备需受信客户端和逐次授权。随机信号与公开回放分别标注来源。

## Mac 内测 · 自编 v3 作品

从自己的 HTML、JS、素材与模型工程创建作品，或用[深海拾光与山间气候](skills/omni-eeg/references/omni-app.md)复现两组独立输入和计算。用 `brain platform create --format v3`、`check`、`pack` 生成并检查原包。当前演示只允许本人在同批 Mac OmniWave Preview 选择虚拟设备并授权。真实信号、Windows 运行与公开分发未开放。投稿仅可选择登录桌面内测，需另行授权和人工复核。下文的真机、预览与访客范围沿用 v1/v2 规则。

## 开始创作

从 GitHub 固定版本页面复制安装指令或版本链接，粘贴到 WorkBuddy 普通空白对话，请助手安装全域脑电 Skill。助手按客户端安全流程获取 ZIP，核对提交、摘要和实际加载版本。已有同版可复用，遇到冲突先保留原文件并征求确认。新开对话输入「我要开发一个脑电应用。」。详见[创建者安装验收](docs/product/SKILL_INSTALL.md)。

[Omni EEG Skill](skills/omni-eeg/SKILL.md) 按五阶段十一步引导创作。第 02 步确认指标和点位。v1 控制作品使用后脑左右 O1、O2，采样率至少 250 Hz。v2 声明式作品可按玩法指定有序点位、最低采样率、本地计算图和场景，见[两份可重建的工程示例](skills/omni-eeg/references/omni-app.md)。第 03 步由助手检查共享 Runtime 并给出本机设备链接。先检查真实设备权限，由本人在受信的 Wave 前台选择、连接并确认点位。Skill 页面不能直接采集真人信号，也不会继承 Wave 的授权。没有硬件时，可由本人主动选择随机模拟。MUSMET 公开回放未核实后脑点位，只能查看质量。

第 04–06 步检查点位、信号质量和输入要求，第 07 步选择模型或算法，第 08 步评估效果。规则演示无需下载权重。模拟信号仅验证软件流程，不能代替真人校准或模型验证。参阅[设备与环境](skills/omni-eeg/references/devices.md)和[模型与算法](skills/omni-eeg/references/omnieeg.md)。

第 09 步由助手创建并核验作品包。v1 给出同包预览链接，核实来源与质量，允许本局读取控制事件后点击「开始游戏」。v2 由兼容原生 Wave 验证同一包和本机通道权限，旧网页无法预览。缺少匹配的宿主或 Runtime 时只记录离线验包结果，暂停试玩与投稿。第 10 步试用、暂停、恢复和退出。第 11 步另行确认是否投稿。开放内测 beta 和公开 public 均面向全体访客，投稿前须取得作者对该范围的授权并由本人完成官网配对。自定义场景需人工审核，投稿后核对回执和匿名目录。

[创建、编译、验包与投稿](skills/omni-eeg/references/omni-app.md) · [自定义场景示例](skills/omni-eeg/references/example.html) · [验收标准](ACCEPTANCE.md) · [应用用例](APP-LEVELS.md)

## 共享设备与权限

同一系统用户下，Skill 和 Wave 复用一个 [OmniRuntime](https://github.com/Omni-Intel/OmniRuntime)。当前 Skill 绑定应用 API 1.0 与设备组件 2026.12.29.7。v2 包格式独立演进，沿用 .7 引擎，需同批支持通道订阅的连接器和原生 Wave。基本创作命令支持 Python 3.9+，桌面设备组件与连接器依赖本机已有的受信 CPython 3.12，适用 Apple 芯片 Mac 与 Windows x64。不会额外安装 Python。请使用与[锁定清单](skills/omni-eeg/scripts/runtime-lock.json)匹配的组件。请保留系统保护。Windows 实机与真机采集尚未验收。

宿主通过 macOS 的 Unix 域套接字或 Windows 的命名管道连接服务。设备页和作品预览页只在本机打开，带临时票据的链接请勿转发或保存。v1 应用只读本局授权的控制事件，原始脑电默认留在本机。v1 单次授权最长 15 分钟，退出本局即撤权并释放该页连接。换设备或重新开局须再次确认。其他应用独立授权，停止某一页不会中断其他应用。

开发者从仓库根目录检查现有组件时，可运行 `python3 -ISB skills/omni-eeg/scripts/brain runtime setup` 和 `python3 -ISB skills/omni-eeg/scripts/brain runtime devices`。两条命令均不选择设备。普通用户由助手完成这些检查，无需手动导入、运行终端或配置端口。

## 用自然语言指定模拟数据

- 做应用可以说「我没设备，带我做一个随模拟脑电改变节奏的音乐应用。」
- 接入助手可以说「现在能读到脑电吗？先告诉我来源，没有授权就不要开始。」

自定义生成和导入记录属于单独的模拟与回放流程。共享设备页仅提供随机模拟和可用的公开回放，不会自动切换来源。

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


</details>
