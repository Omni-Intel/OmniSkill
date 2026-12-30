# 共享设备服务的双用户验收补充

版本 1.0 · 2026-12-29 · Q09 增量 P0 · 官网、OmniSkill、OmniCloud、Wave、OmniRuntime 同文同摘要引入。沿用 Q01–Q09、rule14、三层验收以及现有审批规则。冲突时执行更严格的约束。

## 准入

每次任何改动都重新冻结五仓提交、构建产物和测试配置。文案、规则、定时任务、小修和本补充自身也适用。由外层 Q09 提供从未用过的轮次、实算的完整清单摘要及 SDK 摘要，不能从待验报告自己取值。保留历史证据去重、清理和可逆恢复记录，禁止同一轮次跨版本使用。仅清理确定没有其他应用在用的测试副本。

先跑确定性回归。随后由两位独立于开发者的测试者从正常公开入口零起点探索，不提供命令行、隐藏路径、预授权或工程师代操作。创建者从固定 GitHub 发行进入实际 AI 工具，按原 01–11 步完成创作、选源、预览、故障恢复、隔离账户配对、明确投稿、审核和分享。消费者从官网或分享入口匿名浏览，实际下载、安装并正常打开 Wave，首次组件准备验证进度、取消、断网重试，选源、检查点位和质量、直接读取、玩完、退出结束本次读取，第二个游戏验证复用。两端必须打开同一候选及新发布作品。另用两份不同作品验证独立并发。最后独立审美和体验复核，至少 85 分、严重问题为零。失败修复后两条全链从头重跑。任何适用项 FAIL、NOT_RUN、跨版本或缺证据都阻断，不能用本检查的成功代替 Q09，也不自动提交审批。

同一系统用户的当前 Runtime 和配套 Python 验证后复用。第一次安装与复用分别记录，第二次、另一个工具和应用切换不得重复安装或添加无用确认。缺失或不兼容应明确说明系统要求和下一步，保留原版本及活动会话。禁止偷偷装另一份、降级、忽略文件篡改或跳过系统权限。检查当前版本的各功能入口，禁止为通过测试擅自删减功能。保留必要的安装确认、设备选择、点位确认及每个应用独立授权。

## 软件与原生实测矩阵

- 使用本轮独立冻结清单中的 engine 版本，设备协议 omni.device-hub/2，连接协议 omni.local-link/1。后续变更先经明确契约修订再重验。每个操作系统、真实或虚拟来源、原生或软件层各自一份报告。Mac 实机、本机 Codex 直连或 UU 控制的 Windows 实机分开。回放只按实际许可与点位证据测试。虚拟不能支持真机声明。真实验收需用户逐项明确授权，不记录原始脑电、设备序列号、私有凭据、握手密钥或令牌。
- 在同一台机器、同一操作系统账户下启动两个独立、实际交付的客户端，分别以 Wave 先就绪、Skill 先就绪、服务已退出的同时冷启动验证。禁止单进程模拟、仅串行操作或以脚本代替真实用户。在冷竞态中两端启动时间必须都早于首个就绪时刻。保留无旧服务、独立进程、启动次序、并发持续时间与实际事件证据。
- 每一轮两端均核对同一 owner PID 和 32 位十六进制实例标识、两个独立转发 PID、两个不同应用和公开会话标识。记录健康接口原始字段。每端 devices 为 1，consumers 为 2。同源时 active_sources 为 1，切换到不同来源时为 2。切源时仅结束自己的原订阅，按所选来源重新核对会话。验证同源事件来自相同采集会话、异源事件分别来自目标设备。仅计数不足以证明实际来源。
- 两端都能在连接设备后直接读取，逐应用授权提示次数为零。退出任一端时核实该会话已关闭且另一端事件连续。错误 API、冒充身份、重放请求必须拒绝，无泄露。交替让双方正常退出与异常中止，仅中止测试客户端。记录幸存端原 owner、原会话和后续有效事件。全退出后确认闲置服务退出，新实例可由两方重新加入。共同库、Python 和安装记录前后核对，重复安装同样摘要也判失败。

## 机器检查

在本目录运行 Python 3.9 或更高版本的 `python3 -B -m unittest -v test_check`。合成单测仅证明检查器的判定行为。对真实运行调用以下命令。参数都来自独立冻结的 Q09 执行上下文。

```sh
python3 -IB check.py "$REPORT" --cycle "$CYCLE" --engine "$ENGINE" --manifest-sha256 "$MANIFEST_SHA256" --link-sha256 "$LINK_SHA256"
```

检查失败退出 1，命令参数错误也阻断。加入 `--integration-only` 仅检查软件并发结构，成功为 SOFTWARE_EVIDENCE_ONLY。默认另查真实原生证据，结构齐备仅为 ELIGIBLE_FOR_INDEPENDENT_P0_REVIEW。两种输出始终 q09_pass=false 和 release_approved=false。摘要绑定字节，不能证明操作者、截图或日志的真实性。独立审查必须对照原始录屏、操作系统进程、采集会话、授权事件和外层 Q09 轮次账本，禁止自报 PASS 放行。

### 证据契约 omni.shared-runtime-p0/1

1. 根对象含 schema、cycle、manifest_sha256、link_sha256、version、protocol、platform（macOS 或 Windows）、mode（integration 或 native）、source（virtual 或 physical）、cases、checks。根和每个 case 含 evidence 与 sha256。证据为报告目录下不同相对文件，禁止符号链接、路径越界、复制复用。根日志含轮次与 SDK 摘要，每轮日志含实例、owner PID、两端 client_pid 和 session。所有 SHA256 为小写完整十六进制。
2. cases 含 wave_first、skill_first、cold_race 三个 name，每项有 wave、skill 和两组按 Wave、Skill 固定顺序的健康快照 same、different。每个角色记录 start_ns、ready_ns（统一单调时钟）、health、session、app（完整 id/version/sha256）、install_before、install_after、installs。健康快照含 version、protocol、pid、instance、client_pid、session、link_sha256、devices、consumers、active_sources。session 是公开通道标识。不得输出命令 nonce 或 IPC 凭据。install_before/after 绑定同一只读安装库存，installs 是实际安装次数。
3. checks 逐项布尔值见 check.py 的 CHECKS。缺证据填 null，失败填 false，不能补写 true。软件检查只以这些值辅助筛查。原生报告另需 native.clean_start、operator_independent、python_installs、repeat_runtime_installs、hardware_tested。虚拟需 virtual_label_visible，真机需 device_consent、mapping_confirmed 和 hardware 证据。各角色 native.wave、native.skill 含 entry=GUI、cycle、manifest_sha256、evidence、sha256 和单独 screenshot 证据对象（PNG）。角色日志含轮次、清单、角色、平台、来源，设备日志含轮次、清单和 physical。
4. native.proofs 对 CHECKS 和 UX 的每个键单独提供 result、evidence、sha256，日志含轮次、清单和检查键。控制证据要求双方分别记录 denied_before、explicit_actions、events_after 和 denied_after、other_events_after。越权记录 wave_denied、skill_denied。旧版、冒充、重放各记录 denied、leaked_events。两种退出各按 wave、skill 记录幸存者 same_owner、same_session、events_after。闲置恢复记录 old_instance、new_instance、old_exited、both_joined。免重装记录 before、after。缺失和不兼容分别记录 action_visible、existing_preserved、automatic_install。

共享服务检查记录实际运行 ABI。Mac 填 `312`，Windows 根据已载入解释器填 `312` 或 `313`。两条应用路径必须使用同一 ABI 的真实连接器，分别与本轮 SDK 对应的 `runtime_link.pyc` 或 `cp313/runtime_link.pyc` 对照。
