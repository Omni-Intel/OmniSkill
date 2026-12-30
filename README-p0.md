# Omni Runtime · 共享状态与虚拟设备

## 第一次体验

按 [GitHub 源码安装入口](docs/product/SKILL_INSTALL.md) 让 WorkBuddy 助手安装后，开启新任务直接说：

> 我没有脑电设备，帮我用虚拟设备验收三个客户端是否一致，模拟接触不良、丢样、断线、过期和恢复。给我能打开的回放和报告。

测试只访问本机。它使用独立临时凭据，启动一次虚拟设备和独立只读 MCP 与 WebSocket 客户端，逐个比较 12 个检查点的完整 JSON，退出后检查拒绝读取。输出目录中的 index.html 是加速离线回放，report.json 是模拟窗口记录。过期采用注入旧时间戳，不等待真实断流。

## Windows 与 macOS

Windows 解压验收包，双击 verify-windows.cmd。请使用 Python 3.9 或更高版本。脚本只在临时目录安装测试副本，结束后同目录保留一份虚拟回放与报告。它不会修改 WorkBuddy、注册 MCP 或安装设备驱动。缺 Python 时退出。Windows 用 py -3 或 python 替代下文的 python3。macOS 在项目根目录运行以下命令。

~~~sh
python3 -IB -X utf8 test_runtime.py
python3 -IB -X utf8 verify_skill.py
python3 -IB -X utf8 skills/omni-eeg/scripts/brain runtime test --out trial-01
~~~

## 同一设备供多个应用读取

用同一操作系统用户启动以下命令。各客户端不必使用相同的工作目录。也可直接指定已安装的 scripts/brain 绝对路径。

~~~sh
python3 -IB -X utf8 skills/omni-eeg/scripts/brain runtime start --device omni-8ch --seconds 300
python3 -IB -X utf8 skills/omni-eeg/scripts/brain runtime state
python3 -IB -X utf8 skills/omni-eeg/scripts/brain runtime watch --seconds 60
~~~

另一个终端可依次执行以下命令。每个模拟控制会立即注入一个窗口。后台约每两秒更新一次。初始校准需 10 个连续有效窗口，重连或过期后重新计数。

~~~sh
python3 -IB -X utf8 skills/omni-eeg/scripts/brain runtime simulate alpha
python3 -IB -X utf8 skills/omni-eeg/scripts/brain runtime simulate poor
python3 -IB -X utf8 skills/omni-eeg/scripts/brain runtime simulate disconnect
python3 -IB -X utf8 skills/omni-eeg/scripts/brain runtime simulate reconnect
python3 -IB -X utf8 skills/omni-eeg/scripts/brain runtime stop
~~~

MCP 宿主使用 Python 可执行文件、参数 -IB、-X、utf8、brain 绝对路径、runtime、mcp。也支持 agent serve --runtime。此入口按权限提供 get_neural_snapshot 和 recall_neural_bookmarks，连接不会开启采集。旧版 agent serve --demo 是独立的演练环境，不会自动接入共享会话。

## 实现边界

- runtime_sources.py 生成 2 或 8 通道合成波形，或从已安装的 OmniBCI SDK 逐窗读取。真机使用 live --port 端点 --seconds 120，要求前台本人确认。没有 Windows 驱动或 SDK 时不能连接真机。
- neural_state.py 在每个窗口筛查缺样、非有限数、平线和异常振幅，统一 α、β 相对功率与基线偏差。监测和对话的真机路径复用同一基线类。10 个连续两秒窗逐频段取中位数。仅输出特征，概率和置信度为空，不作心理推断。
- runtime_transport.py 将 HTTP 与 WebSocket 绑定到本机，使用文件锁防止重复服务。watch 使用 WebSocket 接收最新状态。客户端须检查时效与拒识。
- 运行时按助手和权限单独授权。本人标记的书签明文保存在本机。默认不保存原始脑电。详见[架构与隐私边界](ARCHITECTURE.md)。
- Windows 尚待实机验收，旧版菜单栏、Hook、独立标注和工作站没有全部迁移到共享服务。
