> 本文仅用于单独的控件测试和离线演示。开发应用时即使没有真机，也必须从 Runtime 的内置虚拟源读取 /v1/eeg，按 [开发与交付](build.md) 接入。

# 从没设备到第一次试用

默认只做离线模拟。不要要求用户操作命令。每轮标明步骤，已有选择沿用。下方命令都追加在已确认解释器执行的 scripts/brain 后面。Windows 用 python-windows.cmd check 返回的路径，Mac 用 python3，均带 -IB -X utf8。路径有空格要加引号。不要运行无参数向导。

## 第 08/12 步 · 模拟解码选择（先完成所选来源的 04–07）

用自己的话举一个贴近当前创意的例子，再问是否按这个顺序生成。比如「建议模拟专注 → 走神 → 回到专注，走神时提醒。你也能换成开心、难过，或加入断线。这些是测试输入，不判断你的真实感受。先用这一版吗？」选择明确就继续。模拟不用讲电极，真机才讲。

- 解释来源。预设标签直接驱动界面，不调用模型。节律观察用合成电压，滤波后每两秒比较 α、β 频段相对功率。二者都不能证明能识别真实走神。原始波形按通道记录随时间变化的电压，实时读取先检查质量，再对照个人基线。详见 runtime.md。
- 第 02 步按[任务选型](omnieeg.md)推荐方案，第 08 步仅按需安装。规则演示无需下载。真实情绪或走神识别还需经验证的下游模型和适用设备。
- 主动告诉用户「其他助手和程序也能读取这台电脑上经授权的模拟状态。想试就说‘让另一位助手读两分钟’。当前预览不共享。」不要为介绍功能自动开启服务。

## 第 10/12 步 · 只交预览

用全新输出目录，例 `starter --scene focus --out "work/first"`。不要自己重写已有场景。输出目录内的 app.html 是用户预览，index.html 是技术工作台。启动时只定位到第一窗，用户按自动演示才连播。给预览绝对路径并请用户点击一个按钮说出实际结果，然后结束这一轮。12 条等批测数字只代表合成信号的规则检查。

| 场景参数 | 按钮和顺序代码 | 对应互动 |
|---|---|---|
| focus | focused,drifting,back | 专注、走神提醒、回来 |
| mood | calm,happy,sad,tense | 平静、开心、难过、紧张变色 |
| rest | awake,tired,rested | 清醒、疲劳、恢复 |
| rhythm | alpha,beta | 根据合成波形实际计算选择节拍提示，不播放音乐 |

心情版仅改变圆球，平静湖水蓝、开心日光橙、难过雨雾紫、紧张珊瑚红。请按实物说明，不预告整屏变色。切换顺序从一种有效输入开始。前三类可用 `--sequence focused,drifting,poor,recover,back` 等指定各自顺序，每项两秒，重复可延长。poor、disconnect 后须 recover 才恢复。用 --message "喝口水吧" 改第二个输入的反馈。新创意按 build.md 开发自定义页面，提供场景切换、暂停、信号差、断开、恢复、手动验收和来源说明，不用已有模板冒充。

## 第 11–12 步 · 反馈后再交付

交付和回答原始数据问题时，先逐字引用命令返回的「本次应用实际依据」。可复核 app-data.json 中 simulation.driver 和 explanation。心情、专注、休息都是 scripted_labels，不能把独立批测使用的频段或电脑上已安装的模型说成驱动界面。只有 rhythm 使用 band_ratio。普通书签比较频段，向量记忆调用 OmniEEG 编码。

邀请用户按页内清单确认正常、信号差、恢复和重开。不能代用户勾选。本人试用并认可这一版后才运行 `release "work/first" --preview-confirmed`，校验失败不发布。给 dist/index.html，告知关闭即结束本地演示。记录未测项。自定义应用沿用 build.md。

## 可选共享 · 与回放分开

询问接收方、权限与时长。按 [共享说明](runtime.md) 确认模拟采集时长并 ensure，等 ready。仅本人经助手控制虚拟会话，例 runtime simulate happy。上述标签写在 simulated_input，origin 为 scripted；不是模型的 state。rhythm 改用 simulate alpha 或 beta。异常时不输出标签。页面按钮只控制离线预览，不会修改共享会话。

按客户端单独 grant。用 MCP 的 get_neural_snapshot、HTTP 查询、CLI state 或 WebSocket watch 订阅，权限见 runtime.md。需要给出方法时说明如何配置 OMNI_CLIENT_FILE 的路径，绝不向对话粘贴凭据。用接收端实际读取两次，核对同一 session_id 且 sequence 推进；不能把生成配置说成接通。按需 revoke，停止整个会话用 runtime stop。远程或云端访问另行评估。
