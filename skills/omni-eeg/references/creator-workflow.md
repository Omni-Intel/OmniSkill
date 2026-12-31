# 五步创作 · 助手操作手册

只在自己的 AI 工具里开发。以下是助手执行的命令，不是要求用户逐条完成的操作。不打开设备网页，不依赖连接状态，禁止模拟设备就绪或真人验收。复用宿主可信解释器运行 scripts/brain，命令路径见 SKILL.md。任务目录、下列文件和工程由助手创建。普通单人示例中的点位和速率需替换为本次实际需求。

## 1 说想法 · 2 定玩法

确认目标、反馈规则或模型及局限。在独立任务目录写入 UTF-8 input.omnirequirements。例如

```json
{"schema":"omni.runtime.device-requirements/1","sites":[{"site":"FZ","required":true},{"site":"CZ","required":true}],"minHz":250}
```

本人确认方案后执行 `brain creator begin --project 任务目录 --goal 目标 --purpose eeg --requirements input.omnirequirements --confirmed`。确认无脑电输入才改用 --purpose no-input 并省略 --requirements。需求文件只用于本地校验。所需设备由 Wave 根据最终包的 input 判断。恢复时用 creator status --project 任务目录，历史记录不证明当前设备可用。

## 3 做应用

完成原型并按下列命令验证实际代码。后续命令都在 creator 子命令后加 `--project 任务目录`。文件路径相对任务目录。

- `brain creator prepare --project 任务目录 --plan prepare.json`。直通示例 `{"mode":"passthrough","method":"原样","reason":"规则直接计算","requiredMetadata":["unit","reference"],"artifacts":[],"adapter":null,"delivery":{}}`。元数据需求留待运行时检查。使用 implementation 时列出 artifacts、adapter、delivery 并加 --fixtures 预处理用例.json。无输入时省略 --plan。
- `brain creator choose --project 任务目录 --choice choice.json --confirmed`。沿用本人确认的方案，声明 kind 为 none/rule/model，填写 name 和 reason，validationScope 选 component-only/human-required/live-raw-required 之一，artifacts 为代码依赖路径数组，adapter 为 {"path":"adapter.cjs","function":"run"}，delivery 见下文。无输入用 none、空数组、adapter 和 delivery 均为 null。
- `brain creator test --project 任务目录 --fixtures cases.json`。无输入省略 --fixtures。此处只验证组件，若需真人、原始样本或校准，在交付中标明尚未验证，不能宣称效果达标。

### 可信验证契约：实际数据，而非自报通过

由助手根据本次真实任务，在运行前固定 UTF-8 fixture 文档，定义两个以上不同的实际数据输入、正常预期与异常拒识要求。不要编造人体样本；用明确标注的合成数据，选择合理任务相关的规则与期待，不能降低真实用户目标。示例仅解释结构，具体算法、输入和预期必须按用户任务改写：

```json
{"schema":"omni.creator-fixtures/2","cases":[
 {"name":"信号正常","kind":"positive","input":{"valid":true,"samples":[1,3]},"expect":[{"path":"","op":"eq","value":2}]},
 {"name":"失效输入","kind":"negative","input":{"valid":false,"samples":[]},"expect":[]}
]}
```

正例 `expect` 是对实际 `output` 的 JSON Pointer（空路径表示整体输出）断言，支持 `eq/value`、数值 `approx/value/absTolerance`、`range/minimum/maximum`；针对任意标量、数组、对象和不同模型自主定义。至少一项正常和一项异常输入，预期在运行前记录并哈希，禁止通过空阈值、复制同输入或作者的passed字段伪过。异常必须返回明确拒识及空反馈。允许多个正常输入验证真实变化，而非固定单一模板指标。

实际适配器仅收到该用例的 `input`，不收到用例类别、预期、challenge、测试报告或凭据；Skill在隔离临时目录复制校验已确认的实际资源后真实调用所声明 Python/JS 函数。薄适配器可调用任何本机获准且可复现的模型/算法/资源；函数返回 `{"schema":"omni.creator-adapter-output/1","accepted":true,"output":<实际计算的JSON结果>}` 或拒识时 `{"schema":"omni.creator-adapter-output/1","accepted":false,"output":null}`。这是数据接口，不是作者的测试报告。不得输出`passed`回执或事先写死正反答案。可信驱动实际计算断言与拒识结果，前后比对代码、权重、适配入口、fixture、驱动摘要及本次需求，将实际合成输出和摘要保存到任务目录（不入包）。任何变更或运行失败都不通过。独立的实际作者/消费者验收仍必须证明最终作品真实调用所选实现，不能宣称对故意造假的本地代码或虚假的测试期待有全能防护。本地测试执行不是OS沙箱，不运行未经本人同意的陌生代码，不上传脑电或传凭据。

### 绑定真实功能交付依赖

选择声明的 `delivery` 包括 `entry` 最终HTML路径、`entrySource` 任务目录内实际原型HTML路径、`entryMode`（`route` 核对script/src及事件属性等功能入口路由；算法内嵌或复杂入口用 `exact` 并将完整HTML文件列入功能映射）、`files` 对象（最终作品内相对路径→本任务中确切已选源资源路径，例如 `{"model/predict.mjs":"prototype/predict.mjs"}`）、`models`（实际最终manifest模型清单数组；无需模型时为空）。预处理实现计划的 `delivery` 仅是相同路径映射。作者测试专用薄适配器不必随包分发，但真实被测并供作品消费的算法、权重、加载器、预处理、功能代码及入口都要正确声明；若代码/权重有合法转换，先实际验证转换后的最终实现及其对应资源，不可把不同结果冒充同一个模型。纯文字或CSS的UI修改如不改变功能路由和功能文件，可直接重打包，但新包仍要实际试玩；原生入口路由签名是保守变更检验，不能代替独立代码审查及GUI实际消费验证。

新建时执行 `brain creator create --project 任务目录 -- app --id lab.demo.flower --name 花园 --author 作者 --kind trigger --sites FZ,CZ --min-hz 250`。已有自编 HTML 用 --entry main.html，省略 --kind。无输入用 --no-input，省略 --kind、--sites 和 --min-hz。修改已有工程后可用 creator review-app --project 任务目录 --app app 重新检查。多人和设备专用作品按[专业规范](omni-app.md)单独验证。

## 4 检查打包

按顺序执行。替换任务目录为绝对路径，交付目录不含临时文件、适配器或开发记录。

```text
brain platform check 任务目录/app
brain creator pack --project 任务目录 --out 作品.omniapp
brain creator verify-package --project 任务目录 --package 作品.omniapp
```

## 5 导入 Wave 试玩

交付刚核验的文件，提示「应用 → 导入本地应用」。查看作品详情的输入要求，由 Wave 核验实际映射、速率、单位、质量与断流。在 Wave 选择合适的来源并运行，记录实际结果。无设备时可完成交付，试玩待验证。不要打开额外的设备页面或自动发布。
