# OmniWave 5.0 自定义场景

Python 3.9+。在 skill 目录执行。Windows 可用 py -3。先拟定应用 ID 和署名。每次使用新的包路径。

```sh
python3 -IB scripts/brain platform create garden --id lab.demo.garden --name 花园 --author 作者 --kind continuous
python3 -IB scripts/scene.py references/example.html garden
```

把 example.html 复制到工程外修改，重新编译。完善 manifest.json 中的 subtitle、guide、manual，描述玩法、输入和授权，不以来源区分应用。设备页明确展示所选来源。使用兼容新版桌面端，体验时可选 Runtime 虚拟设备的游戏测试，校准并授权控制事件。切换来源须重新授权和校准，不把试玩当真人效果。将自己的无 EXIF 基线 JPEG 放在 garden/cover.jpg，边长不超过 2048，最多 80 KiB。可用 scripts/cover.jpg 作为开发封面。不要改写自动生成的 eeg-input.json、control.json 或 events 权限。只接收枕区 O1、O2，至少 250 Hz，会话校准后输出连续值或触发事件，证据 untested。控制值不表示心理状态或医疗测量。

## 画面与规则

任意组合 1–96 个图层。使用 XML 兼容 HTML 子集，main 的背景和各层颜色使用六位十六进制。div 或 span 的 class 可选 rect、circle、text。坐标范围按 340 × 200 设计，矩形左上角，圆形中心及半径 w，文字居中、字号 h、最大宽 w。文字可含 {score}。不加载外部资源。仅本机渲染。封面按审核结果展示。

script 内写 JavaScript 数值表达式子集，每行用分号分隔。可引用 time、dt（有效秒数）、value（0–1）、edge（首次上升为 1）、s0 至 s31（初始为零，连续编号）。状态按上一帧同时更新，随后计算 score 和 finish。支持 + - * / %、比较、sin、cos、floor、abs、min、max、select(条件,真值,假值)。除零返回零。小于号写作 &lt;。无需循环，最多 2048 个表达式节点、16 层深度，最长 30 分钟。源文件不进入安装包。编译成 omni.scene.v1 JSON，客户端不执行任意脚本，不提供 DOM、网络、文件或原始数据。禁止持久化用户信息。作品需在测试副本核对信号中断、暂停、恢复、退出与结算。

```sh
python3 -IB scripts/brain platform check garden
python3 -IB scripts/brain platform pack garden --out garden.omniapp
python3 -IB scripts/brain platform check garden.omniapp
```

包上限 96 KiB，五文件。platform publish 仅写本机目录。确认公开授权后执行以下命令，开放内测将下方的 `--channel public` 换成 `--channel beta --confirm-open-beta`。两种渠道上架后均可被所有访客看到，须先取得作者对所有访客开放的授权。兼容旧版私有内测的服务不可按新版开放内测处理。一次提交最多八款，每款一个版本，账号普通额度三款、每款三版、总计 384 KiB。平台保留 cn.omni.*，第一方需另验受邀身份与固定包摘要。

```sh
python3 -IB scripts/brain platform submit garden.omniapp --channel public --confirm-rights
python3 -IB scripts/brain platform remote
```

使用 `python3 -IB scripts/brain platform pilot login` 可单独验证授权，会话不会保留。投稿时再次配对。仅在固定官网由开发者本人完成配对。普通自定义场景进入人工审核，核查来源、封面、权限、内容与实测。未上架时不得声称发布完成。断网先查 platform pilot status，再用原包重试。比对 ID、版本、摘要、public 渠道和空白玩家下载。若旧站拒绝配对，确认服务版本，暂停自动投稿。仅在官网明确提供手动送审且支持当前包时，可由本人登录开发者账号，在「我的应用」上传同一验过的包，核对摘要、声明与范围。旧星图可选 platform pilot journey sky。
