# 跨会话历史召回发布回执

北京时间 2026-12-27 19:25，批次 `saki-cross-chat-recall-20261227` 已发布并验收。对应 [CHG-20261227-001](../../../docs/changes/CHG-20261227-001-cross-chat-recall.md)。

[安装清单与前后 SHA-256](manifest.json) 涵盖 app.py、blueprints/group.py、services/history_retrieval.py、services/prompt_builder.py、三语 templates/guide、CHANGELOG.md 和本次变更记录。按生产原文件合入指南及更新日志，保留线上原有条目。仓库中的变更记录在验收后补记状态。

- 发布门禁通过 308 项核心测试、37 项子测试、2 项安全边界测试，9 个文件基线全部匹配。归档本地与远端 SHA-256 均为 `602396d5373eee0349b72caf8959b2158fe39bbcd686180273061d8213613916`。
- 安装器再次校验基线、备份并核对旧文件，保留属主和权限原子替换。备份在 `/var/backups/sakiglobal/saki-cross-chat-recall-20261227`，新增变更记录的 before 为空。未触发回滚。
- 网页与任务服务重启。旧网页进程退出期间登录页短暂 502，之后网页、任务、Agent 均 active，登录页恢复 200。安装器核验全部目标摘要并返回 RELEASE_OK。
- 生产虚拟环境运行隔离合成数据探针，验证单聊和群聊双向检索、排除非成员群、群名及发言人、各 21 条窗口和时间顺序。未使用真实账号或真实模型。
- 独立公网请求三种语言的 /guide 均为 200，Content-Language、页面语言、memory 锚点、前后各 10 条、群名和发言者及同义词说明均匹配。
