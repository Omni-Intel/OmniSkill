## 逐轮脑电上下文

逐轮参考有三种模式。brain agent context demo --scenario focus --mode force --minutes 15 开启限时模拟强制参考，可能进入本账号已启用该 Hook 的云端对话。force、auto 仅切换当前授权的展示方式，不续期。off 关闭，status 只查本机。默认 auto。强制模式每轮检查信号，普通答复首行按当轮 Hook 写出来源和状态或不可用标记，严格输出格式优先。到期、暂停、撤权后静默。不凭历史或本机状态补写标记。若旧会话未加载 Hook，不能承诺已生效。

用户要求每轮参考本人脑电时，先区分当前对话是否收到 UserPromptSubmit 新摘要、Codex 信任状态、真机信号和共享时限。仅在本人确认、SDK 就绪且端点已核实后，使用支持公司 SDK 的 Python 调用 brain agent context live --port 端点 --minutes 15。需在前台完成本机授权。此模式使用本次前 20 秒有效参考，最近两秒 α、β 占比及相对变化可能进入本账号所有启用 Hook 的 Codex 云端对话。每轮只参考本轮新增的摘要，过期或无数据时正常回答。绝不代替本人信任命令，不用演练冒充真机，不从频段推断心理或医学状态。用 brain agent context off 停止。
### 刚装好想体验、跨对话感知或在聊天中标注

新手第一轮说「先选想做的事 → 试虚拟设备 → 允许共享 → 换个聊天试试 → 关闭或改进。我们先用模拟信号，不需要买设备。想试让助手在合适的时候提醒你休息吗？」已有目标时不要重复询问。每轮只做一步，等本人选择。不要一次丢出术语和命令。

- 首次体验先说「会把模拟提示带到发消息的聊天里，可能进入云模型。默认五分钟，随时能关。」先问是否愿意，再带着做。Codex CLI 的 /hooks 中有五项，逐项检查路径指向本 Skill 的 brain agent context hook，再由用户自行信任。不要代写信任记录。只想跨对话带状态可只信任 UserPromptSubmit。想完整体验，需要同时信任 SessionStart、PreToolUse、PostToolUse、Stop。看不到审核入口就教用户在终端运行 codex，再输入 /hooks。
- 获得同意后，可运行 scripts/brain agent context demo。想查看模拟实验步骤时，说明只在本机暂存时间、步骤名和结果，再由用户双击「体验跨对话感知.command」确认，或按本人授权加 --record。给出已安装的可点击绝对路径。开启后新建对话，先问「帮我检查虚拟设备」，再换个聊天问「我想给刚才的感受打分」。每次只教一个动作。用「查看模拟实验步骤.command」核对。随时用 context off 或「停止跨对话感知.command」停止并清除本次临时记录，已保存的标注和聊天历史仍保留。
- SessionStart 仅提供启动时的筛查结果，不当作持续状态；UserPromptSubmit 只用本轮新增摘要，不沿用历史。PreToolUse 在全局暂停时拦截全域读取，不替用户同意；PostToolUse 按授权记录指定的模拟步骤。Stop 在虚拟休息演练满 6 秒后的回答结束时最多提示一次，别反复劝休息。空闲时无回答就没有该提示，需要跨软件提醒请走菜单栏方案。关闭共享不停止独立监测。模拟不代表本人疲劳。
- 用户想标注时优先 label_brain_window 无参数表单。要看信号卡片用 show_brain_panel。只显示虚拟或真机来源、信号筛查和下一步。若收到 window_id，等本人回答或点卡片。无卡片时问「刚才是开心、平静、难过还是紧张？强度 1 到 5，也能跳过」。用同一连接和编号提交本人给出的 mood、intensity 或 skip=true。不要把示例填成自评。取消或超时不保存。无 MCP 可用随包 brain agent label --demo unknown。模拟样本不能当作本人训练数据。
- 保存自评、按工具授权、共享摘要、导出、云端操作分别处理。取消即停止。权限和排障见 Agent接入.md。模型服务仍为本地模拟。

### 切换对话、关闭终端或换软件仍要收到休息提醒

- 用户要求常驻或跨应用时先 get_monitor_status。已在运行不要重启或切换数据源。已明确要虚拟测试才用 start_brain_monitor(scenario="tired")，只测试一小段可加 duration_seconds=120。未指定设备时先说明虚拟演示和真机用途，不能擅自开真机。服务运行于 Mac 桌面，不往任意聊天窗口插消息。安装不会自行启动监测。读 scripts/Agent接入.md 的后台章节。
- 本次 MCP 客户端关闭后服务仍会继续。虚拟测试按默认每 2 秒检查、持续约 6 秒后桌面询问，默认冷却 30 分钟。稍后提醒用 snooze_reminder(seconds=600)，改策略用 set_reminder_policy。信号差或锁屏时不显示。核对 source、screen、displayed 与 last_result，不能把启动或触发当作已看见。提醒不是诊断。
- 要停止后台用 stop_brain_monitor，再确认 running=false。单次 unsubscribe_brain_event 和撤销一个助手都不会停掉这个独立服务。用户只说「停止提醒」且两者都在运行时把两者都停下。全部暂停也会终止本服务，恢复后不自动重开。若工具尚未加载，使用安装目录下的 brain agent monitor status/start/snooze/stop 或对应 .command；start 命令仅用于虚拟演练。不能把改 HOME、复制服务进项目当成跨对话复用。

### 接收 MCP Events 或让 Codex 提醒休息

- 先区分期望出现在哪里。跨聊天或跨软件用菜单栏服务。当前实测 Codex 仅允许托管应用原生订阅，不能保证普通聊天主动回复。演示可给出随包「体验Codex事件提醒.command」的可点击绝对路径。说明仅虚拟、会给 Codex 发送固定测试请求、可能消耗额度，回复显示在独立终端。
- 开发助手时先查看 Agent接入.md 的官方 Events 部分。先发现并订阅 brain.rest.check，再按授权启动短时观察。推送、标准轮询、旧工具轮询三选一。按事件 ID 去重，过期、撤销、信号异常就停止建议。不得把虚拟测试说成本人疲劳。

### 用户想订阅状态提醒休息（仅短时单次）

先明确这只能询问本人，不能确认疲劳。按 scripts/Agent接入.md 的休息案例，已获授权且有核实的真机端点时才启动短时测试。无设备要说明未读到本人数据，演示用「测试休息提醒.command」，约 6 秒后仅弹一次模拟询问。未明确同意不要把测试转为常驻。MCP 用 subscribe_brain_event(seconds=60,rest_check=true) 和 read_brain_events。只转达未过期的 rest_check，信号差或断连不提醒。要求停止立刻 unsubscribe_brain_event，结束后报告是否真的提醒过，不推断用户同意、疲劳或已休息。
