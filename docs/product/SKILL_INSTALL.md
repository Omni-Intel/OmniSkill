# 普通 Skill 源码安装

## 安装或更新

把[固定版本的源码目录](https://github.com/Omni-Intel/OmniSkill/tree/45807b3d638e3a2f3de5e58e38093325ad48f63c/skills/omni-eeg)链接或下方一段完整指令复制到 AI 助手的新对话。保留已有修改，确认加载后再开新对话说「我要开发一个脑电应用」。前四步无需注册或连接设备。第五步导入 Wave 后，由本人选择设备。公开发布另行由本人在 Wave 确认具体版本和范围。

### 中文

```text
请只从以下 GitHub 固定源码安装全域脑电 Skill（omni-eeg）。
https://github.com/Omni-Intel/OmniSkill/tree/45807b3d638e3a2f3de5e58e38093325ad48f63c/skills/omni-eeg
核对 Git 提交 45807b3d638e3a2f3de5e58e38093325ad48f63c 和源码树 SHA-256 5cdaa3bc6883e60efdafee047cfdc77f5c1419f733e9fad02e1145c0fc379a69。已加载同版请复用。否则先征得我同意，再按客户端安全流程安装并核对实际加载版本。无法访问、权限不足或校验不符时停止并说明原因，不换用其他来源。只用虚拟信号做本地原型，不登录或投稿，不连接设备，不读取真实脑电或公司文件。
```

### English

```text
Install Omni EEG Skill (omni-eeg) only from this pinned GitHub source.
https://github.com/Omni-Intel/OmniSkill/tree/45807b3d638e3a2f3de5e58e38093325ad48f63c/skills/omni-eeg
Verify Git commit 45807b3d638e3a2f3de5e58e38093325ad48f63c and source tree SHA-256 5cdaa3bc6883e60efdafee047cfdc77f5c1419f733e9fad02e1145c0fc379a69. Reuse a matching loaded version. Otherwise ask me first, follow the client’s security checks and verify the loaded version. Stop and explain if access, permissions or verification fail. Do not substitute another source. Prototype locally with simulated signals only. Do not sign in, submit, connect devices or read real EEG or company files.
```

## 发行核对

源码提交固定到产品目录。将后续指南提交写入外部发行清单的 skillEntry.guideCommit 和预检的 skillGuide。两个提交的产品子树必须相同。源码树摘要以目录相对路径为键，原始 Git 文件字节的 SHA-256 小写十六进制为值，按键排序为无多余空格、无 ASCII 转义的 UTF-8 JSON 后取 SHA-256。指南和清单位于产品目录外。

B.github 记录实际页面、复制内容及摘要。B.host 记录普通客户端的粘贴、发送、取源、安装和新会话加载，核对源码提交、下载树和加载树。手动导入、归档、预装或模拟结果不能替代现场证据。

首次体验先记录测试机已装版本，备份后确认目标 Skill 在客户端中不可见。独立记录复制、粘贴发送、安装结果及新会话加载，保存脱敏截图、来源链接、文本摘要、操作次数、时间和首次困难。主分支与预发布分开。只下载、手动导入 ZIP、终端代装、预置或沿用旧 Skill、跳过安全检查均不得算通过。无可复制入口或助手被阻断则原地记录原因。旧导入超时仅作诊断。

N13 要求验证正确入口，并拒绝旧版、漏证、错误摘要与手工替代。B.github 记录 GitHub 可见页面、实际复制内容及固定指向。B.host 记录普通对话输入、助手获取源码来源、实际 Git 提交和实算源码树摘要、安装及实际加载的内容指纹。安全检查未完成或路径错误必须拦截。两步及其截图与同一清单、轮次、角色绑定。路径验证通过后仍须依次完成 五阶段十一主题记录、明确投稿与审核分享、独立消费者实际下载同一作品并使用，再独立复核体验。Mac 与 Windows 证据独立，Windows 用实体电脑，本机 Codex 直连优先，UU 备用。工程检查不能替代用户操作。

当前 Q09/1.5 以[五阶段采集规范](CREATOR_RECEIPTS.md)和同版模板为准。十一项为检查主题，无需十一轮问答。
