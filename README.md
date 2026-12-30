# Omni EEG · GitHub 源码内测候选

本候选按应用 API 1.0 和所需能力复用共享 Runtime，安装包版本独立演进。Skill 只携带启动和校验工具。兼容时不查新、不下载。缺失或已确认接口不兼容时，用户同意后由助手获取并验证适用于本机的最新稳定兼容版。若发布通道尚未开放，保留现有环境并说明停点。

本次为源码内测。第 03 步由 Skill 在 Agent 内打开本机 HTML 设备页。连接等操作需要已核验的 Runtime 提供 `device_control.browser_action = loopback-navigation/1`。缺少该能力时页面只读。安装 Skill 本身不会更新 Runtime。

Mac 在独立环境使用 Runtime 2026.12.30.6 候选，已核验虚拟八导的页面连接、指标共享和第 04、05 步。此版本号仅用于记录联测环境。公开发行与本地候选可能不同，请以实际协商的能力为准。前台断开、真实硬件、Windows 实机和完整双角色流程尚未在本候选上验收。

本源码为内测，发布与再分发须经权利方授权。本地创作与运行不依赖测试后台。本人可任选实际满足声明点位、采样率、质量及授权范围的真实设备、随机模拟或合法公开回放，分别真实标明来源；原始脑电默认留在本机。

## 新作品默认 v3 · 普通 Wave

普通十一步创作先完成 [creator 阶段门禁](skills/omni-eeg/references/creator-workflow.md)，再以 `brain creator create` 创作可改写工程；专业独立作者仍可用通用 `brain platform create`，也可用 `--entry` 指向作者已有的网页与本机模型。按[作品规范](skills/omni-eeg/references/omni-app.md)提交封面、玩法、人数和有序输入要求，双人各自声明 playerInputs。历史原件独立保留。需要迁移时以新工程验证。

## 开始创作

安装入口：[本次实测的 Skill 源码](https://github.com/Omni-Intel/OmniSkill/tree/b2cb3eb69949f3a53dc5d292abe9839470ed843f/skills/omni-eeg)。安装时按本页所链接的来源清单核对，不需要手动下载或导入 ZIP。Apple 芯片 Mac 的启动器是此项目自有配套文件，可由 `native/mac/build.sh` 构建；它不是 Runtime 或 Python 安装包。源树摘要及来源见 [SOURCE_PROVENANCE_20261230.json](SOURCE_PROVENANCE_20261230.json)。

从 GitHub 固定版本页面复制安装指令或版本链接，粘贴到 WorkBuddy 普通空白对话，请助手安装全域脑电 Skill。助手按客户端安全流程取得指定 GitHub 源码提交与 skills/omni-eeg 子目录，核对源码树摘要和实际加载版本；普通用户无需下载或导入 ZIP。已有同版可复用，遇到冲突先保留原文件并征求确认。新开对话输入「我要开发一个脑电应用。」。详见[创建者安装验收](docs/product/SKILL_INSTALL.md)。

[Omni EEG Skill](skills/omni-eeg/SKILL.md) 按五阶段十一步引导创作。第 02 步确认指标和点位。作品按目标确定输入、采样率、算法和模型，见[两份可重建的工程示例](skills/omni-eeg/references/omni-app.md)。第 03 步由助手检查共享 Runtime，传入第02步确认的结构化点位和最低采样率，并在 Agent 内打开 Skill 的本机 HTML 设备页。本人在其中选择、连接设备，主动开启本机指标共享并核对输入匹配；无需安装或打开 Wave。原始脑电共享另行由本人决定，不因指标共享自动开放。若控制接口不可用或操作被拒绝，明确停点，不绕过授权。本人可任选实际满足点位和采样率的来源，真实、随机模拟及公开回放分别标明。公开回放按实际有效点位映射和质量判断；例如当前 MUSMET 未核实所需点位时不能充当对应原始通道。

第 04–06 步分别检查实际点位、质量和预处理，第 07 步由本人确认模型、规则或无模型，第 08 步执行本任务具体验证。换设备会使相关旧记录失效；每步显示结论或不适用理由，不能跳到09。规则演示无需下载权重。模拟信号仅验证软件流程，不能代替真人校准或模型验证。参阅[设备与环境](skills/omni-eeg/references/devices.md)和[模型与算法](skills/omni-eeg/references/omnieeg.md)。

第 09 步检查工程、使用普通创作门禁 creator pack/verify-package 绑定实际功能入口和已验证依赖并验原包。在普通 Wave 的「应用 → 导入本地应用」打开同一作品，核对封面、玩法和输入详情。本人可任选实际满足点位、采样率、质量和授权范围的真实或虚拟设备，明确标明来源。第 10 步核对本次授权、试用与停止。第 11 步按验过的包和摘要做本机交付。线上投稿须另外确认。

[普通 Wave 创作与导入](skills/omni-eeg/references/omni-app.md)

## 共享设备与权限

同一系统用户下，Skill 和 Wave 复用一个 [OmniRuntime](https://github.com/Omni-Intel/OmniRuntime)。Skill 按 API 1.0 和当前实际能力复用本机已核验的服务。有输入的作品需核对当前服务的通道能力。Apple 芯片 Mac 通过原生入口核验 Runtime 自带的私有运行环境。Windows x64 复用 Runtime 安装包内已经核验的共享私有解释器；缺失时自动获取同一个官方 Runtime 安装包。无需手动安装 Python，不修改系统解释器或 PATH。系统保护、权限或文件异常时停止。Windows 实机与真机采集尚未验收。

宿主通过 macOS 的 Unix 域套接字或 Windows 的命名管道连接服务。Skill 设备页只在本机提供，Runtime 无界面；普通连接和作品输入兼容须分别核对。有输入的作品只接收本次授权的必要通道，原始脑电默认留在本机。结束本次作品时撤权并释放其订阅；Runtime 的全局设备连接由本人明确断开才停止。换设备或重新开局须再次确认。其他应用独立授权。

开发者从仓库根目录可用 `skills/omni-eeg/scripts/setup-mac.command` 检查 Mac 环境，用 `skills/omni-eeg/scripts/setup-mac.command --brain runtime manager --status --requirements <本次需求文档绝对路径>` 查询当前已选择并共享的设备。Windows 入口为 `skills/omni-eeg/scripts/setup-windows.ps1`。两端默认均不下载、不选择设备。安装确认和后续命令见[设备与环境](skills/omni-eeg/references/devices.md)。普通用户由助手执行。

## 用自然语言指定模拟数据

- 做应用可以说「我没设备，带我做一个随模拟脑电改变节奏的音乐应用。」
- 接入助手可以说「现在能读到脑电吗？先告诉我来源，没有授权就不要开始。」

自定义生成和导入记录属于单独的模拟与回放流程。Runtime 原生管理器仅提供当前实际支持的来源，不会自动切换；未确认的回放点位不能作为作品输入。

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
