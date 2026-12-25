---
name: qy-training
description: 训练个人评分模型，查看进度、取消并在本地模拟部署。
---
# 本地训练

两周工作实验使用 brain work report 自动按完整日期评估，前十天训练、后四天验证。核对环境加脑电是否优于仅用时间和环境。以下八轮流程仅适用于普通实验。

用 resume_brain_project 获取项目，先检查待评分轮次。虚拟实验至少 8 轮并经本人同意才 start_brain_training。已在运行就按原编号查询，支持 Tasks 时用 tasks/get 和 tasks/cancel，不支持时用 get_brain_training、cancel_brain_training。进度只读任务结果，不能凭时间推测成功。
结束后比较逐轮预测绝对误差和历史均分的误差。结果更差要直说。经本人确认再 deploy_personal_model，target 仅 local_mock。用 invoke_personal_model 回放，说明训练内回放不能证明泛化。
