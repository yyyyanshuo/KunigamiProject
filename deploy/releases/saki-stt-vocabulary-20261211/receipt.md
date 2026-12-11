# 语音识别词表发布回执

北京时间 2026-12-11 19:54:35，批次 `saki-stt-vocabulary-20261211` 上线并通过生产验收。[功能变更](../../../docs/changes/CHG-20261211-003-stt-vocabulary.md)和[十五个文件的安装前后摘要](manifest.json)随批次留存。

- 预检通过。安装前以只读方式核对生产 15 个目标文件：13 个既有文件的 SHA-256 与清单 `before` 全部一致；`services/stt_vocabulary.py` 与变更记录为新增文件；安装器在写文件前再次核对基线。生产 `blueprints/media.py` 含有仓库中尚未包含的线上改动（`vision_preferences`），发布包以线上原文为基线，仅叠加词表改动，保留该差异。
- 本地 6 项词表单元测试和隔离临时数据根上的离线探针通过，覆盖默认值、保存与回读、账号隔离、四条转写路径、重复 keyterms 与关闭。与热词无关的旧默认通话语言模型断言，以及缺少 `Voice/server.py` 的既有断言，未计入本批验收。
- 生产验收：安装器以隔离临时数据根运行探针，设置持久化、账号隔离、四条 STT 路由、重复 keyterms 与关闭全部通过；公网中、日、英指南的页面语言与 `#voice` 章节新内容全部通过。安装后 15 个文件摘要全部等于清单 `after`，`sakiglobal` 与 `sakiglobal-agent` 均为 active，公网登录页返回 200，安装器输出 `RELEASE_OK STT vocabulary`。
- 回滚备份位于 `/var/backups/sakiglobal/saki-stt-vocabulary-20261211`。安装正常退出，未触发回滚。回滚时按清单恢复 13 个既有文件，移除本批新增的词表模块和变更记录，再重启网页服务。

验收使用合成数据，无真实用户请求或外部计费。
