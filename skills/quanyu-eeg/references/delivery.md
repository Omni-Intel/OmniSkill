# 第 12 步 · 从开发者电脑交付到另一台设备

接收方只拿应用包和自己的设备。在首页点「设置」，模拟无需授权。首次连接真机时点「连接并允许读取」，成功后自动接收数据，撤销只影响真机。更换设备不需要重新授权。桌面和手机均不得打包账户数据、只读令牌、密钥、已保存的蓝牙地址、个人标签和原始记录。暂停应用和停止设备采集的含义需明确区分。

## 先验证应用内操作

默认用应用自己的窗口承载网页。启动后点「设置」→「虚拟设备」→「开始模拟」，看到波形后返回首页，确认读数持续更新，再次打开设置确认采集未中断。停止模拟并退出本次测试的 Runtime。整个过程不应弹出浏览器。只有用户明确选择网页版或同意浏览器方案时才交付浏览器版。

Apple 芯片 Mac 的打包脚本使用系统 WKWebView（最低 macOS 12），首页和设置页在同一窗口切换。关闭窗口只退出该应用和它的首页服务。共享 Runtime 可能继续采集，需要停止时先点「停止采集」。Windows 优先接入 WebView2，下面的 Windows 模板仍使用外部浏览器，不能当作已完成内嵌交付。

## Windows x64 与 Apple 芯片 Mac

Windows 若只需本地测试包，使用标准 runtime_app.py 和 runtime_app.html 入口，运行 `python -IB app_package.py windows --portable --project 应用目录 --kit 离线依赖目录 --out 新文件.zip`，无需 NSIS。解压全部内容后运行 Start.cmd，用户无需预装 Python。安装版另按下方操作。

先核对项目中的 app-name.txt 与 app-id.txt。使用显示名作为安装包文件名和桌面图标名，改名后重新打包。打包命令默认读取项目名，传 --name 会更新项目显示名。手机项目保持原包名和签名，换包名会被系统视为新应用。

授权交付后，针对桌面模板运行本包 scripts/app_package.py。以下均在开发者端操作。项目默认为 runtime_app.py 与 runtime_app.html，文件名不同要指定 --entry 和 --html。插入自定义模块、本地资源或模型时先扩展显式文件清单并核对许可。默认只带基础应用和八导运行环境。模板未包含模型权重。

- Windows 使用 Python 3 运行 `app_package.py windows --project 项目目录 --kit 离线依赖目录 --makensis makensis路径 --out 新文件.exe`。要求 NSIS 3 Unicode。依赖目录包含 python-3.12.10-embed-amd64.zip、numpy-2.5.5-cp312-cp312-win_amd64.whl、omnibci-0.3.6-cp311-abi3-win_amd64.whl。脚本核验各自 SHA-256，分别来自 Python 官方、PyPI 和 Omni-Intel/omnibci-python v0.3.6。缺依赖先说明并取得安装或下载授权。安装到当前用户，含桌面入口和卸载项。验证中文路径、无 Python 环境、蓝牙权限和 USB 端点。
- Apple 芯片 Mac 用 `app_package.py mac --project 项目目录 --python 独立可迁移的Python3.12根目录 --site 已安装SDK和numpy的site-packages --out 新文件.zip`。需命令行开发工具和独立 Apple Silicon Python。此脚本只做本地临时签名。公开分发前需适当的签名、公证和许可复核，私有蓝牙地址查询组件不用于 App Store。系统拦截时不要指导关闭防护。
- 桌面应用按 App ID 和本机用户密钥识别。显示名、安装路径不参与新版身份计算。相同项目的重打包沿用 app-id.txt，分发包只带公开 ID 与名称，不能包含本机密钥或授权。不同应用即使同名也应有不同 ID。旧版无 ID 的应用继续按原名和路径识别，升级到新 ID 后首次真机读取需重新确认，不按名字转移授权。移到另一台电脑必须由新用户重新允许。测试重装或同一设备重启时说明保留的授权状态。

## iOS 与 Android

手机运行应用内置 Runtime，首页打开应用内设置。每次新应用先从 scripts/mobile/mobile.html 开始，保留 settings 按钮，按创意实现 window.onOmniSamples(frame)。这是独立移动端适配，不能把桌面 Python 业务代码直接放入网页。frame 为 null 时清空。仅支持前台采集和 OmniBCI-8CH BLE 路径。要求设备支持经校验的通道配置读取。先验证虚拟源，再用支持的真机与桌面数据对照。

用 `python3 mobile_project.py --html 定制的移动页面 --project 项目目录 --out 新工程目录` 生成 Android Studio 与 Xcode 源码。保留首次连接真机时的读取说明和撤销按钮。系统蓝牙权限仍由手机单独处理。Android 12+ 用 JDK 17、Gradle 8.9、SDK 35 构建 APK，交付前验证签名、安装和设备权限。iOS 16+ 用完整 Xcode、开发团队、唯一 bundle ID 与有效签名在 iPhone 上构建并测试。授权后通过合适的签名分发渠道提供给其他用户。源码工程不是安装包。测试签名不能冒充正式签名。

各端分别列出编译、签名、安装、虚拟、真机和收件人测试的结果。不能把 Mac 浏览器测试当作手机测试。缺少凭证、开发工具或目标硬件时保留已完成制品并注明范围。
