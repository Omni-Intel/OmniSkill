# OmniWave · 作品创建与投稿

由助手复用第 03 步核验过的解释器，在 Skill 目录后台执行。Mac 使用 Apple 芯片官方 CPython 3.12，Windows x64 使用官方 CPython 3.12 或 3.13。

随机模拟输入的作品先按 SKILL.md 第 08 步执行 `python -IB scripts/virtual_check.py`，确认本轮留出对照与拒识，未完成就停在第 08 步。独立合成对照不证明自定义计算图的效果。以下建工程命令仅用于第 09 步。先拟定应用 ID 和署名。每次使用新的包路径。已有 v1 工程沿用原格式。

## v3 · 自编网页作品，Mac 隔离内测

用户可以自己设计交互、计算和画面。首轮运行仅支持同批 Mac OmniWave Preview 和手选虚拟设备。既有 v1/v2 见后文。不要给 v3 连接真实设备、打开普通网页预览或承诺 Windows 已可运行。示例署名与 MIT 许可仅用于示范。投稿前逐项核实作者、代码、模型和素材的权利。

### 从自己的工程开始

在独立的干净目录准备 HTML、相对路径 CSS、本机图片和常规 JS。`--entry` 可在已有工程中创建清单，不覆盖源码。若需空白工程，使用新的目录名，省略 `--entry`。以下命令由助手运行。

```sh
python3 -IB scripts/brain platform create atelier --format v3 --id lab.demo.atelier --name 光庭 --author Example --license MIT --entry pages/index.html --sites C3,C4 --min-hz 250 --batch-ms 100
```

- `manifest.json` 指定入口、版本、许可和 `web.sandbox.v1`。`--sites` 对应大写点位，也可改用 `--channels` 指定有序通道名。默认 O1、O2，250 Hz，100 ms，uV，设备参考，要求有效质量。按设备能力选择，无法满足就停止。`--no-input` 不请求通道权限，清单的 input 为 null。包可表达此类作品，启动须确认宿主支持。
- 模型可以留空。使用模型时，为 `models` 的每一项填写 `path` 权重相对路径、`format` 格式、`license` 许可和 `loader` 加载计算脚本。权重字节可归档，不保证任意原生库或二进制框架可执行。示例用普通脚本依次载入权重、计算、交互和信号处理代码，无跨域模块或网络请求。
- 宿主单向投递 `window.addEventListener('omni:frame', ({detail:f}) => …)`。核对 f.source 为 virtual、epoch、递增 cursor（批末下一样本序号）、timestamp（Unix 秒）、hz、unit、reference、quality、names 顺序及 samples 中逐通道数值数组。断流、缺点、乱序、过期、无效或收到 `omni:stop` 时清空计算窗口、停止反馈。不得保存原始信号、联网、申请额外权限或通过代码自动授权。
- 整个目录会进入包。只用待分发文件，不放密钥、录制、人名、缓存或开发环境。拒绝隐藏文件、链接、路径冲突和越界引用。`files` 由打包器写入长度与 SHA-256，勿手填。默认上限 512 MiB、8192 项（含清单）、清单 4 MiB。打包和验包均不会执行作者代码。

### 两份可改写的独立工程

```sh
python3 -IB scripts/brain platform create reef --format v3 --example reef --id lab.demo.reef --name 深海拾光 --author Example --license MIT
python3 -IB scripts/brain platform create weather --format v3 --example weather --id lab.demo.weather --name 山间气候 --author Example --license MIT
```

| 作品 | 手选虚拟设备 | 实际计算与互动 |
|---|---|---|
| 深海拾光 | virtual，O1、O2，250 Hz | 用一秒 8–12 Hz 占 2–22 Hz 功率比和两项手设权重，经逻辑函数改变拾光半径。点击画面或按上下键驾驶潜艇，收集八枚光珠。 |
| 山间气候 | virtual2，16 通道，1250 Hz | 对一秒去均值均方根做四组加权空间投影和 tanh 映射。点击天空移动光源，切换晚霞和极光，看山脊随各路信号变化。 |

两例均为手工设权的数学模型，只演示合成信号的变化，不代表经过训练或得到真人专注、情绪或医学判断。可在 `model/weights.js` 和 `model/predict.js` 核对实际数值与计算。

### 校验、试用和内测投稿

```sh
python3 -IB scripts/brain platform check reef
python3 -IB scripts/brain platform pack reef --out reef.omniapp
python3 -IB scripts/brain platform check reef.omniapp
```

对其他工程替换同一组路径。每次使用工程目录之外的新文件名。`brain platform publish reef.omniapp` 仅保存本机副本，`brain platform list` 可查看。试用时在同批 Mac OmniWave Preview 点「选择本地作品」，核对原包、点位和速率，由本人手选匹配的虚拟设备并点「授权并运行」。随时点「停止」。拒绝、到期或连接断开均停止。核验包与本人试用分别记录。无法运行就停在第 09 步。

仅当第 10 步试用通过，作者明确授权该精确包及登录桌面内测范围，且已启用同批 v3 服务，才在第 11 步使用 `brain platform submit reef.omniapp --channel beta --confirm-rights --confirm-v3-beta`。每次一包，本人完成官网配对。分段上传中断可用同一账号和原包续传，保留上传编号并用 `brain platform pilot status --v3-upload 上传编号` 查询。已完成就先查回执，不重复提交。`manual` 等待人工复核，`approved` 等待运营上架，仅 `listed` 且 channels 含 beta 表示在已登录桌面内测目录上架。匿名目录、自动上架和 public 均不适用于 v3。下文开放范围及投稿参数只适用于 v1/v2。

## v2 · 由作品声明输入和本机算法

需要自定通道、计算方式和画面联动时使用 v2。第 02 步按玩法确认点位和最低采样率，第 07 步确认算法、模型及素材许可。示例作者和 MIT 许可只用于以下示范，创作时务必换成已确认的署名和许可。第 09 步先生成新工程。

```sh
python3 -IB scripts/brain platform create tidelight --format v2 --id lab.demo.tidelight --name 潮光 --author Example --sites O1,O2 --min-hz 250 --model relativeAlpha --license MIT
python3 -IB scripts/brain platform create pulseorbit --format v2 --id lab.demo.pulseorbit --name 星轨 --author Example --sites C3,C4 --min-hz 200 --model rms --license MIT
```

| 作品 | 点位与最低采样率 | 本机计算 | 画面 |
|---|---|---|---|
| 潮光 | O1、O2，250 Hz | 两点 8–12 Hz 与 2–22 Hz 的功率比取均值 | 光点上下移动 |
| 星轨 | C3、C4，200 Hz | 两点去均值均方根取平均，再除以 100 微伏 | 光点左右移动 |

这是两份可重写的起点。让助手按用户的想法直接修改工程 JSON，无需选定游戏模板。作品不得推断意图、情绪或医学状态。

- `manifest.json` 声明作品 ID、版本、说明、许可、权限和输入。仅可请求 `channels.local`。点位按顺序填写 1–8 个不同的大写标识，最低采样率为 50–1000 Hz 的整数，单位为 uV，按设备参考，要求质量有效。按需声明，不能从设备名猜接线。工程不填文件摘要，打包时自动写入。
- `scene.json` 可自定义标题、1–64 个圆形或矩形元素、六位十六进制颜色、目标和达标窗口数。x、y、size、goal 取 0–1，每个元素可绑定 x、y 或 size，scale 为 −1 到 1。hold 是 1–60 个连续窗口。示例阈值为 0.55，连续 3 窗达标。
- 可选的 `model.json` 是有版本和许可的受限计算图，只依赖 `omni.math.v1`。每秒按点位去均值，再对 1–16 项特征计算相对 α 功率或均方根。各特征只能引用已声明的点位。权重求和后加偏置，有限值截到 0–1。无有效信号时拒绝计算。若只需首个点位均方根除以 100，可选 `--model none` 并只声明该点位。无需权重下载。
- 使用包内固定封面，不添加程序、外部资源或样本文件。包内仅有清单、场景、封面和可选计算图，总计不超过 96 KiB。详见[结构约束](../scripts/omni.app.v2.schema.json)。

```sh
python3 -IB scripts/brain platform check tidelight
python3 -IB scripts/brain platform pack tidelight --out tidelight.omniapp
python3 -IB scripts/brain platform check tidelight.omniapp
python3 -IB scripts/brain platform check pulseorbit
python3 -IB scripts/brain platform pack pulseorbit --out pulseorbit.omniapp
python3 -IB scripts/brain platform check pulseorbit.omniapp
```

### 可选的多阶段玩法

在工程的 `scene.json` 中添加 `states` 数组即可自定义跳转，保留原有的 `goal` 和 `hold`。下方是合并到场景的字段，示范先连续两窗进入目标区，再连续两窗回落。改动后同步修改玩法说明，另用新路径打包。

```json
{
  "states": [
    {"min": 0.55, "max": 1, "hold": 2, "hit": 1, "miss": 0, "label": "进入光圈"},
    {"min": 0, "max": 0.4, "hold": 2, "hit": -1, "miss": 0, "label": "返回起点"}
  ]
}
```

可定义 1–32 个状态，从数组下标 0 开始。每个有效窗口最多跳转一次。区间满足 0 ≤ min ≤ max ≤ 1。在区间内连续达到 hold 个窗口后跳到 hit，hold 取 1–60 的整数。有效读数在区间外时清零连续计数并跳到 miss。两个跳转值均为数组内下标，−1 表示完成。label 遵循场景标题规则，最多 48 个字符。无效窗口不触发跳转。

### v2 同包核验

核对三次回执的 ID、版本和摘要一致。修改任一文件后重新核验，已发布作品必须递增版本。第 09–10 步使用支持通道订阅的原生 Wave 核对同一个包。受信宿主在用户主动选择设备并单独同意后按需订阅 60 秒，原始样本只在宿主本机计算，网页和云端均不接收。核对缺点位、质量不足、过期、断流、换源和撤权时停止反馈。到期不自动续权。

本批沿用 2026.12.29.7 引擎，需与新增通道订阅的连接器和 Wave 同批核验。旧的 `platform preview` 只支持 v1，不能代替 v2 试玩。缺少匹配宿主或引擎时停在第 09 步并说明原因，不提交。第 11 步仅在实际验收通过、作者明确同意后，使用下方相同投稿入口，将文件名替换成所核对的原包。

## v1 · 控制事件与自由场景

```sh
python3 -IB scripts/brain platform create garden --id lab.demo.garden --name 花园 --author 作者 --kind continuous
python3 -IB scripts/scene.py references/example.html garden
```

把 example.html 复制到工程外修改，重新编译。完善 manifest.json 中的 subtitle、guide、manual，描述玩法、输入和授权，不以来源区分应用。设备页明确展示所选来源。优先连接真实设备，只有用户主动选择时才可用虚拟设备。切换来源须重新授权和校准，不把试玩当真人效果。将自己的无 EXIF 基线 JPEG 放在 garden/cover.jpg，边长不超过 2048，最多 80 KiB。可用 scripts/cover.jpg 作为开发封面。不要改写自动生成的 eeg-input.json、control.json 或 events 权限。只接收枕区 O1、O2，至少 250 Hz，会话校准后输出连续值或触发事件，证据 untested。控制值不表示心理状态或医疗测量。

### v1 画面与规则

任意组合 1–96 个图层。使用 XML 兼容 HTML 子集，main 的背景和各层颜色使用六位十六进制。div 或 span 的 class 可选 rect、circle、text。坐标范围按 340 × 200 设计，矩形左上角，圆形中心及半径 w，文字居中、字号 h、最大宽 w。文字可含 {score}。不加载外部资源。仅本机渲染。封面按审核结果展示。

script 内写 JavaScript 数值表达式子集，每行用分号分隔。可引用 time、dt（有效秒数）、value（0–1）、edge（首次上升为 1）、s0 至 s31（初始为零，连续编号）。状态按上一帧同时更新，随后计算 score 和 finish。支持 + - * / %、比较、sin、cos、floor、abs、min、max、select(条件,真值,假值)。除零返回零。小于号写作 &lt;。无需循环，最多 2048 个表达式节点、16 层深度，最长 30 分钟。源文件不进入安装包。编译成 omni.scene.v1 JSON，客户端不执行任意脚本，不提供 DOM、网络、文件或原始数据。禁止持久化用户信息。作品需在测试副本核对信号中断、暂停、恢复、退出与结算。

```sh
python3 -IB scripts/brain platform check garden
python3 -IB scripts/brain platform pack garden --out garden.omniapp
python3 -IB scripts/brain platform check garden.omniapp
```

### v1 第 09–10 步 · 在本机运行同一作品

作品按有效运行时间计时。校准、等待信号、暂停期间不推进进度。界面提示校准时先等待，恢复后从下一段有效控制继续。不要猜测需要几秒、反汇编安装文件或另做计时器。获取不到有效信号时报告页面原文，回到设备选择核对质量。重新连接后需要本人再次授权。

用户确认要做商店作品时，第 02 步就写明「后脑左右 O1、O2，采样率至少 250 Hz」。第 09 步完成以上建工程、编译、核验、打包和再核验后，由助手在用户电脑的后台执行以下命令。路径替换为实际核验的原包。

```sh
python3 -IB scripts/brain platform preview garden.omniapp --no-browser
```

只将首行一次性本机链接发给当前用户，不保存、截图或转发链接。保持预览进程运行。链接过期或重载时重新打开同一包，不改游戏或设备。页面仅渲染核验后的自由场景或星图，不运行作者脚本，不申请原始样本。禁止通过独立采集进程、单独页面或另建桌面工程替代预览。旧版自有游戏使用对应 Wave 专用渲染器，按兼容范围分别记录。

先检查真实设备。Skill 页面不能替 Wave 前台签署真机授权。用户主动选择虚拟设备后才能连接，公开回放未核实后脑点位时禁止开局。核对来源与质量，由用户自己勾选本局控制事件权限，点击「开始游戏」。第 10 步由本人试用、暂停、恢复并完成或退出本局。退出立即撤权和释放本局连接，留着页面再开一局也需重新确认。多人共用电脑时，其他应用的授权与连接独立。单局最多 15 分钟。网断、掉线或拒绝时不自动重连或改来源。若改过包，重新核验和试用。

## 第 11 步 · 提交已确认的作品

两种格式包上限均为 96 KiB。v1 固定五文件，v2 三或四文件。`brain platform publish 作品.omniapp` 仅写本机目录，不上传、不启动。确认公开授权后执行以下命令，开放内测将下方的 `--channel public` 换成 `--channel beta --confirm-open-beta`。两种渠道上架后均可被所有访客看到，须先取得作者对所有访客开放的授权。兼容旧版私有内测的服务不可按新版开放内测处理。一次提交最多八款，每款一个版本，账号普通额度三款、每款三版、总计 384 KiB。平台保留 cn.omni.*，第一方需另验受邀身份与固定包摘要。

```sh
python3 -IB scripts/brain platform submit garden.omniapp --channel public --confirm-rights
python3 -IB scripts/brain platform remote
```

使用 `python3 -IB scripts/brain platform pilot login` 可单独验证授权，会话不会保留。投稿时再次配对。仅在固定官网由开发者本人完成配对。本测试站未配置额外内容规则时，基础检查通过、作者明确同意公开且权限有效的投稿自动审核上架。有额外规则时按实际审核状态说明。来源、封面、权限、内容与实际运行仍须核查，私有稿不得公开。未上架时不得声称发布完成。断网先查 platform pilot status，再用原包重试。比对 ID、版本、摘要、public 渠道和空白玩家下载。若旧站拒绝配对，确认服务版本，暂停自动投稿。仅在官网明确提供手动送审且支持当前包时，可由本人登录开发者账号，在「我的应用」上传同一验过的包，核对摘要、声明与范围。旧星图可选 platform pilot journey sky。
