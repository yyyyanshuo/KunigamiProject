# 2026 年度报告发布回执

北京时间 2026-12-11 20:25:59，批次 `saki-annual-report-20261211` 上线并通过生产验收。[功能变更](../../../docs/changes/CHG-20261211-003-annual-report.md)和[十六个文件的安装前后摘要](manifest.json)随批次留存。

- 第 2 步更新了 `manifest.json`：本次发布前，线上已包含同日 19:54 的语音词表批次，`app.py`、三语指南和 `CHANGELOG.md` 的线上内容与基础提交 1074851 不同。发布包按 `codex/global-beta` 与 `annual-report-2026` 合并后的内容重建了这 5 个文件，其余 11 个文件不变；`before` 取当时的线上 SHA-256，`refresh_baseline.py` 输出 `PASS: production baseline confirmed for 16 files (read-only)`。
- 第 3 步通过：246 项核心回归、32 个子测试和两项安全边界检查通过，输出 `PASS: offline core regression, payload and production hashes (16 files)`。
- 安装日志：`PASS keyword libraries: jieba 0.42.1 + janome`，`[Annual Report] preview 2026: {'refreshed': 1, 'skipped': 0, 'failed': 0}`，`PASS start-up preview computes only the preview account, with keywords`，`PASS floating entry appears only once the report is ready`，`PASS report page and API serve the computed report`，`RELEASE_OK annual report 2026: public login, guides in three languages, export script, signed-out API 401, synthetic probe; installed hashes match`，`TASK_LOG [Annual Report] preview 2026: {'refreshed': 1, 'skipped': 0, 'failed': 0}`。单位 `MemoryCurrent=360284160`（约 344 MiB），`Result=success ExecMainStatus=0`。
- 第 6 步通过：线上 16 个文件摘要与清单 `after` 一致，`PASS: offline core regression, payload and production hashes (16 files)`。
- 回滚备份位于 `/var/backups/sakiglobal/saki-annual-report-20261211`。安装正常退出，未触发回滚。回滚时按清单恢复 8 个既有文件，删除 8 个新增文件，重启 `sakiglobal` 与 `sakiglobal-task`。
- 验收使用合成数据；用户 1 的真实预览由任务进程计算，只读取计数，不读取真实账号内容。
