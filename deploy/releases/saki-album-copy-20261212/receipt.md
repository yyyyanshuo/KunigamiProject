# 聊天多图复制发布回执

- 批次 saki-album-copy-20261212，包含 [CHG-20261212-008](../../../docs/changes/CHG-20261212-008-album-copy.md)。经开发机受限发布入口上线，用户在对话中明确授权“上线”。
- 北京时间 2026-12-12 22:22:03 开始安装，22:22:08 完成。只重启了 `sakiglobal`；`sakiglobal-task` 和 `sakiglobal-agent` 未重启，安装后三项服务均为 active。
- 安装前两次只读核对线上基线（构建时和安装前）。6 个文件均为 `same`：页面模板和三语指南与基础提交 `fe80d57` 逐字节相同；`CHANGELOG.md` 只有年度报告条目的位置不同，清单 `before` 记录的是线上实际摘要。新增的变更记录线上原本不存在。
- 预检通过 246 项核心测试、32 项子测试和 2 项安全边界检查，输出 `PASS: payload, offline core regression and production hashes (6 files)`。
- 安装日志：`PASS chat page renders; multi-image copy keeps image tags; copy button shows a check mark`，`RELEASE_OK album copy: public login, guides in three languages, chat page probe; installed hashes match`，`Result=success`。
- 安装后复核：`PASS: production hashes match the release (6 files)`。另从开发机访问公网，确认登录页返回 200，中日英 `/guide#chat-images` 均含新段落。
- 未在生产账号中实际点击复制。聊天页行为由合成数据探针和本地页面验证，见变更记录。
- 生产备份位于 `/var/backups/sakiglobal/saki-album-copy-20261212`，未触发回滚。回滚方式：按[清单](manifest.json)恢复 5 个既有文件，删除新增的变更记录，重启 `sakiglobal`。
