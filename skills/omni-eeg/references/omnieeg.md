# 按分析问题选模型或算法

## 统一准备

应用开发到第 07 步才展示下表的模型、算法和下载链接。当前 Skill 直接按表核对目标、输入和许可，商用另核授权。商店作品复用共享 Runtime 的节律规则，不下载模型。候选算法需要另行实现或验证，下文安装与测试仅限已核实支持相应命令的独立工具。优先核对用户已有模型的输入规范、目标人群、独立验证及许可。缺标签时不能把规则或模型向量当作已验证的状态。

|目标与任务参数|首选及验证|
|---|---|
|看原始波形 raw|直接绘图，检查计数、采样率与断流，无需模型|
|α 节律变化 bandpower|Welch 功率谱，比较后脑电极同条件下的频带占比|
|左右手运动想象 motor-imagery|[CSP + LDA](https://mne.tools/1.8/auto_examples/decoding/decoding_csp_eeg.html)，运动区多通道、本人标注、跨场次留出验证|
|已知频率刺激 ssvep|CCA，比较枕区信号与目标频率，测无目标误触|
|事件相关电位 erp|正则化 LDA，核实事件标记、时序与目标试次标签|
|感受分类 emotion|频带特征加线性 SVM，使用本人同步自评并跨场次验证|
|走神 attention 或疲劳 fatigue|逻辑回归，先定义任务探针、反应时或自评标签，比较行为基线与加入脑电后的误报漏报|
|片段特征比较 encoder|先用频带距离作对照，确需向量时可选 [OmniEEG-0.1-Large](https://github.com/Omni-Intel/OmniEEG-0.1#model-overview)。商用先核许可|

## 推荐时必须随附下载地址

每个首选和备选都要在当轮给出对应的可点击文件链接，不能只给论文、项目首页或安装命令。下表以外的模型先核实官方文件可下载、任务和许可匹配。无法提供有效权重地址时，不推荐为现成模型。现场无法联网验证须标明。下载地址不等于用户已同意安装。

- 预训练编码器只输出向量，列出主权重和配套文件。仅非商业候选，商用未另获许可时不推荐。
- 经典算法给出下表的实现源码下载，明确“无预训练权重”，说明是否需自训。源码不是即用模型或平台安装包，安装优先选适配 Python 和系统的发行包。用户限定开箱即用时，没有匹配权重就明确告知。
- 原始展示无需下载。命令返回 download_urls 供复核，download=false 表示未发起下载。

|任务|下载|
|---|---|
|bandpower|[scipy](https://files.pythonhosted.org/packages/ae/00/48c2f661e2816ccf2ecd77982f6605b2950afe60f60a52b4cbbc2504aa8f/scipy-1.13.1.tar.gz)|
|motor-imagery|[mne](https://files.pythonhosted.org/packages/49/95/7f452591f863ca9d5a98b171ca6d2b3c357e94ca02e02a87149776a7db8e/mne-1.8.0.tar.gz)、[scikit-learn](https://files.pythonhosted.org/packages/9e/a5/4ae3b3a0755f7b35a280ac90b28817d1f380318973cff14075ab41ef50d9/scikit_learn-1.6.1.tar.gz)|
|ssvep|[scikit-learn](https://files.pythonhosted.org/packages/9e/a5/4ae3b3a0755f7b35a280ac90b28817d1f380318973cff14075ab41ef50d9/scikit_learn-1.6.1.tar.gz)|
|erp|[scikit-learn](https://files.pythonhosted.org/packages/9e/a5/4ae3b3a0755f7b35a280ac90b28817d1f380318973cff14075ab41ef50d9/scikit_learn-1.6.1.tar.gz)|
|emotion|[scipy](https://files.pythonhosted.org/packages/ae/00/48c2f661e2816ccf2ecd77982f6605b2950afe60f60a52b4cbbc2504aa8f/scipy-1.13.1.tar.gz)、[scikit-learn](https://files.pythonhosted.org/packages/9e/a5/4ae3b3a0755f7b35a280ac90b28817d1f380318973cff14075ab41ef50d9/scikit_learn-1.6.1.tar.gz)|
|attention|[scikit-learn](https://files.pythonhosted.org/packages/9e/a5/4ae3b3a0755f7b35a280ac90b28817d1f380318973cff14075ab41ef50d9/scikit_learn-1.6.1.tar.gz)|
|fatigue|[scikit-learn](https://files.pythonhosted.org/packages/9e/a5/4ae3b3a0755f7b35a280ac90b28817d1f380318973cff14075ab41ef50d9/scikit_learn-1.6.1.tar.gz)|
|encoder|[model.safetensors](https://huggingface.co/omni-intel/OmniEEG-0.1/resolve/4df0dc8eccec1e476e7a196f7846c6a89b6b9f7e/model.safetensors)、[brain_atlas_forward.safetensors](https://huggingface.co/omni-intel/OmniEEG-0.1/resolve/4df0dc8eccec1e476e7a196f7846c6a89b6b9f7e/brain_atlas_forward.safetensors)、[config.json](https://huggingface.co/omni-intel/OmniEEG-0.1/resolve/4df0dc8eccec1e476e7a196f7846c6a89b6b9f7e/config.json)、[brain_atlas_meta.json](https://huggingface.co/omni-intel/OmniEEG-0.1/resolve/4df0dc8eccec1e476e7a196f7846c6a89b6b9f7e/brain_atlas_meta.json)|

只有 encoder 使用下方专用安装流程。reuse 直接复用，free_space 先检查空间，ask_before_install 先询问。

可说「我们会在这台电脑上装一份全域脑电模型，以后做其他应用也能共用。它能提取波形特征，用来比较两段脑电。首次从官方 GitHub、Hugging Face 和 Python 软件源下载，权重约 1.38 GB，依赖另计，保存在个人目录 .quanyu-eeg/models/OmniEEG-0.1。脑电留在本机。公开许可限非商业使用。现在帮你安装并继续吗？」

同意后按[安装与复查](memory.md)执行。已有[官方权重](https://huggingface.co/omni-intel/OmniEEG-0.1)只补缺项，失败说明原因并提供重试。明确拒绝后不再追问，可继续不调用模型的功能，说明限制。商用前另核对[许可](https://github.com/Omni-Intel/OmniEEG-0.1#license)。模型安装不授权采集或共享。

## 本机验证

在 Skill 根目录运行。其他目录下给 scripts/brain 加上完整路径。Windows 按 devices.md 使用已检查的解释器绝对路径。只验收已安装模型时直接执行第二条，等待命令退出。输出目录必须尚不存在。

```sh
python3 -IB -X utf8 scripts/brain runtime capabilities
python3 -IB -X utf8 scripts/brain runtime test --omnieeg --out omni-model-test
```

读取 report.json 的 encoder 和 frames，打开 index.html 对比正常、α 增强、接触不良和恢复。核对 verified_weights、official_api_equivalence、changed_input、encoder_gate。报告参数量、编码次数、基于同一已重采样输入的归一化向量最大绝对误差和会话编号。文件存在不代表加载成功。失败时提供原始错误，禁止用普通测试结果顶替。

- 测试用八导模拟输入，每两秒 500 点，经抗混叠重采样为 200 Hz、400 点。示例顺序 Fp1 Fp2 C3 C4 P3 P4 O1 O2。校准后每窗输出 1024 维向量。默认仅在内存保留本段参考和当前向量。只有明确选择向量记忆才跨会话写入。客户端可见与首个合格编码窗的余弦相似度和耗时。该相似度没有专注度或情绪含义。信号无效时重置。
- 持续虚拟服务可在 runtime start 后加 --omnieeg，遵循 [授权和停止规则](runtime.md)。真机须由用户另行同意，在同时具备 SDK 和模型依赖的解释器运行 runtime live，加 --omnieeg 和 --channels，按实际接线填写逗号分隔的标准电极名。禁止沿用虚拟布局猜测接线。

## 首次准备

使用[模型管理器](memory.md)检查、安装和修复。代码固定到 Omni-Intel/OmniEEG-0.1 的 4f3d64c，权重固定到 4df0dc8。Windows 支持 Python 3.12 x64。仓库版另提供 verify-windows.cmd --omnieeg。
