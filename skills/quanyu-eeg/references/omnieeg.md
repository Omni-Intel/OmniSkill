# OmniEEG-0.1 本机编码

## 统一准备

应用开发第 08 步按需选用 [OmniEEG-0.1-Large](https://github.com/Omni-Intel/OmniEEG-0.1#model-overview)（282M）。先运行 `brain runtime model recommend`，旧参数 --use 只记录用途。reuse 直接继续，free_space 提示腾出空间后重查，ask_before_install 根据缺项询问一次。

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
