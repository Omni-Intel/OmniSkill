# 第 11 步 · 从开发者电脑交付到另一台设备

桌面应用复用接收方已安装的受信 CPython（Apple 芯片 Mac 3.12，Windows x64 3.12 或 3.13）和共享 OmniRuntime。应用启动前会验证解释器和设备组件，不会自动下载、替换或升级 Python。低版本可升级到兼容的 3.12，版本更新或架构不匹配时请用适配现有环境的应用。签名或权限未通过时保留原有安装和系统保护。

应用访问设备需要单独同意。退出游戏、换设备或授权到期时确认控制事件停止。应用名不证明发行者身份，未经真机验证的版本不得声称支持真实设备。不得打包账号、令牌、密钥、设备地址或原始记录。

## 先验证应用内操作

默认用应用自己的窗口承载网页。启动后点「设置」→「虚拟设备」→「开始模拟」，看到波形后返回首页，确认读数持续更新，再次打开设置确认采集未中断。停止模拟并退出本次测试的 Runtime。整个过程不应弹出浏览器。只有用户明确选择网页版或同意浏览器方案时才交付浏览器版。

Apple 芯片 Mac 的打包脚本使用系统 WKWebView（最低 macOS 12），首页和设置页在同一窗口切换。关闭窗口只退出该应用和它的首页服务。共享 Runtime 可能继续采集，需要停止时先点「停止采集」。Windows 优先接入 WebView2，下面的 Windows 模板仍使用外部浏览器，不能当作已完成内嵌交付。

## Windows x64 与 Apple 芯片 Mac

先核对项目的 app-name.txt、app-id.txt 和目标平台。沿用应用 ID，修改显示名后重新打包。收到交付授权后，开发者从 Skill 的 scripts 目录运行下列命令。打包环境也需要可用的共享组件。自定义入口用 `--entry` 和 `--html`，额外资源请先扩展文件清单并核对许可。

- Windows 便携测试包使用标准 runtime_app.py 和 runtime_app.html。运行 `python -ISB app_package.py windows --portable --project 项目目录 --out 新文件.zip`。完整解压后运行 Start.cmd。启动脚本遵守 PowerShell 执行策略，若被拦截请停止并交由发行者处理签名。
- Windows 安装包运行 `python -ISB app_package.py windows --project 项目目录 --makensis NSIS路径 --out 新文件.exe`。需 NSIS 3 Unicode。安装和卸载仅针对本应用。两个入口都要求已登记且位于受保护 Program Files 目录中的官方 x64 Python 3.12。
- Apple 芯片 Mac 运行 `python3 -ISB app_package.py mac --project 项目目录 --out 新文件.zip`。需命令行开发工具。启动器核对已安装的 Python Software Foundation 发行者签名和系统信任状态。脚本的本地临时签名只供构建检查，公开分发前需正式签名、公证与许可复核。

旧命令可继续传入 `--kit`、`--python`、`--site`，打包时忽略这些目录。应用包不携带解释器、驱动或模型。首次使用前，若缺少共享设备组件，经本人确认后由 Skill 在已核验的同一解释器中自动准备，系统安装检查与本局设备授权各自独立。复测正常启动、拒绝授权、断线恢复及第二款应用复用。分别记录 Windows 实机、Mac 实机、虚拟信号与真实设备的结果。

## iOS 与 Android

手机运行应用内置 Runtime，首页打开应用内设置。每次新应用先从 scripts/mobile/mobile.html 开始，保留 settings 按钮，按创意实现 window.onOmniSamples(frame)。这是独立移动端适配，不能把桌面 Python 业务代码直接放入网页。frame 为 null 时清空。仅支持前台采集和 OmniBCI-8CH BLE 路径。要求设备支持经校验的通道配置读取。先验证虚拟源，再用支持的真机与桌面数据对照。

用 `python3 mobile_project.py --html 定制的移动页面 --project 项目目录 --out 新工程目录` 生成 Android Studio 与 Xcode 源码。保留设备选择和停止按钮。系统蓝牙权限仍由手机单独处理。Android 12+ 用 JDK 17、Gradle 8.9、SDK 35 构建 APK，交付前验证签名、安装和设备权限。iOS 16+ 用完整 Xcode、开发团队、唯一 bundle ID 与有效签名在 iPhone 上构建并测试。授权后通过合适的签名分发渠道提供给其他用户。源码工程不是安装包。测试签名不能冒充正式签名。

各端分别列出编译、签名、安装、虚拟、真机和收件人测试的结果。不能把 Mac 浏览器测试当作手机测试。缺少凭证、开发工具或目标硬件时保留已完成制品并注明范围。
