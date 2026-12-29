## 开发与验收

## 实时应用

面向 Wave 商店时，直接走[商店建包与本机预览](omni-app.md)，不再创建桌面工程。其他桌面游戏先按[控制层](eeg-input.md#桌面游戏控制层)选择 --control。事件模板使用 runtime_app.html 的 onOmniControl，跳过下文样本模板的 Analysis 和 Processor 步骤。

本版不指定 `--control` 的 `brain runtime app` 生成独立质量模板。用 `Processor.add(status)` 核对本次设备和输入声明，未连接、点位或采样不足时不能继续。仅有质量信息，不读取原始样本。点停止结束本次连接，关闭页面后退出，超时自动释放。下文历史样本模板仅供已有独立工具、接口与相应权限的工程核对，不能用来启动第二套采集。

设计时就预留应用内返回路径。把首页所需字体、脚本和图片随包交付，不依赖外部网页。桌面入口沿用 runtime_home.launch 和原有设置接口，不自行调用浏览器或新开标签页。

1. 先问交付的设备和系统。AI 根据用户的创意拟名，无须为命名增加一轮。用户给过名字时优先用它。按[输入规范](eeg-input.md)准备声明，用 `brain runtime app --out work/my-app --name "打字小鱼" --input-spec 需求.json` 创建项目，移动端也可复用这个项目的元数据。可选 --id 指定自有包名。直接调用 CLI 时可传 --idea 作简单兜底。保留 runtime_home.py、runtime_client.py、runtime 目录和首页的设置按钮。保留 eeg-input.json、eeg_input.py 和 Analysis.add，应用逻辑写入 Processor.add，默认接收按声明取列的原始批次，处理后只把应用必需的数据交给 runtime_app.html。生成的计数示例须继续替换成用户需要的应用。移动端按[跨平台打包](delivery.md)生成内置 Runtime 工程。
   项目根目录的 app-name.txt 保存可修改的显示名，app-id.txt 保存不可随改名改变的公开 App ID。用户说「改叫月光小鱼」时运行 `brain runtime rename --project work/my-app --name "月光小鱼"`。用运行时的 name 渲染首页和标题，修改定制界面的旧文案，退出旧应用后重开，检查首页与设置显示。重新交付时用新名称打包。不要修改已签名应用。另做一款应用要新建项目，不能复制原 ID。
2. 桌面端 follow 自动发现本机 Runtime，须逐个授权。服务未启动时点设置启动。桌面 Runtime 只监听 127.0.0.1。请在设备页核对自己刚启动的应用和用途，分别允许原始脑电或控制事件。授权最长 15 分钟，可随时撤销，停止采集或换设备后须重新授权。应用名称由客户端提供，不代表签名认证。停流后清空，恢复后重新授权。
3. 应用不重开 SDK、不找文件、不自行产生信号。/v1/eeg 的 rows 默认逐行是原始样本，列为 names，单位微伏，hz 为采样率。source 可为 sdk、brainflow、virtual 或 replay。桌面端需要滤波或伪迹抑制时按[实时样本接口](runtime.md#实时样本接口)配置 follow 并修改 Analysis 处理无效样本。收到 None 或遇到过期、间断、来源变化、断开、撤权时清空缓冲和旧反馈。不同场次的样本不混窗。home 模板会在断流时重建 Analysis。信号质量、模型推理和交互按应用需求实现。
4. 验证两个应用同时读取、设备切换、停止和重启。不得将控制地址、凭据或原始数据写入日志或分发包。

## 离线回放

优先用 --file 本次录制.bdf 替代 --device cyton，保留相同预处理参数，禁止悄悄换源。下面的 cyton 示例仅用于另行选择的合成测试。

在新的工作目录创建自包含 HTML 和独立的测试脚本。实际调用中替换下面的路径，每次 run 使用不存在的输出目录。

```sh
./brain run --out work/trial-01 --device cyton --seconds 12 --preset basic --models ratio,strict --template work/app.html --test work/check.py --deploy none
```

- 前端写入一次 `const D=/*SESSION*/null;`。D.blocks 每项包含 t（秒）、bands（δ、θ、α、β、γ 相对功率）、spectrum、label。D.pred 与完整两秒窗对齐，来自第一个模型。D.source、D.name、D.model 标明来源。模板额外包含 `/*COMPARE*/` 时，D.comparisons 提供各组合的 device、model、outputs、score、reason。仅在需要时嵌入。用 textContent 显示文件名和标签，不引入外部服务。
- check.py 从标准输入读 JSON 数组，每项含 device、model、t、bands、prediction。标准输出只能是等长 JSON 数组，每项必须带布尔 ok。测试用户目标、边界和异常，尽量直接执行应用实际逻辑，避免重写同一计算当作验证。检查界面实际使用的数据，另测交互。测试替身无法验证浏览器画面和声音。
- 非零退出先查错误和 app-tests.json。修复根因后换输出目录重试，不放宽断言来求通过。检查 app.html 的数据注入与交互，第 11 步获准交付后必须运行 `./brain release work/trial-01`。它校验结果与制品后再发布。旧版本没有 release 时，先核对测试数量、每条 ok 以及输出与输入一致，再执行 `./brain deploy work/trial-01 --target local`。核对 dist/index.html。勿分享整个工作目录，里面有原始数据。发布页仍可能含特征和标签。
- 只报告实测结果、可打开文件和未验证范围。云端为模拟回执，只有用户要演练时才用 --target cloud，不给出虚假线上地址。

## 联动中断与证据

断线、接触差、过期或撤权后，立即清掉页面上的旧强度、预测标签和依赖读数的图形。用户选的固定鼓点等安全反馈可以保留，并标记无信号。断线期间拖动进度或继续播放仍须保持拒识，恢复后才显示有效读数。把这三步写进交互测试。用模拟 DOM 或音频替身只能报告逻辑测试，不能声称亲自听到或在客户端操作过。

独立生成的虚拟回放和共享会话分别注明来源。不能仅凭相同时长说页面数据来自正在运行的会话。仅明确要求的离线回放任务可独立使用文件。

## 需要时再用

- 文件回放使用 --file 路径替换设备参数。CSV 为 time、各信号列、可选 label 和 marker，单位为秒和微伏。也支持 OpenBCI GUI TXT。OpenBCI 桥接可先运行 ./brain gui doctor，./brain gui check 仅检查模拟收发。发送真实或录制信号涉及未加密组播，需要明确授权。
- 多模拟设备使用 --matrix。./brain train 训练.csv --out personal.json --preset basic 训练最近质心分类器。用同预处理、不同场次的测试集执行 --models personal.json,ratio,strict。不要把训练集重复、无标签、模拟设备得分当作真机结论。云端基础模型未接入。

测试前用 command -v node 检查 JavaScript 运行时。若 Mac 上没有 PATH 入口，可检查 /Applications/ChatGPT.app/Contents/Resources/node 是否存在且可执行。没有运行时就明确报告未执行的交互检查，不将 Python 数据测试计作页面验证。
