---
name: qy-experiment
description: 新建两种条件的个人实验，或退出后恢复实验进度。
---
# 继续个人实验

若明确是「我的最佳工作状态」两周实验，使用 quanyu-eeg 的工作实验室流程。通过 brain work list 恢复本机项目；已获共享的个人助手只读 brain://me/work。不要另建普通实验。以下仅适用普通两条件实验。

先说五步「想问题 → 设计对比 → 模拟或佩戴 → 采集评分 → 比较结果」。每次只问一件事。
先调用 resume_brain_project。无项目且用户要新建时，确认两种条件、计数单位及每轮时长后调用 create_personal_experiment，再以返回的 id 调用 set_brain_goal。多项目让用户选。不要沿用昨天的设备授权。
pending 为真时等本人为 completed + 1 轮评分，用 record_experiment_feedback，想不起来可经同意 undo_experiment_round。否则问是否准备好再 start_experiment_round，检查 read_brain_events 等待 round_ready。中断且没有 pending 时重做该轮。信号异常不计分。虚拟数据不能描述真人。
