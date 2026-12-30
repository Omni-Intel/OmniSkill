# 研发规则

## A0 / A1 强制架构评审

按[共同规范](docs/product/DELIVERY.md)执行。开发分派前运行 A0，完整测试前由独立评审人运行 A1。缺少对应通过记录立即阻断。保留既有验收和发布条件。

所有设备入口遵守 [Q09-P0-15 通道、点位与作品需求对照](docs/product/FIRST_USE_P0.md)，新增设备同步维护现实形态的虚拟档案。

应用只依赖 Runtime API 和实际能力。发行号只供可信安装、归属校验和冻结审计使用。按 [P0-14/15](docs/product/FIRST_USE_P0.md) 验证跨发行复用。

首次使用遵循 [Runtime 首装和复用](docs/product/FIRST_USE_P0.md)，兼容即复用，Wave 联网和断网都优先随包安装。
