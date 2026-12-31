# 普通 Wave · 新建、验包和导入作品

按[设备与环境](devices.md)复用第 03 步核验通过的运行环境。下方示例使用 Mac 的 `scripts/setup-mac.command`，由助手替换为安装目录中该入口的绝对路径。Windows 将示例中的入口和 `--brain`、`--virtual-check` 分别替换成已核验解释器加 `-ISB` 及相应的 `brain`、`virtual_check.py` 绝对路径。

普通十一步必须先完成[creator 阶段门禁](creator-workflow.md)04–08各自检查，并用 `brain creator create --project 任务目录 -- ...` 进入09。本次所选算法/显示逻辑须有实际正常与异常组件验证，而非固定 α/β 测试。下方低层 `platform create`/`platform pack` 仅供明确的专业独立工程/示例说明，不能规避普通引导门禁。普通作者必须 `creator pack` 与 `creator verify-package` 绑定实际所选模型、功能入口与精确原包摘要；真实产品验收仍须普通 Wave。每次使用独立包路径。

## v3 · 新建作品的默认格式

新作品默认保存为 `omni.app.v3`。支持作者自有 HTML、JS、素材及本机模型。用户决定玩法和所需输入。起点代码、示例点位、模型权重、采样率都可替换。本人在普通 Wave 中任选实际符合要求的真实或虚拟设备，清楚标明来源。未核实的公开回放仅供查看质量。

### 从自己的工程开始

已有作品使用 `--entry` 指定入口。目录应只含准备交付的内容，不覆盖原清单。全新目录可先创建互动起点，再按创意改代码。示例名称、ID、署名与 MIT 仅供演示，交付前核实全部权属。第一条命令可直接生成带封面、玩法、可编辑代码和本机算法的示例。

```sh
scripts/setup-mac.command --brain platform create ripples --id lab.demo.ripples --name 光涟 --author Example --kind trigger --sites C3,C4 --min-hz 250
scripts/setup-mac.command --brain platform create atelier --id lab.demo.atelier --name 光庭 --author Example --version 1.0.0 --license MIT --entry pages/index.html --sites F3,F4 --min-hz 500 --batch-ms 100 --cover assets/cover.png --description '点击画布改变波纹方向，停止后清空反馈。'
```

- `manifest.json` 填写 id、name、author、version、license、入口 entry 和隔离宿主 `web.sandbox.v1`。需要实时输入时 permissions 为 `["channels.local"]`。input 包含 kind、names、minHz、unit、reference、quality、batchMs。普通跨设备实时作品必须显式 --sites 声明有序标准电极位置，依据实际头皮、耳周等所需位置，不用 CH1/CH2 等硬件通道号。Runtime 负责按设备可靠映射并将实际位置按声明顺序交付；缺位置、未确认映射或错位时 Wave 明确拒绝，不猜测。无输入作品使用 --no-input；内置明确示例自带输入。显式 --channels 仅用于已有设备专用工程，不能自动跨硬件映射为同一位置，需本人明确设备、核实映射与宿主实际能力，不宣称可移植。默认 250 Hz、100 ms 为可调整的模板数值；不默认点位。按需指定 `--reference`。`--no-input` 对应空权限和 input 为 null。运行前根据宿主能力、实际映射、速率、每帧上限与窗口检查兼容，不能为通过测试伪造输入。
- 封面在 `manifest.cover` 设置相对路径，普通 Wave 支持单帧 PNG、JPEG 或 WebP，最长边 2048 像素、文件至多 2 MiB。`wave-details.json` 为 `omni.app.details.v1`，用 description 填写具体玩法，players 为人数。双人作品用支持 `omni:multi-frame` 的作者入口和 `--player-inputs 角色.json`，参数为数组，写入详情的 playerInputs。每项为 `{"roleId":"left","input":{…}}` 结构，另一方使用独立角色 ID。每个 input 均含上述七项，第一方与 manifest.input 一致。每人独立选择设备并核对输入。每包核对 roles 内的 roleId、sourceId、sessionId 和 frame。任何一方连接、身份、来源、点位、采样或同步失效，整局清分并终止；由宿主建立新会话才能重新运行。双人自备作者可复用 scripts/v3/multi-stream.js（定义 createOmniMultiStream；须将该文件纳入作品目录并采用下述回调），不生成第二路或重用第一路。
- models 数组允许为空。为自有工程提供 `--models 模型.json` 或直接编辑清单，逐项填写 path、format、license、loader。加载器由作者提供，确保隔离宿主能本地执行。示例的权重文件与计算脚本在 model/ 下，默认互动采用一秒去均值 RMS 与手设缩放参数，只表达振幅变化，不推断专注、情绪或诊断。`--kind trigger` 示例在光环亮起时点击计次，省略则点击移动光源。
- 单人通过 `omni:frame` 接收本次声明的输入。核对可信宿主发出的真实来源标识、epoch、连续 cursor、Unix 秒时间戳、hz、unit、reference、quality、names 顺序及 samples 各通道的有限数值。缺点位、过期、乱序、断流、来源/epoch/采样变化和 omni:stop 终止本局并清分，须宿主重新开启新实例。切到后台不改变读取会话。仅同一来源和连接代次的质量拒识可暂停，保留身份锁并在新完整有效窗口恢复，不能因清空窗口而重绑设备。当前 raw 只由可信宿主按实际来源、有效标准点位、映射、采样率和能力交付；当前示例窗口协议 20–1000 ms 整数采样窗，实际能力由 Runtime 协商。公开回放缺映射时不宣称有 raw；不能按来源标签拒绝合法已核实通道，也不能因标签认定输入合格。禁止静默切源、持久化或上传原始信号。
- 整个目录会进入包。只用待分发文件，不放密钥、录制、人名、缓存或开发环境。拒绝隐藏文件、链接、路径冲突和越界引用。`files` 由打包器写入长度与 SHA-256，勿手填。默认上限 512 MiB、8192 项（含清单）、清单 4 MiB。打包和验包均不会执行作者代码。

### 两份可改写的独立工程

```sh
scripts/setup-mac.command --brain platform create reef --format v3 --example reef --id lab.demo.reef --name 深海拾光 --author Example --license MIT
scripts/setup-mac.command --brain platform create weather --format v3 --example weather --id lab.demo.weather --name 山间气候 --author Example --license MIT
```

| 作品 | 输入要求 | 实际计算与互动 |
|---|---|---|
| 深海拾光 | O1、O2，至少 250 Hz | 一秒 8–12 Hz 与 2–22 Hz 功率比加手设权重，改变拾光范围。点击水面或按方向键调整深度。 |
| 山间气候 | 16 路，至少 1250 Hz | 去均值 RMS 经空间投影控制山脊纹理。保留原输入要求，当前设备或服务速率不足时暂停试玩。 |

示例为手设参数的数学计算。可在 `model/weights.js` 和 `model/predict.js` 核对实际数值和计算。

### 本机校验与普通 Wave 试用

```sh
scripts/setup-mac.command --brain platform check reef
scripts/setup-mac.command --brain platform pack reef --out reef.omniapp
scripts/setup-mac.command --brain platform check reef.omniapp
```

Mac 先核对正在使用的 Wave.app 是否位于「应用程序」内。若宿主要求移入，提示退出后将 Wave.app 放入「应用程序」，从该处重新打开，再核对作品库。已有同名程序时不覆盖。导入对话框选择验过的 .omniapp 文件，向本人给出该文件实际完整路径。不要选择工程目录、Skill 目录、Wave.app 或把作品放入程序包。导入后在「应用」核对同一版本和可运行入口，卡片不可见或点开无首帧时记录实际提示并停步。

有回合的作品区分正常结算与宿主终止。可参考 scripts/v3/starter-app.js。结算只冻结本局分数，继续监听同一会话。重开复位计分、计时、冷却和交互，保留来源绑定和连续帧校验。断流、换源或 omni:stop 后禁止按钮复活旧读取。打包前用实际入口跑到结算，点击再来一局并验证新输入有效，另验失效后不能重开。第10步仍须本人在 Wave 内完成同一原包的两局。

每次使用工程目录以外的新文件名。`brain platform publish` 仅保存本机副本，不能代替 Wave 导入。第 09 步在普通 Wave 选择「应用 → 导入本地应用」，导入同一 .omniapp。核对标题、作者、版本、封面、玩法、人数与点位。在 Wave 内核对要使用的设备、实际点位和质量。连接设备后，同一系统账户下的所有本机应用均可通过官方 SDK 直接读取指标、控制事件和原始脑电，无需逐应用注册或授权。第 10 步核对运行、停止和断流。关闭页面或退出应用只结束自己的读取。明确断开设备会停止该来源的采集，所有应用随即停止读取。换源或重连后重新核验，不能沿用旧读数。

第 11 步记录原包摘要、用户试用结果和交付范围。当前流程到本机交付为止，不自动投稿、上架或请求账户权限。另有官网授权的内测投稿工具。须另行确认目标服务、作者权利和可见范围。以实际回执区分待审、已审核与已上架。

### 多人作者通用事件适配器

自有 HTML 加载 multi-stream.js 后，执行 createOmniMultiStream({playerInputs,onFrame,onPause,onStop})，playerInputs 与作品详情完全相同。onFrame 收到按角色的原始同步窗口，onPause 清空各自计算窗口并暂停，onStop 清除本局结果、禁止重开，仅宿主重新创建新实例。回调由作者实现，不硬编码模型、角色玩法或信号指标；任何权限、来源或时间约束失败由可信宿主关闭。
