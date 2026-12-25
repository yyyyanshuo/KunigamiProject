# 手机管理员迁移发布回执

- 批次 saki-mobile-migration-20261225，关联 [CHG-20261225-001](../../../docs/changes/CHG-20261225-001-mobile-migration.md)。北京时间 2026-12-25 10:45 复核生产摘要，10:47 完成手机联测，10:48 补验生产机隔离执行器。
- [11 个文件及安装前后 SHA-256](manifest.json) 含管理接口、模板、队列、执行器、后台进程、服务单元、三语指南、更新日志和变更记录。以线上为基线，保留无关差异。另将单元安装为 /etc/systemd/system/sakiglobal-migration.service，副本摘要一致。
- 首轮检查因新增路由总数变化停止，登记新增接口后重跑 deploy/check-release.py 通过。252 项核心测试、37 项子测试、2 项安全边界测试均通过。迁移专项及模拟失败回滚通过。
- 安装单元 release-saki-mobile-migration-20261225 退出码 0。生产备份 /var/backups/sakiglobal/saki-mobile-migration-20261225，旧文件及清单已逐项核对，新增文件在清单中 before 为空。未触发生产回滚。网页重启，任务服务和 Agent 未重启。独立 worker 已启用自启并持有排他锁。四项服务 active/running，复核时 NRestarts 均为 0。
- 公网登录页正常，迁移 API 未登录返回 401。中文、日文、英文 /guide 的语言头、页面语言、legacy-migration 锚点与操作说明通过。已装源码以合成管理员验证空列表、提交、鉴权、重复提交、重开后读取、二次确认和结果。
- [手机浏览器联测](mobile.cjs) 通过 [隔离通道](isolated_bridge.py) 调用服务器临时离线 Flask 实例。360×800 无头 Chrome 使用已安装模板、站内脚本和真实管理接口，模拟无关统计请求及队列冲突和完成状态。提交、关页、重开、提示、确认、显示完成和横向宽度均通过，页面脚本无异常。
- 另在生产机临时目录以合成两站、模拟 COS 和服务控制验证已安装 worker 与 engine，空账号迁移及变更后再次确认、备份替换均通过。未使用真实用户进行迁移，未在实体手机或真实管理员登录会话中执行破坏性操作。
