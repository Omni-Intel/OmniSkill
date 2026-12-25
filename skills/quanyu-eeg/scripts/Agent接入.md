# 让自己的助手使用脑电

在支持本地 stdio MCP 的桌面助手里试一句「现在适合再做一轮设计吗？」先用模拟数据。助手应先标明模拟，只演示回应方式。真实测量也不能替你做决定。

## 第一次试跨对话感知

1. 在终端运行 codex，输入 `/hooks`。逐项审核指向本 Skill 的 `brain agent context hook` 的命令。只需要消息感知时可只选 UserPromptSubmit。完整体验请核对下表五项。用户未信任时 Codex 会跳过对应项。安装不写入信任记录，不会开启共享。
2. 双击「体验跨对话感知.command」，阅读说明后按回车。默认 5 分钟。对话摘要可能进入云模型。打开一个新聊天问「请检查虚拟设备信号」，再换个聊天说「让我给刚才两秒的感受打分」。自评由你选，也可取消。
3. 双击「查看模拟实验步骤.command」核对步骤。双击「停止跨对话感知.command」停止共享，同时删除本轮临时记录。自评、聊天和独立的菜单栏服务另行管理。
4. 若看不到状态，先检查授权时间和信号，再确认 /hooks 的信任状态并新开会话。空闲时不会执行回答结束的 Hook，跨软件提醒请使用菜单栏。全局 pause 后原共享授权失效，恢复后需重新开启。

| 触发点 | 实际动作 |
| --- | --- |
| SessionStart | 仅检查已授权的虚拟信号或绑定的菜单栏服务，不自动连接蓝牙。通过时提供启动摘要。 |
| UserPromptSubmit | 随新消息提供当轮的状态提示。信号差、暂停、过期或关闭时不附加。 |
| PreToolUse | 只匹配全域 MCP。全局暂停时拒绝读取，允许用户停止监测和撤销。敏感工具保留 Codex 和服务端审批，不自动放行。 |
| PostToolUse | 仅在开启步骤记录后，从指定虚拟工具结果中提取检查、标注、实验等节点。只暂存最近 30 条时间、步骤和结果，不存工具原文、评分或波形。 |
| Stop | tired 模拟满 6 秒后的回答结束时，由 Codex 发出一条系统提示。仅在本机检查回答末轮是否已有休息建议，不保存正文。同一轮授权跨聊天最多一次，菜单栏监测模式不重复提醒。 |

### CLI 操作

- `python3 -I -B ./brain agent context demo` 默认不记录步骤。加 `--record` 开启本轮记录。可选择 --scenario focus、tired、sleep、unknown、poor 和 --minutes 1、5、15。场景为指定的虚拟测试值。
- `brain agent context history` 查看模拟步骤。status 查看本机可用状态，无法证明宿主已信任并执行。off 清除当前共享及其临时记录。授权到期后记录不再可读，磁盘上的临时文件在关闭或重新开启时清除。
- `brain agent context monitor` 只绑定当前菜单栏实例，真机需另行确认，只附上筛查通过提示。锁屏、信号异常、延后、过期或停止时均不附加监测状态。该模式不记录模拟步骤。

## 在聊天里给两秒信号做标记

- 直接说「用虚拟设备让我给刚才的感受打分」。label_brain_window 无参数启动两秒窗口。支持交互的客户端会询问感受和强度。Codex 需允许交互审批，无人值守的会话可能自动取消。回答和摘要可能进入模型上下文。真机保存需在本机再次确认。
- show_brain_panel 关联 ui://quanyu/brain-check.html。兼容 MCP Apps 的客户端可以内嵌卡片。无界面时按返回的 window_id 调用 label_brain_window，带 mood 和 intensity，或 skip=true。片段只在同一连接有效，每次仅保留最近一个，90 秒后过期。信号差时无法提交。卡片只做基础筛查和自评，完整波形用全域工作站。
- 终端用 `python3 -I -B ./brain agent label --demo unknown`。保存在 ~/.quanyu-eeg/agent/labels-demo.json 或 labels-sdk.json，分来源各最多 200 条，含时间、本人选择和频段摘要，不含波形。删除对应文件可清理该类本地标注。与图片训练数据分开，不自动训练或上传。
- 44 个工具保留文本响应，新增 structuredContent、outputSchema 和工具行为说明。quanyu_ok 表示请求有无错误，业务还需看 saved、quality、decision 等字段。用 `brain agent permissions` 查看建议策略，配置以 Codex 实际设置为准。对新注册及无自定义单工具策略的标准虚拟连接写入敏感工具 prompt 设置。自定义连接和已有审批策略保留。服务端保留真机确认、导出确认和全局暂停，工具注解不授予权限。共享授权独立于 revoke_authorization 的单个 MCP 进程权限。

## 关闭聊天后仍然提醒我

安装包会将独立服务、菜单栏组件和 MCP 放到当前用户的 Skill 目录。有 Codex CLI 时自动注册 quanyu-eeg 本地 stdio 服务，默认虚拟设备 unknown，已存在同名配置时保留。新开会话后生效。macOS 12+，Python 3.9+，组件为本机签名的 Intel 和 Apple 芯片通用测试版，尚未公证。

双击「开启全域后台提醒.command」或说「用虚拟设备开后台休息提醒」。可以关闭终端、切换对话或到其他软件工作。菜单栏「全域」提供稍后提醒和停止。提示窗右上角出现，不抢键盘焦点，约 10 秒后收起。点「知道了」只收起本次提醒。双击「查看全域后台状态.command」确认，双击「停止全域后台提醒.command」结束。

| MCP 工具 | 参数和效果 |
|---|---|
| start_brain_monitor | 虚拟演练传 {"scenario":"tired"}，也可用 focus、poor 或 unknown 检查不提醒分支。可选 duration_seconds 为 10–86400 秒。虚拟设备默认持续到停止或注销。重复调用返回原进程，不改来源。 |
| get_monitor_status | 无参数。running 表示进程心跳，screen 为 locked 或 ready，windows 是已检查的两秒窗口数，triggered 是发送给显示组件的请求数，displayed 是 AppKit 确认可见次数，不能证明本人看到了。 |
| set_reminder_policy | 可单独设置 trigger_seconds（6–3600）、cooldown_seconds（10–86400）或 snooze_seconds（5–7200）。虚拟与真机各自保留。真机触发至少 60 秒，冷却至少 300 秒。 |
| snooze_reminder | 可传 {"seconds":600}。到期仍符合条件时才再次提醒。 |
| stop_brain_monitor | 无参数。终止本机账号共享的后台服务，收起提示和菜单栏，不影响独立实验。 |

每 2 秒初筛。tired 为模拟场景，不代表用户疲劳。默认持续 6 秒询问一次，冷却 30 分钟，延后 10 分钟。不会读取屏幕、应用或对话。锁屏、休眠后和信号异常时不补发旧提醒。下一次解锁会重新累计窗口。提示由本机桌面显示，不会自动往聊天中发消息。系统、其他窗口或全屏独占模式可能影响可见性。

服务由当前登录会话的 launchd 管理，安装时不启动监测，不设置开机自启。当前对话结束、单一助手撤权和短时退订不影响独立服务。全部暂停会终止，恢复后需主动重开。本地状态在 ~/.quanyu-eeg/agent/monitor，包含策略、来源、时间与计数，不存原始波形。首次真机启动临时传递端点后删除。卸载前先停止。

真机仅通过已接官方 SDK 的 MCP 服务启动，不传 scenario。确认后默认 30 分钟，最多 1 小时，不自动续期。以首个两秒窗为参照，α 占比同方向变化至少 10 个百分点且默认持续 180 秒才询问，断连则结束。该规则未经疲劳识别验证。真机信号差会重建参照。首次使用请先在虚拟设备验证显示。

没有加载工具时，可用随包 brain agent monitor start、status、policy --trigger-seconds 10、snooze --seconds 600、stop。命令行启动只用虚拟设备，默认 tired。

## 先体验

在本目录运行 `python3 -I -B ./brain agent example`，体验画画助手在四种模拟事件下怎样回应。仅修改示例内存中的设置，不接设备，不改变系统提醒或播放器。自建助手可参考 brain_agent.py 的 example 和 policy。

## 接入

1. 让 Skill 在随包脚本目录执行 `python3 -I -B ./brain agent config --demo tired`。将输出的一项服务合并到宿主的本地 MCP 配置。已有配置保留。若宿主分别填写命令和参数，照抄 command 和 args 各项。没有本地进程能力的手机或网页不能直接启动。无需开放网络端口。
2. 重启这项服务，检查是否列出 get_signal_quality、get_brain_state、compare_brain_reference 和 export_raw_eeg。让助手先调用 get_signal_quality，通过后再调用 get_brain_state。两次可复用 3 秒内的同一窗口。检查 source 和 demo。模拟的 focus、tired、sleep、poor、unknown 由配置选定，与波形无因果关系。更换场景后重启。不要为了测试而调用导出。
3. 真机仅支持已装官方 omnibci SDK 的 Python 和已核实的全域八导端点。用项目的 .eeg-env/bin/python 替代 python3，将 --demo tired 换成 --port 后跟实际端点，重新生成配置。不要分享含端点的配置。先退出占用设备的采集会话。连接有延迟，先按需问一次。没数据先查设备占用、电源与 SDK，不能偷偷换成演示。

## 可粘贴的助手规则

先查信号，再读状态。报错、拒绝、缺数据或 quality 不为 pass，立即停止基于脑电的调整，恢复普通提醒。模拟只做说明。真实 alpha_fraction、beta_fraction 是本次 2 秒窗口内跨通道频段功率占比，不能直接判定疲劳、专注、睡眠、心理意图或疾病。先问我自己的感觉，再结合我说的任务、时限和偏好，给一个能撤回的小建议。比如「这两秒的读数不能说明你累了。你觉得吃力吗？如果是，我可以先把剩下的事压成三行。」不替我做决定。

## 用官方 MCP Events 接收休息询问

想跨软件收到提醒，直接用「开启全域后台提醒.command」。想看 Codex 回答，双击「体验Codex事件提醒.command」。演示会启动虚拟设备，收到事件后在终端先显示本地提示，再向已登录的 Codex 发送固定的虚拟测试请求，可能消耗额度。回答只在该终端展示。没有网络时可以双击「测试休息提醒.command」。

本机 Codex CLI 0.179.0-alpha.5.1 的实验性事件流仅允许 hosted apps。已有聊天不会因为本地 stdio 事件自动开一轮对话。安装不会启用实验开关，也不会注册云端 webhook。

### 自建助手

1. 沿用原来的 stdio 启动命令。随包包含官方 TypeScript SDK 2.6.0 的构建产物。新版需 Node 20+，会尝试系统路径和 ChatGPT 自带运行时。老客户端仍可用 Python 的 44 个工具。支持自动协商的客户端在新版发现失败时可回退。
2. 使用支持 [Events Beta](https://github.com/modelcontextprotocol/ext-events/blob/main/specification/beta/events/events.mdx) 的客户端，通过 server/discover 确认 2026-07-28 和 io.modelcontextprotocol/events，调用 events/list。通过 events/stream 推送，或用 events/poll 按服务建议间隔和游标拉取。只选一条路径。服务没有对公网开放端口。
3. 在同一个连接先订阅 brain.rest.check，再调用 subscribe_brain_event，传入 `{"seconds":6,"rest_check":true}`。测试配置用 --demo tired。仅订阅不启动设备。虚拟模式每 2 秒检查一次，第 6 秒询问一次。真机必须单独授权，频段变化不能确诊疲劳。
4. 只显示未过 expires_at_unix 的询问，按 eventId 去重。source 为 demo 的事件必须注明虚拟。origin 为 watch 表示当前短时任务，monitor 表示本机已运行的虚拟后台发出的新提醒，约每 0.5 秒检查状态。桌面已提醒时避免重复打扰。真机后台数据不跨会话转发。事件不含波形、设备地址或用户输入。
5. brain.signal.ready 表示基础检查通过，brain.alpha.changed 表示频段变化。brain.signal.degraded 和 brain.device.disconnected 到达时立即停用脑电建议。取消流用 SDK 的 cancel()，停止短时采集用 unsubscribe_brain_event，关闭后台另用 stop_brain_monitor。断连后不要补发旧提醒。

## 事件与授权

- 由宿主按需调用或在明确授权的一段时间里定时检查，旧版走工具轮询。每个用户和会话单独启动服务，不共享进程。停止或切换对话时关闭服务。真机质量和摘要分别经 Mac 弹窗授权，至服务退出或最长 15 分钟。拒绝后不要自动重试。无弹窗能力默认拒绝。摘要可能进入宿主云端及日志，要求完全离线时只接本地运行的助手。
- 自建宿主可复用 brain_agent.py 的 policy(event, quality, action, allowed)。只把经过验证的个人模型事件和用户主动允许的动作交给它。返回 local 才能执行对应的可撤销本地动作，默认只建议。持续专注可延后普通通知，保留紧急提醒。疑似疲劳可缩短回复。疑似入睡可记住进度再暂停。须提供恢复入口。当前未接入这些真实分类器，示例事件不执行动作。
- 发消息、改日程、上传都需在宿主逐次确认。禁止仅凭脑电付款、签约、诊断或推断用户意愿。服务没有这些执行接口，其他工具的权限仍需在宿主限制。
- 原始导出只在本人要求后调用。先读取，再于 10 秒内发起导出。每次单独本机确认，保存到主目录 EEG-开头的 CSV，工具仅返回文件名。若宿主还具备文件或终端权限，需另外限制其读取和上传。撤销后已导出的文件需自行删除。

## 和我刚才相比，发生了什么变化？

同一台 Mac 的同一系统账号下，两个助手可以先后对照同一次记录。每个助手独立授权，不共享工具进程。每个账号请只给一个人使用，端点一致不代表戴的人或电极位置相同。只有本人确认佩戴、任务、睁眼条件可比时才解释差值。

1. 首次使用先询问是否想留一份参考。用户同意后，坐好睁眼看固定位置，按正常状态安静 20 秒。用带官方 SDK 的解释器运行 `python3 -I -B ./brain agent reference create --port 端点`。在本机确认后，替换此前的真机记录。无设备演练用 `python3 -I -B ./brain agent reference create --demo`，两种来源分开。
2. 在任一已接入助手询问「我现在跟刚才有什么不同？」只调用 compare_brain_reference 即可，内置质量检查。每次真机比较需本机确认。只回传两项差值及来源、时间、质量等元数据，无需向助手公开绝对值。参考来自一次采集的 10 个不重叠的 2 秒窗口，取各自频段占比的中位数。与当前 2 秒比较，有效期 24 小时。这是演示流程采用的参数，不能代表长期习惯或判断工作能力。
3. 双击随包「暂停所有助手读取.command」或让助手执行 `python3 -I -B ./brain agent pause`。此版本服务每次调用都查同一开关。正在采集的请求可能完成设备读取，但检测到暂停后会丢弃结果。要立即断开设备另需关闭服务。恢复需本人明确要求，再执行 `python3 -I -B ./brain agent resume` 并在 Mac 上确认。旧的读取授权不会恢复。
4. 想删除参考时把 create 换成 forget。真机的端点参数用于选择真机类别，清除该账号唯一一份真机参考。数据存于 ~/.quanyu-eeg/agent，目录仅限当前账号，文件明文保存，含端点哈希、时间、方法、设备参数和两个中位数。删除和暂停均不能撤回助手历史、已导出的文件或其他有本机文件权限的程序读取的数据。

### 给开发者的字段约定

工具的 text 内容是 JSON。先检查 isError、decision=stop 和 quality，任何错误或缺失都停止判断。schema 为 quanyu.eeg.v1。source 为 sdk 或 demo，demo=true 时只演示。measured_at_unix 和 expires_at_unix 是秒级时间，到期后只能按历史读数描述。alpha_delta_pp 和 beta_delta_pp 的单位是百分点，正值表示高于参考。reference 只有 matched 可用，missing 表示没有记录，expired 表示过期，incompatible 表示采样参数或端点不匹配，invalid 表示记录损坏。宿主不得把模拟、过期、异常结果用作自动化依据。

## 让另一个助手记得哪些建议有用

先试一句「我刚才照你的建议休息了一会儿，感觉有用。只记这一次。」如果当时没保存，也没有刚才的有效读数，就说明无法追记，不能用新采的数据替代。以下工具配合前面的四个工具使用。

| 工具 | 调用方式和边界 |
|---|---|
| save_brain_observation | 只在本人明确要求时保存本进程最近一次合格的 get_brain_state。90 秒内有效，每个窗口一次。advice 取 break 休息、brief 缩短回答、quiet 少打扰、continue 继续。返回记录 id。 |
| submit_feedback | 传 id 和 rating。helpful 有用、unhelpful 没用、unsure 说不准。同一条再次提交会更正评价。 |
| get_brain_profile | 只给建议与评价计数，pending 是还没评价。问“休息对我有用吗”时优先使用，不读取逐条记录。 |
| get_feedback_history | 更正或删除前用时间和建议定位。仅返回最多 30 条记录的编号、时间、建议与评价，不含脑电数值。 |
| get_brain_history | 查看最近 5 条摘要，按保存顺序倒排。用时间、建议类别和编号尾号核对，无法分辨时先问本人。 |
| forget_brain_observation | 指定 id 删除对应摘要和评价。不会删除参考、导出或对话。 |
| list_authorizations | 只查本工具进程的会话读取授权。逐次确认没有持久权限。 |
| revoke_authorization | 仅停用本工具进程。重启后真机须重新授权。不同助手必须各起独立服务。 |

真机的每次保存、历史查询、统计、评价和删除各自需要本机确认，汇总与明细都可能被宿主发给云模型。查看历史不需要佩戴、采集或建立参考。模拟与真机各保留最近 30 条，超过后移除最早保存的一条。摘要含采样时间、算法标识、两个频段占比、建议类别、反馈和随机编号。按本机账号分开，未按人脸或设备识别人。存储在 ~/.quanyu-eeg/agent 下的明文 journal-sdk.json 与 journal-demo.json，系统账号下的其他程序可能读取。日志是历史自评，不能当作实时状态、模型训练或效果证明。

用户明确要清空某类历史时，在随包目录运行 `python3 -I -B ./brain agent clear-history sdk` 或将 sdk 换为 demo。全局暂停时也可清空。清空不会停掉采集、删除参考或保证撤回其他应用的副本。要阻止所有服务继续读取，请先全局暂停。


## 订阅事件、做实验与持续学习

[个人实验助手使用说明](个人实验助手.md) 提供 10 个新增工具的接口和步骤。订阅开启后服务在后台采集，兼容宿主通过 read_brain_events 领取事件。终止本次监听用 unsubscribe_brain_event。默认不在后台长期采集。

## 个人时间线、报告与数据来源

在随包目录运行 `python3 -I -B ./brain agent tools` 查看全部 44 个工具和 JSON 参数。真实设备记录调用下列接口时每次都需本机确认。时间用 Unix 秒，start_unix 含起点，end_unix 不含终点。两个参数均可省略。日志只覆盖保留的最近 30 条观察，空结果不能解释为没有活动。

| 工具 | 输入与输出 |
|---|---|
| record_activity | 传 save_brain_observation 返回的 24 位 id 和 activity。可选 drawing、reading、studying、working、resting、exercise、other、clear。只标注这条已保存的观察，clear 去掉标签。 |
| get_brain_timeline | 可选起止时间。默认返回按采样时间排列的观察、频段占比、活动、建议及评价。另传 experiment_id 可查单个实验已评分的轮次。 |
| get_personal_pattern | 可选起止时间。按活动和建议分组，列出评价计数。在至少 3 个本机自然日出现明确有用或没用的评价后，才计算两者中的有用比例。此门槛只控制展示，不能据此证明长期规律。 |
| generate_brain_report | 默认汇总日志，支持起止时间。或仅传 experiment_id，按完整配对生成实验报告。返回中文 text 和结构化汇总，不保存文件。 |
| get_data_provenance | 传 id，24 位查观察，12 位查实验。返回来源、时间、算法和适用的模型信息，不含设备端点、波形或模型权重。 |

## 本机模拟 MaaS

只对同一账号、同一来源、同一端点的普通模式实验生效。工作区 --project 样例和纸笔实验不接入此服务。真机模型也只在本机运行，MCP 宿主仍可能将工具结果交给云模型。部署不会生成公网地址。

1. 用实验工具完成至少 4 轮评分，明确同意后开启学习。调用 deploy_personal_model，传实验 id 和 target 值 local_mock。返回 mock=true、uploaded=false，以及 deployment.deployment_id。四轮只够验证接口可运行。
2. 用 invoke_personal_model 传实验 id、deployment_id 和已评分的 round。从返回的 predicted_rating、actual_rating 核对。in_training_data 为 true 只说明训练内回放。继续收集一轮可用固定旧版回放后来提交的新数据。
3. 后续训练不会自动替换固定版本。再次部署更新版本后旧编号失效。undeploy_personal_model 传 id 和 deployment_id 下线，成绩和训练模型保留。关闭学习、撤回已评分轮次或删除实验也会移除固定版本。

## 案例：工作时提醒我休息

先双击「测试休息提醒.command」，或运行 `python3 -I -B ./brain agent rest --demo tired --seconds 6 --popup`。六秒后弹出一次明确标有模拟字样的询问，未选择时八秒后关闭。选项只表示本人当下意愿，不会暂停电脑、发消息或保存评价。改成 --demo focus 或 --demo poor 可测试不提醒的分支。没有设备也能演练。

真机用项目中已安装公司 SDK 的解释器，改用 `./brain agent rest --port 已核实端点 --seconds 60 --popup`。每次本机确认，只测试一次，按 Ctrl+C 提前结束。以最初两秒为参考，后续连续两个两秒窗 α 占比同向变化至少 10 个百分点，才询问一次是否想休息。这是测试触发条件，无法据此判断人是否疲劳。信号初筛可能漏掉眨眼、动作等干扰。不保证一定会提醒。测试结束不会自动续订。

自建助手调用 subscribe_brain_event，参数为 `{"seconds":60,"rest_check":true}`。可选时长 6、20、60 秒。未使用官方 Events 的宿主每 0.5 秒调用 read_brain_events，先处理返回事件，再判断 running 是否结束。只在收到未过期的 rest_check 时显示 hint，模拟要标明来源。expires_at_unix 为 Unix 秒，排队超过 5 秒的询问丢弃。遇 poor_signal、disconnected、错误或取消时停止，不能用旧值补发。用户说停止立即调用 unsubscribe_brain_event。MCP 只发事件，弹窗由宿主展示。默认 rest_check 关闭，普通实验不自动打扰。

## 从零开始或继续昨天的个人实验

双击「继续我的实验.command」，或「语音实验助手.command」。首次选择示例，后续按题目和进度选择。评分前退出不会丢掉刚采完的轮次，未采完的轮次需要重做。输入暂停离开，重新打开继续。Mac 听写可能联网，随时可改用键盘。虚拟实验不会打开设备。

在安装目录运行 `python3 -I -B ./brain journey guide`，最后一个词可以改用 voice、list、resume、goal、skills。自定义可用 `journey new '读书对比' --a 音乐 --b 安静 --unit 页`。多项目加 `--id 编号`。collect 后用 `score '四分，完成五个' --recorded-round 1`，轮次按实际填写。至少八轮后用 train、status、cancel 控制本机训练。deploy 和 replay 只模拟部署和回放。goal --codex 在支持 Goals 的 Codex 创建暂停目标，由本人决定是否继续。进度保存在当前账号 ~/.quanyu-eeg/agent，换电脑不会同步。请勿在题目里填写敏感信息。

MCP 可读 brain://me/profile、history、projects、models 四个个人摘要。新客户端可用 Skills 扩展发现三份操作说明、Tasks 查询与取消，普通请求可传 progressToken。兼容工具为 list_brain_skills、set_brain_goal、resume_brain_project、start_brain_training、get_brain_training、cancel_brain_training。保留每个项目最近二十个任务，断开后用项目编号查原任务。项目记录与会话授权分开保存。

## 七天学习助手与个人 Agent

Mac 安装后双击「七天学习助手.command」。选择新建，每个完整对比日各做一次轻音乐和安静条件的练习。可以关闭页面，关闭终端会停止本地页面服务，重开可继续。虚拟数据仅供演练。跨天按本机日历计算，漏做可以延长。任务停在等待确认时请先读原因，取消保留记录。模拟部署不会上传模型。

所有示例命令在 Skill 的 scripts 目录用 `python3 -I -B ./brain` 代替 brain。在开发项目中用该脚本的绝对路径。

| 操作 | 命令 |
|---|---|
| 查看九个入口，打开学习助手 | `brain templates`、`brain start study` |
| 查看学习进度和只读复盘 | `brain journey list`、`brain study report --id 编号` |
| 生成待确认的 Codex 定期复盘计划 | `brain study automation --id 编号` |
| 为当前项目生成七个桌面操作 | `brain study actions` |
| 在新临时账号里驱动 Chrome 进行七天测试 | `brain study test`，需 Node、Playwright 和浏览器 |
| 仅本机识别用户提供的工作站截图 | `brain study help --image 文件.png`，当前识别程序为 Apple 芯片 Mac 版 |
| 查看某日或某周的实验评分摘要 | `brain read brain://me/daily/2026-12-19`、`brain read brain://me/weekly/2026-W51` |
| 选择角色，生成独立 MCP 配置 | `brain agent config --demo unknown --profile study` |
| 要求训练前复核，回答暂停的训练 | `brain journey train --review --id 编号`、`brain journey decide continue --id 编号` 或将 continue 换成 cancel |

项目 Actions 写入当前目录的 .codex/environments/environment.toml，保留已有配置。定时计划由宿主在用户授权后创建，CLI 只生成参数。桌面应用与电脑需运行，未授权时不会定时采集或建立任务。四种受限角色与 developer 完整角色由服务启动参数固定，不能通过工具参数更换。宿主需把不同助手放进不同连接，具有本机文件或命令权限的应用仍能绕过单个 MCP 服务的可见范围。

动态资源支持 daily、weekly、experiments、models、sessions 下的 quality 和 activities。日期按本机时区，周按 ISO 周。质量摘要只列出已通过筛查的轮次数。模型版本以学习轮次数表示，历史只返回尚保留的评测摘要。用户要求演练网页授权时使用 preview_service_consent，支持 URL Elicitation 的客户端显示本机入口，旧版显示三分钟有效链接。没有连接云端授权系统。截图用系统 Vision 识别提示词，只返回排查类型，不保存文字，也不代替通道检查。

Codex 插件和全局安装包二选一。插件默认 experiment 角色，使用本地市场，无需公开发布。全局安装为开发者保留原有服务。Hook 须自行审核。真实设备接入、原始数据导出、定时共享和云端操作需要单独确认。

## 我的最佳工作状态

在 Mac 上双击「我的最佳工作状态.command」。练习用虚拟设备，不接入真实蓝牙，不播放音乐。新手从工作、阅读、创作中选一个模板。设置信号和画面的联动，建立参考后做每天两个时段的模拟任务，最后用反馈选择休息建议。阅读和创作模板共享实验流程，分别使用页数与图形数，默认效果为波纹和花开。

命令在随包脚本目录使用，以下 brain 代表 `python3 -I -B ./brain`。多项目用 `--id 项目编号`。所有输入都按模拟演练处理。

| 用途 | 示例 |
|---|---|
| 运行本地工作台 | `brain work open` |
| 了解建议和可行性 | `brain work ideas '我想提高工作效率'` |
| 设计、确认后创建 | `brain work design '上午与下午，音乐与安静，工作多久'`，确认后用相同问题和 new。可选 `--template read` 或 draw |
| 参考、调试、保存 | `brain work base`、`brain work test --band alpha --threshold 10 --hold 2 --effect 花开`，降低演练加 --low，用 map 代替 test 保存 |
| 找回项目、历史、设置 | `brain work list`、`brain work read`、`brain work history`、`brain work config` |
| 记录 | `brain work collect` 后，按本人确认的评分调用 `brain work score --token 本轮令牌 --rating 4 --count 3`。记不清时可用 undo 和本轮令牌撤回 |
| 评估 | `brain work report`。前十个完整日训练、后四日验证，不够时不给安排 |
| 规则 | `brain work parse '工作45分钟提醒我休息，至少间隔20分钟'`。核对后用 rule 保存，preview 试运行，enable 启用，disable 停用，remove 删除 |
| 场景 | `brain work preview --minutes 50 --scene meeting`。正常演练用 tick 和 normal。也可选 critical、mute、poor、lost、stale。只在当前页面连续演练或显式调用时运行 |
| 反馈 | `brain work feedback --token 建议令牌 --answer helpful`。可选 same、worse、never 或 skip。worse 和 never 会停用。forget 清除该项目的反馈偏好 |
| 分享 | 本人同意后用 share，仅 work 或 developer 虚拟连接可读 brain://me/work，30 分钟内有效。revoke 即刻停止新读取。撤权不能删除已进入对话的内容 |
| 删除 | `brain work delete --id 项目编号 --confirm 项目编号` 会删除该项目与记录，请先核实编号 |

本机 SQLite 存储在 ~/.quanyu-eeg/agent/work-demo.sqlite3。每个项目独立保存模拟参考、频段占比、评分、设置与反馈，不保存原始波形。虚拟流程按操作系统账号区分，未额外加密。每次评估用已保存记录重新拟合本地岭回归模型，无模型上传。预设语句只识别时段、音乐、工作时长及休息提醒，不可当作任意自然语言编程。所有会议、勿扰和操作状态均由演练者手动选择。

## 逐轮真机摘要

用户要求每轮参考本人脑电时，先区分当前对话是否收到 UserPromptSubmit 新摘要、Codex 信任状态、真机信号和共享时限。仅在本人确认、SDK 就绪且端点已核实后，使用支持公司 SDK 的 Python 调用 brain agent context live --port 端点 --minutes 15。需在前台完成本机授权。此模式使用本次前 20 秒有效参考，最近两秒 α、β 占比及相对变化可能进入本账号所有启用 Hook 的 Codex 云端对话。每轮只参考本轮新增的摘要，过期或无数据时正常回答。绝不代替本人信任命令，不用演练冒充真机，不从频段推断心理或医学状态。用 brain agent context off 停止。 真机 SDK 单独安装。可选 1、5、15 分钟。只信任 /hooks 中需要的全域 UserPromptSubmit 命令。原始波形仅在内存，失联或样本满 5 秒不附加。撤销后不会删除已有聊天内容。

逐轮参考有三种模式。brain agent context demo --scenario focus --mode force --minutes 15 开启限时模拟强制参考，可能进入本账号已启用该 Hook 的云端对话。force、auto 仅切换当前授权的展示方式，不续期。off 关闭，status 只查本机。默认 auto。强制模式每轮检查信号，普通答复首行按当轮 Hook 写出来源和状态或不可用标记，严格输出格式优先。到期、暂停、撤权后静默。不凭历史或本机状态补写标记。若旧会话未加载 Hook，不能承诺已生效。
