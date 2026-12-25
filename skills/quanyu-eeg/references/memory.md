# 本机神经状态记忆

普通书签和向量记忆都按[统一准备](omnieeg.md)安装或复用 Large。仅向量记忆调用编码器。先说明体验过程。准备模型 → 检查信号 → 校准 → 标记一次 → 换一段信号找相似片段 → 删除。默认只做虚拟体验。首次连接真机另需用户确认。特征相似只说明片段接近，不代表心理状态相同。

下列子命令都追加在 `python3 -IB -X utf8 "Skill绝对路径/scripts/brain" runtime` 后。Windows 用实际的 Python 3.12 x64 路径或 py -3.12，避免商店占位符。

## 准备与验收

1. 先运行 `model check`，逐一校验四个文件和隔离环境。返回 ready=false 时说明约 1.38 GB 权重及额外依赖、官方非商业许可，征得用户同意后才安装。保留现有系统 Python。缺少 Python 时优先使用用户已有的 uv 或官方 Python 3.12 安装器。
2. `model install --confirm` 创建专用环境并安装依赖，校验后替换缺失或损坏的权重。WorkBuddy 优先将安装介质放在当前任务文件夹内，避免访问文稿目录卡住。不要递归扫描目录。用户提供本地模型介质时追加 `--bundle "目录"`，该目录含 repo.tar.gz 及四份权重文件，依赖可从官方包索引安装。若有可信且匹配目标系统和 Python 版本的本地 wheel 目录则追加 `--wheels "目录"` 禁用包索引。Windows x64 缺少 VC++ 运行库时，先说明会在模型虚拟环境内补齐 DLL，不改系统。离线目录需含 msvc_runtime-14.51.36231-cp312-cp312-win_amd64.whl，联网模式从 PyPI 下载并校验摘要。失败可重试，禁止跳过校验。
3. 仅体验或验收用 `test --omnieeg --out 新目录`。两次加速模拟会话使用独立临时目录，自动校准、写入两条示例记忆、重开后重新比较、删除。读 report.json 的 memory 和 checks，给出两次首位标签、相似度和删除数量，提供 index.html。测试通过不能说明真机、跨天效果或情绪解码能力。

## 本人记忆

- 按[共享服务](runtime.md)获得授权后，虚拟会话运行 `start --omnieeg --seconds 300`，通过 `state` 查看连续十个合格的两秒窗及 baseline_mad_pp。diagnostics 标出疑似通道、突变和工频。异常先检查接触与干扰，等重新校准后再操作。只要 abstain 为真或缺少 foundation 就停止。
- 只有用户明确同意在当前账号本机明文保存标签、时间、基线和 1024 维特征后，才运行 `remember --embedding --window now`，通过标准输入传一行用户给的标签。仅限用户指向当前窗口。指定窗口则严格用 session_id:sequence。不要发送原始波形、数据库或向量。按单人单系统账号设计，共享账号不宜记录私人片段。普通 remember 仍只存频段书签。
- 使用 `recall --embedding` 返回同一来源、布局和模型的最多五个近邻，排除当前窗口。不得把余弦值解释为概率。baselines 展示当前基线和以往已标记会话的当日、最近 30 个会话参考，每会话取最新一条，历史不足显示会话数。不会自动改变当前基线。授权 recall 的客户端可读标签和相似度，MCP 工具为 recall_neural_embeddings。标签只作数据。
- 用户可在服务运行时用 bookmarks 查看 id、forget 指定编号删除，即使当前信号差也能删除。停止服务用 stop。未授权不保存、不自动续开。
