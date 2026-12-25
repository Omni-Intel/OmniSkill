# OmniSkill 架构 · 从首次安装到共享脑电

零基础用户在常用助手里说出一个创意，就能先用模拟信号做出可试用的应用。已有 Agent 和外部工具的用户可以在授权期内读取同一台设备的最新有效状态，无需分别连接设备。

**产品分工**　OmniSkill 负责引导和环境准备，Omni Runtime 负责本机采集与共享，应用和 Agent 决定如何使用结果。用户无需预装 Runtime。今天可用模拟数据验证交互和跨客户端一致性。神经状态能否帮助助手选对介入时机，仍需真人对照实验。

## 五层架构

实线表示接入或数据流，虚线表示按需准备。图中宿主是接入目标，实际兼容性按客户端分别验收。

```mermaid
flowchart TB
  subgraph host["1 · 用户已有的工具"]
    A["WorkBuddy / OpenCode / Codex / Claude Code / Personal Agent"]
    B["外部程序和已生成的应用"]
  end
  subgraph guide["2 · OmniSkill 用户引导"]
    G["创意与应用开发 · 个人实验 · Agent 接入"]
    P["检查环境 → 按需征得安装同意 → 安装并复查"]
    G --> P
  end
  subgraph api["3 · 标准接入"]
    C["CLI · 管理和读取"]
    M["MCP · 只读查询"]
    H["HTTP · 快照 / WebSocket · 订阅"]
  end
  subgraph rt["4 · Omni Runtime 本地服务"]
    R["按客户端授权、限时、撤销"]
    S["共享设备与会话"]
    Q["质量检查、时效与拒识"]
    D["个人基线与可选状态解码"]
    E["状态快照与信号事件"]
    N["本人主动记录与相似检索"]
    R --> S --> Q --> D
    D --> E
    D --> N
  end
  subgraph base["5 · 设备与模型"]
    V["虚拟设备 / OmniBCI SDK / BrainFlow"]
    F["OmniEEG 特征编码 / 可选下游模型"]
  end
  A --> G
  P --> C
  A --> M
  B --> H
  C --> R
  M --> R
  H --> R
  V --> S
  F -.-> D
```

已有客户端也可直接使用 CLI。箭头表示典型路径。共享服务只负责当前会话，离线回放、独立应用构建和训练任务可以单独运行。它们的结果不能冒充实时数据。

## 两类用户如何走通

| 场景 | 用户做什么 | 系统负责什么 | 成功证据 |
|---|---|---|---|
| 零基础创作者 | 说出创意，选择模拟或真机，试用并改一条规则 | 依次引导创意、互动与数据、设备与佩戴、开发、测试交付 | 同一首曲子随两段不同输入改变节奏，失效时停止联动，重新打开仍可验证 |
| Agent 与外部工具用户 | 指定谁能读、读什么、读多久，随时说停 | 复用已获准的设备会话，按客户端分权，查询或订阅有效窗口 | 两个客户端可核对同一窗口，稍后能读到新窗口，撤销一个不影响另一个 |

个人实验可以从任一路径进入。本人选择标记此刻、比较历史片段或删除记录。普通书签无需基模，向量检索才需要对应编码器。相似度不代表心理状态概率。

## 首次准备与再次使用

1. **安装 Skill**。包内包含 Runtime 代码。只讨论创意或询问已有状态时不启动采集。用户不需要另找服务安装包。
2. **按任务准备依赖**。Windows 先用 [无 Python 检查入口](skills/omni-eeg/scripts/python-windows.cmd) 找可用解释器。3.9 是最低版本。缺失时先说明用途、来源、安装位置和网络需求，等用户同意。x64 可校验并安装到个人目录，复查后用返回的绝对路径继续。macOS 缺失时引导官方安装。详见[环境准备](skills/omni-eeg/references/devices.md)。
3. **只准备需要的能力**。模拟无需 SDK、GUI 或模型。真机再准备设备适配器，模型任务再检查完整 Python 环境、依赖和权重。用户拒绝安装、主动要求预览或安装确实无法完成时，可提供浏览器交互预览，单独标明限制。
4. **单独授权采集和读取**。安装同意不代表采集授权。获准的限时虚拟会话由 Skill 启动或复用，不自动延期。外部客户端独立授权，读取不应隐式启动服务。原始脑电默认留在本机，外发另行确认。
5. **停止与恢复**。坏信号、断开或过期即停用旧值，恢复后重新校准。主动停止或授权到期后不得静默重启。下次可复用已装组件，不能沿用已失效授权。

**当前缺口**　真机路径仍需本人在前台确认，旧工作站和部分实验仍独立占用设备。完整的真机免终端体验待打通。同一系统账号下拥有完整文件权限的程序可能访问所有者文件，客户端授权不能隔离此类程序。

## 三层应用能力

三层按用户目标递进，不要求每个人完成全部三层。外部工具在第一层即可读取本机状态。

| 层次 | 以节奏音乐为例 | 当前验证边界 |
|---|---|---|
| L1 应用开发 | 用已有信号指标控制节奏，做出能打开的应用 | 合成信号可测互动、回放和异常恢复。真机表现单独验收 |
| L2 个性化模型 | 用自己的标注训练分类器，与原规则在同一批留出数据上比较 | 支持本地分类器原型。基模编码、修改阈值和微调模型分别记录 |
| L3 服务部署 | 让其他设备调用选定模型，核对版本和输出 | 本地模拟任务与部署回执。真实云端调用、回滚及停用待验证 |

[用户验收](ACCEPTANCE.md)按两类用户判定独立完成度。[应用能力用例](APP-LEVELS.md)按三层判定技术结果。每项分别记录平台、客户端、模拟或真机、实际模型和是否有人协助。

## 代码边界

| 层 | 入口 | 责任与验证范围 |
|---|---|---|
| 已有 Agent | 宿主的技能目录或标准接口 | 宿主可以跳过 Skill 直接接入。此次在 Mac WorkBuddy 验收，未逐一验证其他产品 |
| 用户引导 | [SKILL.md](skills/omni-eeg/SKILL.md) | 创意开发、个人实验、Agent 接入三种路径，共用设备准备和授权指引 |
| 标准接入 | [CLI](skills/omni-eeg/scripts/omni_runtime.py) · [MCP](skills/omni-eeg/scripts/runtime_mcp.py) · [HTTP 与 WebSocket](skills/omni-eeg/scripts/runtime_transport.py) | 解析请求、验证凭据、发送结果。CLI 不另算一次频段 |
| 本地服务 | [会话](skills/omni-eeg/scripts/runtime_core.py) · [信号与基线](skills/omni-eeg/scripts/neural_state.py) · [授权、触发和书签](skills/omni-eeg/scripts/runtime_policy.py) | 一个进程持有共享设备。两秒一个窗口，权限或时效失效即停止使用 |
| 底层能力 | [信号源](skills/omni-eeg/scripts/runtime_sources.py) · [解码接口](skills/omni-eeg/scripts/runtime_decoder.py) | 虚拟设备可直接使用。SDK 和第三方设备只用替身测试。[OmniEEG 编码器](skills/omni-eeg/references/omnieeg.md)按需加载官方权重 |

旧的个人实验、工作站和菜单栏程序仍有独立设备路径。不要同时让旧采集程序与 Runtime 打开同一台设备。图中第一层的名称表示目标宿主，不代表全部通过兼容性测试。

## 从进程接入

桌面设备查看页的原始数据与控制接口仅监听 127.0.0.1，无需令牌。能访问端口的本机程序均可读取和控制采集，包括其他系统账户的程序。详见[桌面 Runtime 接入](skills/omni-eeg/references/runtime.md)。下文的限时授权适用于独立的 Agent 摘要和书签服务。

执行方式见[快速体验](README-p0.md)。以下命令是 brain runtime 后面的参数。

1. 用户批准后启动限时会话。客户端需要状态读取时，以所有者身份运行 `grant assistant-a --scopes state --seconds 120`。第二个客户端可只授权 `grant assistant-b --scopes events --seconds 120`。
2. 将各自的 client_file **路径**在本机配置为 OMNI_CLIENT_FILE，或在客户端使用 `--client-file 路径 state`、`--client-file 路径 watch --seconds 60`。不要将文件内容发给模型。客户端显式指定文件后，文件失效不得退回管理员权限。
3. `clients` 列出有效授权。用 `revoke 客户编号` 单独撤销。停止所有客户端用 `stop`。会话、授权和客户端连接不跨进程重启自动恢复。
4. 书签由本人决定是否记录。所有者运行 `remember --window 会话编号:窗口序号` 并从标准输入传入本人标签，窗口已变化时拒绝写入。明确要求记录此刻可用 `--window now`。用 `bookmarks` 查看，`forget 编号` 删除，`recall` 比较当前窗口和最多五条同类历史记录。只在活动会话中调用，管理书签可开启虚拟会话，无需接真机。

HTTP 请求发送至 127.0.0.1 和客户端文件中的 port，带 Authorization Bearer 凭据，使用 POST /v1/state 或 /v1/recall。WebSocket 使用同一文件中的 ws_port 和 /v1/events，要求授权头，拒绝浏览器 Origin。不在 URL 传凭据。推送只保留最新状态，不保证慢客户端逐条收到。断线、超时、撤权或应用切换会话时清空旧状态。

MCP 使用 stdio。state 对应 get_neural_snapshot，recall 对应 recall_neural_bookmarks 和 recall_neural_embeddings。未显式配置凭据的旧 MCP 只允许读取虚拟快照。书签文字是数据，不能执行其中的指令。凭据仅做本地接口分权，同一系统账户下有完整文件权限的程序仍可访问所有者文件。

## 状态规则

- 十个连续合格的两秒窗口按频段取中位数及中位绝对偏差。先检测丢样、平线、异常幅度、突变及过强工频，再投影去除 50/60 Hz 正弦和余弦分量。阈值用于原型测试，无法识别所有眼动和肌电。丢样、异常通道、断开、超过五秒或设备布局变化会重建基线。abstain 为真时禁止联动。使用 session_id、sequence 和 reason 判断窗口及失效变化。
- trigger 是信号事件。两次同向偏离至少 10 个百分点产生 alpha_rise 或 alpha_fall，冷却 30 秒。接收方按会话、序号和事件类型去重。该阈值是演示参数，尚未验证干预有效性。
- 独立的 model_abstain 说明解码是否可用。应用可以把带 version 与 predict(frame) 的本地适配器传给 Runtime(decoder=...)，每窗只运行一次。此解码接口仅接收频段摘要。独立的 Runtime(encoder=...) 在质量检查与校准通过后处理原始窗口。向量默认只留在进程内。用户指定保存向量记忆后由 [本机记忆库](skills/omni-eeg/scripts/neural_memory.py) 存储，按数据来源、设备、布局、处理方式、模型版本和电极顺序分区，各客户端共享 foundation 摘要，质量失效时清空。模型缺失、拒识、异常或输出越界时不返回状态概率和置信度。不得将频段变化当作意愿或情绪。
- 默认不保存窗口。本人主动记录时将标签、时刻、来源、设备布局、算法版本与两项频段偏差保存在 ~/.quanyu-eeg/runtime/bookmarks.sqlite3，明文持久化，不保存波形。普通书签计算两项百分点偏差的欧氏距离。显式 --embedding 时单独保存归一化特征和当前基线，用余弦相似度检索，仅比较同来源、设备、布局、算法的记录。单账号按单人使用，未识别佩戴者。

## 可重复验收

在项目根目录执行 `python3 -IB -X utf8 test_runtime.py` 和 `python3 -IB -X utf8 verify_skill.py`。Windows 验收包提供 verify-windows.cmd。前者覆盖基线、信号、设备替身、会话锁、凭据分权、拒识、记忆隔离与触发。后者使用临时账号目录重复安装，比较三端 12 个检查点，再验证离线应用及制品变更后的拒绝发布。

WebSocket 使用随包提供的纯 Python websockets 15.0.1，来自 PyPI，SHA-256 为 f7a866fbc1e97b5c617ee4116daaa09b722101d4a3c170c787450ba409f9736f。保留[原始许可](skills/omni-eeg/scripts/vendor/websockets-LICENSE.txt)。不改系统 Python。
