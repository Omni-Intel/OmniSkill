# Omni EEG · 全域脑电（omni-eeg）

**完整功能候选，尚未正式发布。** [下载一个 omni-eeg.zip](https://raw.githubusercontent.com/Omni-Intel/OmniSkill/refs/heads/review/omniskill-public-20261228/omni-eeg.zip) 即可使用内置 Runtime、虚拟源、真机接入、官网授权和商店投稿。真机依赖按设备另装，须本人确认采集。客户端具备入口不保证目标服务器已升级。

## WorkBuddy 从 GitHub 安装候选版

在 WorkBuddy 空白项目的对话框粘贴以下内容。仅在 Mac 上首次安装时使用。若已有同名技能，请先备份到技能目录以外，再执行。

```sh
repo=$(mktemp -d) && git clone --depth 1 --branch review/omniskill-public-20261228 https://github.com/Omni-Intel/OmniSkill.git "$repo" && test ! -e "$HOME/.workbuddy/skills/omni-eeg" && mkdir -p "$HOME/.workbuddy/skills" && cp -R "$repo/skills/omni-eeg" "$HOME/.workbuddy/skills/omni-eeg" && git -C "$repo" rev-parse HEAD
```

刷新技能列表，新开会话说「我要开发一个脑电应用」。使用兼容的 OmniWave 客户端时，可在本机 Runtime 设备页选择虚拟设备的游戏测试，或连接符合输入要求的设备。应用只接收授权控制事件。切换来源后重新授权并校准。

## OmniWave 商店

[创建、编译、验包与投稿](skills/omni-eeg/references/omni-app.md) · [自定义场景示例](skills/omni-eeg/references/example.html)

主包直接运行 `scripts/brain platform`。选择开放内测 beta 或公开 public 前核实作者授权，两个渠道上架后均面向全体访客。自定义场景需要 scene/1.0 服务与兼容客户端，第三方场景需人工审核。旧 constellation/1.0 只支持星图。官网须支持 Skill 配对，投稿后核对回执和匿名目录。

[原独立商店预发布](skills/omni-eeg-store-pilot/SKILL.md) 保留供旧用户参考，不含设备 Runtime。使用主包无需另装。

## Omni EEG 主工具

[新手指南](新手指南.md) · 开发应用按五阶段十一步进行。实时通过 Runtime 直连 SDK 或使用内置虚拟源，工作站可用于调试或离线录制。第 02 步只给脑电指标和头皮采集位置，第 07 步核对数据后推荐模型或算法并附下载链接，第 08 步验证效果并按需补采或微调。规则演示无需下载权重。

[两类用户验收标准](ACCEPTANCE.md) · [五层架构与首次安装流程](ARCHITECTURE.md) · [三层应用用例](APP-LEVELS.md) · [共享设备和三端验收指南](README-p0.md) · Windows / macOS，运行时需要 Python 3.9+

第一次做脑电应用可以先试虚拟设备。原始波形无需模型，左右手运动想象可先评估 CSP + LDA，比较片段时才考虑编码器。[各方案下载地址](skills/omni-eeg/references/omnieeg.md)区分权重与算法源码。桌面端可按[接入说明](skills/omni-eeg/references/devices.md)试接 BrainFlow 串口板卡，实物待验证。

桌面 Runtime 只监听 127.0.0.1。请在设备页核对自己刚启动的应用和用途，分别允许原始脑电或控制事件。授权最长 15 分钟，可随时撤销，停止采集或换设备后须重新授权。应用名称由客户端提供，不代表签名认证。点「停止采集」结束所有应用的数据流。关闭单个应用不会停止设备。移动端仍使用应用内 Runtime 和系统蓝牙权限。

## 用自然语言指定模拟数据

在 Runtime 查看页点「虚拟设备 → 虚拟数据源」，选择自定义生成、导入本地记录或开放许可的 MUSMET、GamER。准备后核对情绪顺序，点「开始回放」。

试说“生成 8 通道、250 Hz 的合成波形，平静 10 秒，快乐 20 秒，再紧张 10 秒”，或“用 GamER 真实回放开心 5 秒和难过 5 秒”。[三级模拟与回放](skills/omni-eeg/references/simulation.md)支持定制 CSV 和桌面 Runtime。L1 用标签测试交互，L2 改变合成频点强度，L3 按需下载有标注的公开 EEG。标注不能当作识别结果。安装包不含参与者记录。

## 安装入口

[Codex 安装命令](#install) · [下载 omni-eeg.zip](https://raw.githubusercontent.com/Omni-Intel/OmniSkill/refs/heads/review/omniskill-public-20261228/omni-eeg.zip) · [发布记录](https://github.com/Omni-Intel/OmniSkill/releases)

## 第一次使用

先把技能包导入助手。无需预装 Omni Runtime。缺 Python 时，助手会先征求安装同意，准备好后继续原任务。安装、采集和分享分别确认。

- 做应用可以说「我没设备，带我做一个随模拟脑电改变节奏的音乐应用。」
- 接入助手可以说「现在能读到脑电吗？先告诉我来源，没有授权就不要开始。」
- 外部程序可直接查看[本机接口与授权](ARCHITECTURE.md#从进程接入)。

## 首次体验神经状态记忆

在 WorkBuddy 里从「添加技能 → 上传技能 → 选择 ZIP 文件」导入根目录含 SKILL.md 的技能包。建议先打开空白任务，发这句话。

> 请用 `$omni-eeg` 检查模型环境。用虚拟设备带我体验记住、重新校准、找回和删除。安装前说明需要哪些文件，等我确认。

[安装与隐私说明](skills/omni-eeg/references/memory.md) · [本机架构](ARCHITECTURE.md)

命令行用户可从仓库根目录执行下列命令。第一条只做离线回归，第二条明确授权安装 Skill、Python 依赖和指定版本的模型。默认安装到当前用户 .agents，指定 --target opencode 则安装到 .config/opencode。已通过 WorkBuddy 导入时改用 --target workbuddy 且省略 --install，避免覆盖手动安装的技能。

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

在一个空白项目打开新对话，发送下面这句话。无需 GitHub 账号。

> 请从 https://github.com/Omni-Intel/OmniSkill 安装 skills/omni-eeg。请把仓库克隆到临时目录，使用 Python 3.9 或更高版本运行 install_global.py --skill-only，确认安装目录中 SKILL.md 的名称是 omni-eeg。先不要安装 SDK、工作站或注册后台服务。

安装后重新打开 Codex，在空白项目新建对话，试着说：

> 我没有编程经验，想做一个脑电应用。请用 $omni-eeg 从第一步带我做。

第一轮应先展示五阶段十一步总览，只询问创意。等到用得上设备或依赖时，再说明原因并征得同意。

<a id="install"></a>

## 安装到 Codex（Git 和 Python 3.9+）

在没有同名 omni-eeg 子目录的位置打开终端。以下命令只安装 Skill，不安装 SDK、模型或后台服务。

**macOS**

```sh
git clone --depth 1 --branch review/omniskill-public-20261228 https://github.com/Omni-Intel/OmniSkill.git omni-eeg
cd omni-eeg
python3 -IB install_global.py --skill-only
```

**Windows PowerShell**

```powershell
git clone --depth 1 --branch review/omniskill-public-20261228 https://github.com/Omni-Intel/OmniSkill.git omni-eeg
cd omni-eeg
py -3 -IB -X utf8 install_global.py --skill-only
```

如果没有 py 启动器，可用 Python 3.9+ 的 python 命令替换 py -3。安装完成后重启 Codex，新开对话输入「我要开发一个脑电应用。」

**WorkBuddy** 用户可直接[下载 omni-eeg.zip](https://raw.githubusercontent.com/Omni-Intel/OmniSkill/refs/heads/review/omniskill-public-20261228/omni-eeg.zip)并在添加技能时导入。

Codex 安装位置为 `~/.agents/skills/omni-eeg`。重复安装会校验文件，遇到本地修改会保留原目录并停止。只安装 Skill 不修改 Codex 的 MCP 和 Hook 配置。

**升级旧版**　同一安装位置内，安装器会先核对旧版清单，再把未修改的旧 Skill 移出技能目录并备份。手动解压、改动过的版本或仍被 Codex 的 MCP、Hook 引用的旧版会保留，请先处理原有配置。通过客户端导入 ZIP 的用户请先停用旧版，再导入新版。底层 Runtime 继续使用原有数据目录，保留模型、个人书签和权限记录。

**其他客户端**　在仓库根目录将上述命令的 `--skill-only` 换为 `--workbuddy` 或 `--opencode`。手动安装 OpenCode 时将 ZIP 解压到 `~/.config/opencode/skills/omni-eeg/`，确保 SKILL.md 在该目录的第一层。

如需体验完整 Agent 接入，在仓库根目录运行 `python3 -IB install_global.py` 或双击「安装全域脑电.command」。安装器会尝试为 Codex 注册本地虚拟设备 MCP 和 5 个 Hook。请核对安装输出和 Hook 授权。默认不启动监测。两个安装方式都不附带 OmniBCI SDK 和工作站。

- [Skill 说明](skills/omni-eeg/SKILL.md)
- [Agent 接入](skills/omni-eeg/scripts/Agent接入.md)
- [依赖与云端演练](skills/omni-eeg/scripts/开发环境与云端演练.md)

## 维护与验收

唯一入口为 [SKILL.md](skills/omni-eeg/SKILL.md)。新手流程、通用授权边界和模块选择放在入口，专项操作由 references 按任务加载。scripts/brain 调度本地能力。实验子流程由 brain_journey.catalog 读取内部 guide.md，避免宿主把它们重复识别为独立技能。

- 仅对话时无需运行脚本。脑电应用通过 `brain runtime app --out 新目录` 生成客户端，统一从 Runtime 读取原始样本。run 和 release 仅用于离线预览与验证。
- WorkBuddy 导入单独的技能 ZIP，根目录须含 SKILL.md。Windows 使用原生 Python 的 UTF-8 模式。Windows 已验证上一版桌面引导、八导连接与 EXE 安装，改名后请另做桌面验收。共享状态只读 MCP 可独立运行。work 的命令行支持个人实验，Windows 实机待验。旧版实验界面、监测、Agent 扩展和 Mac 工作站在 Windows 上不启用。
- 在仓库根目录运行 `python3 -IB verify_skill.py`，使用临时用户目录检查重复安装、入口、文件完整性、模拟应用生成、离线交付与修改后拒绝发布。命令后可追加一个不存在的 ZIP 路径打包。维护新增脚本时更新 install_global.py 的 FILES 清单。

## OmniCloud 统一账号

通过官网账号授权 Skill，先核对标识再确认。使用 `brain platform remote` 浏览公开目录，投稿通过 `brain platform submit` 明确范围和权利确认。短期授权只存内存，完成后退出。旧令牌和 18443 接口停用。本地 HTML 宿主只读取内置与本机作品，云端应用在 OmniWave 验证运行。离线演练不计为云端投稿。
