# 花期聊天发送失败保留输入框发布回执

- 批次 `saki-chat-send-failure-keep-input-20261130`，关联 [CHG-20261130-004](../../../docs/changes/CHG-20261130-004-chat-send-failure-keep-input.md)。北京时间 2026-11-30 16:24:33 完成安装与服务就绪核验（16:25:56 完成独立公网 HTTPS 复核）。
- [发布清单](manifest.json)包含 7 个代码、三语界面文案、站内指南、更新日志及变更记录文件（`templates/chat.html`、`static/locales/ui.json`、`templates/guide/zh-CN.html`、`templates/guide/ja.html`、`templates/guide/en.html`、`CHANGELOG.md`、`docs/changes/CHG-20261130-004-chat-send-failure-keep-input.md`）。安装前预检与安装后 `check-release.py --installed` 全部通过，SHA-256 均核对一致。
- 预检与安装均在离线/隔离夹具中通过 232 项核心测试、32 项子测试及 2 项安全边界测试；生产服务器 `probe.py` 使用隔离合成账号验证 `GET /chat/smoke`、`static/locales/ui.json`（保留线上已有键值与新增三语失败提示）、三语 `/guide` 与 `POST /api/smoke/messages` `request_id` 幂等重放/冲突拦截（`PROBE_OK`），未读取或修改生产用户数据。
- 安装后重启 `sakiglobal.service`，`sakiglobal.service`、`sakiglobal-task.service`、`sakiglobal-agent.service` 均为 `active`；安装单元退出码为 0（`Result=success`, `ExecMainStatus=0`），日志确认 `RELEASE_OK`。
- 独立无登录公网请求验证通过：`https://hellosaki.com/login` 返回 HTTP 200，`https://hellosaki.com/static/locales/ui.json` 返回 HTTP 200 且 SHA-256 与清单 `after` 一致（`905d3ef1001d5c07947deae6628cf6f0688837b6dc4b1b4908ef49b1d2c68b98`），`https://hellosaki.com/guide` 分别携带 `Accept-Language: zh-CN`、`ja`、`en` 均返回 HTTP 200、对应 `Content-Language` 及已更新的 `#chat` 章节文案。
- 备份位于 `/var/backups/sakiglobal/saki-chat-send-failure-keep-input-20261130`，未触发回滚。
