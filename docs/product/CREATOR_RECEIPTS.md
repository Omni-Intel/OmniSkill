# Q09/1.5 采集约定

Mac、Windows 共用 creator-receipt.json 与 ci/q09-template.json。A 创建者对应 developer 的 B.official 至 B.share，消费者历史事件名称维持不变。顺序字段按空格拆开；事件是观察点，不增设用户操作。每阶段 facts.stage 为两位编号，facts.topics 按映射逐主题收集，键是历史编号，值是具名观察字段。01 只记录已说出的目标，02 保存本人确认，03 是明确标注的合成测试，04 记录包核验，05 按实际来源记录 Wave 的映射和质量。每一行携带独立真实原始回执和截图，禁止填写旧 userResponse、answeredInHost 或虚构问答。主题不得因复用信息缺项。

WaveCloud 与桌面用同一脱敏关联摘要记录 intentHash、requestHash、app/version/sha256 和 bytes。先本人确认权属及公开范围，再 pair、auth、exchange、submit。otp 与 reuse 二选一，禁止保存手机号、验证码、令牌、原始请求或完整签发 URL。每端完整走冷暖旅程，双向互测各保留八项。网站与后端共用同一提交号，分别绑定 frontend 和 backend 的 Git 子树对象，不合并逻辑键。

## 冻结与分工

冻结清单 rule 为 Q09/1.5，delivery 为 1.0。回执顶层 creatorSchema 为 omni.creator-evidence/2。将 [映射](../../ci/creator-receipt.json) 与门禁代码一起列入 automation.json 的 files，使用同一版本的[空模板](../../ci/q09-template.json)。五个 repos 键都要保留。waveCloudTrees.website 和 waveCloudTrees.cloud 分别取 git rev-parse 提交号:frontend 和 提交号:backend。Skill 的 repos.skill 固定安装源码提交，skillEntry.guideCommit 固定含门禁的指南提交。干净检出时仅对 skills/omni-eeg/scripts/python-windows.cmd 在本地 .git/info/attributes 指定 -text，按原 blob 逐字节核对。其余文件仍须通过工作树检查。

每端由独立新手 A 和 B 真实执行同一新作品的创建和消费。保留冷场清理、暖场复用、每端两份独立证据、四份旅程后第五位执行者的双向各八项互测、L1 回归、L3 独立体验审查、至少 85 分且零硬伤。保留架构前置和人工审核。系统原生截图与脱敏 JSON 一一对应，保留原始时间、操作、失败与恢复。同一阶段的截图无法覆盖全部内容时保留额外原件供审核。结构自测、命令行、预装、模拟回执均不得计入实测。缺证或无法确认真实性时不得签发通过。

## 两端采集

| 阶段 | 对应历史主题及观察 |
|---|---|
| 01 说想法 | 01 目标原话，与当步 input 相同 |
| 02 定玩法 | 02 指标、理由与限制，04 所需点位和最低采样率，06 预处理，07 方法，09 交互与失败行为。保留本人确认 |
| 03 做应用 | 06 管线，07 实现，08 基线测试，09 反馈，10 可区分的合成正反例与结果 |
| 04 检查打包 | 10 检查、回读、修订和回退，11 包 SHA-256 与字节数 |
| 05 导入 Wave 试玩 | 03 设备，04 实测映射和采样率，05 质量，08 校准，10 恢复，11 同包导入摘要 |

各字段名和来源按映射逐项记录。sites 是大写点位数组，mapping 为点位到实际通道名的对象，minHz 和 hz 是正整数，单位 uV。包回读、导入、确认、交换与投稿对应同一个 appId/version/sha256。设备、试玩与暖复用绑定同一 Runtime 实例。真实设备优先，虚拟或许可回放须本人主动选择并单列，不能算真机。前四阶段及之前保留零 runtimeRequests、deviceOperations、accountOperations。导入后再记录 Runtime 冷加载与复用、设备选择和试玩。冷回执与 B.runtime 核对同一来源、请求数和校验信息，bundled 绑定客户端摘要且零 Runtime 请求，online 留存索引和包。后续记录断线、重试和回退。

## WaveCloud 与桌面关联

事件时间统一为 Unix 秒，可含小数。记录连续区间内的请求和字节计数，含事件间隙。直到 B.confirm 结束 publishRequests 为零，B.submit 前 uploadedBytes 为零。B.confirm 保存本人确认的公开快照，intentHash 贯穿至提交，B.pair 起同时记录 requestHash。仅记录脱敏关联摘要，不改 SMS-1 请求字段。B.auth.trace 按映射二选一，otp 保存发送和验证时间，reuse 记录有效会话与复用时间且不发码。模板中未采用的分支字段须去掉。配对 180 秒内由原窗口完成交换，短信有效期最多 120 秒且不超过配对期限。复核未取消及快照一致后方可上传。记录首次字节时间、总量、202 pending、自动审核、上架和稳定 /a/{id}/{version}。逐项核对原件，禁止从同一张已上架截图反推前序事件。

原始记录按实际路径填写。B.device 对真机记录 physicalVerified，对许可回放记录 licensed 与 dataset 摘要。B.auth 发送短信另需 userRequested。B.runtime 按冻结渠道仅填实际验证的 integrityVerified 或 signatureVerified，绑定平台、版本、字节、索引、工件、relay、manifest 及健康状态。不得从离线工件校验推断现场安装。服务写入授权记录的时刻不能替代桌面本人点击时间。
